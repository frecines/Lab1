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


# ===================================================================== matriz de tramos + resultados del laboratorio
COLUMNAS_MATRIZ = {"HOLE_NUMBER": ("hole_number", "holeid", "hole", "sondaje", "ddh"),
                   "SAMPLE_NUMBER": ("sample_number", "codigo muestra", "codigo", "muestra", "sample"),
                   "alter": ("alteracion_ensy", "alteracion", "alter", "alteration"),
                   "lito": ("rock_type_code", "litologia", "lito", "rock_type", "litho"),
                   "depth_from": ("depth_from", "desde", "from"), "depth_to": ("depth_to", "hasta", "to"),
                   "peso_campo": ("peso_campo", "peso campo", "peso")}
PATRON_MUESTRA = r"S[A-Z]+\d+-\d+"


def _norm_col(c):
    import unicodedata
    t = unicodedata.normalize("NFKD", str(c).strip().lower())
    return "".join(ch for ch in t if not unicodedata.combining(ch))


def leer_matriz(origen):
    """Matriz de muestras de densidad: una fila por muestra con sondaje, tramo, litologia y alteracion.
    origen: ruta del Excel (primera hoja) o DataFrame ya leido (desde la base de datos)."""
    df = origen.copy() if isinstance(origen, pd.DataFrame) else pd.read_excel(origen, sheet_name=0, engine=dl._motor())
    mapa = {_norm_col(c): c for c in df.columns}
    out = {}
    for destino, alias in COLUMNAS_MATRIZ.items():
        col = next((mapa[a] for a in alias if a in mapa), None)
        if col is not None:
            out[destino] = df[col]
    faltan = [c for c in ("HOLE_NUMBER", "SAMPLE_NUMBER", "alter") if c not in out]
    if faltan:
        raise ValueError("La matriz de densidad debe tener las columnas HOLE_NUMBER, SAMPLE_NUMBER y la alteración "
                         f"(alteracion_ensy); faltan: {', '.join(faltan)}.")
    m = pd.DataFrame(out)
    m["SAMPLE_NUMBER"] = m.SAMPLE_NUMBER.astype(str).str.strip()
    m = m[m.SAMPLE_NUMBER.str.fullmatch(PATRON_MUESTRA)].copy()
    m["HOLE_NUMBER"] = m.HOLE_NUMBER.astype(str).str.strip()
    m["alter"] = pd.to_numeric(m["alter"], errors="coerce")
    if "lito" in m:
        m["lito"] = pd.to_numeric(m["lito"], errors="coerce")
    return m.drop_duplicates("SAMPLE_NUMBER", keep="last").reset_index(drop=True)


def _leer_texto(ruta):
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            with open(ruta, encoding=cod) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    raise ValueError("No se pudo leer el archivo de texto.")


def leer_pelim(ruta):
    """Entrega de densidad del laboratorio (CSV tipo PELIM...): (meta, DataFrame COD_LAB, ARCHIVO, WGHT, SpG, Agua).
    Solo se toman las filas de muestras (SMR25001-01...); REP y STD del laboratorio no se usan."""
    import csv
    import io
    import os
    filas = list(csv.reader(io.StringIO(_leer_texto(ruta))))
    meta, cab = {}, None
    for i, f in enumerate(filas):
        if f and f[0].strip().upper() == "SAMPLE":
            cab = i
            break
        if f and f[0].strip():
            meta[f[0].strip().rstrip(":").strip()] = f[1].strip() if len(f) > 1 else ""
    if cab is None:
        raise ValueError("No se encontró la fila «SAMPLE» en el archivo de densidad del laboratorio.")
    nombres = [c.strip() for c in filas[cab]]
    col = {_norm_col(n): j for j, n in enumerate(nombres) if n}
    j_sg = next((col[k] for k in ("spg", "sg", "spg03") if k in col), None)
    if j_sg is None:
        raise ValueError("El archivo no tiene la columna SpG (peso específico).")
    j_w = next((col[k] for k in ("wght", "peso") if k in col), None)
    j_a = next((col[k] for k in col if k.startswith("density of water")), None)

    def num(f, j):
        if j is None or j >= len(f):
            return np.nan
        try:
            return float(f[j].strip().replace(",", "."))
        except ValueError:
            return np.nan
    reg = [(f[0].strip(), num(f, j_w), num(f, j_sg), num(f, j_a)) for f in filas[cab + 1:]
           if f and pd.Series([f[0].strip()]).str.fullmatch(PATRON_MUESTRA).iloc[0]]
    df = pd.DataFrame(reg, columns=["COD_LAB", "WGHT|WGHT", "SpG|SPG03", "Agua|SPG03"])
    df.insert(1, "ARCHIVO", os.path.basename(ruta))
    return meta, df


