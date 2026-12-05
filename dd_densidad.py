# -*- coding: utf-8 -*-
"""
Densidad (SG) por alteracion o litologia, con depuracion iterativa.

Fuente: BD_KPDI_MUESTRAS_DENSIDAD.xlsx, hoja DENS (muestras de campo y SpG) y hoja
RESULTADOS DENS (fechas de finalizacion del laboratorio por labjob).

Regla que reproduce las 322 muestras del informe de setiembre 2026:
PROJECT = <proyecto>, SpG y ALTER no vacios y labjob finalizado hasta la fecha de
corte. Depuracion: pasada 0 = todos; pasadas 1 y 2 descartan lo que quedo fuera de
media +-3SD (SD n-1) de la pasada anterior. El informe usa la media de la 2.a.

@author: frecines
"""
import numpy as np
import pandas as pd

import dd_leyes as dl


def _leer_excel(ruta, hoja, **kw):
    return pd.read_excel(ruta, sheet_name=hoja, engine=dl._motor(), **kw)


def hojas(ruta):
    return pd.ExcelFile(ruta, engine=dl._motor()).sheet_names


def leer_densidad(ruta, proyecto, corte):
    """Devuelve (usadas, base, excluidas).

    usadas: muestras con SpG y alteracion, de labjobs finalizados hasta `corte`.
    base: todas las del proyecto con SpG y alteracion. excluidas: las posteriores al corte.
    """
    if isinstance(ruta, tuple):                 # (hoja DENS, hoja RESULTADOS DENS o None) ya leidas (desde la base de datos)
        d, r_hoja = ruta[0].copy(), ruta[1]
    else:
        d, r_hoja = _leer_excel(ruta, "DENS"), None
        if "RESULTADOS DENS" in hojas(ruta):
            r_hoja = _leer_excel(ruta, "RESULTADOS DENS")
    d.columns = [str(c).strip() for c in d.columns]
    faltan = [c for c in ("PROJECT", "SAMPLE_NUMBER", "SpG", "ALTER", "LabjobNo") if c not in d]
    if faltan:
        raise ValueError(f"La hoja DENS no tiene las columnas {faltan}.")
    d = d[d.SAMPLE_NUMBER.astype(str).str.fullmatch(r"S[A-Z]+\d+-\d+")].copy()
    fin = pd.Series(dtype="datetime64[ns]")
    if r_hoja is not None:
        r = r_hoja.copy()
        r.columns = [str(c).strip() for c in r.columns]
        if "DATE FINALIZED" in r and "LabjobNo" in r:
            fin = r.groupby("LabjobNo")["DATE FINALIZED"].first().map(pd.to_datetime)
    d["FIN_LAB"] = d.LabjobNo.map(fin) if len(fin) else pd.NaT
    base = d[(d.PROJECT == proyecto) & d.SpG.notna() & d.ALTER.notna()].copy()
    limite = pd.Timestamp(corte)
    usadas = base[base.FIN_LAB <= limite].copy()
    excluidas = base[base.FIN_LAB > limite]
    usadas["alter"] = usadas.ALTER.astype(int)
    usadas["sg"] = usadas.SpG.astype(float)
    if "LITO" in usadas:
        usadas["lito"] = pd.to_numeric(usadas.LITO, errors="coerce")
    return usadas, base, excluidas


def leer_leyenda(ruta, hoja, n=0):
    """La n-esima tabla 'Codigo / Descripcion / Abreviatura' de una hoja."""
    h = _leer_excel(ruta, hoja, header=None)
    pos = [(i, j) for i in range(h.shape[0]) for j in range(h.shape[1])
           if str(h.iat[i, j]).strip() == "Código"]
    if not pos:
        raise ValueError(f"No se encontro una tabla 'Código' en la hoja {hoja}.")
    i, j = pos[min(n, len(pos) - 1)]
    filas = []
    for k in range(i + 1, h.shape[0]):
        if pd.isna(h.iat[k, j]):
            break
        filas.append((int(h.iat[k, j]), str(h.iat[k, j + 1]).strip(), str(h.iat[k, j + 2]).strip()))
    return pd.DataFrame(filas, columns=["codigo", "descripcion", "abrev"])


def densidad_iterativa(df, grupo="alter", col="sg"):
    """Tabla del informe: N, retiradas, media/SD final (2.a pasada), media original y de la 1.a."""
    filas = []
    for g, s in df.groupby(grupo):
        etapas = _etapas(s[col].astype(float).to_numpy())
        n0 = etapas[0][0]
        filas.append((g, n0, n0 - etapas[2][0], etapas[2][1], etapas[2][2], etapas[0][1], etapas[1][1]))
    return pd.DataFrame(filas, columns=["grupo", "N", "retiradas", "media_final", "SD_final",
                                        "media_orig", "media_it1"])


def _etapas(valores):
    """[(n, media, sd)] de las pasadas 0, 1 y 2 de depuracion a +-3SD."""
    cur, etapas = valores, []
    for _ in range(3):
        mu = cur.mean() if len(cur) else np.nan
        sd = cur.std(ddof=1) if len(cur) > 1 else np.nan
        etapas.append((len(cur), mu, sd))
        if len(cur) > 1:
            cur = cur[(cur >= mu - 3 * sd) & (cur <= mu + 3 * sd)]
    return etapas


def resumen_por_iteracion(df, grupo="alter", col="sg", iteracion=2):
    """Tabla N total / N usado / descartados / media / SD / +-2SD / +-3SD (iteracion 0, 1 o 2)."""
    filas = []
    for g, s in df.groupby(grupo):
        etapas = _etapas(s[col].astype(float).to_numpy())
        n0 = etapas[0][0]
        n, mu, sd = etapas[iteracion]
        filas.append((g, n0, n, n0 - n, mu, sd, mu - 2 * sd, mu + 2 * sd, mu - 3 * sd, mu + 3 * sd))
    return pd.DataFrame(filas, columns=["grupo", "N total", "N usado", "Descartados", "Media",
                                        "SD", "-2SD", "+2SD", "-3SD", "+3SD"])


def marcar_descartes(df, grupo="alter", col="sg", iteracion=2):
    """Copia de df con la columna `descartada` (True si se elimina hasta esa iteracion)."""
    df = df.copy()
    df["descartada"] = False
    for g, s in df.groupby(grupo):
        vivos = s.index
        for _ in range(iteracion):
            v = df.loc[vivos, col].astype(float)
            if len(v) < 2:
                break
            mu, sd = v.mean(), v.std(ddof=1)
            vivos = v[(v >= mu - 3 * sd) & (v <= mu + 3 * sd)].index
        df.loc[s.index.difference(vivos), "descartada"] = True
    return df
