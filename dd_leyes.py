# -*- coding: utf-8 -*-
"""
Lectura de los archivos de leyes del laboratorio (CSV, TXT, XLSX, XLS...) y del batch.

Los archivos de texto admiten cualquier separador (se detecta solo o se indica en
Parametros: coma, punto y coma, tabulacion, barra vertical u otro caracter). Los Excel se
leen igual que los CSV: la misma estructura exportada a Excel.

Los archivos del laboratorio traen: metadatos (LabjobNo, DispatchNo, fechas...), 5 filas
de cabecera (metodo, variable, unidad, minimo y maximo de deteccion) y una fila
por muestra. Valores '<x' (bajo el limite), celdas vacias y columnas repetidas del
mismo elemento con otro metodo (MA402, altas leyes).

@author: frecines
"""
import csv
import io
import json
import os
import re

import numpy as np
import pandas as pd

import dd_params as dp

EXT_TEXTO = (".csv", ".txt", ".tsv")
EXT_EXCEL = (".xlsx", ".xlsm", ".xls", ".xlsb", ".ods")
EXT_TABLA = EXT_TEXTO + EXT_EXCEL
CANDIDATOS_SEP = [",", ";", "\t", "|"]

# Archivos que no se usan como leyes del batch
RE_EXCLUIR = re.compile(r"CMACSV|Subjob", re.I)
RE_REANALISIS = re.compile(r"\.r\.[a-z]+$", re.I)


def es_tabla(nombre):
    return nombre.lower().endswith(EXT_TABLA) and not os.path.basename(nombre).startswith("~$")


def limpiar_nombre(nombre):
    """Nombre de archivo sin espacios ni '#U00a0' (espacio duro) antes de la extension."""
    base, ext = os.path.splitext(nombre)
    base = base.replace("#U00a0", "").replace(" ", " ").strip()
    return base + ext.lower()


def clasificar_archivo(nombre):
    """'leyes' | 'reanalisis' | 'excluido' | 'otro' segun el nombre del archivo."""
    if not es_tabla(nombre):
        return "otro"
    if RE_EXCLUIR.search(nombre):
        return "excluido"
    if RE_REANALISIS.search(limpiar_nombre(nombre)):
        return "reanalisis"
    return "leyes"


def _decodificar(ruta):
    datos = open(ruta, "rb").read()
    try:
        return datos.decode("utf-8-sig")        # archivos nuevos (con BOM)
    except UnicodeDecodeError:
        return datos.decode("latin-1")          # archivos antiguos


def detectar_separador(texto):
    """Separador de un texto tabular: el candidato que da un numero de campos estable."""
    lineas = [l for l in texto.splitlines()[:80] if l.strip()]
    mejor, puntaje = ",", 0
    for cand in CANDIDATOS_SEP:
        cuentas = [l.count(cand) for l in lineas]
        frecuentes = [c for c in cuentas if c > 0]
        if not frecuentes:
            continue
        moda = max(set(frecuentes), key=frecuentes.count)
        p = frecuentes.count(moda) * moda
        if p > puntaje:
            mejor, puntaje = cand, p
    return mejor


