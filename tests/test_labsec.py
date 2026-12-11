# -*- coding: utf-8 -*-
"""Laboratorio secundario: lectura del Excel/PDF, validacion de codigos, pares, RMA e informe."""
import os

import numpy as np
import pandas as pd
import pytest

import dd_labsec as dls
import dd_params as dp

TEXTO_PDF = """METODOS DE ENSAYO Y CODIGOS DE SERVICIO
Cu G0125MCR1 IC-VH-C20 Analisis de Cu nivel traza por AAS (Met. del Cliente)
Cu G0040MCR1 IC-VH-C20 Analisis de Cu nivel mena por AAS
Malla - 140 G0732MCR1 QC-PMM-01 Control Granulometrico
Au G9999MCR1 FA-01 Ensayo al fuego
"""


def _excel(ruta, filas_datos):
    cab = [["LabjobNo :", "SEP0114.R26"], ["DespatchNo :", "GQ26"], ["# of SAMPLES :", len(filas_datos)], [], [],
           ["", "G0125MCR1", "G0040MCR1", "G0100MCR1"], ["SAMPLE", "Cu", "Cu", "Ag"], ["", "%", "%", "g/t"],
           ["", 0.0005, 0.01, 0.5], ["", 2.5, 100, 100]]
    pd.DataFrame(cab + filas_datos).to_excel(ruta, header=False, index=False)


def test_codigos_desde_texto():
    f = dls.codigos_desde_texto(TEXTO_PDF)
    assert [x["codigo"] for x in f] == ["G0125MCR1", "G0040MCR1", "G0732MCR1", "G9999MCR1"]
    assert f[0]["analito"] == "Cu" and f[0]["metodo"] == "IC-VH-C20"
    assert f[2]["analito"] == "Malla - 140"


def test_validar_codigos_avisa_codigo_nuevo_y_metodo_distinto():
    p = dp.normalizar({})
    inf = {"informe": "X1", "codigos": dls.codigos_desde_texto(TEXTO_PDF)}
    av = dls.validar_codigos(p, {}, [inf])
    assert len(av) == 1 and "G9999MCR1" in av[0] and "valide el método" in av[0]
    inf2 = {"informe": "X2", "codigos": [{"analito": "Cu", "codigo": "G0125MCR1", "metodo": "OTRO-99", "descripcion": ""}]}
    assert "cambió" in dls.validar_codigos(p, {}, [inf2])[0]
    assert dls.validar_codigos(p, {"G0125MCR1": {"analito": "Cu"}}, [])[-1].startswith("No hay informe")


def test_leer_resultados_y_valores(tmp_path):
    ruta = str(tmp_path / "r.xlsx")
    _excel(ruta, [["26300001", 0.47, "", 8.7], ["26300002", ">2.500", 2.69, "<0.5"], ["Std STD 186", 1, 1, 1]])
    meta, ancho = dls.leer_resultados(ruta)
    assert list(ancho.COD_LAB) == ["26300001", "26300002"] and "Cu|G0125MCR1" in ancho
    assert meta["LabjobNo"] == "SEP0114.R26" and set(meta["codigos"]) == {"G0125MCR1", "G0040MCR1", "G0100MCR1"}
    p = dp.normalizar({})
    v = dls.valores_secundario([("r.xlsx", meta, ancho)], p).set_index("COD_LAB_SEC")
    assert v.loc["26300001", "Cu"] == 0.47 and v.loc["26300002", "Cu"] == 2.69      # >traza -> mena
    assert v.loc["26300002", "Ag"] == 0.25                                          # '<0.5' -> la mitad


