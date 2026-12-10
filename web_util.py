# -*- coding: utf-8 -*-
"""
Utilidades del backend web: DataFrames -> JSON, figuras de matplotlib -> PNG con los
puntos para los tooltips, limpieza de tipos numpy y apertura de rutas.

@author: frecines
"""
import base64
import io
import os
import subprocess
import sys

import numpy as np
import pandas as pd

import estilo_graficos as eg

# valor de la celda -> clase CSS (semaforo de clasificaciones)
CLASES = {"excelente": "ok", "aceptable": "ok", "consistente": "ok", "certificado": "ok",
          "cuestionable": "warn", "marginal": "warn", "provisional": "warn",
          "inaceptable": "bad", "pobre": "bad", "inconsistente": "bad",
          "referencial": "info", "no certificado": "mute", "sin datos": "mute"}


def limpiar(obj):
    """Convierte tipos numpy/pandas a tipos JSON (NaN -> None)."""
    if isinstance(obj, dict):
        return {str(k): limpiar(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [limpiar(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (float, np.floating)):
        return None if not np.isfinite(obj) else float(obj)
    if isinstance(obj, pd.Timestamp):
        return obj.strftime("%Y-%m-%d")
    if obj is pd.NaT or obj is pd.NA:
        return None
    if isinstance(obj, pd.DataFrame):
        return a_tabla(obj)
    return obj


def _texto(valor, decimales):
    if valor is None or (not isinstance(valor, str) and pd.isna(valor)):
        return ""
    if isinstance(valor, (bool, np.bool_)):
        return "Sí" if valor else ""
    if isinstance(valor, (float, np.floating)):
        if valor != 0 and abs(valor) < 10 ** (-decimales):
            return f"{valor:.2e}"
        texto = f"{valor:.{decimales}f}"
        return texto.rstrip("0").rstrip(".") if decimales > 2 else texto
    if isinstance(valor, pd.Timestamp):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


def a_tabla(df, decimales=4, semaforo=True, max_filas=None, colores=None, col_color=None,
            gris_primera=False):
    """DataFrame -> {cols, filas, est, num, total}. `est` lleva la clase CSS de cada celda
    (o un color '#rrggbb' de fondo para la columna `col_color`)."""
    total = len(df)
    if max_filas is not None:
        df = df.head(max_filas)
    cols = [str(c) for c in df.columns]
    filas, est = [], []
    for i in range(len(df)):
        fila, e = [], []
        for j in range(df.shape[1]):
            v = df.iat[i, j]
            t = _texto(v, decimales)
            fila.append(t)
            clase = ""
            if semaforo and isinstance(v, str):
                clase = CLASES.get(v.strip().lower(), "")
            if j == col_color:
                clase = (colores or {}).get(t, "#d9d9d9")
            elif j == 0 and gris_primera:
                clase = "gris"
            e.append(clase)
        filas.append(fila)
        est.append(e)
    num = [bool(pd.api.types.is_numeric_dtype(df.dtypes.iloc[j])) for j in range(df.shape[1])]
    return {"cols": cols, "filas": filas, "est": est, "num": num, "total": total}


# ------------------------------------------------------------------- figuras
def _puntos(fig, alto):
    """Posicion (px de la imagen) y texto de los puntos registrados con _tooltip."""
    xs, ys, ts = [], [], []
    for artista, texto in getattr(fig, "_tips", []):
        try:
            if hasattr(artista, "get_offsets"):
                pts = np.asarray(artista.get_offsets(), dtype=float)
                trans = artista.get_offset_transform()
            else:
                pts = np.asarray(artista.get_xydata(), dtype=float)
                trans = artista.get_transform()
            if pts.size == 0:
                continue
            pant = trans.transform(pts)
        except Exception:  # noqa: BLE001 - un artista raro no debe romper el grafico
            continue
        for i, (x, y) in enumerate(pant):
            if not (np.isfinite(x) and np.isfinite(y)):
                continue
            try:
                t = texto(i)
            except Exception:  # noqa: BLE001
                continue
            xs.append(round(float(x), 1))
            ys.append(round(float(alto - y), 1))
            ts.append(t)
    return {"x": xs, "y": ys, "t": ts}


def figura_web(dibujar, tamano, dpi=100, tips=True):
    """Dibuja `dibujar(fig)` y devuelve {png (data URI), w, h, puntos}."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    fig = Figure(figsize=tamano, dpi=dpi, facecolor="white")
    FigureCanvasAgg(fig)
    fig._tips = [] if tips else None
    fig._celdas = []
    eg.dibujar(dibujar, fig)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi)
    ancho, alto = fig.canvas.get_width_height()
    res = {"png": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii"),
           "w": int(ancho), "h": int(alto), "puntos": _puntos(fig, alto) if tips else {"x": [], "y": [], "t": []}}
    celdas = []
    for parche, destino in fig._celdas:                       # zonas en las que se puede hacer clic (matrices)
        bb = parche.get_window_extent()
        celdas.append({"x0": round(float(bb.x0), 1), "x1": round(float(bb.x1), 1),
                       "y0": round(float(alto - bb.y1), 1), "y1": round(float(alto - bb.y0), 1), "d": destino})
    if celdas:
        res["celdas"] = celdas
    fig.clf()
    return res


def guardar_png(dibujar, tamano, ruta, dpi=300):
    """Guarda un grafico como PNG (sin tooltips, recorte ajustado)."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    fig = Figure(figsize=tamano, facecolor="white")
    FigureCanvasAgg(fig)
    fig.estatica = True
    eg.dibujar(dibujar, fig)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    fig.savefig(ruta, dpi=dpi, bbox_inches="tight")
    fig.clf()
    return ruta


def base_info(db):
    """Resumen de la base de datos para la tarjeta «Base de datos»: ruta, tamano, tablas e historial."""
    r = db.resumen()
    h = db.historial(60)
    return {"ruta": r["ruta"], "mb": round(r["bytes"] / 1048576, 2), "tablas": [[k, v] for k, v in r["tablas"].items()],
            "importaciones": r["importaciones"], "historial": a_tabla(h, semaforo=False)}


# ------------------------------------------------------------------- sistema
def abrir_ruta(ruta):
    """Abre un archivo o carpeta con el programa del sistema."""
    if sys.platform.startswith("win"):
        os.startfile(ruta)  # noqa: S606 - ruta propia del proyecto
    elif sys.platform == "darwin":
        subprocess.Popen(["open", ruta])
    else:
        subprocess.Popen(["xdg-open", ruta])


def carpeta_usuario():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    ruta = os.path.join(base, "ModuloQAQC")
    os.makedirs(ruta, exist_ok=True)
    return ruta
