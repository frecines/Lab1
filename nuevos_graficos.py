# -*- coding: utf-8 -*-
"""
Graficos adicionales para analizar los resultados en la aplicacion (no se incluyen en el informe).
Usan el mismo estilo y la misma configuracion que el resto (estilo_graficos).

@author: Felix Recines Trinidad
"""
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch

import estilo_graficos as eg

ENC3 = ["control", "elem", "N", "fallas", "TE", "clase"]
ENC4 = ["elem", "std", "BV", "media", "N", "MFC", "sesgo", "CV", "clase"]


def _sin_datos(fig, titulo, motivo="Sin datos para este gráfico"):
    ax = fig.add_subplot(111)
    ax.set_axis_off()
    ax.text(0.5, 0.5, motivo, ha="center", va="center", fontsize=eg.fs(12), color=eg.SUAVE, transform=ax.transAxes)
    eg.cabecera(fig, titulo)


def sesgo_barras(fig, t4, titulo="Exactitud de los estándares", pie=""):
    """t4 con columnas elem, std, sesgo, clase."""
    if t4.empty:
        return _sin_datos(fig, titulo)
    t = t4.copy()
    t["etq"] = t.elem + "  " + t["std"].astype(str)
    t = t.iloc[::-1].reset_index(drop=True)
    ax = eg.preparar(fig, derecha=0.96, bajo=0.8)
    lim = max(12.0, float(np.nanmax(np.abs(t.sesgo))) * 1.2)
    for a, b, c, k in ((-5, 5, eg.VERDE, 0.05), (-10, -5, eg.AMBAR, 0.05), (5, 10, eg.AMBAR, 0.05)):
        if eg.ACTUAL["sombreado"]:
            ax.axvspan(a, b, color=c, alpha=eg.alfa(k), lw=0, zorder=0)
    ax.axvline(0, color=eg.TINTA, linewidth=eg.lw(0.8))
    ax.barh(t.index, t.sesgo, color=[eg.color_clase(c) for c in t.clase], height=0.62, zorder=3)
    for i, r in t.iterrows():
        ax.text(r.sesgo + (0.5 if r.sesgo >= 0 else -0.5), i, f"{r.sesgo:+.1f}%", va="center",
                ha="left" if r.sesgo >= 0 else "right", fontsize=eg.fs(8), color=eg.TINTA)
    ax.set_yticks(t.index)
    ax.set_yticklabels(t.etq, fontsize=eg.fs(8.5))
    ax.set_xlim(-lim, lim)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Sesgo respecto al valor certificado (%)")
    eg.cabecera(fig, titulo, "Aceptable ±5 %  ·  Cuestionable 5–10 %  ·  Inaceptable > 10 %")
    eg.pie(fig, pie)


def matriz(fig, t, filas, columnas, valor, titulo, subtitulo="", pie="", fmt="{:.1f}%"):
    """Matriz tipo semaforo; t con columnas control, elem, <valor>, clase."""
    ax = fig.add_subplot(111)
    h, w = fig.get_figheight(), fig.get_figwidth()
    fig.subplots_adjust(left=0.2, right=0.97, top=1 - 1.15 / h, bottom=0.06)
    ax.grid(False)
    for lado in ax.spines.values():
        lado.set_visible(False)
    n = len(filas)
    for i, f in enumerate(filas):
        for j, c in enumerate(columnas):
            r = t[(t.control == f) & (t.elem == c)]
            if r.empty:
                continue
            ax.add_patch(FancyBboxPatch((j + 0.06, n - 1 - i + 0.08), 0.88, 0.84, boxstyle="round,pad=0,rounding_size=0.08",
                                        fc=eg.color_clase(r["clase"].iloc[0]), alpha=0.9, ec="none"))
            ax.text(j + 0.5, n - 1 - i + 0.5, fmt.format(r[valor].iloc[0]), ha="center", va="center", color="white",
                    fontsize=eg.fs(10), fontweight="bold")
    ax.set_xlim(0, len(columnas))
    ax.set_ylim(0, n)
    ax.set_xticks(np.arange(len(columnas)) + 0.5)
    ax.set_xticklabels(columnas, fontsize=eg.fs(10), color=eg.TINTA)
    ax.xaxis.tick_top()
    ax.set_yticks(np.arange(n) + 0.5)
    ax.set_yticklabels(filas[::-1], fontsize=eg.fs(9.5), color=eg.TINTA)
    ax.tick_params(length=0)
    eg.cabecera(fig, titulo, subtitulo)
    eg.pie(fig, pie)


