# -*- coding: utf-8 -*-
"""API de la interfaz web (sin ventana): proyectos, modulo mina con datos sinteticos y
modulo diamantino (con los datos reales si QAQC_DD_DATOS apunta a ellos)."""
import os
import shutil
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import qaqc_proyecto as qp  # noqa: E402
from app_api import Ajustes, Api  # noqa: E402
from servidor_dev import DialogosPrueba  # noqa: E402
from test_qaqc import datos_sinteticos  # noqa: E402

DATOS = os.environ.get("QAQC_DD_DATOS")


@pytest.fixture()
def api(tmp_path):
    return Api(DialogosPrueba(), Ajustes(str(tmp_path / "ajustes.json")))


def ok(r):
    assert r["ok"], r.get("error")
    return r["datos"]


def test_proyecto_importa_y_limpia(tmp_path):
    p = qp.Proyecto.crear(str(tmp_path), "Campaña 1", "mina")
    origen = tmp_path / "BD leyes#U00a0.xlsx"
    origen.write_bytes(b"x")
    destino, accion = p.importar("BD_Leyes", str(origen))
    assert accion == "copiado" and os.path.basename(destino) == "BD leyes.xlsx"
    assert origen.exists()
    with pytest.raises(qp.ErrorProyecto):
        qp.Proyecto.crear(str(tmp_path), "Campaña 1", "mina")


def test_selector_y_errores(api, tmp_path):
    assert {m["clave"] for m in ok(api.inicio())["modos"]} == {"mina", "diamantina"}
    r = api.crear_proyecto("mina", str(tmp_path), "  ")
    assert not r["ok"] and "nombre" in r["error"].lower()
    info = ok(api.crear_proyecto("diamantina", str(tmp_path), "D1"))
    assert info["modo"] == "diamantina"
    assert [p["nombre"] for p in ok(api.listar_proyectos("diamantina", str(tmp_path)))] == ["D1"]
    assert ok(api.listar_proyectos("mina", str(tmp_path))) == []
    assert not api.llamar("__init__", [])["ok"]            # solo metodos publicos de la sesion
    ok(api.cerrar_proyecto())
    assert not api.llamar("estado", [])["ok"]


def test_mina_flujo(api, tmp_path):
    leyes, sec = datos_sinteticos()
    f_leyes, f_sec = tmp_path / "bd.xlsx", tmp_path / "rep.xlsx"
    with pd.ExcelWriter(f_leyes) as w:
        leyes.to_excel(w, sheet_name="General", index=False)
    with pd.ExcelWriter(f_sec) as w:
        sec.to_excel(w, sheet_name="LEYES SGS", index=False, startrow=1)
    ok(api.crear_proyecto("mina", str(tmp_path / "proy"), "M1"))
    ok(api.llamar("cargar_archivo", ["BD_Leyes", str(f_leyes)]))
    e = ok(api.llamar("cargar_archivo", ["Reporte_QAQC", str(f_sec)]))
    assert e["listo"] and e["rango"] == ["1000", "1399"] and e["filtros"]["mallas"]
    e = ok(api.llamar("procesar", ["1000", "1399", "(Todas)", "(Todos)"]))
    assert e["procesado"] and e["muestras"] == 400 and e["estandares"]
    t = ok(api.llamar("tablas", []))
    assert t["Duplicado"]["filas"] and "Estandares" in t
    g = ok(api.llamar("graficos", ["duplicado", "DC"]))
    assert len(g["graficos"]) == 6 and g["graficos"][0]["png"].startswith("data:image/png")
    assert g["graficos"][0]["puntos"]["x"], "los tooltips deben traer puntos"
    g = ok(api.llamar("graficos", ["estandar", e["estandares"][0]["clave"]]))
    assert g["graficos"]
    ok(api.llamar("graficos", ["historico"]))
    assert ok(api.llamar("exportar_reporte", []))["ruta"].endswith("Reporte_QAQC.xlsx")
    r = ok(api.llamar("ratio", ["2024", "Enero"]))
    assert r["filas"]
    assert not api.llamar("graficos", ["rma"])["ok"]        # sin control externo
    assert ok(api.llamar("guardar_graficos", ["blanco", "BF"]))["cantidad"] == 6
    d = ok(api.llamar("informe_datos", []))
    d.update(para="Jefe", anexo=False, acumulado=False)
    ruta = ok(api.llamar("informe", [d]))["ruta"]
    assert os.path.getsize(ruta) > 10000
    # el proyecto se reabre con los archivos ya cargados
    ok(api.cerrar_proyecto())
    ok(api.abrir_proyecto(str(tmp_path / "proy" / "M1")))
    assert ok(api.llamar("estado", []))["listo"]


