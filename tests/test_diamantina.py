# -*- coding: utf-8 -*-
"""Pruebas del modulo de perforacion diamantina: python -m pytest tests/test_diamantina.py

Hay dos grupos:
  * Pruebas con datos sinteticos (siempre se ejecutan).
  * Regresion contra el informe de setiembre 2026: compara las tablas con
    referencia/Tablas_QAQC_reproducidas.xlsx. Necesita los datos del paquete; indicar la
    carpeta 'datos' con la variable QAQC_DD_DATOS (si no existe, esas pruebas se omiten).
"""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import dd_calc as dc  # noqa: E402
import dd_densidad as dd  # noqa: E402
import dd_export as dx  # noqa: E402
import dd_leyes as dl  # noqa: E402
import dd_params as dp  # noqa: E402
import dd_roundrobin as rrm  # noqa: E402
import qaqc_proyecto as qp  # noqa: E402

DATOS = os.environ.get("QAQC_DD_DATOS", "")
hay_datos = bool(DATOS) and os.path.isdir(os.path.join(DATOS, "leyes_todas"))
requiere_datos = pytest.mark.skipif(not hay_datos, reason="defina QAQC_DD_DATOS con la carpeta 'datos' del paquete")


# ------------------------------------------------------------------ sinteticos
def _csv_lab(ruta, filas, labjob="PELIM2600001", encoding="utf-8-sig"):
    lineas = [f"LabjobNo :,{labjob}", "DispatchNo :,GQ26-01-0001", "CLIENT :,CLIENTE",
              f"# of SAMPLES:,{len(filas)}", "DATE RECEIVED :,01/07/2026", "DATE FINALIZED :,10/07/2026",
              "PROJECT :,PRUEBA", "CERTIFICATE COMMENTS :,", "",
              ",WGHT,MA405,MA405,MA405,MA405,MA405,MA402,",
              "SAMPLE,WGT,Cu,Ag,Mo,As,Zn,Cu,",
              "DESCRIPTION,kg,%,g/ton,%,%,%,%,",
              "MIN DETECTION,0.01,0.001,0.2,0.0005,0.001,0.001,0.001,",
              "MAX DETECTION,,1,100,0.5,1,1,30,"]
    for cod, cu, ag, mo, as_, zn, cu2 in filas:
        lineas.append(f"{cod},0.2,{cu},{ag},{mo},{as_},{zn},{cu2},")
    with open(ruta, "w", encoding=encoding, newline="") as f:
        f.write("\r\n".join(lineas) + "\r\n")


def _escenario(tmp_path):
    """Batch de 12 filas: A (assay), D (dup campo), B (blanco fino), G (grueso), STD x3..."""
    qc = ["ASSAY", "Duplicado Campo (ddh)", "ASSAY", "Duplicado Pulpa", "Blanco Fino",
          "Blanco Grueso (Caliza)", "STD BAJO", "STD BAJO", "STD BAJO", "STD MEDIO", "STD ALTO", "ASSAY"]
    cods = [26200001 + i for i in range(len(qc))]
    batch = pd.DataFrame({"BATCH": [1.0] * 6 + [2.0] * 6, "HOLE_NUMBER": ["DDH-1"] * 12,
                          "Depth_From": np.arange(12.0), "Depth_To": np.arange(12.0) + 1,
                          "codigo mina": np.nan, "QC": qc, "MUESTRA LAB2": cods})
    batch.loc[12 - 1, "BATCH"] = 2.0
    pb = tmp_path / "BATCH.xlsx"
    batch.to_excel(pb, index=False)
    # valores: [cu, ag, mo, as, zn, cu_sobre]
    v = {26200001: (0.500, 2.0, 0.010, 0.010, 0.020, ""), 26200002: (0.510, 2.1, 0.010, 0.010, 0.021, ""),
         26200003: (0.400, 1.0, 0.020, 0.020, 0.030, ""), 26200004: (0.900, 1.0, 0.020, 0.020, 0.030, ""),
         26200005: ("<0.001", "<0.2", "<0.0005", "0.001", "0.001", ""),   # blanco fino: bajo LD
         26200006: ("0.050", "0.5", "0.0005", "0.001", "0.001", ""),       # grueso: Cu 0.05 > 5xLPD
         26200007: (0.240, 2.2, 0.0042, 0.0058, 0.020, ""), 26200008: (0.242, 2.1, 0.0041, 0.0060, 0.020, ""),
         26200009: (0.241, 2.2, 0.0043, 0.0059, 0.020, ""), 26200010: (0.380, 3.9, 0.0100, 0.0129, 0.045, ""),
         26200011: (">1", 7.4, 0.0165, 0.0296, 0.128, "1.5"), 26200012: (0.300, 1.0, 0.010, 0.010, 0.010, "")}
    filas = [(c, *vals) for c, vals in v.items()]
    ley = tmp_path / "leyes"
    ley.mkdir(exist_ok=True)
    _csv_lab(ley / "PELIM2600001.csv", filas[:6], "PELIM2600001")
    _csv_lab(ley / "PELIM2600002.CSV", filas[6:], "PELIM2600002", encoding="latin-1")
    return str(pb), str(ley)


