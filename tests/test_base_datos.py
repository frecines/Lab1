# -*- coding: utf-8 -*-
"""Base de datos SQLite del proyecto: importacion, lectura, multiusuario, configuracion y apertura con solo el .db."""
import multiprocessing
import os
import shutil
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import qaqc_calc as calc  # noqa: E402
import qaqc_db  # noqa: E402
import qaqc_proyecto as qp  # noqa: E402
from app_api import Ajustes, Api  # noqa: E402
from servidor_dev import DialogosPrueba  # noqa: E402
from test_diamantina import _csv_lab  # noqa: E402
from test_qaqc import datos_sinteticos  # noqa: E402

DATOS = os.environ.get("QAQC_DD_DATOS")


def ok(r):
    assert r["ok"], r.get("error")
    return r["datos"]


@pytest.fixture()
def api(tmp_path):
    return Api(DialogosPrueba(), Ajustes(str(tmp_path / "ajustes.json")))


# ------------------------------------------------------------------------- nucleo
def test_tabla_ida_y_vuelta(tmp_path):
    db = qaqc_db.BaseDatos(str(tmp_path / "x" / "qaqc.db"))
    df = pd.DataFrame({"id": [1, 2, 3], "x": [1.5, np.nan, 3.0], "mixto": ["<0.001", 0.5, "abc"],
                       "fecha": pd.to_datetime(["2026-01-02", None, "2026-03-04"]), "txt": ["a", None, "c"]})
    db.importar_tabla("Batch", "b.xlsx", df, "h1", 10)
    r = db.leer_tabla("Batch")
    assert list(r.id) == [1, 2, 3] and r.x.isna().tolist() == [False, True, False]
    assert list(r.mixto) == ["<0.001", 0.5, "abc"]                       # numeros y textos tal como venian
    assert r.fecha.iloc[0] == pd.Timestamp("2026-01-02") and pd.isna(r.fecha.iloc[1])
    # una version nueva reemplaza a la anterior y deja historial
    db.importar_tabla("Batch", "b2.xlsx", df.head(2), "h2", 10)
    assert len(db.leer_tabla("Batch")) == 2 and db.nombres("Batch") == ["b2.xlsx"]
    h = db.historial()
    assert set(h.estado) == {"vigente", "reemplazado"} and len(h) == 2
    assert not db.activo_igual("Batch", "b.xlsx", "h1") and db.activo_igual("Batch", "b2.xlsx", "h2")
    db.desactivar("Batch", "b2.xlsx")
    assert db.leer_tabla("Batch") is None
    db.guardar_config("parametros", "{}")
    assert db.leer_config("parametros") == "{}" and db.leer_config("nada") is None


def test_entregas_de_laboratorio_con_duplicados_y_reemplazo(tmp_path):
    db = qaqc_db.BaseDatos(str(tmp_path / "qaqc.db"))
    df = pd.DataFrame({"COD_LAB": ["26204041", "26204042", "26204042", "x"], "ARCHIVO": "a.csv",
                       "Cu|MA405": ["0.1", "<0.001", "0.3", ""], "Ag|MA405": ["1", "2", "", "4"]})
    db.importar_lab("a.csv", "h", 1, {"LabjobNo": "PELIM1"}, df, "leyes")
    db.importar_lab("r.csv", "h2", 1, {}, df, "reanalisis")                  # se registra pero no guarda valores
    (nombre, meta, ancho), = db.leer_lab()
    assert nombre == "a.csv" and meta == {"LabjobNo": "PELIM1"} and len(ancho) == 4      # conserva filas repetidas
    assert list(ancho["Cu|MA405"]) == ["0.1", "<0.001", "0.3", ""] and ancho.COD_LAB.tolist() == df.COD_LAB.tolist()
    db.importar_lab("a.csv", "h3", 1, {"LabjobNo": "PELIM2"}, df.head(2), "leyes")      # mismo nombre: reemplaza
    (_, meta, ancho), = db.leer_lab()
    assert meta["LabjobNo"] == "PELIM2" and len(ancho) == 2


def _trabajador(args):
    ruta, k = args
    db = qaqc_db.BaseDatos(ruta)
    df = pd.DataFrame({"COD_LAB": [f"{26200000 + k * 1000 + i}" for i in range(300)], "ARCHIVO": f"e{k}.csv",
                       "Cu|MA405": [str(i / 10) for i in range(300)]})
    for rep in range(3):
        db.importar_lab(f"e{k}.csv", f"h{k}{rep}", 1, {"LabjobNo": f"L{k}"}, df, "leyes")
        db.guardar_config(f"c{k}", str(rep))
    return k


