# -*- coding: utf-8 -*-
"""
Calculo QAQC de perforacion diamantina (sin interfaz grafica).

Reglas verificadas contra el informe QA/QC de setiembre 2026 y la base de Qorec:
  * Duplicados: metodo hiperbolico  f(x) = sqrt(m^2 x^2 + b^2),  m = (2+e)/(2-e),
    b = LPD x F, x = minimo y y = maximo del par. Falla si y > f(x).
  * Blancos: falla si valor >= LPD x factor (fino 3, grueso 5).
  * Estandares: media y SD (n-1); los puntos fuera de +-3SD son MFC y se excluyen de
    la media, el sesgo y el CV de la tabla de exactitud.
  * %TE = fallas / N x 100.

El dato crudo (batch y leyes) nunca se modifica: los ajustes (Omitir, Intercambiar,
Cambiar Control) vienen de una bitacora aparte y se aplican sobre una copia.

@author: frecines
"""
import re

import numpy as np
import pandas as pd

import dd_params as dp

ACCIONES = ("Omitir", "Intercambiar", "Cambiar Control")
COLUMNAS_BITACORA = ["cod_lab", "accion", "nuevo_codigo", "parent_sample", "observaciones"]


# ------------------------------------------------------------- clasificacion
def clase_te(te):
    """Precision: 0-5 Excelente, 5-10 Aceptable, 10-20 Marginal, >20 Pobre."""
    if pd.isna(te):
        return ""
    return "Excelente" if te <= 5 else "Aceptable" if te <= 10 else "Marginal" if te <= 20 else "Pobre"


def clase_sesgo(s):
    """Exactitud: 0-5 Aceptable, 5-10 Cuestionable, >10 Inaceptable."""
    if pd.isna(s):
        return ""
    return "Aceptable" if s <= 5 else "Cuestionable" if s <= 10 else "Inaceptable"


def clase_blanco(te):
    """Contaminacion: <= 5 % Aceptable, > 5 % Inaceptable."""
    if pd.isna(te):
        return ""
    return "Aceptable" if te <= 5 else "Inaceptable"


# --------------------------------------------------------------------- union
def unir(batch, leyes, p):
    """Batch + leyes por codigo de laboratorio, limitado a los batches del proyecto."""
    m = batch.merge(leyes, on="COD_LAB", how="left")
    m = m[(m.BATCH >= p["batch_desde"]) & (m.BATCH <= p["batch_hasta"])].reset_index(drop=True)
    for e in dp.ELEM:                      # sin archivo de leyes: columnas vacias
        if e not in m:
            m[e], m[e + "_flag"] = np.nan, ""
    return m


def leer_bitacora(ruta):
    """Lee la bitacora de ajustes (CSV). Devuelve DataFrame con COLUMNAS_BITACORA."""
    bit = pd.read_csv(ruta, dtype=str, encoding="utf-8-sig").fillna("")
    bit.columns = [c.strip() for c in bit.columns]
    for c in COLUMNAS_BITACORA:
        if c not in bit:
            bit[c] = ""
    return bit[COLUMNAS_BITACORA].apply(lambda s: s.str.strip())


def bitacora_vacia():
    return pd.DataFrame(columns=COLUMNAS_BITACORA)


def validar_bitacora(m, bit, p):
    """Lista de problemas en la bitacora (codigos inexistentes, acciones invalidas...)."""
    problemas = []
    codigos = set(m.COD_LAB)
    tipos = set(p["TIPOS"])
    for i, r in bit.iterrows():
        n = i + 1
        if r.cod_lab not in codigos:
            problemas.append(f"Fila {n}: el codigo {r.cod_lab} no esta en el batch evaluado.")
        if r.accion not in ACCIONES:
            problemas.append(f"Fila {n}: la accion '{r.accion}' no es valida "
                             f"({', '.join(ACCIONES)}).")
        if r.accion == "Intercambiar" and r.nuevo_codigo not in codigos:
            problemas.append(f"Fila {n}: el codigo a intercambiar ({r.nuevo_codigo}) no existe.")
        if r.accion == "Cambiar Control" and r.nuevo_codigo not in tipos:
            problemas.append(f"Fila {n}: el nuevo control '{r.nuevo_codigo}' no es un tipo valido.")
        if r.parent_sample and r.parent_sample not in codigos:
            problemas.append(f"Fila {n}: la muestra padre {r.parent_sample} no existe.")
    repetidas = bit.cod_lab[bit.accion.isin(["Omitir", "Cambiar Control"])].duplicated()
    for c in bit.cod_lab[bit.accion.isin(["Omitir", "Cambiar Control"])][repetidas]:
        problemas.append(f"El codigo {c} tiene mas de una accion.")
    return problemas