def test_mina_estandares_protegidos(api, tmp_path):
    ok(api.crear_proyecto("mina", str(tmp_path), "M2"))
    s = ok(api.llamar("std_leer", []))
    assert s["estandares"] and not ok(api.llamar("std_clave", ["mala"]))
    assert ok(api.llamar("std_clave", ["qaqc"]))
    r = api.llamar("std_guardar", [s["estandares"], "mala"])
    assert not r["ok"] and "ontrase" in r["error"]


@pytest.mark.skipif(not DATOS, reason="QAQC_DD_DATOS no definido")
def test_diamantina_flujo(api, tmp_path):
    ok(api.crear_proyecto("diamantina", str(tmp_path), "D2"))
    j = lambda *a: os.path.join(DATOS, *a)  # noqa: E731
    leyes = sorted(os.path.join(DATOS, "leyes_todas", n) for n in os.listdir(j("leyes_todas")))
    shutil.copy(j("parametros.json"), api._proyecto.ruta_parametros())      # alcance del informe: batches 19-44
    ok(api.llamar("agregar", ["Batch", [j("BATCH.xlsx")]]))
    ok(api.llamar("agregar", ["Leyes", leyes]))
    ok(api.llamar("agregar", ["Densidad", [j("BD_KPDI_MUESTRAS_DENSIDAD.xlsx"), j("d783aba7-Dominios_de_Alteracion_MCP_2021.xlsx"),
                                            j("7d7f5177-Dominios_Litologicos_Toromocho_2021.xlsx")]]))
    ok(api.llamar("agregar", ["RoundRobin", [j("ALL_DATA_ROUND_ROBIN.xlsx")]]))
    e = ok(api.llamar("estado", []))
    assert e["con_datos"] and e["muestras"] == 4676 and e["con_densidad"] and e["con_rr"]
    r = ok(api.llamar("resultados", [True]))
    assert set(r["orden"]) == {"T1_Batches", "T2_RatioInsercion", "T3_Precision", "T4_Exactitud",
                               "T5_Contaminacion", "T6_LD_LPD"}
    assert len(r["manual"]) == len(r["tablas"]["T4_Exactitud"]["filas"])
    d = ok(api.llamar("datos", ["Todos", "Todos", "", False]))
    assert d["total"] == 4676 and d["filas"]
    g = ok(api.llamar("grafico", ["Duplicados", 0, "Cu", True]))
    assert not g["vacio"] and g["puntos"]["x"]
    assert not ok(api.llamar("grafico", ["Blancos", 0, "Cu", False]))["vacio"]
    assert not ok(api.llamar("grafico", ["LPD", 0, "Cu", True]))["vacio"]
    dn = ok(api.llamar("densidad", ["Alteración", 2]))
    assert not dn["vacio"] and "322 muestras" in dn["info"]
    rr = ok(api.llamar("rr", [None, "Cu"]))
    assert not rr["vacio"] and rr["sugerencia"]["filas"]
    ok(api.llamar("rr_aplicar", []))
    # ajuste rapido exige justificacion y deja bitacora
    cod = d["filas"][0][4]
    assert not api.llamar("ajuste_rapido", [cod, "Omitir", "", "", ""])["ok"]
    ok(api.llamar("ajuste_rapido", [cod, "Omitir", "", "", "prueba"]))
    assert ok(api.llamar("bitacora", []))["filas"][-1][0] == cod
    ok(api.llamar("quitar_ajustes", [cod]))
    # parametros: formulario -> validacion -> guardado
    p = ok(api.llamar("parametros", []))["p"]
    form = {k: p[k] for k in ("LD", "MAX", "LPD", "BV", "DUP", "FC_BLANCO", "FACTOR_MIN", "FACTOR_MAX", "batch_desde",
                              "batch_hasta", "control_externo", "METODO", "METODO_SOBRELIMITE", "DENS",
                              "COLUMNAS_BATCH", "TIPOS")}
    assert ok(api.llamar("parametros_cambios", [form])) == []
    form["LPD"] = dict(form["LPD"], Cu="abc")
    assert "no es un número" in api.llamar("parametros_cambios", [form])["error"]
    x = ok(api.llamar("exportar", [True, ["Duplicados"], "Con cambios"]))
    assert any(a.endswith(".xlsx") for a in x["archivos"]) and sum(a.endswith(".png") for a in x["archivos"]) == 15


