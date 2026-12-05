# -*- coding: utf-8 -*-
"""
Consultas hechas: listas listas para usar sobre los resultados del proyecto (blancos fallidos,
duplicados con error, estandares fuera de limite, resumen por batch...). Respetan la bitacora
(con o sin cambios), los batches elegidos y el elemento.

@author: Felix Recines Trinidad
"""
import numpy as np
import pandas as pd

import dd_calc as dc
import dd_params as dp


def _elems(elemento):
    return dp.ELEM if elemento in (None, "", "Todos") else [elemento]


def _vacia(cols):
    return pd.DataFrame(columns=cols)


def blancos_fallidos(m, p, elemento):
    cols = ["Control", "Elemento", "Batch", "Sondaje", "Código lab", "Valor", "Límite", "Veces el límite"]
    filas = []
    for t in dp.TIPOS_BLANCO:
        for e in _elems(elemento):
            d = dc.detalle_blancos(m, t, e, p)
            for r in d[d.error].itertuples():
                filas.append([dp.CORTO[t], e, r.BATCH, r.HOLE_NUMBER, r.COD_LAB, r.valor, r.limite, r.valor / r.limite if r.limite else np.nan])
    return pd.DataFrame(filas, columns=cols).sort_values(["Veces el límite"], ascending=False) if filas else _vacia(cols)


def _pares(m, p, elemento):
    partes = []
    for t in dp.TIPOS_DUP:
        for e in _elems(elemento):
            d = dc.pares_duplicados(m, t, e, p)
            if len(d):
                d = d.assign(Control=dp.CORTO[t], Elemento=e)
                d["ER"] = (d.y - d.x) / ((d.x + d.y) / 2).replace(0, np.nan) * 100
                partes.append(d)
    return pd.concat(partes, ignore_index=True) if partes else None


_COLS_DUP = ["Control", "Elemento", "Batch", "Sondaje", "Código lab", "Padre", "Original", "Duplicado", "Error relativo (%)"]


def _fmt_dup(d):
    return pd.DataFrame({"Control": d.Control, "Elemento": d.Elemento, "Batch": d.BATCH, "Sondaje": d.HOLE_NUMBER,
                         "Código lab": d.COD_LAB, "Padre": d.PARENT, "Original": d.orig, "Duplicado": d.dup,
                         "Error relativo (%)": d.ER.abs()})


def duplicados_con_error(m, p, elemento):
    d = _pares(m, p, elemento)
    if d is None or not d.error.any():
        return _vacia(_COLS_DUP)
    return _fmt_dup(d[d.error]).sort_values("Error relativo (%)", ascending=False)


def duplicados_mayor_error(m, p, elemento):
    d = _pares(m, p, elemento)
    if d is None:
        return _vacia(_COLS_DUP)
    d = d[(d.x + d.y) > 0]
    return _fmt_dup(d).sort_values("Error relativo (%)", ascending=False).head(30)


def estandares_fuera(m, p, elemento):
    cols = ["Estándar", "Elemento", "Batch", "Sondaje", "Código lab", "Valor", "Media", "z (SD)", "Estado"]
    filas = []
    for t in dp.TIPOS_STD:
        for e in _elems(elemento):
            d = dc.detalle_estandar(m, t, e, p)
            for r in d[d.a | d.b | d.c].itertuples():
                z = (r.valor - r.media) / r.sd if r.sd else np.nan
                filas.append([dp.NOMBRE_STD[t], e, r.BATCH, r.HOLE_NUMBER, r.COD_LAB, r.valor, r.media, z,
                              "Fuera de ±3SD" if r.b else "Sospechoso (±2SD o racha)"])
    return pd.DataFrame(filas, columns=cols).sort_values("z (SD)", key=lambda s: -s.abs()) if filas else _vacia(cols)


def resumen_por_batch(m, p, elemento):
    d = m.groupby(["BATCH", "TIPO"]).size().unstack(fill_value=0)
    d.insert(0, "Total", d.sum(axis=1))
    d = d.rename_axis(None, axis=1).reset_index().rename(columns={"BATCH": "Batch"})
    d = d.rename(columns={"ASSAY": "Ordinarias", **{t: dp.CORTO.get(t, t) for t in dp.TIPOS_BLANCO + dp.TIPOS_DUP + dp.TIPOS_STD}})
    ctrl = [c for c in d.columns if c not in ("Batch", "Total", "Ordinarias")]
    d["Controles"] = d[ctrl].sum(axis=1)
    d["Ratio de inserción (%)"] = d.Controles / d.Total * 100
    return d


