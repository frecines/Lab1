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


# ------------------------------------------------------------ elementos adicionales
def _p_con_au(**extra):
    p = dp.normalizar({"ELEMENTOS": [dict({"nombre": "Au", "unidad": "g/t"}, **extra)]})
    p["LD"]["Au"], p["MAX"]["Au"], p["LPD"]["Au"] = 0.01, 100.0, 0.02
    for t in dp.TIPOS_STD:
        p["BV"][t]["Au"] = 0.5
    return p


def test_parametros_con_elemento_adicional():
    p = _p_con_au()
    assert dp.elementos(p) == dp.ELEM_BASE + ["Au"] and p["ELEMENTOS"][0]["divisor"] == 1.0
    dp.validar(p)
    dp.activar(p)
    try:
        assert dp.ELEM[-1] == "Au" and dp.UNIDAD["Au"] == "g/t" and dp.DIVISOR["Au"] == 1.0
    finally:
        dp.activar(dp.normalizar({}))
    assert dp.ELEM == dp.ELEM_BASE and "Au" not in dp.UNIDAD
    falta = dp.normalizar({"ELEMENTOS": [{"nombre": "Fe", "unidad": "%"}]})
    with pytest.raises(dp.ErrorParametros, match="LD de Fe"):
        dp.validar(falta)
    for malo, msg in (("Cu", "repetido"), ("1x", "no válido"), ("A u", "no válido")):
        with pytest.raises(dp.ErrorParametros, match=msg):
            dp.validar(dict(_p_con_au(), ELEMENTOS=[{"nombre": malo, "unidad": "%", "divisor": 1e4, "metodo": "", "metodo_sobre": ""}]))


def test_leyes_con_elemento_y_metodo_propio(tmp_path):
    import dd_leyes as dl
    lineas = ["LabjobNo :,PELIM2600001", "DispatchNo :,GQ26-01-0001", "CLIENT :,C", "# of SAMPLES:,2", "DATE RECEIVED :,01/07/2026",
              "DATE FINALIZED :,10/07/2026", "PROJECT :,P", "CERTIFICATE COMMENTS :,", "",
              ",WGHT,MA405,FA350,", "SAMPLE,WGT,Cu,Au,", "DESCRIPTION,kg,%,g/ton,",
              "MIN DETECTION,0.01,0.001,0.01,", "MAX DETECTION,,1,100,",
              "26204041,0.2,0.156,0.35,", "26204042,0.2,0.223,<0.01,"]
    ruta = tmp_path / "au.csv"
    ruta.write_text("\r\n".join(lineas) + "\r\n", encoding="utf-8-sig")
    avisos = []
    d = dl.cargar_leyes([str(ruta)], _p_con_au(metodo="FA350"), avisos)
    assert list(d.Au.round(3)) == [0.35, 0.005] and list(d.Au_flag) == ["", "<"]
    assert d.Cu.iloc[0] == 0.156
    assert not [a for a in avisos if "Au" in a]
    # sin el metodo propio, avisa que falta Au con MA405
    avisos = []
    dl.cargar_leyes([str(ruta)], _p_con_au(), avisos)
    assert any("Au" in a and "MA405" in a for a in avisos)


def test_libro_con_elemento_nuevo(tmp_path):
    p = _p_con_au(metodo="FA350")
    ruta = str(tmp_path / "cfg.xlsx")
    cf.exportar(ruta, p)
    libro = openpyxl.load_workbook(ruta)
    assert any(r[0].value == "ELEMENTO" and r[1].value == "Au" for r in libro["Parametros"].iter_rows(min_row=2))
    assert any(r[2].value == "Au" for r in libro["Estandares"].iter_rows(min_row=2))
    c = cf.leer(ruta, dp.normalizar({}))                   # un proyecto sin Au recibe el elemento desde el libro
    assert dp.elementos(c["p"])[-1] == "Au" and c["p"]["ELEMENTOS"][0]["metodo"] == "FA350"
    assert c["p"]["LPD"]["Au"] == 0.02 and c["p"]["BV"][dp.T_SB]["Au"] == 0.5
    wb = openpyxl.load_workbook(ruta)                      # sin las filas ELEMENTO el elemento se quita (las demas siguen)
    ws = wb["Parametros"]
    for fila in list(ws.iter_rows(min_row=2)):
        if str(fila[0].value).startswith("ELEMENTO") or fila[1].value == "Au":
            for c_ in fila:
                c_.value = None
    ws2 = wb["Estandares"]
    for fila in ws2.iter_rows(min_row=2):
        if fila[2].value == "Au":
            for c_ in fila:
                c_.value = None
    wb.save(ruta)
    assert cf.leer(ruta, p)["p"]["ELEMENTOS"] == []
    wb = openpyxl.load_workbook(ruta)                      # un elemento desconocido da un mensaje que indica como agregarlo
    wb["Parametros"].append(["LD", "Fe", 0.01, ""])
    wb.save(ruta)
    with pytest.raises(cf.ErrorConfiguracion, match="fila ELEMENTO"):
        cf.leer(ruta, p)