def aplicar_bitacora(m, bit):
    """Copia de `m` con los ajustes de la bitacora (el original no se modifica).

    Omitir: excluye la muestra (y su par). Intercambiar: permuta la etiqueta de
    control entre dos codigos (no los valores). Cambiar Control: cambia el control
    y/o fija la muestra padre.
    """
    m = m.copy().set_index("COD_LAB", drop=False)
    for _, r in bit.iterrows():
        c = str(r.cod_lab)
        if c not in m.index:
            continue
        if r.accion == "Omitir":
            m.loc[c, "ACCION"] = "Omitir"
        elif r.accion == "Intercambiar":
            o = str(r.nuevo_codigo)
            if o in m.index and m.loc[c, "ACCION"] != "swap-done":
                t1, t2 = m.loc[c, "TIPO"], m.loc[o, "TIPO"]
                m.loc[c, "TIPO"], m.loc[o, "TIPO"] = t2, t1
                m.loc[c, "ACCION"] = m.loc[o, "ACCION"] = "swap-done"
        elif r.accion == "Cambiar Control":
            m.loc[c, "TIPO"] = r.nuevo_codigo
            if str(r.parent_sample):
                m.loc[c, "PARENT"] = str(r.parent_sample)
    return m.reset_index(drop=True)


def _usadas(m):
    return m[m.ACCION != "Omitir"]


# ---------------------------------------------------------------- duplicados
def pares_duplicados(m, tipo, e, p):
    """Un registro por par (original, duplicado) valido de un tipo y elemento.

    Columnas: COD_LAB, PARENT, BATCH, HOLE_NUMBER, orig, dup, x (min), y (max),
    f (valor de la hiperbola en x) y error (True si y > f).
    """
    e_pct, F = p["DUP"][tipo]
    d = _usadas(m)[_usadas(m).TIPO == tipo]
    idx = m.drop_duplicates("COD_LAB").set_index("COD_LAB")
    d = d[d.PARENT.isin(idx.index)]
    d = d[d.PARENT.map(idx["ACCION"]) != "Omitir"]
    orig = d.PARENT.map(idx[e]).astype(float)
    dup = d[e].astype(float)
    ok = orig.notna() & dup.notna()
    d, orig, dup = d[ok], orig[ok], dup[ok]
    x, y = np.minimum(orig, dup), np.maximum(orig, dup)
    mm = (2 + e_pct / 100) / (2 - e_pct / 100)
    f = np.sqrt(mm * mm * x * x + (p["LPD"][e] * F) ** 2)
    return pd.DataFrame({"COD_LAB": d.COD_LAB.values, "PARENT": d.PARENT.values,
                         "BATCH": d.BATCH.values, "HOLE_NUMBER": d.HOLE_NUMBER.values,
                         "orig": orig.values, "dup": dup.values, "x": x.values, "y": y.values,
                         "f": f.values, "error": (y > f).values})


def curva_hiperbolica(tipo, e, p, xmax, n=200):
    e_pct, F = p["DUP"][tipo]
    mm = (2 + e_pct / 100) / (2 - e_pct / 100)
    x = np.linspace(0, xmax if np.isfinite(xmax) and xmax > 0 else 1, n)
    return x, np.sqrt(mm * mm * x * x + (p["LPD"][e] * F) ** 2)


def precision(m, p):
    filas = []
    for t in dp.TIPOS_DUP:
        for e in dp.ELEM:
            d = pares_duplicados(m, t, e, p)
            n, fallas = len(d), int(d.error.sum())
            te = fallas / n * 100 if n else np.nan
            filas.append((t, e, n, fallas, te, clase_te(te)))
    return pd.DataFrame(filas, columns=["control", "elem", "N", "fallas", "TE", "clase"])


# -------------------------------------------------------------------- blancos
def detalle_blancos(m, tipo, e, p):
    d = _usadas(m)[_usadas(m).TIPO == tipo]
    d = d[d[e].notna()]
    limite = p["FC_BLANCO"][tipo] * p["LPD"][e]
    return pd.DataFrame({"COD_LAB": d.COD_LAB.values, "BATCH": d.BATCH.values,
                         "HOLE_NUMBER": d.HOLE_NUMBER.values, "valor": d[e].astype(float).values,
                         "limite": limite, "error": (d[e].astype(float) >= limite).values})


