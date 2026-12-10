# -*- coding: utf-8 -*-
"""Graficos de la determinacion del nivel de precision laboratorio primario - laboratorio secundario (estilo unificado)."""
import functools

import numpy as np
import pandas as pd

import dd_export as dx
import dd_labsec as dls
import dd_params as dp
import estilo_graficos as eg
import nuevos_graficos as ng
import qaqc_plots as qp

PRI, SEC = "Lab. primario", "Lab. secundario"


def _f(v, n=3):
    return f"{v:.{n}g}" if abs(v) < 1 else f"{v:.{n}f}".rstrip("0").rstrip(".")


def _sin(fig, titulo):
    ng._sin_datos(fig, titulo)


def hiperbola(fig, d, e, p, nombres=(PRI, SEC)):
    titulo = f"{e}: {nombres[0]} vs {nombres[1]} (Max–Min)"
    if d is None or d.empty:
        return _sin(fig, titulo)
    ax = eg.preparar(fig, derecha=0.965)
    ok, mal = d[~d.error], d[d.error]
    xmax = float(max(d["min"].max(), d["max"].max()))
    m, b = dls._hiperbola(p, e)
    cx = np.linspace(0, xmax, 200)
    cy = np.sqrt(m * m * cx ** 2 + b * b)
    if eg.ACTUAL["sombreado"]:
        ax.fill_between(cx, cx, cy, color=eg.AZUL, alpha=eg.alfa(0.04), lw=0, zorder=0)
    ax.plot([0, xmax], [0, xmax], color=eg.SUAVE, linewidth=eg.lw(1), linestyle="--", zorder=1)
    ax.plot(cx, cy, color=eg.ROJO, linewidth=eg.lw(1.4), zorder=2)
    if len(ok):
        pt = eg.puntos(ax, ok["min"], ok["max"], eg.AZUL)
        qp._tooltip(fig, pt, lambda i: f"{ok.COD_LAB.iloc[i]} / {ok.COD_LAB_SEC.iloc[i]}\nmín {_f(ok['min'].iloc[i])}  máx {_f(ok['max'].iloc[i])}")
    if len(mal):
        pt = ax.scatter(mal["min"], mal["max"], s=eg.s(46), facecolor="none", edgecolor=eg.ROJO, linewidth=eg.lw(1.3), zorder=4)
        qp._tooltip(fig, pt, lambda i: f"{mal.COD_LAB.iloc[i]} / {mal.COD_LAB_SEC.iloc[i]}\nmín {_f(mal['min'].iloc[i])}  máx {_f(mal['max'].iloc[i])}")
    n, fallas = len(d), int(d.error.sum())
    te = fallas / n * 100
    clase = dls.clase_te(te)
    e_pct, F = p["DUP"][dp.T_DP]
    ax.set_xlim(0, xmax * 1.03)
    ax.set_ylim(0, max(float(np.nanmax(cy)), xmax) * 1.03)
    ax.annotate("límite hiperbólico", xy=(0.97, 0.97), xycoords="axes fraction", ha="right", va="top", fontsize=eg.fs(8), color=eg.ROJO)
    ax.set_xlabel(f"Valor menor del par ({dp.UNIDAD[e]})")
    ax.set_ylabel(f"Valor mayor del par ({dp.UNIDAD[e]})")
    eg.cabecera(fig, titulo, f"Método hiperbólico (pulpa) · e = {_f(e_pct)} % · F = {_f(F)} · LPD = {_f(p['LPD'][e])}",
                [(f"TE {te:.1f} %", eg.CLASE.get(clase, eg.SUAVE)), (clase, eg.CLASE.get(clase, eg.SUAVE)), (f"N {n}", eg.SUAVE)])
    eg.pie(fig, f"{fallas} pares fuera del límite de {n}")