def error_por_batch(m, p, elemento):
    """Tasa de error (%) de cada control por batch para un elemento (si es 'Todos', Cu)."""
    e = "Cu" if elemento in (None, "", "Todos") else elemento
    filas = {}
    for t in dp.TIPOS_DUP:
        d = dc.pares_duplicados(m, t, e, p)
        for b, g in d.groupby("BATCH"):
            filas.setdefault(b, {})[dp.CORTO[t]] = g.error.mean() * 100
    for t in dp.TIPOS_BLANCO:
        d = dc.detalle_blancos(m, t, e, p)
        for b, g in d.groupby("BATCH"):
            filas.setdefault(b, {})[dp.CORTO[t]] = g.error.mean() * 100
    for t in dp.TIPOS_STD:
        d = dc.detalle_estandar(m, t, e, p)
        for b, g in d.groupby("BATCH"):
            filas.setdefault(b, {})[dp.CORTO[t] + " (fuera ±3SD)"] = g.b.mean() * 100
    df = pd.DataFrame(filas).T.sort_index().rename_axis("Batch").reset_index()
    return df.assign(**{"Peor tasa (%)": df.drop(columns="Batch").max(axis=1)}).sort_values("Peor tasa (%)", ascending=False)


def controles_por_sondaje(m, p, elemento):
    d = m.groupby(["HOLE_NUMBER", "TIPO"]).size().unstack(fill_value=0)
    d.insert(0, "Total", d.sum(axis=1))
    return d.rename_axis(None, axis=1).reset_index().rename(columns={"HOLE_NUMBER": "Sondaje", "ASSAY": "Ordinarias"})


def leyes_mas_altas(m, p, elemento):
    e = "Cu" if elemento in (None, "", "Todos") else elemento
    d = m[(m.TIPO == dp.T_ASSAY) & m[e].notna()].nlargest(30, e)
    return pd.DataFrame({"Elemento": e, "Batch": d.BATCH, "Sondaje": d.HOLE_NUMBER, "Desde": d.DEPTH_FROM, "Hasta": d.DEPTH_TO,
                         "Código lab": d.COD_LAB, f"Ley ({dp.UNIDAD[e]})": d[e]})


# clave -> (titulo, descripcion, usa elemento, funcion)
CONSULTAS = {
    "blancos_fallidos": ("Blancos fallidos", "Blancos fino y grueso cuya ley supera el límite seguro (factor × LPD), de mayor a menor.", True, blancos_fallidos),
    "duplicados_error": ("Duplicados con error", "Pares de duplicados de campo, grueso y pulpa fuera de la hipérbola, con su error relativo.", True, duplicados_con_error),
    "duplicados_mayor": ("Los 30 duplicados con mayor error relativo", "Aunque estén dentro del límite: sirve para revisar los casos más dispares.", True, duplicados_mayor_error),
    "estandares_fuera": ("Estándares fuera de límite", "Estándares fuera de ±3SD o sospechosos (±2SD y rachas), con su desviación en SD.", True, estandares_fuera),
    "resumen_batch": ("Resumen por batch", "Muestras ordinarias y de control de cada batch, controles totales y ratio de inserción.", False, resumen_por_batch),
    "error_batch": ("Tasa de error por batch", "Tasa de error de cada control en cada batch (elemento elegido; Cu si es «Todos»), de peor a mejor.", True, error_por_batch),
    "controles_sondaje": ("Controles por sondaje", "Cuántas muestras de cada tipo hay por sondaje.", False, controles_por_sondaje),
    "leyes_altas": ("Las 30 leyes más altas", "Muestras ordinarias con mayor ley del elemento (Cu si es «Todos»).", True, leyes_mas_altas),
}


def ejecutar(clave, m, p, elemento="Todos"):
    if clave not in CONSULTAS:
        raise ValueError(f"Consulta desconocida: {clave}")
    return CONSULTAS[clave][3](m, p, elemento).reset_index(drop=True)