def error_por_batch(fig, d, titulo, umbral_ambar=5, umbral_rojo=10, pie=""):
    """d: pares con columnas BATCH y error (bool)."""
    if d.empty:
        return _sin_datos(fig, titulo)
    g = d.groupby("BATCH").agg(n=("error", "size"), fallas=("error", "sum")).reset_index()
    g["te"] = g.fallas / g.n * 100
    ax = eg.preparar(fig)
    cols = [eg.VERDE if t <= umbral_ambar else eg.AMBAR if t <= umbral_rojo else eg.ROJO for t in g.te]
    ax.bar(g.BATCH.astype(str), g.te, color=cols, width=0.7, zorder=3)
    ax.axhline(umbral_rojo, color=eg.ROJO, linestyle="--", linewidth=eg.lw(1.2))
    ax.axhline(umbral_ambar, color=eg.AMBAR, linestyle="--", linewidth=eg.lw(1))
    total = d.error.mean() * 100
    ax.axhline(total, color=eg.TINTA, linestyle=":", linewidth=eg.lw(1))
    eg.etiquetas_sin_solape(ax, [(umbral_rojo, f"{umbral_rojo} %", eg.ROJO), (umbral_ambar, f"{umbral_ambar} %", eg.AMBAR),
                                 (total, f"Total {total:.1f}%", eg.TINTA)])
    for x, (t, n) in enumerate(zip(g.te, g.n)):
        ax.text(x, t + 0.01 * (g.te.max() or 1), f"{n}", ha="center", va="bottom", fontsize=eg.fs(7), color=eg.SUAVE)
    ax.set_xlabel("Batch  (el número sobre cada barra es el N de pares)")
    ax.set_ylabel("Tasa de error (%)")
    ax.grid(axis="x", visible=False)
    eg.cabecera(fig, titulo, "¿Algún lote empeora? Verde ≤ 5 %, ámbar ≤ 10 %, rojo > 10 %")
    eg.pie(fig, pie)


def cusum(fig, d, titulo, k=0.5, h=5, pie=""):
    """d: serie del estandar con valor, media, sd y orden."""
    if d.empty:
        return _sin_datos(fig, titulo)
    z = ((d.valor - d.media) / d.sd).values
    cp, cn, a, b = np.zeros(len(z)), np.zeros(len(z)), 0.0, 0.0
    for i, v in enumerate(z):
        a, b = max(0, a + v - k), max(0, b - v - k)
        cp[i], cn[i] = a, b
    ax = eg.preparar(fig)
    techo = max(h * 1.4, cp.max() * 1.1, cn.max() * 1.1)
    eg.banda(ax, h, techo, eg.ROJO, 0.03)
    eg.banda(ax, -techo, -h, eg.ROJO, 0.03)
    ax.axhline(h, color=eg.ROJO, linestyle="--", linewidth=eg.lw(1.2))
    ax.axhline(-h, color=eg.ROJO, linestyle="--", linewidth=eg.lw(1.2))
    ax.axhline(0, color=eg.SUAVE, linewidth=eg.lw(0.8))
    ax.plot(d.orden, cp, color=eg.AMBAR, linewidth=eg.lw(1.8), label="Deriva hacia arriba (C+)")
    ax.plot(d.orden, -cn, color=eg.AZUL, linewidth=eg.lw(1.8), label="Deriva hacia abajo (C−)")
    ax.set_ylim(-techo, techo)
    eg.etiquetas_sin_solape(ax, [(h, f"Límite +{h}", eg.ROJO), (-h, f"Límite −{h}", eg.ROJO)])
    ax.legend(loc="upper left", frameon=False, fontsize=eg.fs(8.5))
    ax.set_xlabel("Muestras en orden de envío")
    ax.set_ylabel("Suma acumulada (en SD)")
    derivo = max(cp.max(), cn.max()) >= h
    eg.cabecera(fig, titulo, "Detecta cambios lentos que la carta de control no muestra",
                [("Deriva detectada" if derivo else "Sin deriva", eg.ROJO if derivo else eg.VERDE)])
    eg.pie(fig, pie)


