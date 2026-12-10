# -*- coding: utf-8 -*-
"""
Laboratorio secundario (diamantina): determinacion del nivel de precision laboratorio primario - secundario.

Entradas:
  - BATCH_LAB_SEC (Excel): une el codigo de la muestra en el laboratorio primario (MUESTRA LAB2) con el codigo en el
    laboratorio secundario (COD_LAB_SEC) y dice que es cada muestra (ASSAY, blanco, estandar, duplicado).
  - Resultados del laboratorio secundario (Excel xlsx / xls, el mismo contenido en distinto formato): codigos de
    servicio, analito y valores de cada muestra.
  - Informe de ensayo (PDF): metodos de ensayo y codigos de servicio. Sus codigos se comparan con la lista validada
    (parametro LAB_SEC) y, si hay uno distinto, se avisa para validar el metodo o agregar el codigo.

Cada par (primario, secundario) se evalua con el metodo hiperbolico del duplicado de pulpa y con la regresion RMA
(sesgo, pendiente, R2), igual que el control externo de operacion mina.

@author: Felix Recines Trinidad
"""
import os
import re

import numpy as np
import pandas as pd

import dd_params as dp

# codigo de servicio -> analito, nivel (traza / mena / control) y metodo de ensayo esperado
CODIGOS_FABRICA = {
    "G0125MCR1": {"analito": "Cu", "nivel": "traza", "metodo": "IC-VH-C20"},
    "G0040MCR1": {"analito": "Cu", "nivel": "mena", "metodo": "IC-VH-C20"},
    "G0100MCR1": {"analito": "Ag", "nivel": "traza", "metodo": "IC-VH-C20"},
    "G0144MCR1": {"analito": "Mo", "nivel": "traza", "metodo": "IC-VH-C20"},
    "G0105MCR1": {"analito": "As", "nivel": "traza", "metodo": "IC-VH-C20"},
    "G0172MCR1": {"analito": "Zn", "nivel": "traza", "metodo": "IC-VH-C20"},
    "G0095MCR1": {"analito": "Zn", "nivel": "mena", "metodo": "IC-VH-C20"},
    "G0732MCR1": {"analito": "Malla - 140", "nivel": "control", "metodo": "QC-PMM-01"},
    "G0131MCR1": {"analito": "Digestion", "nivel": "control", "metodo": "IC-VH-C20"},
    "G0049MCR1": {"analito": "Digestion", "nivel": "control", "metodo": "IC-VH-C20"},
}
LAB_SEC_DEFECTO = {"nombre": "CERTIMIN", "codigos": CODIGOS_FABRICA}
PATRON_CODIGO = r"[A-Z]\d{4}[A-Z]{2,4}\d"
COLUMNAS_BATCH = ["BATCH", "HOLE_NUMBER", "Muestras Mina", "Depth_From", "Depth_To", "MUESTRA LAB2", "COD_LAB_SEC", "QAQC"]
T_ASSAY = "ASSAY"


class ErrorLabSec(ValueError):
    pass


def _leer_excel(ruta, **kw):
    try:
        import python_calamine  # noqa: F401
        motor = "calamine"
    except ImportError:
        motor = None
    return pd.read_excel(ruta, engine=motor, **kw)


def _txt(v):
    return "" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v).strip()


def _cod(v):
    """Codigo de muestra como texto sin decimales ('26300001.0' -> '26300001')."""
    s = _txt(v)
    return s[:-2] if re.fullmatch(r"\d+\.0", s) else s


# --------------------------------------------------------------------- batch del laboratorio secundario
def leer_batch(ruta):
    """Tabla BATCH_LAB_SEC: una fila por muestra enviada al laboratorio secundario."""
    return normalizar_batch(_leer_excel(ruta, sheet_name=0))