def test_elemento_adicional_en_todo_el_flujo(tmp_path):
    datos = os.environ.get("QAQC_DD_DATOS")
    if not datos:
        pytest.skip("QAQC_DD_DATOS no definido")
    import shutil

    import docx
    a = Api(DialogosPrueba(), Ajustes(str(tmp_path / "aj.json")))
    ok(a.crear_proyecto("diamantina", str(tmp_path), "X1"))
    j = lambda *x: os.path.join(datos, *x)  # noqa: E731
    leyes = sorted(os.path.join(datos, "leyes_todas", n) for n in os.listdir(j("leyes_todas")))
    shutil.copy(j("parametros.json"), a._proyecto.ruta_parametros())
    ok(a.llamar("agregar", ["Batch", [j("BATCH.xlsx")]]))
    ok(a.llamar("agregar", ["Leyes", leyes]))
    try:
        form = ok(a.llamar("parametros", []))["p"]
        form["ELEMENTOS"] = [{"nombre": "Au", "unidad": "g/t", "divisor": "1", "metodo": "", "metodo_sobre": ""}]
        for k, v in (("LD", 0.01), ("MAX", 100), ("LPD", 0.02)):
            form[k]["Au"] = str(v)
        for t in dp.TIPOS_STD:
            form["BV"][t]["Au"] = "0.5"
        ok(a.llamar("parametros_guardar", [form]))
        assert [e["nombre"] for e in ok(a.llamar("elementos", []))] == dp.ELEM_BASE + ["Au"]
        assert not ok(a.llamar("grafico", ["Duplicados", 0, "Au", True]))["vacio"]
        assert ok(a.llamar("consulta", ["duplicados_error", "Au", None, True]))["tabla"]["cols"]
        r = ok(a.llamar("resultados", [True]))
        assert any(f[1] == "Au" for f in r["tablas"]["T3_Precision"]["filas"])
        d = ok(a.llamar("informe_datos", []))
        d.update(para="A", de="B", asunto="X", graficos=False, anexo=False)
        ruta = ok(a.llamar("informe", [d]))["ruta"]
        texto = "\n".join(p_.text for p_ in docx.Document(ruta).paragraphs)
        assert "Anexo 2" in texto and "elementos adicionales" in texto
        # y se puede volver a los cinco elementos base
        form["ELEMENTOS"] = []
        ok(a.llamar("parametros_guardar", [form]))
        assert dp.ELEM == dp.ELEM_BASE
    finally:
        dp.activar(dp.normalizar({}))


# ------------------------------------------------------------------------- mina
def _mina_con_datos(api, tmp_path, nombre="M1", extra_au=False):
    import pandas as pd
    from test_qaqc import datos_sinteticos
    leyes, sec = datos_sinteticos()
    if extra_au:
        leyes["AU"] = (pd.to_numeric(leyes["CU"], errors="coerce") * 0.8).round(4)
    f_leyes, f_sec = tmp_path / "bd.xlsx", tmp_path / "rep.xlsx"
    with pd.ExcelWriter(f_leyes) as w:
        leyes.to_excel(w, sheet_name="General", index=False)
    with pd.ExcelWriter(f_sec) as w:
        sec.to_excel(w, sheet_name="LEYES SGS", index=False, startrow=1)
    ok(api.crear_proyecto("mina", str(tmp_path / "pm"), nombre))
    ok(api.llamar("cargar_archivo", ["BD_Leyes", str(f_leyes)]))
    ok(api.llamar("cargar_archivo", ["Reporte_QAQC", str(f_sec)]))
    return ok(api.llamar("estado", []))


@pytest.fixture()
def restaurar_mina():
    yield
    import mina_parametros as mp
    mp.activar(mp.normalizar({}))


def test_mina_consultas(tmp_path, restaurar_mina):
    api = Api(DialogosPrueba(), Ajustes(str(tmp_path / "aj.json")))
    _mina_con_datos(api, tmp_path)
    ok(api.llamar("procesar", ["1000", "1399", "(Todas)", "(Todos)"]))
    lista = ok(api.llamar("consultas", []))
    assert len(lista) == 7
    for c in lista:
        r = ok(api.llamar("consulta", [c["clave"], "Todos"]))
        assert r["tabla"]["cols"], c["clave"]
    ok(api.llamar("consulta_exportar", ["duplicados_mayor", str(tmp_path / "c.xlsx"), "Cu"]))
    assert os.path.exists(tmp_path / "c.xlsx")