def _resultado(tmp_path, bit=None):
    pb, ley = _escenario(tmp_path)
    p = dp.normalizar({})
    L = dl.cargar_leyes(dl.listar_leyes(ley), p)
    return dc.Resultado(dl.leer_batch(pb, p), L, bit if bit is not None else dc.bitacora_vacia(), p)


def test_leer_leyes_y_reglas_de_valor(tmp_path):
    pb, ley = _escenario(tmp_path)
    p = dp.normalizar({})
    avisos = []
    L = dl.cargar_leyes(dl.listar_leyes(ley), p, avisos).set_index("COD_LAB")
    assert len(L) == 12 and not avisos
    assert L.loc["26200005", "Cu"] == pytest.approx(0.5 * 0.001) and L.loc["26200005", "Cu_flag"] == "<"
    assert L.loc["26200005", "Ag"] == pytest.approx(0.5 * 0.2)
    assert L.loc["26200011", "Cu"] == pytest.approx(1.5) and L.loc["26200011", "Cu_flag"] == ">"   # sobrelimite
    assert L.loc["26200001", "LAB_JOB"] == "PELIM2600001" and L.loc["26200012", "DISPATCH"] == "GQ26-01-0001"


def test_clasificar_archivos():
    c = dl.clasificar_archivo
    assert c("PELIM2601371.csv") == "leyes" and c("PELIM2601160.CSV") == "leyes"
    assert c("PELIM2601371.r.csv") == "reanalisis" and c("CMACSV.csv") == "excluido"
    assert c("PELIM2601514_Subjob.CSV") == "excluido" and c("foto.png") == "otro"
    assert c("PELIM2601090#U00a0.csv") == "leyes"
    assert dl.limpiar_nombre("PELIM2601090#U00a0.csv") == "PELIM2601090.csv"
    assert dl.limpiar_nombre("PELIM2601153 .CSV") == "PELIM2601153.csv"


def test_csv_que_no_es_del_laboratorio(tmp_path):
    ruta = tmp_path / "x.csv"
    ruta.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="SAMPLE"):
        dl.leer_csv_lab(str(ruta))
    avisos = []
    assert dl.cargar_leyes([str(ruta)], dp.normalizar({}), avisos).empty and avisos


def test_batch_columnas_y_tipos(tmp_path):
    pb, _ = _escenario(tmp_path)
    b = dl.leer_batch(pb)
    assert b.TIPO.iloc[1] == dp.T_DC and b.PARENT.iloc[1] == b.COD_LAB.iloc[0]
    assert b.COD_LAB.iloc[0] == "26200001"
    otro = dp.normalizar({"TIPOS": {dp.T_DC: "Dup Campo"}})        # el texto no coincide
    assert dl.leer_batch(pb, otro).TIPO.iloc[1] == "MUESTRA"
    malo = dp.normalizar({"COLUMNAS_BATCH": {"QC": "NoExiste"}})
    with pytest.raises(ValueError, match="NoExiste"):
        dl.leer_batch(pb, malo)