def _celda(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    if isinstance(v, (pd.Timestamp,)) or hasattr(v, "strftime"):
        return v.strftime("%d/%m/%Y")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _filas(ruta, separador="auto"):
    """Todas las filas de un archivo (texto o Excel) como listas de texto."""
    if ruta.lower().endswith(EXT_EXCEL):
        hojas = pd.read_excel(ruta, header=None, sheet_name=None, engine=_motor())
        elegida = next(iter(hojas.values()))
        for df in hojas.values():                       # la hoja que tiene la fila 'SAMPLE'
            if df.shape[1] and df.iloc[:, 0].astype(str).str.strip().str.upper().eq("SAMPLE").any():
                elegida = df
                break
        return [[_celda(v) for v in fila] for fila in elegida.itertuples(index=False, name=None)]
    texto = _decodificar(ruta)
    sep = detectar_separador(texto) if separador in (None, "", "auto") else separador
    return list(csv.reader(io.StringIO(texto), delimiter=sep))


def leer_tabla(ruta, separador="auto"):
    """Tabla con encabezado en la primera fila (batch): Excel o texto con separador."""
    if ruta.lower().endswith(EXT_EXCEL):
        return pd.read_excel(ruta, engine=_motor())
    texto = _decodificar(ruta)
    sep = detectar_separador(texto) if separador in (None, "", "auto") else separador
    return pd.read_csv(io.StringIO(texto), sep=sep)


def leer_csv_lab(ruta, separador="auto"):
    """Lee un archivo de leyes del laboratorio (CSV, TXT, XLSX, XLS). Devuelve (meta, DataFrame, deteccion).

    meta: dict con LabjobNo, DispatchNo, DATE RECEIVED, ...
    DataFrame: COD_LAB, ARCHIVO y una columna 'Variable|Metodo' por analito.
    deteccion: {'Variable|Metodo': (min, max, unidad)}.
    """
    filas = _filas(ruta, separador)
    meta, i_muestra = {}, None
    for i, r in enumerate(filas):
        if r and r[0].strip().upper() == "SAMPLE":
            i_muestra = i
            break
        if r and r[0].strip().endswith(":") and len(r) > 1:
            meta[r[0].strip(" :")] = r[1].strip()
    if i_muestra is None or i_muestra < 1:
        raise ValueError(f"{os.path.basename(ruta)}: no se encontro la fila 'SAMPLE' "
                         "(no parece un archivo de leyes del laboratorio).")
    metodos, nombres = filas[i_muestra - 1], filas[i_muestra]
    unidades = filas[i_muestra + 1] if len(filas) > i_muestra + 1 else []
    minimos = filas[i_muestra + 2] if len(filas) > i_muestra + 2 else []
    maximos = filas[i_muestra + 3] if len(filas) > i_muestra + 3 else []
    columnas = [(j, (metodos[j].strip() if j < len(metodos) else ""), n.strip())
                for j, n in enumerate(nombres) if j > 0 and n.strip()]
    archivo = limpiar_nombre(os.path.basename(ruta))
    registros = []
    for r in filas[i_muestra + 4:]:
        if not r or not r[0].strip():
            continue
        rec = {"COD_LAB": r[0].strip(), "ARCHIVO": archivo}
        for j, m, n in columnas:
            rec[f"{n}|{m}"] = r[j].strip() if j < len(r) else ""
        registros.append(rec)

    def celda(fila, j):
        return fila[j].strip() if j < len(fila) else ""
    deteccion = {f"{n}|{m}": (celda(minimos, j), celda(maximos, j), celda(unidades, j))
                 for j, m, n in columnas}
    return meta, pd.DataFrame(registros), deteccion


def _a_float(texto):
    """float de un texto con punto o coma decimal ('0,012' y '1,234.5' tambien valen)."""
    t = texto.strip().replace(" ", "").replace("\u00a0", "")
    if "," in t and "." not in t:
        t = t.replace(",", ".")
    elif "," in t:
        t = t.replace(",", "")
    return float(t)


def num(valor):
    """(valor, bajo_limite). '<0.001' -> (0.001, True); vacio -> (nan, False)."""
    v = valor.strip() if isinstance(valor, str) else ""
    if not v:
        return float("nan"), False
    if v.startswith("<"):
        try:
            return _a_float(v[1:]), True
        except ValueError:
            return float("nan"), False
    try:
        return _a_float(v), False
    except ValueError:
        return float("nan"), False


def regla_valor(crudo, crudo_sobre, e, p):
    """Valor numerico de una celda segun las reglas del proyecto.

    '<x' -> FACTOR_MIN * LD.  '>x' -> valor del metodo de sobrelimite (MA402) o
    FACTOR_MAX * MAX.  Devuelve (valor, bandera) con bandera '<', '>' o ''.
    """
    crudo = crudo.strip() if isinstance(crudo, str) else ""
    if not crudo:
        return np.nan, ""
    if crudo.startswith("<"):
        return p["FACTOR_MIN"] * p["LD"][e], "<"
    if crudo.startswith(">"):
        v, _ = num(crudo_sobre if isinstance(crudo_sobre, str) else "")
        return (v if not np.isnan(v) else p["FACTOR_MAX"] * p["MAX"][e]), ">"
    v, _ = num(crudo)
    return v, ""


def cargar_leyes(archivos, p=None, avisos=None):
    """Une los CSV de leyes en una tabla con una fila por codigo de laboratorio.

    Solo se toman codigos de 8 digitos (se ignoran los controles internos del
    laboratorio: BLK, STD OREAS, REP...). Si un codigo se repite, prevalece el
    ultimo archivo (en orden alfabetico). Devuelve DataFrame con COD_LAB, LAB_JOB,
    DISPATCH, fechas, ARCHIVO y, por elemento, valor y bandera ('Cu', 'Cu_flag').
    """
    p = dp.normalizar(p or {})
    elementos = dp.elementos(p)
    avisos = avisos if avisos is not None else []
    filas = []
    for item in archivos:
        if isinstance(item, tuple):             # entrega ya leida (desde la base de datos): (nombre, meta, DataFrame)
            nombre_arch, meta, df = item
        else:
            nombre_arch = os.path.basename(item)
            try:
                meta, df, _ = leer_csv_lab(item, p.get("SEPARADOR", "auto"))
            except ValueError as e:
                avisos.append(str(e))
                continue
        df = df[df.COD_LAB.str.fullmatch(r"\d{8}")]
        base = {"LAB_JOB": meta.get("LabjobNo", ""),
                "DISPATCH": meta.get("DispatchNo") or meta.get("DespatchNo", ""),
                "FECHA_RECIBIDA": meta.get("DATE RECEIVED", ""),
                "FECHA_FIN": meta.get("DATE FINALIZED", "")}
        for e in elementos:
            metodo = dp.metodos(p, e)[0]
            col = df.get(f"{e}|{metodo}")
            if col is None:
                avisos.append(f"{nombre_arch}: no tiene {e} con el metodo {metodo}.")
        for _, r in df.iterrows():
            rec = {"COD_LAB": r.COD_LAB, **base, "ARCHIVO": r.ARCHIVO}
            for e in elementos:
                metodo, sobre = dp.metodos(p, e)
                v, flag = regla_valor(r.get(f"{e}|{metodo}"), r.get(f"{e}|{sobre}"), e, p)
                rec[e], rec[e + "_flag"] = v, flag
            filas.append(rec)
    if not filas:
        return pd.DataFrame(columns=["COD_LAB", "LAB_JOB", "DISPATCH", "FECHA_RECIBIDA",
                                     "FECHA_FIN", "ARCHIVO"]
                            + [c for e in elementos for c in (e, e + "_flag")])
    todo = pd.DataFrame(filas)
    repetidos = int(todo.COD_LAB.duplicated().sum())
    if repetidos:
        avisos.append(f"{repetidos} codigos de laboratorio repetidos entre archivos; "
                      "prevalece el ultimo archivo (orden alfabetico).")
    return todo.drop_duplicates("COD_LAB", keep="last").reset_index(drop=True)


def resumen_desde_base(archivos):
    """Tabla resumen de las entregas del laboratorio registradas en la base (DataFrame de qaqc_db.archivos)."""
    filas = []
    for r in archivos.itertuples():
        info = json.loads(r.meta or "{}")
        meta = info.get("meta", {})
        fila = {"Archivo": r.nombre, "Tipo": {"leyes": "leyes", "reanalisis": "reanalisis", "excluido": "excluido"}.get(r.clase, "otro")}
        if r.clase == "error":
            fila["Estado"] = "Error: " + str(info.get("error", ""))
        else:
            fila.update({"Labjob": meta.get("LabjobNo", ""), "Dispatch": meta.get("DispatchNo", ""),
                         "Recibido": meta.get("DATE RECEIVED", ""), "Finalizado": meta.get("DATE FINALIZED", ""),
                         "Muestras": int(r.filas), "Estado": "OK"})
        filas.append(fila)
    return pd.DataFrame(filas)


def leer_entrega(ruta, separador="auto"):
    """(nombre limpio, meta, DataFrame ancho) de un archivo del laboratorio."""
    meta, df, _ = leer_csv_lab(ruta, separador)
    return limpiar_nombre(os.path.basename(ruta)), meta, df


def resumen_archivos(archivos, separador="auto"):
    """Tabla con un resumen por archivo (labjob, dispatch, fechas, N muestras)."""
    filas = []
    for ruta in archivos:
        nombre = os.path.basename(ruta)
        fila = {"Archivo": limpiar_nombre(nombre), "Tipo": clasificar_archivo(nombre)}
        try:
            meta, df, _ = leer_csv_lab(ruta, separador)
            fila.update({"Labjob": meta.get("LabjobNo", ""),
                         "Dispatch": meta.get("DispatchNo", ""),
                         "Recibido": meta.get("DATE RECEIVED", ""),
                         "Finalizado": meta.get("DATE FINALIZED", ""),
                         "Muestras": int(df.COD_LAB.str.fullmatch(r"\d{8}").sum()),
                         "Estado": "OK"})
        except Exception as e:  # noqa: BLE001 - se muestra en la tabla
            fila["Estado"] = f"Error: {e}"
        filas.append(fila)
    return pd.DataFrame(filas)


def listar_leyes(carpeta):
    """Archivos de leyes (CSV/TXT/Excel) de una carpeta (recursivo), sin reanalisis ni excluidos."""
    salida = []
    for raiz, _, nombres in os.walk(carpeta):
        for n in nombres:
            if clasificar_archivo(n) == "leyes":
                salida.append(os.path.join(raiz, n))
    return sorted(salida, key=lambda r: limpiar_nombre(os.path.basename(r)).lower())


# ---------------------------------------------------------------------- batch
def leer_batch(ruta, p=None):
    """Lee el batch (Excel) y devuelve la tabla base con COD_LAB, TIPO y PARENT.

    Las columnas y los textos de tipo de muestra se toman de los parametros
    (COLUMNAS_BATCH, TIPOS). TIPO queda con el nombre canonico; PARENT es la
    muestra anterior (original del duplicado).
    """
    p = dp.normalizar(p or {})
    cols = p["COLUMNAS_BATCH"]
    if isinstance(ruta, pd.DataFrame):          # tabla ya leida (desde la base de datos)
        b = ruta.copy()
    else:
        try:
            b = leer_tabla(ruta, p.get("SEPARADOR", "auto"))
        except ValueError as e:
            raise ValueError(f"No se pudo leer el batch {os.path.basename(ruta)}: {e}") from e
    b.columns = [str(c).strip() for c in b.columns]
    faltan = [v for k, v in cols.items() if k in ("BATCH", "QC", "COD_LAB") and v not in b.columns]
    if faltan:
        raise ValueError(f"El batch no tiene las columnas {faltan}. Revise el mapeo de "
                         "columnas en Parametros (COLUMNAS_BATCH).")
    b = b[b[cols["BATCH"]].notna() & b[cols["COD_LAB"]].notna()].copy()
    salida = pd.DataFrame({
        "BATCH": pd.to_numeric(b[cols["BATCH"]], errors="coerce"),
        "HOLE_NUMBER": b[cols["HOLE"]] if cols["HOLE"] in b else "",
        "DEPTH_FROM": b[cols["FROM"]] if cols["FROM"] in b else np.nan,
        "DEPTH_TO": b[cols["TO"]] if cols["TO"] in b else np.nan,
        "COD_MINA": b[cols["COD_MINA"]] if cols["COD_MINA"] in b else np.nan,
        "COD_LAB": pd.to_numeric(b[cols["COD_LAB"]], errors="coerce"),
        "QC": b[cols["QC"]].astype("string").str.strip(),
    })
    salida = salida.dropna(subset=["BATCH", "COD_LAB"]).copy()
    salida["BATCH"] = salida["BATCH"].astype("int64")
    salida["COD_LAB"] = salida["COD_LAB"].astype("int64").astype(str)
    inverso = {texto: canonico for canonico, texto in p["TIPOS"].items()}
    salida["TIPO"] = salida["QC"].map(inverso).fillna("MUESTRA")      # no coincide exacto
    salida = salida.reset_index(drop=True)
    salida["PARENT"] = salida["COD_LAB"].shift(1)                     # padre = muestra anterior
    salida["ACCION"] = ""
    return salida


def _motor():
    try:
        import python_calamine  # noqa: F401
        return "calamine"
    except ImportError:
        return None