def test_proyecto_portable_mina(api, tmp_path):
    """Los estandares y los archivos viven dentro del proyecto: copiar la carpeta basta."""
    import shutil
    leyes, sec = datos_sinteticos()
    f_leyes, f_sec = tmp_path / "bd.xlsx", tmp_path / "rep.xlsx"
    with pd.ExcelWriter(f_leyes) as w:
        leyes.to_excel(w, sheet_name="General", index=False)
    with pd.ExcelWriter(f_sec) as w:
        sec.to_excel(w, sheet_name="LEYES SGS", index=False, startrow=1)
    ok(api.crear_proyecto("mina", str(tmp_path / "pc1"), "Mi proyecto"))
    ok(api.llamar("cargar_archivo", ["BD_Leyes", str(f_leyes)]))
    ok(api.llamar("cargar_archivo", ["Reporte_QAQC", str(f_sec)]))
    s = ok(api.llamar("std_leer", []))
    s["estandares"]["STD-13"]["titulo"] = "Estandar editado"
    ok(api.llamar("std_guardar", [s["estandares"], "qaqc"]))
    ruta = str(tmp_path / "pc1" / "Mi proyecto")
    assert os.path.isfile(os.path.join(ruta, "02_Parametros", "estandares.json"))
    assert os.path.isfile(os.path.join(ruta, "01_Entradas", "01_BD_Leyes", "bd.xlsx"))
    # "otra PC": copia de la carpeta y una instalacion sin nada previo
    shutil.copytree(ruta, str(tmp_path / "pc2" / "Mi proyecto"))
    otra = Api(DialogosPrueba(), Ajustes(str(tmp_path / "otra" / "ajustes.json")))
    ok(otra.abrir_proyecto(str(tmp_path / "pc2" / "Mi proyecto")))
    e = ok(otra.llamar("estado", []))
    assert e["listo"] and e["archivos"]["BD_Leyes"] == "bd.xlsx"
    assert ok(otra.llamar("std_leer", []))["estandares"]["STD-13"]["titulo"] == "Estandar editado"
    assert os.path.isfile(os.path.join(str(tmp_path / "pc2" / "Mi proyecto"), "LEEME.txt"))


def test_carpetas_de_proyectos_por_modulo(api, tmp_path):
    inicio = ok(api.inicio())
    assert inicio["raices"]["mina"] != inicio["raices"]["diamantina"]
    ok(api.listar_proyectos("mina", str(tmp_path / "a")))
    ok(api.listar_proyectos("diamantina", str(tmp_path / "b")))
    inicio = ok(api.inicio())
    assert inicio["raices"]["mina"] == str(tmp_path / "a") and inicio["raices"]["diamantina"] == str(tmp_path / "b")