def test_duplicados_hiperbola(tmp_path):
    res = _resultado(tmp_path)
    d = res.duplicados(dp.T_DC, "Cu")                    # 26200002 (0.510) vs padre 26200001 (0.500)
    assert len(d) == 1 and d.x.iloc[0] == 0.5 and d.y.iloc[0] == 0.51 and not d.error.iloc[0]
    e_pct, F = 30, 10
    m = (2 + e_pct / 100) / (2 - e_pct / 100)
    assert d.f.iloc[0] == pytest.approx(np.sqrt(m * m * 0.25 + (0.003 * F) ** 2))
    d = res.duplicados(dp.T_DP, "Cu")                    # 0.9 vs 0.4 con e=10%, F=3 -> falla
    assert bool(d.error.iloc[0]) and len(d) == 1
    t3 = res.tablas()["T3_Precision"]
    fila = t3[(t3.control == dp.T_DP) & (t3.elem == "Cu")].iloc[0]
    assert (fila.N, fila.fallas, fila.TE, fila.clase) == (1, 1, 100.0, "Pobre")


def test_blancos_y_estandares(tmp_path):
    res = _resultado(tmp_path)
    t5 = res.tablas()["T5_Contaminacion"].set_index(["control", "elem"])
    assert t5.loc[(dp.T_BF, "Cu"), "fallos"] == 0 and t5.loc[(dp.T_BF, "Cu"), "clase"] == "Aceptable"
    assert t5.loc[(dp.T_BG, "Cu"), "fallos"] == 1 and t5.loc[(dp.T_BG, "Cu"), "clase"] == "Inaceptable"
    # un blanco igual al limite tambien es error (Ag grueso: 5 x 0.3 = 1.5, como en Qorec)
    b = res.m_original.copy()
    b.loc[b.TIPO == dp.T_BG, "Ag"] = 1.5
    assert bool(dc.detalle_blancos(b, dp.T_BG, "Ag", res.p).error.iloc[0])
    d = res.estandar(dp.T_SB, "Cu")
    assert list(d.orden) == [1, 2, 3] and d.media.iloc[0] == pytest.approx(np.mean([0.240, 0.242, 0.241]))
    t4 = res.tablas()["T4_Exactitud"]
    cu = t4[(t4["std"] == "CHNB-16") & (t4.elem == "Cu")].iloc[0]
    assert cu.N == 3 and cu.MFC == 0
    assert cu.sesgo == pytest.approx(abs(0.241 - 0.2411) / 0.2411 * 100)


def _serie_std(valores):
    return pd.DataFrame({"COD_LAB": [str(i) for i in range(len(valores))], "BATCH": 1, "HOLE_NUMBER": "x",
                         "TIPO": dp.T_SB, "ACCION": "", "Cu": valores})


def test_banderas_de_estandar():
    p = dp.normalizar({})
    d = dc.detalle_estandar(_serie_std([1.0, 1.01, 0.99] * 10 + [3.0]), dp.T_SB, "Cu", p)
    assert d.b.iloc[-1] and d.a.iloc[-1] and d.b.sum() == 1          # 3.0: outlier (fuera de +-3SD)
    d = dc.detalle_estandar(_serie_std([1.0] * 20 + [1.1, 1.1]), dp.T_SB, "Cu", p)
    assert d.a.iloc[-2:].all() and d.c.iloc[-1] and not d.c.iloc[-2]  # dos consecutivos fuera de +2SD


def test_bitacora_no_destructiva(tmp_path):
    base = _resultado(tmp_path)
    bit = pd.DataFrame([("26200004", "Omitir", "", "", "se rompio"),
                        ("26200006", "Cambiar Control", dp.T_BF, "", "era fino"),
                        ("26200007", "Intercambiar", "26200009", "", ""),
                        ("26200009", "Intercambiar", "26200007", "", "")], columns=dc.COLUMNAS_BITACORA)
    res = _resultado(tmp_path, bit)
    assert not res.problemas_bitacora
    a = res.m_ajustada.set_index("COD_LAB")
    o = res.m_original.set_index("COD_LAB")
    assert a.loc["26200004", "ACCION"] == "Omitir" and o.loc["26200004", "ACCION"] == ""   # original intacto
    assert a.loc["26200006", "TIPO"] == dp.T_BF and o.loc["26200006", "TIPO"] == dp.T_BG
    assert a.loc["26200007", "Cu"] == o.loc["26200007", "Cu"]                           # no se cambian valores
    # el duplicado de pulpa omitido deja de contar en precision, pero la version original lo conserva
    assert res.tablas(True)["T3_Precision"].set_index(["control", "elem"]).loc[(dp.T_DP, "Cu"), "N"] == 0
    assert res.tablas(False)["T3_Precision"].set_index(["control", "elem"]).loc[(dp.T_DP, "Cu"), "N"] == 1
    # el ratio de insercion cuenta las muestras omitidas (como el informe)
    assert res.tablas()["T2_RatioInsercion"].iloc[3, 1] == base.tablas()["T2_RatioInsercion"].iloc[3, 1]