def levey_jennings(fig, d, titulo, pie=""):
    """Estandar en unidades z (media 0, +-2SD, +-3SD)."""
    if d.empty:
        return _sin_datos(fig, titulo)
    z = (d.valor - d.media) / d.sd
    ax = eg.preparar(fig)
    for k, c, a in ((3, eg.ROJO, 0.02), (2, eg.AMBAR, 0.04), (1, eg.VERDE, 0.03)):
        eg.banda(ax, -k, k, c, a)
    for k in (-3, -2, 0, 2, 3):
        ax.axhline(k, color={0: eg.VERDE, 2: eg.AMBAR, 3: eg.ROJO}[abs(k)], linestyle="-" if k == 0 else "--",
                   linewidth=eg.lw(1.4 if k == 0 else 1.1))
    ax.plot(d.orden, z, color="#B8BEC8", linewidth=eg.lw(0.9), zorder=2)
    normal, sosp = ~(d.a | d.b | d.c), (d.a | d.c) & ~d.b
    eg.puntos(ax, d.orden[normal], z[normal], eg.AZUL, tam=20)
    eg.puntos(ax, d.orden[sosp], z[sosp], eg.AMBAR, tam=40, zorder=4)
    eg.puntos(ax, d.orden[d.b], z[d.b], eg.ROJO, tam=58, zorder=5)
    ax.set_yticks([-3, -2, 0, 2, 3])
    ax.set_yticklabels(["−3 SD", "−2 SD", "media", "+2 SD", "+3 SD"])
    ax.set_ylim(-4, 4)
    ax.set_xlabel("Muestras en orden de envío")
    ax.set_ylabel("Desviaciones estándar (z)")
    eg.cabecera(fig, titulo, "Escala común: permite comparar estándares y elementos distintos",
                [(f"N {len(d)}", eg.SUAVE), (f"Fuera ±3SD: {int(d.b.sum())}", eg.ROJO if d.b.any() else eg.VERDE)])
    eg.pie(fig, pie)


def panel(fig, tarjetas, titulo="Resumen del periodo", subtitulo="", pie=""):
    """tarjetas: [(etiqueta, valor, detalle, color)]."""
    import textwrap
    ax = fig.add_subplot(111)
    h = fig.get_figheight()
    fig.subplots_adjust(left=0.03, right=0.97, top=1 - 1.0 / h, bottom=0.06)
    ax.axis("off")
    ax.set_xlim(0, len(tarjetas))
    ax.set_ylim(0, 1)
    for i, (etq, valor, detalle, color) in enumerate(tarjetas):
        ax.add_patch(FancyBboxPatch((i + 0.04, 0.04), 0.92, 0.92, boxstyle="round,pad=0,rounding_size=0.05",
                                    fc="white", ec=eg.BORDE, lw=1))
        ax.add_patch(FancyBboxPatch((i + 0.04, 0.04), 0.045, 0.92, boxstyle="round,pad=0,rounding_size=0.02", fc=color, ec="none"))
        ax.text(i + 0.14, 0.80, etq, fontsize=eg.fs(8.5), color=eg.SUAVE, fontweight="bold")
        ax.text(i + 0.14, 0.52, valor, fontsize=eg.fs(17), color=color, fontweight="bold", va="center")
        ax.text(i + 0.14, 0.20, textwrap.fill(detalle, 24), fontsize=eg.fs(7.4), color=eg.TINTA, va="center", linespacing=1.25)
    eg.cabecera(fig, titulo, subtitulo)
    eg.pie(fig, pie)


def bland_altman(fig, x, y, titulo, unidad, pie=""):
    """Diferencia relativa (y - x) frente al promedio (control externo vs interno)."""
    x, y = pd.Series(x).astype(float), pd.Series(y).astype(float)
    ok = (x + y > 0) & x.notna() & y.notna()
    x, y = x[ok], y[ok]
    if len(x) < 3:
        return _sin_datos(fig, titulo)
    prom, dif = (x + y) / 2, (y - x) / ((x + y) / 2) * 100
    mu, sd = dif.mean(), dif.std(ddof=1)
    ax = eg.preparar(fig)
    eg.banda(ax, mu - 1.96 * sd, mu + 1.96 * sd, eg.AZUL, 0.04)
    ax.axhline(mu, color=eg.VERDE, linewidth=eg.lw(1.4))
    ax.axhline(0, color=eg.SUAVE, linewidth=eg.lw(0.8))
    for k in (-1.96, 1.96):
        ax.axhline(mu + k * sd, color=eg.AMBAR, linestyle="--", linewidth=eg.lw(1))
    fuera = (dif > mu + 1.96 * sd) | (dif < mu - 1.96 * sd)
    eg.puntos(ax, prom[~fuera], dif[~fuera], eg.AZUL)
    eg.puntos(ax, prom[fuera], dif[fuera], eg.ROJO, tam=50, zorder=4)
    eg.etiquetas_sin_solape(ax, [(mu, f"Sesgo {mu:+.1f}%", eg.VERDE), (mu + 1.96 * sd, "+1.96 SD", eg.AMBAR),
                                 (mu - 1.96 * sd, "−1.96 SD", eg.AMBAR)])
    ax.set_xlabel(f"Promedio de ambos laboratorios ({unidad})")
    ax.set_ylabel("Diferencia relativa (%)")
    eg.cabecera(fig, titulo, "Concordancia entre laboratorio interno y externo",
                [(f"Sesgo {mu:+.1f} %", eg.color_clase("Aceptable" if abs(mu) <= 5 else "Cuestionable" if abs(mu) <= 10 else "Inaceptable")),
                 (f"N {len(x)}", eg.SUAVE)])
    eg.pie(fig, pie)