def test_varios_usuarios_escribiendo_a_la_vez(tmp_path):
    """Varios procesos (como varios equipos) importando entregas a la misma base: no se pierde ni se corrompe nada."""
    ruta = str(tmp_path / "red" / "qaqc.db")
    qaqc_db.BaseDatos(ruta)
    with multiprocessing.get_context("spawn").Pool(4) as pool:
        assert sorted(pool.map(_trabajador, [(ruta, k) for k in range(6)])) == list(range(6))
    db = qaqc_db.BaseDatos(ruta)
    lab = db.leer_lab()
    assert [n for n, _, _ in lab] == [f"e{k}.csv" for k in range(6)] and all(len(a) == 300 for _, _, a in lab)
    assert all(db.leer_config(f"c{k}") == "2" for k in range(6))
    assert db.resumen()["tablas"]["lab_valores"] == 6 * 300
    import sqlite3
    assert sqlite3.connect(ruta).execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert sqlite3.connect(ruta).execute("PRAGMA journal_mode").fetchone()[0] == "delete"


# ----------------------------------------------------------------------------- mina
def _excel_mina(tmp_path):
    leyes, sec = datos_sinteticos()
    f1, f2 = tmp_path / "bd.xlsx", tmp_path / "rep.xlsx"
    with pd.ExcelWriter(f1) as w:
        leyes.to_excel(w, sheet_name="General", index=False)
    with pd.ExcelWriter(f2) as w:
        sec.to_excel(w, sheet_name="LEYES SGS", index=False, startrow=1)
    return f1, f2


def test_mina_lee_de_la_base_y_da_lo_mismo(api, tmp_path):
    f1, f2 = _excel_mina(tmp_path)
    ok(api.crear_proyecto("mina", str(tmp_path / "p"), "M"))
    ok(api.llamar("cargar_archivo", ["BD_Leyes", str(f1)]))
    ok(api.llamar("cargar_archivo", ["Reporte_QAQC", str(f2)]))
    ok(api.llamar("procesar", ["1000", "1399", "(Todas)", "(Todos)"]))
    desde_base = api._sesion.res.reportes
    directo, _ = calc.unir_bases(calc.leer_bd_leyes(str(f1)), calc.leer_reporte_qaqc(str(f2)), 1000, 1399)
    esperado = calc.ResultadosQAQC(directo, dict(api._sesion.param.estandares)).reportes
    for k in esperado:
        pd.testing.assert_frame_equal(desde_base[k].reset_index(drop=True), esperado[k].reset_index(drop=True), check_dtype=False, obj=k)
    k = ok(api.llamar("estado", []))["estandares"][0]["clave"]
    for grupo, clave in (("cusum", k), ("lj", k), ("err_lab", "DP"), ("err_rel", "DP"), ("matriz", None), ("resumen", None)):
        g = ok(api.llamar("graficos", [grupo, clave]))
        assert g["graficos"] and g["titulo"].startswith("★"), grupo
    info = ok(api.llamar("info_base", []))
    assert info["importaciones"] == 2 and dict(info["tablas"])["datos_bd_leyes"] == 400
    # una version nueva del reporte reemplaza a la anterior sin volver a leer el resto
    ok(api.llamar("cargar_archivo", ["Reporte_QAQC", str(f2)]))
    assert ok(api.llamar("info_base", []))["importaciones"] == 3             # la misma version vuelve a quedar registrada


def test_mina_con_solo_el_db_en_otra_pc(api, tmp_path):
    f1, f2 = _excel_mina(tmp_path)
    ok(api.crear_proyecto("mina", str(tmp_path / "red"), "Mina red"))
    ok(api.llamar("cargar_archivo", ["BD_Leyes", str(f1)]))
    ok(api.llamar("cargar_archivo", ["Reporte_QAQC", str(f2)]))
    s = ok(api.llamar("std_leer", []))
    s["estandares"]["STD-13"]["titulo"] = "Editado en la red"
    ok(api.llamar("std_guardar", [s["estandares"], "qaqc"]))
    db = os.path.join(str(tmp_path / "red" / "Mina red"), "05_Base_de_datos", "qaqc.db")
    suelto = tmp_path / "pendrive" / "qaqc.db"
    suelto.parent.mkdir()
    shutil.copy(db, suelto)                                       # solo el archivo .db
    otra = Api(DialogosPrueba(), Ajustes(str(tmp_path / "otra" / "a.json")))
    info = ok(otra.abrir_base_datos(str(suelto)))
    assert info["modo"] == "mina" and info["nombre"] == "Mina red"
    e = ok(otra.llamar("estado", []))
    assert e["listo"] and e["archivos"]["BD_Leyes"] == "bd.xlsx" and ok(otra.llamar("procesar", ["1000", "1399", "(Todas)", "(Todos)"]))["muestras"] == 400
    assert ok(otra.llamar("std_leer", []))["estandares"]["STD-13"]["titulo"] == "Editado en la red"
    assert not api.abrir_base_datos(str(tmp_path / "bd.xlsx"))["ok"]            # no es una base SQLite


