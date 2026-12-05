# -*- coding: utf-8 -*-
"""
Consultas hechas de Operacion mina: listas listas para usar sobre los resultados procesados
(blancos fallidos, duplicados con error, estandares fuera de limite, error por mes...).

@author: Felix Recines Trinidad
"""
import numpy as np
import pandas as pd

import qaqc_config as cfg


def _elems(elemento):
    return cfg.ELEMENTOS if elemento in (None, "", "Todos") else [e for e in cfg.ELEMENTOS if cfg.ETIQUETA[e] == elemento or e == elemento]


def _una(elemento):
    e = _elems(elemento)
    return e[0] if elemento not in (None, "", "Todos") and e else cfg.ELEMENTOS[0]


def blancos_fallidos(res, bd, elemento):
    cols = ["Control", "Elemento", "SAMPLE_ID", "Mes", "Valor", "Máx. aceptado", "Veces el máximo"]
    filas = []
    for clave, conf in cfg.BLANCOS.items():
        df = res.blancos[clave]
        for e in _elems(elemento):
            d = df[df[f"{e}_ERR"] == 1]
            for r in d.itertuples():
                v, mav = getattr(r, e), getattr(r, f"{e}_MAV")
                filas.append([conf["nombre"], cfg.ETIQUETA[e], r.SAMPLE_ID, r.MES, v, mav, v / mav if mav else np.nan])
    out = pd.DataFrame(filas, columns=cols)
    return out.sort_values("Veces el máximo", ascending=False) if len(out) else out


_COLS_DUP = ["Control", "Elemento", "SAMPLE_ID original", "Original", "Duplicado", "Error relativo (%)", "Límite hiperbólico"]


def _pares(res, elemento):
    filas = []
    for clave, conf in cfg.DUPLICADOS.items():
        df = res.duplicados[clave]
        for e in _elems(elemento):
            d = df.dropna(subset=[f"{e}_ERR"])
            for r in d.itertuples():
                o, du = getattr(r, f"{e}_O"), getattr(r, f"{e}_D")
                filas.append([conf["nombre"], cfg.ETIQUETA[e], r.SAMPLE_ORIG, o, du, abs(getattr(r, f"{e}_RD")),
                              getattr(r, f"{e}_LIM"), getattr(r, f"{e}_ERR") == 1, getattr(r, f"{e}_MAX")])
    return pd.DataFrame(filas, columns=_COLS_DUP + ["_err", "_max"])


def duplicados_con_error(res, bd, elemento):
    d = _pares(res, elemento)
    d = d[d._err] if len(d) else d
    return d.drop(columns=["_err", "_max"]).sort_values("Error relativo (%)", ascending=False)


def duplicados_mayor_error(res, bd, elemento):
    d = _pares(res, elemento)
    return d.drop(columns=["_err", "_max"]).sort_values("Error relativo (%)", ascending=False).head(30)


def estandares_fuera(res, bd, elemento):
    cols = ["Estándar", "Elemento", "SAMPLE_ID", "Valor", "Media histórica", "z (DE)", "Estado"]
    filas = []
    for clave, conf in res.conf_std.items():
        df = res.estandares[clave]
        for e in cfg.ELEMENTOS_STD:
            if elemento not in (None, "", "Todos") and cfg.ETIQUETA[e] != elemento and e != elemento:
                continue
            mh, de = conf["MH"].get(e), conf["DE"].get(e)
            if mh is None or not de or e not in df:
                continue
            for r in df.dropna(subset=[e]).itertuples():
                v = getattr(r, e)
                z = (v - mh) / de
                if abs(z) > 2:
                    filas.append([conf["codigo"], cfg.ETIQUETA[e], r.SAMPLE_ID, v, mh, z, "Fuera de ±3DE" if abs(z) > 3 else "Sospechoso (±2DE)"])
    out = pd.DataFrame(filas, columns=cols)
    return out.sort_values("z (DE)", key=lambda s: -s.abs()) if len(out) else out


def conteo_controles(res, bd, elemento):
    c = res.conteo_controles().rename_axis("Control").reset_index(name="Muestras")
    total = len(res.bd_total)
    c["% del total"] = c["Muestras"] / total * 100 if total else np.nan
    return c


def error_por_mes(res, bd, elemento):
    """Tasa de error (%) de cada blanco y duplicado por mes (elemento elegido; el primero si es «Todos»)."""
    e = _una(elemento)
    filas = {}
    for clave, conf in cfg.BLANCOS.items():
        df = res.blancos[clave]
        for mes, g in df.groupby("MES", sort=False):
            filas.setdefault(mes, {})[conf["nombre"]] = g[f"{e}_ERR"].mean() * 100
    for clave, conf in cfg.DUPLICADOS.items():
        df = res.duplicados[clave]
        if "MES" in df:
            for mes, g in df.groupby("MES", sort=False):
                filas.setdefault(mes, {})[conf["nombre"]] = g[f"{e}_ERR"].mean() * 100
    if not filas:
        return pd.DataFrame(columns=["Mes"])
    return pd.DataFrame(filas).T.rename_axis("Mes").reset_index()


def leyes_altas(res, bd, elemento):
    e = _una(elemento)
    col = cfg.COLUMNA_BD[e]
    d = bd[bd["CONTROLES"].isna() & bd[col].notna()].nlargest(30, col) if "CONTROLES" in bd else bd.nlargest(30, col)
    return pd.DataFrame({"Elemento": cfg.ETIQUETA[e], "SAMPLE_ID": d["SAMPLE_ID"], f"Ley ({cfg.ANALITO[e]})": d[col]})


# clave -> (titulo, descripcion, usa elemento, funcion)
CONSULTAS = {
    "blancos_fallidos": ("Blancos fallidos", "Blancos fino y grueso que superan el máximo aceptado (factor × límite), de mayor a menor.", True, blancos_fallidos),
    "duplicados_error": ("Duplicados con error", "Pares de duplicados fuera de la hipérbola, con su error relativo.", True, duplicados_con_error),
    "duplicados_mayor": ("Los 30 duplicados con mayor error relativo", "Aunque estén dentro del límite: sirve para revisar los casos más dispares.", True, duplicados_mayor_error),
    "estandares_fuera": ("Estándares fuera de límite", "Estándares fuera de ±3DE o sospechosos (±2DE), con su desviación z.", True, estandares_fuera),
    "conteo_controles": ("Conteo de controles", "Cuántas muestras de cada control hay en el rango procesado.", False, conteo_controles),
    "error_mes": ("Tasa de error por mes", "Tasa de error de cada control por mes (elemento elegido; el primero si es «Todos»).", True, error_por_mes),
    "leyes_altas": ("Las 30 leyes más altas", "Muestras con mayor ley del elemento (el primero si es «Todos»).", True, leyes_altas),
}


def ejecutar(clave, res, bd, elemento="Todos"):
    if clave not in CONSULTAS:
        raise ValueError(f"Consulta desconocida: {clave}")
    return CONSULTAS[clave][3](res, bd, elemento).reset_index(drop=True)
