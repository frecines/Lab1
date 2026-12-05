# -*- coding: utf-8 -*-
"""
Estilo unico de los graficos QAQC (operacion mina y perforacion diamantina).

Un solo lugar define colores, tipografia y los ajustes que el usuario puede cambiar desde la
aplicacion: tamano de puntos, de textos y de lineas, intensidad del sombreado, y si se
muestran el sombreado y los codigos de las muestras fuera de limite. La misma
configuracion se usa en pantalla, al guardar PNG y en el informe Word.

@author: Felix Recines Trinidad
"""
import contextlib

import matplotlib

TINTA, SUAVE, BORDE = "#1F2933", "#6B7280", "#D5D9E0"
AZUL, AMBAR, ROJO, VERDE, COBRE = "#2F6FB0", "#E0953A", "#D1332E", "#2E8B57", "#B45F06"
CLASE = {"Excelente": VERDE, "Aceptable": VERDE, "Marginal": AMBAR, "Cuestionable": AMBAR,
         "Pobre": ROJO, "Inaceptable": ROJO}

def color_clase(clase):
    return CLASE.get(str(clase).capitalize(), SUAVE)


#: valor, minimo, maximo de cada ajuste numerico
LIMITES = {"escala_puntos": (0.4, 3.0), "escala_texto": (0.7, 1.8), "escala_lineas": (0.5, 3.0),
           "intensidad_sombreado": (0, 100)}
DEFECTO = {"escala_puntos": 1.0, "escala_texto": 1.0, "escala_lineas": 1.0,
           "intensidad_sombreado": 50, "sombreado": True, "mostrar_codigos": False}
ACTUAL = dict(DEFECTO)


def normalizar(d):
    """Valida un diccionario de ajustes (valores fuera de rango o invalidos vuelven al limite o al defecto)."""
    out = dict(DEFECTO)
    for k, (lo, hi) in LIMITES.items():
        try:
            out[k] = min(hi, max(lo, float(d.get(k, DEFECTO[k]))))
        except (TypeError, ValueError):
            pass
    out["intensidad_sombreado"] = int(round(out["intensidad_sombreado"]))
    for k in ("sombreado", "mostrar_codigos"):
        v = d.get(k, DEFECTO[k])
        out[k] = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "si", "sí")
    return out


def configurar(d=None):
    """Fija la configuracion activa (None = la predeterminada)."""
    ACTUAL.clear()
    ACTUAL.update(normalizar(d or {}))
    return dict(ACTUAL)


# ------------------------------------------------------------------ escalas
def s(base):
    """Area de un punto (matplotlib 's'): crece con el cuadrado de la escala."""
    return base * ACTUAL["escala_puntos"] ** 2


def fs(base):
    return base * ACTUAL["escala_texto"]


def lw(base):
    return base * ACTUAL["escala_lineas"]


def alfa(base):
    """Transparencia de una banda: `base` corresponde a la intensidad 50 (la predeterminada)."""
    return min(0.6, base * ACTUAL["intensidad_sombreado"] / 50)


def rc():
    return {"font.family": ["Segoe UI", "Inter", "DejaVu Sans"], "font.size": 9.5 * ACTUAL["escala_texto"],
            "axes.edgecolor": BORDE, "axes.linewidth": 0.8, "axes.spines.top": False,
            "axes.spines.right": False, "axes.labelcolor": SUAVE, "xtick.color": SUAVE,
            "ytick.color": SUAVE, "axes.grid": True, "grid.color": "#E9ECF1", "grid.linewidth": 0.8,
            "axes.axisbelow": True, "figure.facecolor": "white", "axes.facecolor": "white"}


_CLASICO = [False]


def clasico():
    """True mientras se dibuja con el estilo clasico (opcion al exportar el informe)."""
    return _CLASICO[0]


@contextlib.contextmanager
def con_clasico(activo=True):
    anterior = _CLASICO[0]
    _CLASICO[0] = bool(activo)
    try:
        yield
    finally:
        _CLASICO[0] = anterior


def dibujar(funcion, fig):
    """Dibuja con el estilo y la configuracion activos (o tal cual, si es el estilo clasico)."""
    if clasico():
        return funcion(fig)
    with matplotlib.rc_context(rc()):
        funcion(fig)