def test_pares_rma_y_clases():
    p = dp.normalizar({})
    dp.activar(p)
    x = np.linspace(0.1, 2, 30)
    leyes = pd.DataFrame({"COD_LAB": [f"2620{i:04d}" for i in range(30)], **{e: x for e in dp.ELEM}})
    batch = pd.DataFrame({"BATCH": 1, "HOLE_NUMBER": "H1", "MUESTRA LAB2": leyes.COD_LAB, "COD_LAB_SEC": [f"2630{i:04d}" for i in range(30)],
                          "QAQC": "ASSAY"})
    sec = pd.DataFrame({"COD_LAB_SEC": batch.COD_LAB_SEC, **{e: x * 0.9 for e in dp.ELEM}})
    pares = dls.construir_pares(batch, sec, leyes, p)
    assert set(pares) == set(dp.ELEM) and len(pares["Cu"]) == 30
    r = dls.resumen(pares).set_index("Elemento")
    assert r.loc["Cu", "Sesgo RMA (%)"] == pytest.approx(10.0)              # y = 0.9x: (1 - 0.9) * 100
    assert r.loc["Cu", "Pendiente"] == pytest.approx(0.9)
    assert r.loc["Cu", "R²"] == pytest.approx(1.0)
    assert dls.clase_sesgo(3) == "Aceptable" and dls.clase_sesgo(-8) == "Cuestionable" and dls.clase_sesgo(12) == "Inaceptable"
    # el filtro de batches usa el batch del proyecto (laboratorio primario), no el del archivo del secundario
    pri = pd.DataFrame({"COD_LAB": leyes.COD_LAB, "BATCH": 7})
    assert dls.construir_pares(batch, sec, leyes, p, {7}, pri)["Cu"].shape[0] == 30
    assert dls.construir_pares(batch, sec, leyes, p, {1}, pri) == {}


def test_parametro_lab_sec_se_reemplaza_no_se_mezcla():
    p = dp.normalizar({"LAB_SEC": {"nombre": "OTRO", "codigos": {"G1": {"analito": "Cu", "nivel": "traza", "metodo": "M"}}}})
    assert list(p["LAB_SEC"]["codigos"]) == ["G1"] and p["LAB_SEC"]["nombre"] == "OTRO"
    assert "G0125MCR1" in dp.normalizar({})["LAB_SEC"]["codigos"]


ARCH = os.environ.get("QAQC_LABSEC")


@pytest.mark.skipif(not ARCH, reason="QAQC_LABSEC no definido (carpeta con BATCH_LAB_SEC.xlsx, SEP0114.R26.xlsx y el PDF)")
def test_archivos_reales():
    b = dls.leer_batch(os.path.join(ARCH, "BATCH_LAB_SEC.xlsx"))
    assert (b.QAQC == "ASSAY").sum() == 115
    meta, a = dls.leer_resultados(os.path.join(ARCH, "SEP0114.R26.xlsx"))
    assert len(a) == 65
    pdf = [f for f in os.listdir(ARCH) if f.lower().endswith(".pdf")]
    inf = dls.leer_pdf(os.path.join(ARCH, pdf[0]))
    assert dls.validar_codigos(dp.normalizar({}), meta["codigos"], [inf]) == []


# ------------------------------------------------------------------ graficos informativos adicionales
def test_graficos_informativos_nuevos_dibujan():
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib.figure import Figure

    import nuevos_graficos as ng
    rng = np.random.default_rng(1)
    prec = pd.DataFrame({"prec": rng.random(20), "valor": rng.random(20) * 0.002, "limite": 0.009, "COD_LAB": "x"})
    hist = pd.DataFrame({"BATCH": [1, 2, 3] * 2, "tipo": ["STD Bajo"] * 3 + ["STD Alto"] * 3, "pct": [99, 101, 100, 102, 98, 100]})
    er = pd.DataFrame({"promedio": rng.random(20) + 0.1, "ER": rng.random(20) * 8})
    serie = ng.serie_estandar(rng.normal(1, 0.05, 30))
    assert list(serie.columns) == ["orden", "valor", "media", "sd", "a", "b", "c"] and len(serie) == 30
    for f in (lambda fig: ng.precedente_blanco(fig, prec, "t", "%"), lambda fig: ng.historico_estandares(fig, hist, "t"),
              lambda fig: ng.error_relativo(fig, er, "t", "%", ld=0.001, lpd=0.003), lambda fig: ng.cusum(fig, serie, "t"),
              lambda fig: ng.levey_jennings(fig, serie, "t"), lambda fig: ng.error_por_batch(fig, pd.DataFrame({"BATCH": [1, 1, 2], "error": [True, False, False]}), "t", etiqueta="Reporte")):
        f(Figure(figsize=(6, 4)))
    ng.precedente_blanco(Figure(), prec.iloc[0:0], "vacío", "%")          # sin datos: mensaje, no error