@pytest.mark.skipif(not DATOS, reason="QAQC_DD_DATOS no definido")
def test_diamantina_lpd_e_informe(api, tmp_path):
    ok(api.crear_proyecto("diamantina", str(tmp_path), "D3"))
    j = lambda *a: os.path.join(DATOS, *a)  # noqa: E731
    shutil.copy(j("parametros.json"), api._proyecto.ruta_parametros())
    ok(api.llamar("agregar", ["Batch", [j("BATCH.xlsx")]]))
    ok(api.llamar("agregar", ["Leyes", sorted(os.path.join(DATOS, "leyes_todas", n) for n in os.listdir(j("leyes_todas")))]))
    ok(api.llamar("agregar", ["Densidad", [j("BD_KPDI_MUESTRAS_DENSIDAD.xlsx"), j("d783aba7-Dominios_de_Alteracion_MCP_2021.xlsx")]]))
    # LPD: ley original vs error relativo, filtro por rango y guardado del valor elegido
    d = ok(api.llamar("lpd_datos", ["Ag", "Duplicado Pulpa", "ninguno", "", ""]))
    assert d["n"] > 30 and d["puntos"][0]["er"] >= 0 and d["lpd"] == 0.3
    sub = ok(api.llamar("lpd_datos", ["Ag", "Duplicado Pulpa", "cod", d["rango"]["cod"][0], d["rango"]["cod"][0] + 500]))
    assert 0 < sub["n"] < d["n"]
    assert not api.llamar("lpd_guardar", ["Ag", "0,1"])["ok"]            # menor que el LD (0.2)
    assert ok(api.llamar("lpd_guardar", ["Ag", "0,35"]))["lpd"] == 0.35
    assert ok(api.llamar("lpd_datos", ["Ag", "Duplicado Pulpa", "ninguno", "", ""]))["lpd"] == 0.35
    assert ok(api.llamar("parametros", []))["p"]["LPD"]["Ag"] == 0.35
    # informe Word con el formato del modelo
    datos = ok(api.llamar("informe_datos", []))
    datos.update(para="Ing. Prueba", graficos=False, anexo=False, recomendaciones="Reanalizar los estandares")
    ruta = ok(api.llamar("informe", [datos]))["ruta"]
    import docx
    doc = docx.Document(ruta)
    texto = "\n".join(p.text for p in doc.paragraphs)
    assert "REPORTE QA/QC" in texto and "RESUMEN" in texto and "4.0 CONCLUSIONES" in texto
    assert "Reanalizar los estandares" in texto and "[completar]" in texto
    assert len(doc.tables) == 11 and doc.tables[1].rows[1].cells[4].text.isdigit()
    assert doc.tables[0].rows[0].cells[1].text == "Ing. Prueba"
    assert "0.35" in "".join(c.text for r in doc.tables[8].rows for c in r.cells)       # Tabla 6 con el LPD nuevo


# ------------------------------------------------------------------ licencia
def test_fecha_limite_usa_la_fecha_de_internet(tmp_path, monkeypatch):
    from datetime import datetime, timedelta

    import qaqc_config as cfg
    import qaqc_licencia as lic
    monkeypatch.setattr(cfg, "FECHA_LIMITE", datetime(2026, 12, 1))
    v = str(tmp_path / "codbase.dat")
    # reloj de la PC atrasado, pero internet dice que ya paso la fecha: vencida
    assert lic.vencida(web=datetime(2026, 12, 5), pc=datetime(2026, 1, 1), ruta_vista=v)
    # sin internet y con el reloj atrasado: se usa la ultima fecha vista (anti-retroceso)
    assert lic.vencida(web=None, pc=datetime(2026, 1, 1), ruta_vista=v)
    # dentro de plazo (ruta nueva): no vence
    v2 = str(tmp_path / "otra.dat")
    assert not lic.vencida(web=datetime(2026, 6, 1), pc=datetime(2026, 1, 1), ruta_vista=v2)
    assert lic.fecha_actual(web=None, pc=datetime(2026, 3, 1), ruta_vista=v2) == (datetime(2026, 6, 1), "pc")
    # archivo de fecha manipulado: se ignora
    open(v2, "w").write("2020-01-01T00:00:00|firmafalsa")
    assert lic.leer_vista(v2) is None
    monkeypatch.setattr(cfg, "FECHA_LIMITE", None)
    assert not lic.vencida(web=datetime(2030, 1, 1), ruta_vista=v2)


def test_fecha_web_toma_la_primera_fuente_que_responde():
    from datetime import datetime

    import qaqc_licencia as lic

    def leer(url):
        if "mala" in url:
            raise OSError("sin conexion")
        return datetime(2026, 7, 7)
    assert lic.fecha_web(("https://mala.1", "https://buena.2"), leer) == datetime(2026, 7, 7)
    assert lic.fecha_web(("https://mala.1",), leer) is None


