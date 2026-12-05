# -*- coding: utf-8 -*-
"""Libro de configuracion (parametros + estandares + leyendas) y exportacion por batches."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import openpyxl  # noqa: E402

import dd_configuracion as cf  # noqa: E402
import dd_params as dp  # noqa: E402
from app_api import Ajustes, Api  # noqa: E402
from servidor_dev import DialogosPrueba  # noqa: E402


def ok(r):
    assert r["ok"], r.get("error")
    return r["datos"]


@pytest.fixture()
def api(tmp_path):
    a = Api(DialogosPrueba(), Ajustes(str(tmp_path / "aj.json")))
    ok(a.crear_proyecto("diamantina", str(tmp_path), "C1"))
    return a


def _editar(ruta, hoja, cambios):
    wb = openpyxl.load_workbook(ruta)
    ws = wb[hoja]
    cab = [c.value for c in ws[1]]
    for fila in ws.iter_rows(min_row=2):
        for clave, (col, nuevo) in cambios.items():
            if all(str(fila[cab.index(k)].value) == str(v) for k, v in clave):
                fila[cab.index(col)].value = nuevo
    wb.save(ruta)


def test_ida_y_vuelta_sin_cambios(api, tmp_path):
    ruta = str(tmp_path / "cfg.xlsx")
    ok(api.llamar("config_exportar", [ruta]))
    libro = openpyxl.load_workbook(ruta)
    assert set(libro.sheetnames) == {"LEEME", "Parametros", "Estandares", "Leyendas"}
    v = ok(api.llamar("config_vista", [ruta]))
    assert v["cambios"] == [] and set(v["hojas"]) == {"Parametros", "Estandares", "Leyendas"}


def test_importa_parametros_estandares_y_leyendas(api, tmp_path):
    ruta = str(tmp_path / "cfg.xlsx")
    ok(api.llamar("config_exportar", [ruta]))
    _editar(ruta, "Parametros", {(("Seccion", "LPD"), ("Clave", "Cu")): ("Valor", 0.004),
                                 (("Seccion", "DUP_ERROR"), ("Clave", dp.T_DC)): ("Valor", 25)})
    _editar(ruta, "Estandares", {(("Estandar", dp.T_SB), ("Elemento", "Zn")): ("BV", 0.02)})
    _editar(ruta, "Leyendas", {(("Tipo", "Alteración"), ("Codigo", 5)): ("Descripcion", "Argílica avanzada")})
    v = ok(api.llamar("config_vista", [ruta]))
    claves = [c[0] for c in v["cambios"]]
    assert "LPD.Cu" in claves and "DUP.Duplicado Campo (ddh)" in claves and f"BV.{dp.T_SB}.Zn" in claves
    assert any("leyenda Alteración 5" in c for c in claves)
    r = ok(api.llamar("config_aplicar", [ruta]))
    assert r["cambios"] >= 3
    p = ok(api.llamar("parametros", []))["p"]
    assert p["LPD"]["Cu"] == 0.004 and p["DUP"][dp.T_DC][0] == 25 and p["BV"][dp.T_SB]["Zn"] == 0.02
    ley = dict((x[0], x[1]) for x in ok(api.llamar("leyendas", []))["leyendas"]["alter"])
    assert ley[5] == "Argílica avanzada"


def test_solo_algunas_hojas_y_errores_claros(api, tmp_path):
    ruta = str(tmp_path / "cfg.xlsx")
    ok(api.llamar("config_exportar", [ruta]))
    wb = openpyxl.load_workbook(ruta)
    for h in ("Estandares", "Leyendas", "LEEME"):
        del wb[h]
    wb.save(ruta)
    assert ok(api.llamar("config_vista", [ruta]))["hojas"] == ["Parametros"]
    _editar(ruta, "Parametros", {(("Seccion", "LPD"), ("Clave", "Cu")): ("Valor", "abc")})
    r = api.llamar("config_vista", [ruta])
    assert not r["ok"] and "no es un número" in r["error"]
    _editar(ruta, "Parametros", {(("Seccion", "LPD"), ("Clave", "Cu")): ("Valor", 0.0001)})      # LPD < LD
    r = api.llamar("config_vista", [ruta])
    assert not r["ok"] and "LPD" in r["error"]
    with pytest.raises(cf.ErrorConfiguracion):
        wb = openpyxl.Workbook()
        wb.active.title = "Otra"
        wb.save(ruta)
        cf.leer(ruta, dp.normalizar({}))


def test_exportar_por_batches(tmp_path):
    datos = os.environ.get("QAQC_DD_DATOS")
    if not datos:
        pytest.skip("QAQC_DD_DATOS no definido")
    import shutil
    a = Api(DialogosPrueba(), Ajustes(str(tmp_path / "aj.json")))
    ok(a.crear_proyecto("diamantina", str(tmp_path), "E1"))
    j = lambda *x: os.path.join(datos, *x)  # noqa: E731
    leyes = sorted(os.path.join(datos, "leyes_todas", n) for n in os.listdir(j("leyes_todas")))
    shutil.copy(j("parametros.json"), a._proyecto.ruta_parametros())
    ok(a.llamar("agregar", ["Batch", [j("BATCH.xlsx")]]))
    ok(a.llamar("agregar", ["Leyes", leyes]))
    r = ok(a.llamar("exportar", [True, ["Duplicados"], "Con cambios", [19, 20]]))
    assert any("19" in x and x.endswith(".xlsx") for x in r["archivos"])
    assert all("19-20" in x or "19_20" in x or "19" in x for x in r["archivos"])
    assert not api_sin_seleccion(a)


def api_sin_seleccion(a):
    return a.llamar("exportar", [False, [], "Con cambios", []])["ok"]


def test_consultas_hechas(tmp_path):
    datos = os.environ.get("QAQC_DD_DATOS")
    if not datos:
        pytest.skip("QAQC_DD_DATOS no definido")
    import shutil
    a = Api(DialogosPrueba(), Ajustes(str(tmp_path / "aj.json")))
    ok(a.crear_proyecto("diamantina", str(tmp_path), "Q1"))
    j = lambda *x: os.path.join(datos, *x)  # noqa: E731
    leyes = sorted(os.path.join(datos, "leyes_todas", n) for n in os.listdir(j("leyes_todas")))
    shutil.copy(j("parametros.json"), a._proyecto.ruta_parametros())
    ok(a.llamar("agregar", ["Batch", [j("BATCH.xlsx")]]))
    ok(a.llamar("agregar", ["Leyes", leyes]))
    lista = ok(a.llamar("consultas", []))
    assert len(lista) >= 8
    for c in lista:
        r = ok(a.llamar("consulta", [c["clave"], "Cu", None, True]))
        assert r["tabla"]["cols"], c["clave"]
    # los duplicados con error coinciden con las tasas de error de la tabla de precision
    t3 = ok(a.llamar("resultados", [True]))["tablas"]["T3_Precision"]["filas"]
    fallas = next(f for f in t3 if f[0].startswith("Duplicado Campo") and f[1] == "Cu")[3]
    r = ok(a.llamar("consulta", ["duplicados_error", "Cu", None, True]))
    n_dc = sum(1 for f in r["tabla"]["filas"] if f[0] == "Duplicado de Campo")
    assert n_dc == int(float(fallas))
    # misma seleccion de batches que el informe
    r19 = ok(a.llamar("consulta", ["resumen_batch", "Todos", [19, 20], True]))
    assert {f[0] for f in r19["tabla"]["filas"]} == {"19", "20"}
    x = ok(a.llamar("consulta_exportar", ["blancos_fallidos", str(tmp_path / "c.xlsx"), "Todos", None, True]))
    assert os.path.exists(x["ruta"])