def test_historico_ordena_los_batches_y_la_matriz_trae_celdas_con_clic():
    import matplotlib
    matplotlib.use("Agg")
    import web_util as wu
    import nuevos_graficos as ng
    d = pd.DataFrame({"BATCH": [5, 1, 3, 1, 5, 3], "tipo": ["A"] * 3 + ["B"] * 3, "pct": [100, 101, 99, 98, 102, 100]})
    g = wu.figura_web(lambda fig: ng.historico_estandares(fig, d, "t"), (8, 4))
    assert len(g["puntos"]["t"]) == 6 and g["puntos"]["t"][0].startswith("A\nBatch 1")      # primero el batch menor
    t = pd.DataFrame({"control": ["Blanco Fino"], "elem": ["Cu"], "TE": [1.0], "clase": ["Aceptable"]})
    m = wu.figura_web(lambda fig: ng.matriz(fig, t, ["Blanco Fino"], ["Cu"], "TE", "t", destinos={("Blanco Fino", "Cu"): {"cat": "Blancos", "tipo": 0, "elem": "Cu"}}), (6, 3))
    assert m["celdas"][0]["d"]["cat"] == "Blancos" and m["celdas"][0]["x1"] > m["celdas"][0]["x0"]


def test_codigos_nuevos_y_sugerencia_de_nivel():
    p = dp.normalizar({})
    inf = {"informe": "X", "codigos": dls.codigos_desde_texto(TEXTO_PDF)}
    nuevos = dls.codigos_nuevos(p, {"G7777MCR1": {"analito": "Au"}}, [inf])
    assert {c["codigo"] for c in nuevos} == {"G9999MCR1", "G7777MCR1"}
    assert dls.sugerir_nivel("Malla - 140") == "control" and dls.sugerir_nivel("Cu", "Analisis nivel mena") == "mena" and dls.sugerir_nivel("Zn") == "traza"


def test_eliminar_proyecto_lo_mueve_a_papelera(tmp_path):
    import qaqc_proyecto as qp
    pr = qp.Proyecto.crear(str(tmp_path), "P1", "diamantina")
    destino = qp.Proyecto.mover_a_papelera(pr.ruta)
    assert not os.path.exists(pr.ruta) and os.path.isfile(os.path.join(destino, qp.NOMBRE_ARCHIVO))
    assert qp.Proyecto.listar(str(tmp_path), "diamantina") == []
    with pytest.raises(qp.ErrorProyecto):
        qp.Proyecto.mover_a_papelera(str(tmp_path))


def test_sql_libre_solo_lectura(tmp_path):
    import qaqc_db
    d = qaqc_db.BaseDatos(str(tmp_path / "q.db"))
    cols, filas, trunc = d.consulta_sql("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name LIMIT 2")
    assert cols == ["name"] and len(filas) == 2 and not trunc
    assert "archivos" in d.esquema()
    for malo in ("DELETE FROM archivos", "DROP TABLE meta", "SELECT 1; DELETE FROM meta", "WITH x AS (SELECT 1) DELETE FROM meta", "", "PRAGMA writable_schema=1"):
        with pytest.raises(ValueError):
            d.consulta_sql(malo)
    assert d.consulta_sql("SELECT COUNT(*) FROM archivos")[1] == [[0]]


def test_precedente_del_blanco_grueso_salta_al_fino():
    pytest.skip('cubierto por la prueba con datos reales')


def test_vista_zoom_y_color_por_batch_solo_en_pantalla():
    import matplotlib
    matplotlib.use("Agg")
    import web_util as wu
    import nuevos_graficos as ng
    d = pd.DataFrame({"prec": [1.0, 2.0, 3.0], "valor": [0.001, 0.2, 0.002], "limite": 0.015, "COD_LAB": ["26200001", "26200002", "26200003"]})
    mapa = {"26200001": 1, "26200002": 2, "26200003": 1}
    batch_de = (lambda t: next((mapa[x] for x in str(t).replace("\n", " ").split() if x in mapa), None), "Batch")
    g = wu.figura_web(lambda fig: ng.precedente_blanco(fig, d, "t", "%"), (6, 4), vista={"batch": True, "xlim": [0, 2], "ylim": [0, 0.05]}, batch_de=batch_de)
    assert g["ejes"]["xlim"] == [0.0, 2.0] and g["ejes"]["ylim"] == [0.0, 0.05]
    assert {b for b, _ in g["leyenda_batch"]} == {"1", "2"} and all("Batch" in t for t in g["puntos"]["t"])
    g0 = wu.figura_web(lambda fig: ng.precedente_blanco(fig, d, "t", "%"), (6, 4))          # sin vista: igual que antes
    assert "leyenda_batch" not in g0