def rma(fig, d, e, p, nombres=(PRI, SEC)):
    titulo = f"{e}: regresión RMA {nombres[0]} vs {nombres[1]}"
    if d is None or len(d) < 2:
        return _sin(fig, titulo)
    x, y = d.x_pri, d.y_sec
    ax = eg.preparar(fig, derecha=0.965)
    lim = float(max(x.max(), y.max())) * 1.03
    ax.plot([0, lim], [0, lim], color=eg.SUAVE, linestyle="--", linewidth=eg.lw(0.9), zorder=1)
    pt = eg.puntos(ax, x, y, eg.AZUL, tam=30, zorder=5)          # los puntos van por encima de la recta
    qp._tooltip(fig, pt, lambda i: f"{d.COD_LAB.iloc[i]} / {d.COD_LAB_SEC.iloc[i]}\n{nombres[0]}: {_f(x.iloc[i])}\n{nombres[1]}: {_f(y.iloc[i])}")
    pend, inter = dls.recta_rma(x, y)
    r = np.corrcoef(x, y)[0, 1] if x.std() > 0 and y.std() > 0 else np.nan
    if np.isfinite(pend):
        xr = np.array([x.min(), x.max()])
        ax.plot(xr, inter + pend * xr, color=eg.ROJO, linewidth=eg.lw(1.1), alpha=0.8, zorder=2)
    s = dls.sesgo_rma(x, y)
    clase = dls.clase_sesgo(s)
    ax.set_xlim(0, lim)
    ax.set_ylim(0, lim)
    ax.set_xlabel(f"{nombres[0]} {e} ({dp.UNIDAD[e]})")
    ax.set_ylabel(f"{nombres[1]} {e} ({dp.UNIDAD[e]})")
    signo = "+" if inter >= 0 else "−"
    ec = f"y = {pend:.4f}x {signo} {abs(inter):.4f}   R² = {r ** 2:.4f}" if np.isfinite(pend) and np.isfinite(r) else ""
    ax.annotate(ec, xy=(0.03, 0.96), xycoords="axes fraction", va="top", fontsize=eg.fs(8.5), color=eg.ROJO)
    n_err = int(d.error.sum())
    ax.text(0.97, 0.04, f"Pares {len(d)}\nPares aceptables {len(d) - n_err}\nPares con error {n_err}\nTasa de error {n_err / len(d) * 100:.1f} %",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=eg.fs(8.5), color=eg.TINTA, linespacing=1.4,
            bbox=dict(boxstyle="round,pad=0.5", fc="white", ec=eg.BORDE, alpha=0.95), zorder=6)
    eg.cabecera(fig, titulo, "Tendencia RMA frente a la línea Y = X",
                [(f"Sesgo {s:+.2f} %", eg.color_clase(clase.upper())), (clase, eg.color_clase(clase.upper())), (f"N {len(d)}", eg.SUAVE)])
    eg.pie(fig, "Línea roja: tendencia RMA · Línea gris: Y = X")


def qq(fig, d, e, p, nombres=(PRI, SEC)):
    qp.grafico_qq(fig, d.x_pri if d is not None else [], d.y_sec if d is not None else [], f"{e}: Q-Q {nombres[0]} vs {nombres[1]}",
                  f"{nombres[0]} {e} ({dp.UNIDAD[e]})", f"{nombres[1]} {e} ({dp.UNIDAD[e]})", nombres[0], nombres[1])


def rd(fig, d, e, p, nombres=(PRI, SEC)):
    qp.grafico_rd(fig, d if d is not None else pd.DataFrame({"prom": [], "rd": [], "COD_LAB": []}), "prom", "rd",
                  f"{e}: RD {nombres[0]} vs {nombres[1]}", e, id_col="COD_LAB")


def bland(fig, d, e, p, nombres=(PRI, SEC)):
    ng.bland_altman(fig, d.x_pri if d is not None else [], d.y_sec if d is not None else [],
                    f"{e}: Bland-Altman {nombres[0]} vs {nombres[1]}", dp.UNIDAD[e], ids=None if d is None else d.COD_LAB.astype(str).values)


# categoria -> funcion de dibujo; las dos primeras van al informe, las demas solo se ven en la aplicacion
TIPOS = [("Hipérbola Max–Min", hiperbola, True), ("Regresión RMA", rma, True),
         ("★ Q-Q", qq, False), ("★ RD-Plot", rd, False), ("★ Bland-Altman", bland, False)]
CATEGORIA = "Lab. secundario"


def catalogo(pares, p):
    """[Grafico] por tipo y elemento con pares; el atributo `informe` indica si va al informe Word."""
    lista = []
    for tipo, f, informe in TIPOS:
        for e in dp.ELEM:
            g = dx.Grafico(CATEGORIA, f"LABSEC_{tipo.replace('★ ', '').replace(' ', '_').replace('–', '-')}_{e}", (8, 7),
                           functools.partial(f, d=pares.get(e), e=e, p=p), tipo, e)
            g.informe = informe
            lista.append(g)
    return lista