@contextlib.contextmanager
def con_config(d):
    """Usa temporalmente otra configuracion (vista previa, pruebas)."""
    anterior = dict(ACTUAL)
    configurar(d)
    try:
        yield
    finally:
        ACTUAL.clear()
        ACTUAL.update(anterior)


# ------------------------------------------------------------------ elementos
def preparar(fig, derecha=0.9, alto_cab=1.05, bajo=0.75):
    """Eje principal con margenes en pulgadas, para que el encabezado no dependa del tamano."""
    h, w = fig.get_figheight(), fig.get_figwidth()
    fig.subplots_adjust(left=0.75 / w * 1.3, right=derecha, top=1 - alto_cab / h, bottom=bajo / h)
    ax = fig.add_subplot(111)
    ax.set_axisbelow(True)
    return ax


def cabecera(fig, titulo, subtitulo="", chips=()):
    """Titulo a la izquierda, subtitulo gris y 'chips' de color con los indicadores."""
    h, w = fig.get_figheight(), fig.get_figwidth()
    y = 1 - 0.14 / h
    fig.text(0.04, y, titulo, fontsize=fs(13.5), fontweight="bold", color=TINTA, va="top")
    if subtitulo:
        fig.text(0.04, y - 0.30 * fs(1) / h, subtitulo, fontsize=fs(9), color=SUAVE, va="top")
    x = 0.975
    for texto, color in reversed(list(chips)):
        fig.text(x, y - 0.02, texto, fontsize=fs(8.5), color="white", fontweight="bold", ha="right", va="top",
                 bbox=dict(boxstyle="round,pad=0.35", fc=color, ec="none"))
        x -= (len(texto) * fs(8.5) * 0.5 / 72 + 0.30) / w          # ancho aproximado del chip


def pie(fig, texto=""):
    fig.text(0.04, 0.012, texto, fontsize=fs(7), color="#9AA3AF", va="bottom")
    fig.text(0.975, 0.012, "Módulo QAQC", fontsize=fs(7), color="#9AA3AF", va="bottom", ha="right")


def etiqueta_linea(ax, y, texto, color):
    """Rotulo al extremo derecho de una linea horizontal (reemplaza a la leyenda)."""
    ax.annotate(texto, xy=(1, y), xycoords=("axes fraction", "data"), xytext=(4, 0),
                textcoords="offset points", fontsize=fs(8), color=color, va="center", annotation_clip=False)


def etiquetas_sin_solape(ax, items, separacion=0.045):
    """items: [(y, texto, color)]. Rotulos al borde derecho; los cercanos se separan para no pisarse."""
    y0, y1 = ax.get_ylim()
    paso = separacion * ((y1 - y0) or 1.0)
    previo = None
    for y, texto, color in sorted(items, key=lambda t: t[0]):
        p = y if previo is None or y - previo >= paso else previo + paso
        previo = p
        ax.annotate(texto, xy=(1, p), xycoords=("axes fraction", "data"), xytext=(5, 0),
                    textcoords="offset points", fontsize=fs(8), color=color, va="center", annotation_clip=False)


def banda(ax, y0, y1, color, base_alfa):
    """Sombreado horizontal (respeta 'sombreado' e 'intensidad_sombreado')."""
    if ACTUAL["sombreado"]:
        ax.axhspan(y0, y1, color=color, alpha=alfa(base_alfa), lw=0, zorder=0)


def rotular(ax, x, y, texto, color=ROJO, dx=6, dy=6):
    """Codigo de una muestra fuera de limite (solo si el usuario lo activo)."""
    if ACTUAL["mostrar_codigos"]:
        ax.annotate(str(texto), (x, y), xytext=(dx, dy), textcoords="offset points",
                    fontsize=fs(7.5), color=color)


def puntos(ax, x, y, color, tam=22, borde=True, **kw):
    return ax.scatter(x, y, s=s(tam), color=color, zorder=kw.pop("zorder", 3),
                      edgecolor="white" if borde else color, linewidth=0.5 * ACTUAL["escala_lineas"], **kw)