# ------------------------------------------------------------------------ diamantina
@pytest.mark.skipif(not DATOS, reason="QAQC_DD_DATOS no definido")
def test_diamantina_base_equivalencia_y_solo_db(api, tmp_path):
    j = lambda *a: os.path.join(DATOS, *a)  # noqa: E731
    ok(api.crear_proyecto("diamantina", str(tmp_path / "red"), "D"))
    shutil.copy(j("parametros.json"), api._proyecto.ruta_parametros())
    shutil.copy(j("ajustes_bitacora.csv"), api._proyecto.ruta_bitacora)
    ok(api.llamar("agregar", ["Batch", [j("BATCH.xlsx")]]))
    ok(api.llamar("agregar", ["Leyes", sorted(os.path.join(DATOS, "leyes_todas", n) for n in os.listdir(j("leyes_todas")))]))
    ok(api.llamar("agregar", ["Densidad", [j("BD_KPDI_MUESTRAS_DENSIDAD.xlsx")]]))
    ok(api.llamar("agregar", ["RoundRobin", [j("ALL_DATA_ROUND_ROBIN.xlsx")]]))
    e = ok(api.llamar("estado", []))
    assert e["muestras"] == 4676 and e["con_densidad"] and e["con_rr"]
    base = ok(api.llamar("info_base", []))
    assert base["importaciones"] >= 63 and dict(base["tablas"])["lab_valores"] > 50000
    t1 = ok(api.llamar("resultados", [True]))["tablas"]
    # la segunda apertura no vuelve a importar nada
    n_antes = len(api._sesion.e.db.historial(1000))
    ok(api.llamar("recargar", []))
    assert len(api._sesion.e.db.historial(1000)) == n_antes
    # otra PC con solo el .db: sin archivos de entrada, con la configuracion restaurada
    raiz_db = os.path.join(str(tmp_path / "red" / "D"), "05_Base_de_datos", "qaqc.db")
    suelto = tmp_path / "otra_pc" / "qaqc.db"
    suelto.parent.mkdir()
    shutil.copy(raiz_db, suelto)
    otra = Api(DialogosPrueba(), Ajustes(str(tmp_path / "x" / "a.json")))
    ok(otra.abrir_base_datos(str(suelto)))
    e2 = ok(otra.llamar("estado", []))
    assert e2["muestras"] == 4676 and e2["con_densidad"] and e2["con_rr"]
    assert ok(otra.llamar("resultados", [True]))["tablas"] == t1                   # mismos resultados
    assert ok(otra.llamar("parametros", []))["p"]["batch_desde"] == 19              # configuracion restaurada
    assert len(ok(otra.llamar("bitacora", []))["filas"]) > 5
    # quitar un archivo de leyes lo retira de la base
    nombre = ok(otra.llamar("entradas", []))["tipos"]["Leyes"]["archivos"][1]
    ok(otra.llamar("quitar", ["Leyes", nombre]))
    assert nombre not in ok(otra.llamar("entradas", []))["tipos"]["Leyes"]["archivos"]
    assert ok(otra.llamar("estado", []))["muestras"] == 4676                       # el batch sigue; las muestras sin ley quedan vacias


def test_configuracion_se_restaura_si_falta_el_archivo(api, tmp_path):
    ok(api.crear_proyecto("diamantina", str(tmp_path), "C"))
    ruta = api._proyecto.ruta_parametros("manual.json")
    ok(api.llamar("set_control_externo", [123])) if False else None
    api._sesion.e.manual = {"rr": {"CHNB-16|Cu": "Consistente"}}
    api._sesion.e.guardar_manual()
    assert os.path.exists(ruta)
    os.remove(ruta)
    ok(api.abrir_proyecto(api._proyecto.ruta))
    assert api._sesion.e.manual == {"rr": {"CHNB-16|Cu": "Consistente"}}