def normalizar_batch(df):
    df = df.rename(columns=lambda c: str(c).strip())
    norm = {re.sub(r"[^a-z0-9]", "", c.lower()): c for c in df.columns}
    faltan = [c for c in ("COD_LAB_SEC", "QAQC", "MUESTRA LAB2") if re.sub(r"[^a-z0-9]", "", c.lower()) not in norm]
    if faltan:
        raise ErrorLabSec(f"El batch del laboratorio secundario no tiene la columna {', '.join(faltan)}.")
    out = pd.DataFrame({c: df[norm[re.sub(r"[^a-z0-9]", "", c.lower())]] if re.sub(r"[^a-z0-9]", "", c.lower()) in norm else np.nan
                        for c in COLUMNAS_BATCH})
    out = out[out["COD_LAB_SEC"].notna()].copy()
    for c in ("COD_LAB_SEC", "MUESTRA LAB2", "Muestras Mina"):
        out[c] = out[c].map(_cod)
    out["QAQC"] = out["QAQC"].map(_txt)
    out["HOLE_NUMBER"] = out["HOLE_NUMBER"].map(_txt)
    return out.reset_index(drop=True)


# --------------------------------------------------------------------- resultados del laboratorio secundario
def leer_resultados(ruta):
    """Excel del laboratorio secundario -> (meta, DataFrame ancho 'COD_LAB, ARCHIVO, Analito|Codigo...').

    El archivo trae: datos del informe (LabjobNo, DespatchNo...), una fila con los codigos de servicio, otra con el
    analito (SAMPLE, Cu, Cu, Ag...), unidad, limites y luego una fila por muestra (los controles internos del
    laboratorio, como 'Std STD 186 3ACD', no se usan).
    """
    crudo = _leer_excel(ruta, header=None, dtype=object)
    primera = crudo.iloc[:, 0].map(lambda v: _txt(v).upper())
    filas = list(primera[primera == "SAMPLE"].index)
    if not filas:
        raise ErrorLabSec("No se encontró la fila «SAMPLE» (analitos) en el Excel del laboratorio secundario.")
    i = filas[0]
    if i < 1:
        raise ErrorLabSec("Falta la fila de códigos de servicio sobre la fila «SAMPLE».")
    meta = {}
    for k in range(0, i - 1):
        clave = _txt(crudo.iat[k, 0]).rstrip(":").strip()
        if clave:
            meta[clave] = _txt(crudo.iat[k, 1]) if crudo.shape[1] > 1 else ""
    codigos, columnas = {}, {}
    for j in range(1, crudo.shape[1]):
        cod, analito = _txt(crudo.iat[i - 1, j]), _txt(crudo.iat[i, j])
        if not re.fullmatch(PATRON_CODIGO, cod):
            continue
        codigos[cod] = {"analito": analito, "unidad": _txt(crudo.iat[i + 1, j]) if i + 1 < len(crudo) else "",
                        "minimo": _txt(crudo.iat[i + 2, j]) if i + 2 < len(crudo) else "",
                        "maximo": _txt(crudo.iat[i + 3, j]) if i + 3 < len(crudo) else ""}
        columnas[j] = f"{analito}|{cod}"
    if not columnas:
        raise ErrorLabSec("El Excel no tiene códigos de servicio (por ejemplo G0125MCR1) sobre los analitos.")
    datos = crudo.iloc[i + 4:]
    muestras = datos[datos.iloc[:, 0].map(lambda v: bool(re.fullmatch(r"\d{6,10}", _cod(v))))]
    ancho = pd.DataFrame({"COD_LAB": muestras.iloc[:, 0].map(_cod).values})
    for j, nombre in columnas.items():
        ancho[nombre] = muestras.iloc[:, j].map(lambda v: "" if _txt(v) in ("", "--") else _txt(v)).values
    ancho.insert(1, "ARCHIVO", os.path.basename(ruta))
    meta["codigos"] = codigos
    return meta, ancho.reset_index(drop=True)