def test_validar_bitacora(tmp_path):
    bit = pd.DataFrame([("1", "Borrar", "", "", ""), ("26200001", "Intercambiar", "999", "", ""),
                        ("26200002", "Cambiar Control", "Cualquiera", "", ""),
                        ("26200003", "Omitir", "", "777", "")], columns=dc.COLUMNAS_BITACORA)
    res = _resultado(tmp_path, bit)
    texto = " ".join(res.problemas_bitacora)
    for esperado in ("no esta en el batch", "no es valida", "no existe", "tipo valido"):
        assert esperado in texto


def test_parametros(tmp_path):
    p = dp.normalizar({"LPD": {"Cu": 0.01}})
    assert p["LPD"]["Cu"] == 0.01 and p["LPD"]["Ag"] == 0.3 and isinstance(p["DUP"][dp.T_DC], tuple)
    ruta = str(tmp_path / "Parametros" / "parametros.json")
    dp.guardar(ruta, p)
    assert dp.leer(ruta)["LPD"]["Cu"] == 0.01
    assert dp.diferencias(dp.normalizar({}), p) == [("LPD.Cu", 0.003, 0.01)]
    for malo, texto in (({"LPD": {"Cu": 0.0001}}, "LPD de Cu"), ({"LD": {"Ag": -1}}, "LD de Ag"),
                        ({"DUP": {dp.T_DC: [250, 10]}}, "error %"), ({"batch_desde": 9, "batch_hasta": 2}, "batch")):
        with pytest.raises(dp.ErrorParametros, match=texto):
            dp.validar(dp.normalizar(malo))


def test_proyecto(tmp_path):
    raiz = str(tmp_path / "Proyectos")
    os.makedirs(raiz)
    p = qp.Proyecto.crear(raiz, "MREDP: Setiembre/2026", "diamantina")
    assert p.nombre == "MREDP: Setiembre/2026" and os.path.basename(p.ruta) == "MREDP_ Setiembre_2026"
    for sub in ("01_Entradas/01_Batch", "01_Entradas/02_Leyes_laboratorio", "01_Entradas/03_Densidad_y_leyendas",
                "01_Entradas/04_Round_Robin", "02_Parametros", "03_Bitacora", "04_Resultados"):
        assert os.path.isdir(os.path.join(p.ruta, *sub.split("/")))
    leeme = open(os.path.join(p.ruta, "LEEME.txt"), encoding="utf-8-sig").read()
    assert "01_Entradas" in leeme and "03_Bitacora" in leeme and "MREDP: Setiembre/2026" in leeme
    with pytest.raises(qp.ErrorProyecto):
        qp.Proyecto.crear(raiz, "MREDP: Setiembre/2026", "diamantina")        # ya existe
    mina = qp.Proyecto.crear(raiz, "Mina enero", "mina")
    assert os.path.isdir(os.path.join(mina.ruta, "01_Entradas", "01_BD_Leyes"))
    assert [x.nombre for x in qp.Proyecto.listar(raiz, "mina")] == ["Mina enero"]
    assert len(qp.Proyecto.listar(raiz)) == 2
    origen = tmp_path / "PELIM2601090#U00a0.csv"
    origen.write_text("x", encoding="utf-8")
    destino, accion = p.importar("Leyes", str(origen))
    assert accion == "copiado" and os.path.basename(destino) == "PELIM2601090.csv" and origen.exists()
    assert p.importar("Leyes", str(origen))[1] == "sin cambios"
    origen.write_text("otro contenido", encoding="utf-8")
    assert p.importar("Leyes", str(origen))[1] == "reemplazado"
    p.quitar("Leyes", "PELIM2601090.csv")
    assert p.archivos("Leyes") == [] and any("Archivo quitado" in l for l in p.leer_actividad())
    with pytest.raises(qp.ErrorProyecto):
        p.entradas("BD_Leyes")                                           # no es de este modulo
    with pytest.raises(qp.ErrorProyecto):
        qp.Proyecto(str(tmp_path))