def test_mina_libro_y_parametros(tmp_path, restaurar_mina):
    api = Api(DialogosPrueba(), Ajustes(str(tmp_path / "aj.json")))
    _mina_con_datos(api, tmp_path)
    ruta = str(tmp_path / "cfg.xlsx")
    ok(api.llamar("config_exportar", [ruta]))
    assert set(openpyxl.load_workbook(ruta).sheetnames) == {"LEEME", "Parametros", "Estandares"}
    assert ok(api.llamar("config_vista", [ruta]))["cambios"] == []
    _editar(ruta, "Parametros", {(("Seccion", "LD_BLANCO_FINO"), ("Clave", "CU")): ("Valor", 0.002),
                                 (("Seccion", "UMBRAL"), ("Clave", "FALLOS_BLANCO")): ("Valor", 8)})
    v = ok(api.llamar("config_vista", [ruta]))
    assert {c[0] for c in v["cambios"]} == {"LD_BF.CU", "UMBRAL_FALLOS_BLANCO"} and not v["requiere_clave"]
    ok(api.llamar("config_aplicar", [ruta, ""]))
    p = ok(api.llamar("parametros", []))["p"]
    assert p["LD_BF"]["CU"] == 0.002 and p["UMBRAL_FALLOS_BLANCO"] == 8
    import qaqc_config as cfg
    assert cfg.LD_BLANCO_FINO["CU"] == 0.002 and cfg.BLANCOS["BF"]["ld"]["CU"] == 0.002
    # un valor malo se rechaza con un mensaje claro y no cambia nada
    _editar(ruta, "Parametros", {(("Seccion", "LD_BLANCO_FINO"), ("Clave", "CU")): ("Valor", "x")})
    assert "no es un número" in api.llamar("config_vista", [ruta])["error"]
    # los estandares exigen la contrasena
    _editar(ruta, "Parametros", {(("Seccion", "LD_BLANCO_FINO"), ("Clave", "CU")): ("Valor", 0.002)})
    wb = openpyxl.load_workbook(ruta)
    ws = wb["Estandares"]
    for fila in ws.iter_rows(min_row=3):
        if fila[2].value:
            fila[2].value = float(fila[2].value) * 1.05
            break
    wb.save(ruta)
    v = ok(api.llamar("config_vista", [ruta]))
    assert v["requiere_clave"] and any(c[0].startswith("estándar") for c in v["cambios"])
    assert not api.llamar("config_aplicar", [ruta, "mala"])["ok"]
    ok(api.llamar("config_aplicar", [ruta, "qaqc"]))


def test_mina_elemento_adicional(tmp_path, restaurar_mina):
    import docx
    api = Api(DialogosPrueba(), Ajustes(str(tmp_path / "aj.json")))
    _mina_con_datos(api, tmp_path, extra_au=True)
    form = ok(api.llamar("parametros", []))["p"]
    form["ELEMENTOS"] = [{"clave": "AU", "columna": "AU", "etiqueta": "Au", "analito": "Au g/t"}]
    for k in ("LD_BF", "LD_BG", "LD_LAB", "LD_DUP"):
        form[k]["AU"] = 0.01
    r = ok(api.llamar("parametros_guardar", [form]))
    assert r["cambios"] >= 1 and not r["estado"]["procesado"]
    assert [e["clave"] for e in ok(api.llamar("elementos", []))][-1] == "AU"
    e = ok(api.llamar("procesar", ["1000", "1399", "(Todas)", "(Todos)"]))
    assert e["procesado"]
    g = ok(api.llamar("graficos", ["duplicado", "DC"]))
    assert any(x["nombre"] == "Au" for x in g["graficos"])
    t = ok(api.llamar("tablas", []))
    assert any("Au" in str(f) for f in t["Duplicado"]["filas"])
    assert ok(api.llamar("consulta", ["leyes_altas", "Au"]))["filas"] == 30
    d = ok(api.llamar("informe_datos", []))
    d.update(para="A", de="B", anexo=False, acumulado=False)
    ruta = ok(api.llamar("informe", [d]))["ruta"]
    assert docx.Document(ruta).paragraphs
    # reabrir el proyecto recuerda el elemento; un proyecto sin el vuelve a los de fabrica
    ok(api.cerrar_proyecto())
    ok(api.abrir_proyecto(str(tmp_path / "pm" / "M1")))
    assert [x["clave"] for x in ok(api.llamar("elementos", []))][-1] == "AU"
    ok(api.crear_proyecto("mina", str(tmp_path / "pm"), "M2"))
    assert "AU" not in [x["clave"] for x in ok(api.llamar("elementos", []))]
    # si la BD no trae la columna, el mensaje lo dice
    form["ELEMENTOS"] = [{"clave": "PB", "columna": "PB", "etiqueta": "Pb", "analito": "Pb %"}]
    for k in ("LD_BF", "LD_BG", "LD_LAB", "LD_DUP"):
        form[k]["PB"] = 0.01
    ok(api.abrir_proyecto(str(tmp_path / "pm" / "M1")))
    ok(api.llamar("parametros_guardar", [form]))
    r = api.llamar("procesar", ["1000", "1399", "(Todas)", "(Todos)"])
    assert not r["ok"] and "PB" in r["error"]