def contaminacion(m, p):
    filas = []
    for t in dp.TIPOS_BLANCO:
        for e in dp.ELEM:
            d = detalle_blancos(m, t, e, p)
            n, f = len(d), int(d.error.sum())
            te = f / n * 100 if n else np.nan
            filas.append((t, e, n, f, te, clase_blanco(te) if n else ""))
    return pd.DataFrame(filas, columns=["control", "elem", "N", "fallos", "TE", "clase"])


# ------------------------------------------------------------------ estandares
def detalle_estandar(m, tipo, e, p):
    """Serie de un estandar con media, SD (n-1), +-2SD, +-3SD y banderas.

    Banderas: a = fuera de +-2SD, b = fuera de +-3SD (outlier / MFC), c = dos puntos
    consecutivos fuera de +-2SD del mismo lado (sospechoso).
    """
    d = _usadas(m)[_usadas(m).TIPO == tipo]
    d = d[d[e].notna()]
    v = d[e].astype(float).reset_index(drop=True)
    mu = v.mean() if len(v) else np.nan
    sd = v.std(ddof=1) if len(v) > 1 else np.nan
    a_mas, a_menos = v > mu + 2 * sd, v < mu - 2 * sd
    out = pd.DataFrame({"orden": np.arange(1, len(v) + 1), "COD_LAB": d.COD_LAB.values,
                        "BATCH": d.BATCH.values, "HOLE_NUMBER": d.HOLE_NUMBER.values,
                        "valor": v.values})
    out["media"], out["sd"], out["BV"] = mu, sd, p["BV"][tipo][e]
    out["mas2"], out["menos2"] = mu + 2 * sd, mu - 2 * sd
    out["mas3"], out["menos3"] = mu + 3 * sd, mu - 3 * sd
    out["a"] = (a_mas | a_menos).values
    out["b"] = ((v > mu + 3 * sd) | (v < mu - 3 * sd)).values
    out["c"] = ((a_mas & a_mas.shift(1, fill_value=False)) |
                (a_menos & a_menos.shift(1, fill_value=False))).values
    return out


def exactitud(m, p):
    """Media, sesgo y CV SIN los puntos fuera de +-3SD; MFC = cantidad de esos puntos."""
    filas = []
    for t in dp.TIPOS_STD:
        for e in dp.ELEM:
            x = _usadas(m)[_usadas(m).TIPO == t][e].dropna().astype(float)
            mu, sd = x.mean(), x.std(ddof=1)
            ok = x[(x <= mu + 3 * sd) & (x >= mu - 3 * sd)]
            mu2, sd2 = ok.mean(), ok.std(ddof=1)
            bv = p["BV"][t][e]
            sesgo = abs(mu2 - bv) / bv * 100
            filas.append((e, dp.NOMBRE_STD[t], bv, mu2, len(x), len(x) - len(ok), sesgo,
                          sd2 / mu2 * 100, clase_sesgo(sesgo)))
    return pd.DataFrame(filas, columns=["elem", "std", "BV", "media", "N", "MFC", "sesgo",
                                        "CV", "clase"])


# ------------------------------------------------------------ tablas del informe
def _clave_labjob(j):
    mm = re.match(r"PELIM(\d+)(?:\.(\w))?", j)
    return (int(mm.group(1)), mm.group(2) or "") if mm else (0, j)


def tabla_batches(m):
    def moda(s):
        s = s.dropna()
        return s.mode().iloc[0] if len(s) else ""
    return m.groupby("BATCH").agg(
        SONDAJE=("HOLE_NUMBER", moda), DISPATCH=("DISPATCH", moda),
        LABJOB=("LAB_JOB", lambda s: ", ".join(sorted(set(s.dropna()), key=_clave_labjob))),
        N_MUESTRAS=("COD_LAB", "size")).reset_index()


def ratio_insercion(m, control_externo=0):
    """(total de muestras, DataFrame N/RI por tipo, total de controles)."""
    total = len(m)
    cnt = m.TIPO.value_counts()
    r = {k: int(cnt.get(k, 0)) for k in dp.TIPOS_BLANCO + dp.TIPOS_DUP}
    r["Estándar"] = int(sum(cnt.get(k, 0) for k in dp.TIPOS_STD))
    r["Control Externo"] = control_externo
    df = pd.DataFrame({"N": r})
    df["RI"] = df.N / total * 100 if total else np.nan
    return total, df, int(df.N.sum())