def test_proyecto_antiguo_se_migra(tmp_path):
    """Un proyecto con los nombres de carpeta de la version anterior se renombra al abrirlo."""
    p = qp.Proyecto.crear(str(tmp_path), "Viejo", "diamantina")
    for nuevo, viejo in (("01_Entradas", "Entradas"), ("02_Parametros", "Parametros"), ("04_Resultados", "Resultados")):
        os.rename(os.path.join(p.ruta, nuevo), os.path.join(p.ruta, viejo))
    os.rename(os.path.join(p.ruta, "Entradas", "02_Leyes_laboratorio"), os.path.join(p.ruta, "Entradas", "Leyes"))
    os.remove(os.path.join(p.ruta, "LEEME.txt"))
    (tmp_path / "Viejo" / "Entradas" / "Leyes" / "a.csv").write_text("x")
    q = qp.Proyecto(p.ruta)
    assert os.path.isfile(os.path.join(q.ruta, "01_Entradas", "02_Leyes_laboratorio", "a.csv"))
    assert os.path.isfile(os.path.join(q.ruta, "LEEME.txt")) and not os.path.exists(os.path.join(q.ruta, "Entradas"))


def test_leyes_en_distintos_formatos_y_separadores(tmp_path):
    """El mismo archivo del laboratorio en CSV (, ; tab |), TXT y Excel da los mismos valores."""
    filas = [("26204041", "0.156", "<0.2", "0.0005", "0.004", "0.02", "0.15"),
             ("26204042", "0.223", "1.5", "0.0011", "0.006", "0.03", ">30"),
             ("26204043", "1.2", "3.5", "<0.0005", "0.001", "0.0123", "1.5")]
    base = tmp_path / "base.csv"
    _csv_lab(base, filas)
    esperado = dl.cargar_leyes([str(base)], dp.normalizar({}))
    lineas = dl._decodificar(str(base)).splitlines()
    import csv
    celdas = list(csv.reader(lineas))
    variantes = []
    for nombre, sep in (("pc.csv", ";"), ("tab.txt", "\t"), ("barra.csv", "|")):
        ruta = tmp_path / nombre
        # coma decimal solo cuando el separador no es la coma
        with open(ruta, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f, delimiter=sep).writerows([[c.replace(".", ",") if nombre == "pc.csv" and c.replace(".", "", 1).isdigit() else c for c in r] for r in celdas])
        variantes.append(ruta)
    xl = tmp_path / "excel.xlsx"
    pd.DataFrame([[(float(c) if c.replace(".", "", 1).replace("-", "", 1).isdigit() and len(c) < 8 else c) for c in r] for r in celdas]).to_excel(
        xl, header=False, index=False)
    variantes.append(xl)
    for ruta in variantes:
        got = dl.cargar_leyes([str(ruta)], dp.normalizar({}))
        assert list(got.COD_LAB) == list(esperado.COD_LAB), ruta.name
        for e in dp.ELEM:
            assert np.allclose(got[e].fillna(-1), esperado[e].fillna(-1)), (ruta.name, e)
            assert list(got[e + "_flag"]) == list(esperado[e + "_flag"]), (ruta.name, e)
        assert dl.clasificar_archivo(ruta.name) == "leyes"
    assert dl.clasificar_archivo("PELIM2601514.r.xlsx") == "reanalisis"
    assert dl.detectar_separador("a;b;c\n1,5;2;3\n") == ";"
    # separador indicado a mano
    got = dl.cargar_leyes([str(variantes[0])], dict(dp.normalizar({}), SEPARADOR=";"))
    assert len(got) == 3
    assert "separador" in str(pytest.raises(dp.ErrorParametros, dp.validar, dict(dp.normalizar({}), SEPARADOR=";;")).value).lower()