def test_recorrido_inicial_se_recuerda(api, tmp_path):
    assert ok(api.tour_visto("diamantina")) is False
    ok(api.tour_marcar("diamantina", True))
    assert ok(api.tour_visto("diamantina")) is True and ok(api.tour_visto("mina")) is False
    ok(api.crear_proyecto("diamantina", str(tmp_path), "G1"))
    assert ok(api.llamar("conteo_entradas", [])) == {"Batch": 0, "Leyes": 0, "Densidad": 0, "RoundRobin": 0, "DensMatriz": 0, "DensResultados": 0, "LabSec_Batch": 0, "LabSec_Resultados": 0, "LabSec_Informe": 0}
    pasos = ok(api.llamar("entradas", []))["tipos"]
    assert [(t["paso"], t["obligatorio"]) for t in pasos.values()] == [(1, True), (2, True), (3, False), (4, False), (5, False), (6, False), (7, False), (8, False), (9, False)]
    assert not any(".xlsx" in t["ayuda"] or "PELIM" in t["ayuda"] or "ALL_DATA" in t["ayuda"] for t in pasos.values())


def test_leyendas_internas_editables_e_importables(api, tmp_path):
    import dd_leyendas as ley
    ok(api.crear_proyecto("diamantina", str(tmp_path), "L1"))
    r = ok(api.llamar("leyendas", []))
    assert not r["propias"] and len(r["leyendas"]["alter"]) == 16 and len(r["leyendas"]["lito"]) == 19
    # editar: agregar un codigo nuevo y guardar
    datos = r["leyendas"]
    datos["alter"].append([30, "Alteración nueva", "nva"])
    r = ok(api.llamar("leyendas_guardar", [datos]))
    assert r["propias"] and [30, "Alteración nueva", "nva"] in r["leyendas"]["alter"]
    assert not api.llamar("leyendas_guardar", [{"alter": [[1, "a", ""], [1, "b", ""]], "lito": []}])["ok"]      # codigo repetido
    assert not api.llamar("leyendas_guardar", [{"alter": [["x", "a", ""]], "lito": []}])["ok"]                # codigo no numerico
    # plantilla -> se llena -> se importa (combina con lo que hay)
    plantilla = str(tmp_path / "plantilla.xlsx")
    ok(api.llamar("leyendas_plantilla", [plantilla]))
    import pandas as pd
    with pd.ExcelWriter(plantilla) as w:
        pd.DataFrame({"Codigo": [40, 2], "Descripcion": ["Argílica avanzada", "Potásica (editada)"], "Abreviatura": ["aa", "bio"]}).to_excel(w, sheet_name="Alteracion", index=False)
        pd.DataFrame({"Codigo": [50], "Descripcion": ["Litología nueva"], "Abreviatura": ["ln"]}).to_excel(w, sheet_name="Litologia", index=False)
    imp = ok(api.llamar("leyendas_importar", [plantilla, ok(api.llamar("leyendas", []))["leyendas"]]))
    cods = [f[0] for f in imp["leyendas"]["alter"]]
    assert 40 in cods and 30 in cods and cods.count(2) == 1
    assert [f for f in imp["leyendas"]["alter"] if f[0] == 2][0][1] == "Potásica (editada)" and imp["leidos"] == {"alter": 2, "lito": 1}
    # CSV con columna Tipo
    csv_ = tmp_path / "ley.csv"
    csv_.write_text("Tipo;Codigo;Descripcion;Abreviatura\nlitologia;60;Otra;ot\nalteracion;61;Otra alt;oa\n", encoding="utf-8")
    imp = ok(api.llamar("leyendas_importar", [str(csv_), imp["leyendas"]]))
    assert [60, "Otra", "ot"] in imp["leyendas"]["lito"] and [61, "Otra alt", "oa"] in imp["leyendas"]["alter"]
    # restablecer vuelve a los internos
    assert not ok(api.llamar("leyendas_restablecer", []))["propias"]
    assert len(ley.predeterminadas()["alter"]) == 16