def tabla_ratio(m, control_externo=0):
    total, ri, suma = ratio_insercion(m, control_externo)
    ri = ri.reset_index().rename(columns={"index": "Tipo de control", "N": "N° muestras",
                                          "RI": "RI (%)"})
    ri.loc[len(ri)] = ["Total controles", suma, suma / total * 100 if total else np.nan]
    return ri


def tabla_ld_lpd(p):
    return pd.DataFrame({"Elemento": dp.ELEM, "LD": [p["LD"][e] for e in dp.ELEM],
                         "LPD": [p["LPD"][e] for e in dp.ELEM]})


def todas_las_tablas(m, p):
    """T1..T6 del informe para un conjunto de muestras (original o con cambios)."""
    return {"T1_Batches": tabla_batches(m),
            "T2_RatioInsercion": tabla_ratio(m, p["control_externo"]),
            "T3_Precision": precision(m, p), "T4_Exactitud": exactitud(m, p),
            "T5_Contaminacion": contaminacion(m, p), "T6_LD_LPD": tabla_ld_lpd(p)}


# ------------------------------------------------------------------------ LPD
def error_relativo_pares(m, p, tipo=dp.T_DP):
    """Apoyo para el LPD: error relativo por par (duplicados de pulpa por defecto).

    ER (%) = |orig - dup| / promedio x 100, graficado contra el promedio del par.
    """
    filas = []
    for e in dp.ELEM:
        d = pares_duplicados(m, tipo, e, p)
        if d.empty:
            continue
        prom = (d.orig + d.dup) / 2
        er = (d.orig - d.dup).abs() / prom.replace(0, np.nan) * 100
        filas.append(pd.DataFrame({"elem": e, "COD_LAB": d.COD_LAB, "orig": d.orig, "dup": d.dup,
                                   "promedio": prom, "ER": er}))
    return pd.concat(filas, ignore_index=True) if filas else pd.DataFrame(
        columns=["elem", "COD_LAB", "orig", "dup", "promedio", "ER"])


# ----------------------------------------------------------------- conjunto
class Resultado:
    """Datos unidos y calculos del proyecto: version original y con cambios."""

    def __init__(self, batch, leyes, bitacora, p):
        self.p = dp.normalizar(p)
        self.bitacora = bitacora if bitacora is not None else bitacora_vacia()
        self.m_original = unir(batch, leyes, self.p)
        self.avisos = []
        if self.m_original.COD_LAB.duplicated().any():
            self.avisos.append(f"{int(self.m_original.COD_LAB.duplicated().sum())} codigos de "
                               "laboratorio repetidos en el batch; se usa el primero.")
        sin_ley = int(self.m_original[dp.ELEM[0]].isna().sum())
        if sin_ley:
            self.avisos.append(f"{sin_ley} muestras del batch no tienen resultado de laboratorio.")
        raros = self.m_original.loc[self.m_original.TIPO == "MUESTRA", "QC"].dropna().unique()
        if len(raros):
            self.avisos.append("Tipos de muestra del batch sin equivalencia en Parametros (se "
                               "tratan como muestra): " + ", ".join(map(str, raros[:6])))
        self.problemas_bitacora = validar_bitacora(self.m_original, self.bitacora, self.p)
        self.m_ajustada = aplicar_bitacora(self.m_original, self.bitacora)
        self._cache = {}

    def datos(self, con_cambios=True):
        return self.m_ajustada if con_cambios else self.m_original

    def tablas(self, con_cambios=True):
        clave = ("tablas", con_cambios)
        if clave not in self._cache:
            self._cache[clave] = todas_las_tablas(self.datos(con_cambios), self.p)
        return self._cache[clave]

    def duplicados(self, tipo, e, con_cambios=True):
        return pares_duplicados(self.datos(con_cambios), tipo, e, self.p)

    def blancos(self, tipo, e, con_cambios=True):
        return detalle_blancos(self.datos(con_cambios), tipo, e, self.p)

    def estandar(self, tipo, e, con_cambios=True):
        return detalle_estandar(self.datos(con_cambios), tipo, e, self.p)

    def conteo_tipos(self):
        return self.m_original.TIPO.value_counts()