def unir_matriz(matriz, entregas):
    """Une la matriz con los resultados (entregas: [(nombre, meta, DataFrame ancho)] como las guarda la base de datos).
    Devuelve (usadas, sin_resultado, sin_matriz): `usadas` con alter, lito, sg y las columnas del informe."""
    partes = []
    for nombre, meta, ancho in entregas:
        sg = pd.to_numeric(ancho.get("SpG|SPG03", ancho.get("SpG")), errors="coerce") if len(ancho) else pd.Series(dtype=float)
        p = pd.DataFrame({"SAMPLE_NUMBER": ancho["COD_LAB"].astype(str), "SpG": sg,
                          "WGHT": pd.to_numeric(ancho.get("WGHT|WGHT"), errors="coerce") if "WGHT|WGHT" in ancho else np.nan,
                          "LabjobNo": meta.get("LabjobNo", nombre), "FIN_LAB": pd.to_datetime(meta.get("DATE FINALIZED"), dayfirst=True, errors="coerce"),
                          "ARCHIVO": nombre})
        partes.append(p)
    res = pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=["SAMPLE_NUMBER", "SpG", "WGHT", "LabjobNo", "FIN_LAB", "ARCHIVO"])
    res = res.dropna(subset=["SpG"]).drop_duplicates("SAMPLE_NUMBER", keep="last")        # si se repite, vale la ultima entrega
    u = matriz.merge(res, on="SAMPLE_NUMBER", how="inner")
    u = u[u.alter.notna()].copy()
    u["alter"] = u.alter.astype(int)
    u["sg"] = u.SpG.astype(float)
    u["ALTER"] = u["alter"]
    if "lito" in u:
        u["LITO"] = u["lito"]
    sin_resultado = matriz[~matriz.SAMPLE_NUMBER.isin(res.SAMPLE_NUMBER)]
    sin_matriz = res[~res.SAMPLE_NUMBER.isin(matriz.SAMPLE_NUMBER)]
    return u.reset_index(drop=True), sin_resultado.reset_index(drop=True), sin_matriz.reset_index(drop=True)


def estado_iteraciones(df, grupo="alter", col="sg"):
    """df + columnas SG_iter1, SG_iter2 (vacias si la muestra se excluyo) y Estado: Valido / Excluido iter 1 / Excluido iter 2."""
    out = df.copy()
    out["SG_iter1"] = out[col].astype(float)
    out["SG_iter2"] = out[col].astype(float)
    out["Estado"] = "Válido"
    for g, s in out.groupby(grupo):
        vivos = s.index
        for it in (1, 2):
            v = out.loc[vivos, col].astype(float)
            if len(v) < 2:
                break
            mu, sd = v.mean(), v.std(ddof=1)
            fuera = v[(v < mu - 3 * sd) | (v > mu + 3 * sd)].index
            out.loc[fuera, "Estado"] = f"Excluido iter {it}"
            out.loc[fuera, "SG_iter2" if it == 2 else "SG_iter1"] = np.nan
            if it == 1:
                out.loc[fuera, "SG_iter2"] = np.nan
            vivos = vivos.difference(fuera)
    return out


def resumen_estadistico(df, grupo="alter", col="sg"):
    """Tabla del Excel de referencia: por grupo, N total y, para SG original / 1.a / 2.a iteracion, N, excluidas, media, SD, ±2SD y ±3SD."""
    filas = []
    for g, s in df.groupby(grupo):
        et = _etapas(s[col].astype(float).to_numpy())
        n0 = et[0][0]
        fila = {"Grupo": g, "N Total": n0}
        for k, nom in enumerate(("SG Original", "SG 1ra Iteración", "SG 2da Iteración")):
            n, mu, sd = et[k]
            sd0 = 0.0 if pd.isna(sd) else sd
            fila.update({f"{nom}|N": n, f"{nom}|Excluidas": n0 - n, f"{nom}|Media": mu, f"{nom}|SD": sd0,
                         f"{nom}|-2SD": mu - 2 * sd0, f"{nom}|+2SD": mu + 2 * sd0, f"{nom}|-3SD": mu - 3 * sd0, f"{nom}|+3SD": mu + 3 * sd0})
        filas.append(fila)
    return pd.DataFrame(filas)