# ------------------------------------------------------------------ densidad: matriz + resultados del laboratorio
def _matriz_y_csv(tmp_path):
    n = 14
    m = pd.DataFrame({"HOLE_NUMBER": ["H1"] * n, "SAMPLE_NUMBER": [f"SMR25001-{i:02d}" for i in range(1, n + 1)], "Peso_campo": 1.0,
                      "depth_from": range(n), "depth_to": range(1, n + 1), "rock_type_code": 10, "alteracion_ensy": [4] * 13 + [9]})
    xl = tmp_path / "m.xlsx"
    m.to_excel(xl, index=False)
    sg = [2.7, 2.71, 2.69, 2.7, 2.72, 2.68, 2.7, 2.71, 2.69, 2.7, 2.72, 2.68, 9.0, 3.0]
    filas = "".join(f"SMR25001-{i:02d},1.2,{v},0.99,\n" for i, v in enumerate(sg, 1))
    csv = tmp_path / "PELIM1.csv"
    csv.write_text("LabjobNo :,PELIM1\nDATE FINALIZED :,15/06/2026\n\n,WGHT,SPG03,SPG03,\nSAMPLE,WGHT,SpG,Density of Water,\nDESCRIPTION,kg,N/A,g/cm3,\n"
                   "MIN DETECTION,0.01,,,\n" + filas + "REP SMR25001-01, ,2.7,0.99,\nSTD STD BVIPR-68, ,2.65,0.99,\n", encoding="latin-1")
    return str(xl), str(csv)


def test_densidad_matriz_union_e_iteraciones(tmp_path):
    import dd_densidad as dd
    xl, csv = _matriz_y_csv(tmp_path)
    m = dd.leer_matriz(xl)
    assert len(m) == 14 and {"alter", "lito", "HOLE_NUMBER"} <= set(m.columns)
    meta, df = dd.leer_pelim(csv)
    assert len(df) == 14 and meta["LabjobNo"] == "PELIM1"          # REP y STD del laboratorio no entran
    u, sin_res, sin_mat = dd.unir_matriz(m, [("PELIM1.csv", meta, df)])
    assert len(u) == 14 and sin_res.empty and sin_mat.empty
    u4 = u[u.alter == 4]                                           # el 9.0 supera media ± 3SD: sale en la 1.a iteracion
    assert len(u4) == 13
    det = dd.estado_iteraciones(u4)
    assert (det.Estado == "Excluido iter 1").sum() == 1 and det.loc[det.sg == 9.0, "SG_iter1"].isna().all()
    r = dd.resumen_estadistico(u).set_index("Grupo")
    assert r.loc[4, "N Total"] == 13 and r.loc[4, "SG 1ra Iteración|N"] == 12 and r.loc[4, "SG 1ra Iteración|Excluidas"] == 1
    dd.exportar_excel_referencia(str(tmp_path / "ref.xlsx"), u)
    assert set(pd.ExcelFile(str(tmp_path / "ref.xlsx")).sheet_names) == {"Resumen Estadístico", "Datos Detalle"}


DENS_REAL = os.environ.get("QAQC_DENS_REAL")


@pytest.mark.skipif(not DENS_REAL, reason="QAQC_DENS_REAL no definido (carpeta con Densidad_D1_SG_alter.xlsx)")
def test_iteraciones_reproducen_el_excel_de_referencia():
    import dd_densidad as dd
    ref = pd.read_excel(os.path.join(DENS_REAL, "7ca8cc4e-Densidad_D1_SG_alter.xlsx"), sheet_name="Datos Detalle", engine="openpyxl")
    df = pd.DataFrame({"alter": ref.iloc[:, 4].astype(int), "sg": ref["SG Original"].astype(float)})
    det = dd.estado_iteraciones(df)
    assert det.Estado.value_counts().to_dict() == ref.Estado.value_counts().to_dict()