def test_graficos_y_excel(tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    res = _resultado(tmp_path)
    lista = dx.catalogo(res)
    por_categoria = pd.Series([g.categoria for g in lista]).value_counts().to_dict()
    assert por_categoria["Duplicados"] == 15 and por_categoria["Blancos"] == 10
    assert por_categoria["Estándares"] == 15 and por_categoria["LPD"] == 5
    rutas = dx.exportar_pngs(lista[:3] + lista[15:17] + lista[25:27], str(tmp_path / "png"), dpi=60)
    assert all(os.path.getsize(r) > 1000 for r in rutas)
    for g in lista:                                                     # ninguno falla (aunque no haya datos)
        dx.figura(g)
    ruta = dx.exportar_excel(dx.hojas_excel(res), str(tmp_path / "r.xlsx"))
    hojas = pd.ExcelFile(ruta, engine="openpyxl").sheet_names
    for h in ("T1_Batches", "T3_Precision", "T4_Exactitud", "SinAjustes_T3", "Ajustes", "Datos_ConCambios"):
        assert h in hojas
    assert {"Round Robin", "Estado certificado"} <= set(pd.read_excel(ruta, "T4_Exactitud", engine="openpyxl").columns)


def test_densidad_iterativa():
    rng = np.random.default_rng(0)
    sg = np.append(rng.normal(2.7, 0.05, 60), [4.5, 1.0])               # dos valores atipicos
    df = pd.DataFrame({"alter": 2, "sg": sg})
    t = dd.densidad_iterativa(df, "alter").iloc[0]
    assert t.N == 62 and t.retiradas >= 2 and abs(t.media_final - 2.7) < 0.05 < abs(t.media_orig - 2.7) + 1
    r = dd.resumen_por_iteracion(df, "alter", iteracion=0).iloc[0]
    assert r["N usado"] == 62 and r["+3SD"] > r["+2SD"] > r["Media"] > r["-2SD"] > r["-3SD"]
    marc = dd.marcar_descartes(df, "alter", iteracion=2)
    assert int(marc.descartada.sum()) == t.retiradas
    from matplotlib.figure import Figure
    import dd_plots as plots
    fig = Figure()
    fig.estatica = True
    plots.grafico_densidad(fig, df, "alter", {2: "Potásica"}, 2)


def test_round_robin_sugerencia():
    filas = []
    for lab, k in (("AAA", 1.0), ("BBB", 1.0), ("CCC", 1.2)):          # CCC sobrestima 20 %
        for v in np.linspace(0.97, 1.03, 5):
            filas.append(("STD_BAJO", lab, v * 1e4 * k, "Cu", 1e4, 1.1e4, 0.9e4, 1.2e4, 0.8e4))
    d = pd.DataFrame(filas, columns=["ESTANDAR", "Lab Code", "Valor", "Elemento", "Mean", "Mean +2SD",
                                     "Mean -2SD", "Mean + 3SD", "Mean -3SD"])
    r = rrm.resumen_por_lab(d)
    assert r[r.fuera_2SD]["Lab Code"].tolist() == ["CCC"]
    ex = pd.DataFrame({"elem": ["Cu"], "std": ["CHNB-16"], "media": [1.02]})
    s = rrm.sugerir_consistencia(r, ex)
    assert s.iloc[0].Sugerencia == "Consistente" and s.iloc[0]["Labs fuera de ±2SD"] == "CCC"
    ex.loc[0, "media"] = 1.5
    assert rrm.sugerir_consistencia(r, ex).iloc[0].Sugerencia == "Inconsistente"


# ------------------------------------------------ regresion contra el informe real
@pytest.fixture(scope="module")
def real():
    p = dp.leer(os.path.join(DATOS, "parametros.json"))
    L = dl.cargar_leyes(dl.listar_leyes(os.path.join(DATOS, "leyes_todas")), p)
    b = dl.leer_batch(os.path.join(DATOS, "BATCH.xlsx"), p)
    bit = dc.leer_bitacora(os.path.join(DATOS, "ajustes_bitacora.csv"))
    return dc.Resultado(b, L, bit, p)


@pytest.fixture(scope="module")
def referencia():
    return pd.ExcelFile(os.path.join(DATOS, "..", "referencia", "Tablas_QAQC_reproducidas.xlsx"),
                        engine="openpyxl")


def _igual(esperado, obtenido, cols=None):
    a, b = esperado.reset_index(drop=True), obtenido.reset_index(drop=True)
    cols = cols or list(a.columns)
    assert a.shape[0] == b.shape[0], (a.shape, b.shape)
    for c in cols:
        if pd.api.types.is_numeric_dtype(a[c]):
            np.testing.assert_allclose(a[c].astype(float), b[c].astype(float), atol=1e-9, equal_nan=True,
                                       err_msg=c)
        else:
            assert (a[c].astype(str) == b[c].astype(str)).all(), c


@requiere_datos
@pytest.mark.parametrize("hoja", ["T1_Batches", "T2_RatioInsercion", "T3_Precision", "T4_Exactitud",
                                  "T5_Contaminacion", "T6_LD_LPD"])
def test_tablas_del_informe_con_cambios(real, referencia, hoja):
    assert real.avisos == [] and real.problemas_bitacora == []
    _igual(pd.read_excel(referencia, hoja), real.tablas(True)[hoja])


@requiere_datos
@pytest.mark.parametrize("hoja,clave", [("SinAjustes_T3", "T3_Precision"), ("SinAjustes_T4", "T4_Exactitud"),
                                        ("SinAjustes_T5", "T5_Contaminacion")])
def test_tablas_sin_ajustes(real, referencia, hoja, clave):
    _igual(pd.read_excel(referencia, hoja), real.tablas(False)[clave])


@requiere_datos
def test_cifras_clave_del_informe(real):
    assert len(real.m_original) == 4676
    t2 = real.tablas()["T2_RatioInsercion"].set_index("Tipo de control")
    assert t2.loc["Total controles", "N° muestras"] == 967
    assert t2.loc["Total controles", "RI (%)"] == pytest.approx(20.68, abs=0.01)
    t3 = real.tablas()["T3_Precision"]
    assert (t3[t3.control == dp.T_DC].N == 93).all()                       # 99 - 6 retiradas


@requiere_datos
def test_densidad_del_informe(referencia):
    u, base, excluidas = dd.leer_densidad(os.path.join(DATOS, "BD_KPDI_MUESTRAS_DENSIDAD.xlsx"),
                                          "MREDP PHASE 2", "2026-09-29")
    assert len(u) == 322 and len(excluidas) == 77
    t = dd.densidad_iterativa(u, "alter").sort_values("grupo")
    _igual(pd.read_excel(referencia, "T7_Densidad_alteracion"), t,
           ["grupo", "N", "retiradas", "media_final", "media_orig", "media_it1"])


@requiere_datos
def test_round_robin_real():
    d = rrm.leer(os.path.join(DATOS, "ALL_DATA_ROUND_ROBIN.xlsx"))
    r = rrm.resumen_por_lab(d)
    assert len(d) == 1050 and r.fuera_2SD.sum() == 5 and r.fuera_3SD.sum() == 3
    assert set(r[r.fuera_3SD]["Lab Code"]) == {"ACT"}


@requiere_datos
def test_catalogo_completo_real(real, tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    rr = rrm.leer(os.path.join(DATOS, "ALL_DATA_ROUND_ROBIN.xlsx"))
    lista = dx.catalogo(real, True, rr)
    assert sum(g.categoria in ("Duplicados", "Blancos", "Estándares") for g in lista) == 40
    assert sum(g.categoria == "Round Robin" for g in lista) == 15
    for g in lista:
        dx.figura(g)



@requiere_datos
def test_seleccion_de_muestras_por_batch_y_por_codigo(real):
    import dd_estado
    est = dd_estado.Estado.__new__(dd_estado.Estado)          # solo se usan batch, leyes, p y bitacora
    est.batch, est.p = real.m_original.drop_duplicates("COD_LAB"), real.p
    est.seleccion = {"modo": "alcance"}
    assert est.batch_seleccionado()[0] is est.batch
    lotes = sorted(est.batch.BATCH.unique())[:2]
    est.seleccion = {"modo": "batch", "batches": [int(x) for x in lotes]}
    b, p2 = est.batch_seleccionado()
    assert set(b.BATCH) == set(lotes) and p2["batch_desde"] == min(lotes) and p2["batch_hasta"] == max(lotes)
    cods = pd.to_numeric(est.batch.COD_LAB)
    est.seleccion = {"modo": "codigo", "desde": str(int(cods.min())), "hasta": str(int(cods.min()) + 50)}
    b, _ = est.batch_seleccionado()
    assert 0 < len(b) <= 51 and (pd.to_numeric(b.COD_LAB) <= cods.min() + 50).all()
    est.seleccion = {"modo": "codigo", "desde": "1", "hasta": "2"}
    with pytest.raises(ValueError):
        est.batch_seleccionado()