@pytest.mark.skipif(not DATOS, reason="QAQC_DD_DATOS no definido")
def test_densidad_actualizar_y_leyendas_internas(api, tmp_path):
    ok(api.crear_proyecto("diamantina", str(tmp_path), "D5"))
    maestro = os.path.join(DATOS, "BD_KPDI_MUESTRAS_DENSIDAD.xlsx")
    assert not api.llamar("densidad_actualizar", [os.path.join(DATOS, "BATCH.xlsx")])["ok"]       # sin hoja DENS
    r = ok(api.llamar("densidad_actualizar", [maestro]))
    assert r["antes"] == 0 and r["despues"] > 0
    # solo el maestro (sin archivos de leyenda): los nombres salen de las leyendas internas
    d = ok(api.llamar("densidad", ["Alteración", 2]))
    assert not d["vacio"] and any("Potasica" in f[1] for f in d["tabla"]["filas"])
    assert ok(api.llamar("leyendas", []))["sin_leyenda"] == {"alter": [], "lito": []}
    # version nueva con otro nombre: reemplaza (la anterior queda en _quitados)
    nueva = tmp_path / "densidad_nueva.xlsx"
    shutil.copy(maestro, nueva)
    r2 = ok(api.llamar("densidad_actualizar", [str(nueva)]))
    assert r2["antes"] == r["despues"] and r2["despues"] == r["despues"] and r2["archivo"] == "densidad_nueva.xlsx"
    pr = api._proyecto
    assert [os.path.basename(f) for f in pr.archivos("Densidad")] == ["densidad_nueva.xlsx"]
    assert any("_quitados" in a for a in [os.path.join(dp_, n) for dp_, _, ns in os.walk(pr.entradas("Densidad")) for n in ns])
    # un codigo sin leyenda se avisa
    ley = ok(api.llamar("leyendas", []))["leyendas"]
    ley["alter"] = [f for f in ley["alter"] if f[0] != 2]
    sl = ok(api.llamar("leyendas_guardar", [ley]))["sin_leyenda"]
    assert sl["alter"] == [2]


def test_rangos_de_batches_para_el_informe():
    import dd_informe as di
    assert di.rango_texto([19, 20, 21, 23, 30, 31]) == "19 al 21, 23 y 30 al 31" and di.rango_texto([5]) == "05"
    assert di.etiqueta_batches([19, 20, 21, 23, 30]) == "B19-21_23_30" and di.etiqueta_batches([44]) == "B44"


@pytest.mark.skipif(not DATOS, reason="QAQC_DD_DATOS no definido")
def test_informe_por_cantidad_de_batches(api, tmp_path):
    import docx
    ok(api.crear_proyecto("diamantina", str(tmp_path), "B1"))
    j = lambda *a: os.path.join(DATOS, *a)  # noqa: E731
    shutil.copy(j("parametros.json"), api._proyecto.ruta_parametros())
    ok(api.llamar("agregar", ["Batch", [j("BATCH.xlsx")]]))
    ok(api.llamar("agregar", ["Leyes", sorted(os.path.join(DATOS, "leyes_todas", n) for n in os.listdir(j("leyes_todas")))]))
    lista = ok(api.llamar("informe_batches", []))
    assert lista["alcance"] == [19, 44]
    por_defecto = [x["batch"] for x in lista["batches"] if x["en_alcance"] and x["con_resultados"]]
    assert por_defecto[0] == 19 and len(por_defecto) == 26
    datos = ok(api.llamar("informe_datos", []))
    datos.update(graficos=False, anexo=False, batches=[19, 20, 21, 23])
    ruta = ok(api.llamar("informe", [datos]))["ruta"]
    assert ruta.endswith("_B19-21_23.docx")
    doc = docx.Document(ruta)
    t1 = doc.tables[1]
    assert [r.cells[0].text for r in t1.rows[1:]] == ["19", "20", "21", "23"]
    total = sum(int(r.cells[4].text) for r in t1.rows[1:])
    texto = "\n".join(p.text for p in doc.paragraphs)
    assert f"que incluyen {total} muestras" in texto and "19 al 21 y 23" in texto
    # el alcance guardado en Parametros no cambia
    assert ok(api.llamar("parametros", []))["p"]["batch_hasta"] == 44 and ok(api.llamar("estado", []))["muestras"] == 4676
    assert not api.llamar("informe", [dict(datos, batches=[9999])])["ok"]