# --------------------------------------------------------------------- informe de ensayo (PDF)
def codigos_desde_texto(texto):
    """Filas 'Analito  Cod.Serv  Metodo  Descripcion' de la tabla METODOS DE ENSAYO Y CODIGOS DE SERVICIO."""
    filas = []
    for linea in texto.splitlines():
        m = re.match(rf"^\s*(?P<analito>.+?)\s+(?P<cod>{PATRON_CODIGO})\s+(?P<metodo>[A-Z][A-Z0-9\-]+)\s+(?P<desc>.+?)\s*$", linea)
        if m:
            filas.append({"analito": m["analito"].strip(), "codigo": m["cod"], "metodo": m["metodo"], "descripcion": m["desc"]})
    return filas


def leer_pdf(ruta):
    """Informe de ensayo (PDF) -> {informe, fecha, laboratorio, codigos: [{analito, codigo, metodo, descripcion}]}."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ErrorLabSec("Para leer el informe PDF falta el paquete «pypdf» (instálelo con: pip install pypdf).") from None
    try:
        paginas = [p.extract_text() or "" for p in PdfReader(ruta).pages]
    except Exception as e:  # noqa: BLE001
        raise ErrorLabSec(f"No se pudo leer el PDF: {e}") from None
    texto = "\n".join(paginas)
    m = re.search(r"N°\s*([A-Z]{2,4}\d{3,5}\.[A-Z]\d{2})", texto)
    f = re.search(r"([^\n]*?\d{4})\s*Fecha de reporte", texto)
    lab = re.search(r"realizados en:\s*\n\s*([^\n]+)", texto)
    codigos = codigos_desde_texto(texto)
    if not codigos:
        raise ErrorLabSec("No se encontró la tabla «Métodos de ensayo y códigos de servicio» en el PDF.")
    return {"informe": m[1] if m else os.path.basename(ruta), "fecha": f[1].strip() if f else "",
            "laboratorio": lab[1].strip() if lab else "", "codigos": codigos}


def sugerir_nivel(analito, descripcion=""):
    """traza / mena / control a partir del analito y de la descripcion del metodo del informe."""
    a, d = str(analito).lower(), str(descripcion).lower()
    if any(k in a for k in ("malla", "digest", "humedad", "peso")) or "granulom" in d:
        return "control"
    return "mena" if "mena" in d or "sobrelimite" in d or "sobre limite" in d else "traza"


def codigos_nuevos(p, codigos_excel, informes):
    """Codigos de servicio del Excel o del informe PDF que no estan en la lista validada: [{codigo, analito, metodo, nivel}]."""
    conf = p.get("LAB_SEC", LAB_SEC_DEFECTO)["codigos"]
    out = {}
    for inf in informes:
        for c in inf["codigos"]:
            if c["codigo"] not in conf:
                out[c["codigo"]] = {"codigo": c["codigo"], "analito": c["analito"], "metodo": c["metodo"],
                                    "nivel": sugerir_nivel(c["analito"], c.get("descripcion", ""))}
    for cod, info in codigos_excel.items():
        if cod not in conf and cod not in out:
            out[cod] = {"codigo": cod, "analito": info.get("analito", ""), "metodo": "", "nivel": sugerir_nivel(info.get("analito", ""))}
    return list(out.values())


# --------------------------------------------------------------------- validacion de codigos
def validar_codigos(p, codigos_excel, informes):
    """Avisos sobre codigos de servicio o metodos que no estan en la lista validada (parametro LAB_SEC)."""
    conf = p.get("LAB_SEC", LAB_SEC_DEFECTO)["codigos"]
    avisos, vistos = [], set()

    def nuevo(cod, analito, metodo, origen):
        if cod in vistos:
            return
        vistos.add(cod)
        det = f"{analito}" + (f", método {metodo}" if metodo else "")
        avisos.append(f"Código de servicio {cod} ({det}; {origen}) no está en la lista validada del laboratorio secundario: "
                      "valide el método de ensayo o agregue el código en Parámetros → Laboratorio secundario.")

    for inf in informes:
        for c in inf["codigos"]:
            esperado = conf.get(c["codigo"])
            if esperado is None:
                nuevo(c["codigo"], c["analito"], c["metodo"], f"informe {inf['informe']}")
            elif esperado.get("metodo") and c["metodo"] != esperado["metodo"]:
                avisos.append(f"El método de ensayo del código {c['codigo']} ({c['analito']}) cambió: se esperaba {esperado['metodo']} y el "
                              f"informe {inf['informe']} indica {c['metodo']}. Valide el método o actualícelo en Parámetros → Laboratorio secundario.")
            elif esperado.get("analito") and c["analito"] != esperado["analito"]:
                avisos.append(f"El código {c['codigo']} figura como {c['analito']} en el informe {inf['informe']} y está validado como "
                              f"{esperado['analito']}: valide el método de ensayo.")
    for cod, info in codigos_excel.items():
        esperado = conf.get(cod)
        if esperado is None:
            nuevo(cod, info.get("analito", ""), "", "Excel de resultados")
        elif esperado.get("analito") and info.get("analito") and esperado["analito"] != info["analito"]:
            avisos.append(f"En el Excel de resultados el código {cod} aparece como {info['analito']}, pero está validado como "
                          f"{esperado['analito']}: valide el método de ensayo.")
    if codigos_excel and not informes:
        avisos.append("No hay informe de ensayo (PDF) del laboratorio secundario: no se pudo validar el método de ensayo de los códigos de servicio.")
    return avisos


# --------------------------------------------------------------------- valores numericos
def _numero(v):
    """Texto del laboratorio -> (valor, bandera): '<x' -> x/2 ('<'), '>x' -> x ('>')."""
    s = _txt(v).replace(",", ".")
    if not s:
        return np.nan, ""
    if s.startswith("<"):
        try:
            return float(s[1:]) / 2, "<"
        except ValueError:
            return np.nan, ""
    if s.startswith(">"):
        try:
            return float(s[1:]), ">"
        except ValueError:
            return np.nan, ""
    try:
        return float(s), ""
    except ValueError:
        return np.nan, ""


def valores_secundario(entregas, p):
    """Entregas [(nombre, meta, ancho)] -> DataFrame 'COD_LAB_SEC' + un numero por elemento (traza o, si excede, mena)."""
    conf = p.get("LAB_SEC", LAB_SEC_DEFECTO)["codigos"]
    partes = []
    for _, _, ancho in entregas:
        partes.append(ancho)
    if not partes:
        return pd.DataFrame(columns=["COD_LAB_SEC"] + list(dp.ELEM))
    todo = pd.concat(partes, ignore_index=True).drop_duplicates("COD_LAB", keep="last")
    salida = pd.DataFrame({"COD_LAB_SEC": todo["COD_LAB"].astype(str).values})
    for e in dp.ELEM:
        trazas = [c for c in todo.columns if "|" in c and conf.get(c.split("|", 1)[1], {}).get("analito") == e
                  and conf[c.split("|", 1)[1]].get("nivel") == "traza"]
        menas = [c for c in todo.columns if "|" in c and conf.get(c.split("|", 1)[1], {}).get("analito") == e
                 and conf[c.split("|", 1)[1]].get("nivel") == "mena"]
        vals = np.full(len(todo), np.nan)
        for k in range(len(todo)):
            v, flag = np.nan, ""
            for c in trazas:
                v, flag = _numero(todo.iloc[k][c])
                if not np.isnan(v):
                    break
            if (np.isnan(v) or flag == ">") and menas:
                for c in menas:
                    v2, f2 = _numero(todo.iloc[k][c])
                    if not np.isnan(v2) and f2 != "<":
                        v, flag = v2, f2
                        break
            vals[k] = v
        salida[e] = vals
    return salida


# --------------------------------------------------------------------- pares y estadistica
def _hiperbola(p, e):
    e_pct, F = p["DUP"][dp.T_DP]
    m = (2 + e_pct / 100) / (2 - e_pct / 100)
    return m, p["LPD"][e] * F


def _filtrar_batches(b, batches, batch_pri):
    """Deja las muestras cuyo batch del PROYECTO (laboratorio primario) esta entre `batches`. El BATCH del archivo del
    laboratorio secundario numera los envios al secundario, no los batches del proyecto."""
    if batches is None:
        return b
    sel = {int(x) for x in batches}
    if batch_pri is not None:
        mapa = dict(zip(batch_pri["COD_LAB"].astype(str), pd.to_numeric(batch_pri["BATCH"], errors="coerce")))
        return b[b["MUESTRA LAB2"].astype(str).map(mapa).isin(sel)]
    return b[pd.to_numeric(b["BATCH"], errors="coerce").isin(sel)]


def construir_pares(batch, secundario, leyes, p, batches=None, batch_pri=None):
    """{elemento: DataFrame de pares} con x = primario, y = secundario (solo muestras ASSAY con ambos valores).
    batches: batches del proyecto a incluir (segun el batch del laboratorio primario, `batch_pri` con COD_LAB y BATCH)."""
    if batch is None or secundario is None or leyes is None:
        return {}
    b = batch[batch["QAQC"].str.upper() == T_ASSAY].copy()
    b = b[b["MUESTRA LAB2"].astype(str).str.len() > 0]
    b = _filtrar_batches(b, batches, batch_pri)
    pri = leyes.assign(_cod=leyes["COD_LAB"].astype(str))
    base = b.merge(secundario.rename(columns={e: e + "_sec" for e in dp.ELEM}), on="COD_LAB_SEC", how="inner")
    base = base.merge(pri[["_cod"] + [e for e in dp.ELEM if e in pri]].rename(columns={e: e + "_pri" for e in dp.ELEM}),
                      left_on="MUESTRA LAB2", right_on="_cod", how="inner")
    out = {}
    for e in dp.ELEM:
        if e + "_sec" not in base or e + "_pri" not in base:
            continue
        d = base[["BATCH", "HOLE_NUMBER", "MUESTRA LAB2", "COD_LAB_SEC", e + "_pri", e + "_sec"]].rename(
            columns={"MUESTRA LAB2": "COD_LAB", e + "_pri": "x_pri", e + "_sec": "y_sec"})
        d = d.dropna(subset=["x_pri", "y_sec"]).reset_index(drop=True)
        if d.empty:
            continue
        m, b_ = _hiperbola(p, e)
        d["min"] = np.minimum(d.x_pri, d.y_sec)
        d["max"] = np.maximum(d.x_pri, d.y_sec)
        d["lim"] = np.sqrt(m * m * d["min"] ** 2 + b_ * b_)
        d["error"] = d["max"] > d["lim"]
        suma = (d.x_pri + d.y_sec).replace(0, np.nan)
        d["prom"] = suma / 2
        d["rd"] = 200 * (d.x_pri - d.y_sec) / suma
        out[e] = d
    return out


def recta_rma(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 2 or np.std(x) == 0:
        return np.nan, np.nan
    signo = np.sign(np.corrcoef(x, y)[0, 1]) if np.std(y) > 0 else 1.0
    pend = signo * np.std(y) / np.std(x)
    return pend, np.mean(y) - pend * np.mean(x)


def sesgo_rma(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 2 or np.std(x) == 0:
        return np.nan
    return (1 - np.std(y) / np.std(x)) * 100


def clase_sesgo(s):
    if pd.isna(s):
        return "Sin datos"
    return "Aceptable" if abs(s) <= 5 else "Cuestionable" if abs(s) <= 10 else "Inaceptable"


def clase_te(te):
    if pd.isna(te):
        return "Sin datos"
    return "Excelente" if te <= 5 else "Aceptable" if te <= 10 else "Marginal" if te <= 20 else "Pobre"


def resumen(pares):
    """Tabla por elemento: pares, aceptables, error, TE, sesgo RMA, pendiente, intercepto, R2, promedios y clases."""
    filas = []
    for e, d in pares.items():
        n, err = len(d), int(d.error.sum())
        pend, inter = recta_rma(d.x_pri, d.y_sec)
        r = np.corrcoef(d.x_pri, d.y_sec)[0, 1] if n > 2 and d.x_pri.std() > 0 and d.y_sec.std() > 0 else np.nan
        te = err / n * 100 if n else np.nan
        s = sesgo_rma(d.x_pri, d.y_sec)
        filas.append({"Elemento": e, "Pares": n, "Aceptables": n - err, "Error": err, "TE (%)": te, "Clase TE": clase_te(te),
                      "Sesgo RMA (%)": s, "Clase sesgo": clase_sesgo(s), "Pendiente": pend, "Intercepto": inter,
                      "R²": r ** 2 if pd.notna(r) else np.nan, "Prom. primario": d.x_pri.mean(), "Prom. secundario": d.y_sec.mean()})
    return pd.DataFrame(filas)


def reensayo_por_sondaje(batch, ensayos_primarios, batches=None, batch_pri=None):
    """Tabla: muestras ASSAY del laboratorio primario y del secundario por sondaje, y % de reproducibilidad.
    ensayos_primarios: DataFrame con HOLE_NUMBER y BATCH de las muestras ASSAY del primario."""
    if batch is None:
        return pd.DataFrame(columns=["Sondaje", "Muestras Assay Lab. Primario", "Muestras Assay Lab. Secundario", "% de reproducibilidad"])
    b = batch[batch["QAQC"].str.upper() == T_ASSAY]
    pri = ensayos_primarios
    if batches is not None:
        sel = {int(x) for x in batches}
        b = _filtrar_batches(b, batches, batch_pri)
        pri = pri[pd.to_numeric(pri["BATCH"], errors="coerce").isin(sel)]
    sec = b.groupby("HOLE_NUMBER").size()
    prim = pri.groupby("HOLE_NUMBER").size()
    t = pd.DataFrame({"Muestras Assay Lab. Primario": prim, "Muestras Assay Lab. Secundario": sec}).dropna(subset=["Muestras Assay Lab. Secundario"])
    t["Muestras Assay Lab. Primario"] = t["Muestras Assay Lab. Primario"].fillna(0).astype(int)
    t["Muestras Assay Lab. Secundario"] = t["Muestras Assay Lab. Secundario"].astype(int)
    t["% de reproducibilidad"] = np.where(t.iloc[:, 0] > 0, t.iloc[:, 1] / t.iloc[:, 0].replace(0, np.nan) * 100, np.nan)
    return t.rename_axis("Sondaje").reset_index()


def sondajes_est(est, batches=None):
    """Tabla por sondaje a partir del estado del proyecto (batch del primario, sus leyes y el batch del secundario)."""
    ls = getattr(est, "labsec", None)
    if ls is None or ls["batch"] is None or est.batch is None or est.leyes is None:
        return pd.DataFrame()
    b = est.batch[(est.batch.QC == dp.T_ASSAY) & est.batch.COD_LAB.isin(set(est.leyes.COD_LAB))]
    pri = b.rename(columns={"HOLE": "HOLE_NUMBER"})[["BATCH", "HOLE_NUMBER"]].assign(HOLE_NUMBER=lambda d: d.HOLE_NUMBER.astype(str))
    return reensayo_por_sondaje(ls["batch"], pri, batches, est.batch)


def texto_conclusion(e, fila, unidad):
    """Frase del informe para un elemento (en el estilo del informe de laboratorio secundario)."""
    te, s, n = fila["TE (%)"], fila["Sesgo RMA (%)"], int(fila["Pares"])
    nivel = fila["Clase TE"]
    cuerpo = (f"Se observa que las leyes emitidas por el laboratorio secundario reproducen las leyes reportadas por el laboratorio primario para el {e}: "
              f"{n} pares evaluados, sesgo de {s:.2f}% y tasa de error de {te:.1f}% ({int(fila['Error'])} pares fuera de la hipérbola).")
    if nivel in ("Excelente", "Aceptable"):
        return cuerpo + f" El nivel de precisión es {nivel}."
    return cuerpo + f" El nivel de precisión es {nivel}; se recomienda revisar los pares alejados."