def exportar_excel_referencia(ruta, df, grupo="alter", col="sg", nombres=None, nombre_grupo="Alteración", extra_hojas=None):
    """Excel con el formato de Densidad_D1_SG_alter.xlsx: «Resumen Estadístico» (cabecera de dos filas) y «Datos Detalle»."""
    nombres = nombres or {}
    res = resumen_estadistico(df, grupo, col)
    det = estado_iteraciones(df, grupo, col)
    cols_det = ["HOLE_NUMBER", "SAMPLE_NUMBER", "lito", "alter"] if grupo == "alter" else ["HOLE_NUMBER", "SAMPLE_NUMBER", "alter", "lito"]
    detalle = pd.DataFrame({nombre_grupo: det[grupo].values, "HoleID": det.HOLE_NUMBER.values, "Código Muestra": det.SAMPLE_NUMBER.values,
                            "Litología": det.get("lito", pd.Series([np.nan] * len(det))).values, "Alteración": det["alter"].values,
                            "SG Original": det[col].values, "SG Iter 1": det.SG_iter1.values, "SG Iter 2": det.SG_iter2.values, "Estado": det.Estado.values})
    detalle = detalle.sort_values([nombre_grupo, "HoleID", "Código Muestra"]).reset_index(drop=True)
    with pd.ExcelWriter(ruta, engine="xlsxwriter") as w:
        wb = w.book
        neg = wb.add_format({"bold": True, "bg_color": "#E5E7EB", "border": 1, "align": "center", "valign": "vcenter"})
        num = wb.add_format({"num_format": "0.0000", "border": 1})
        ent = wb.add_format({"border": 1})
        ws = wb.add_worksheet("Resumen Estadístico")
        w.sheets["Resumen Estadístico"] = ws
        sub = ["N", "Excluidas", "Media", "SD", "-2SD", "+2SD", "-3SD", "+3SD"]
        ws.merge_range(0, 0, 1, 0, nombre_grupo, neg)
        ws.merge_range(0, 1, 1, 1, "Descripción", neg)
        ws.merge_range(0, 2, 1, 2, "N Total", neg)
        for k, nom in enumerate(("SG Original", "SG 1ra Iteración", "SG 2da Iteración")):
            ws.merge_range(0, 3 + 8 * k, 0, 10 + 8 * k, nom, neg)
            for j, sc in enumerate(sub):
                ws.write(1, 3 + 8 * k + j, sc, neg)
        for i, r in res.iterrows():
            ws.write(2 + i, 0, int(r["Grupo"]), ent)
            ws.write(2 + i, 1, nombres.get(r["Grupo"], ""), ent)
            ws.write(2 + i, 2, int(r["N Total"]), ent)
            for k, nom in enumerate(("SG Original", "SG 1ra Iteración", "SG 2da Iteración")):
                for j, sc in enumerate(sub):
                    v = r[f"{nom}|{sc}"]
                    ws.write(2 + i, 3 + 8 * k + j, int(v) if sc in ("N", "Excluidas") else (None if pd.isna(v) else float(v)), ent if sc in ("N", "Excluidas") else num)
        ws.set_column(0, 0, 12); ws.set_column(1, 1, 30); ws.set_column(2, 26, 11)
        ws.freeze_panes(2, 2)
        detalle.to_excel(w, sheet_name="Datos Detalle", index=False)
        wd = w.sheets["Datos Detalle"]
        for j, c in enumerate(detalle.columns):
            wd.write(0, j, c, neg)
        wd.set_column(0, 0, 12); wd.set_column(1, 2, 16); wd.set_column(3, 8, 13)
        for nom, d_ in (extra_hojas or {}).items():
            d_.to_excel(w, sheet_name=nom[:31], index=False)
    return ruta
