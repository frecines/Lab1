# -*- coding: utf-8 -*-
"""
Graficos QAQC.

Cada funcion dibuja sobre una matplotlib.figure.Figure ya creada (la interfaz web
la prepara con `fig._tips` para registrar los tooltips de cada punto). Antes habia un
bloque copiado por cada elemento; ahora hay una funcion por tipo de grafico.

@author: frecines
"""
import numpy as np
import pandas as pd

import estilo_graficos as eg
import qaqc_plots_clasico as clasicos
import qaqc_config as cfg
from qaqc_calc import curva_hiperbolica, recta_rma, sesgo_estandar
from qaqc_estandares import categoria_cv, es_referencial

CAJA_ERROR = dict(boxstyle="round,pad=0.3", edgecolor="black", facecolor="lightgray")


# ----------------------------------------------------------------- helpers
def _tooltip(fig, artista, texto):
    """Registra el artista para los tooltips de la interfaz web: `texto(i)` recibe el
    indice del punto. Las figuras para exportar (sin `fig._tips`) no los necesitan."""
    tips = getattr(fig, "_tips", None)
    if tips is not None:
        tips.append((artista, texto))


def _sin_datos(fig, titulo):
    ax = fig.add_subplot(111)
    ax.set_title(titulo, fontsize=14, pad=20)
    ax.text(0.5, 0.5, "Sin datos para el rango / filtros seleccionados",
            ha="center", va="center", fontsize=13, color="gray",
            transform=ax.transAxes)
    ax.set_axis_off()


def _anotar(ax, texto, xy, color="red"):
    ax.annotate(texto, xy=xy, xycoords="axes fraction", fontsize=15,
                color=color, bbox=CAJA_ERROR)


def _fmt(valor, decimales=3):
    return "-" if pd.isna(valor) else f"{valor:.{decimales}f}"


def _marcar_meses(ax, d):
    """Linea vertical tenue al inicio de cada mes y su nombre en la parte baja."""
    if "MES" not in d or d["MES"].isna().all():
        return
    meses = d["MES"].astype(str)
    bloque = meses.ne(meses.shift()).cumsum()
    ymin = ax.get_ylim()[0]
    for _, grupo in d.groupby(bloque, sort=False):
        ax.axvline(grupo["SAMPLE_ID"].iloc[0], color=eg.BORDE, linestyle="--", linewidth=eg.lw(0.9), zorder=1)
        ax.annotate(str(grupo["MES"].iloc[0]), xy=(grupo["SAMPLE_ID"].mean(), ymin),
                    xytext=(0, -6), textcoords="offset points",
                    ha="center", va="top", fontsize=eg.fs(8.5), color=eg.SUAVE)


def _serie_temporal(fig, ax, d, col, etiqueta, color=None, **_):
    """Linea gris + puntos azules (la serie en orden de envio)."""
    ax.plot(d["SAMPLE_ID"], d[col], "-", color="#B8BEC8", linewidth=eg.lw(0.9), zorder=2)
    puntos = eg.puntos(ax, d["SAMPLE_ID"], d[col], eg.AZUL)
    _tooltip(fig, puntos, lambda i: f"SAMPLE_ID: {d['SAMPLE_ID'].iloc[i]}\n"
                                    f"{etiqueta}: {_fmt(d[col].iloc[i], 4)}")
    return puntos


# ----------------------------------------------------------------- blancos
def grafico_blanco(fig, df, elemento, titulo, tasa_error, meses=False):
    if eg.clasico():
        return clasicos.grafico_blanco(fig, df, elemento, titulo, tasa_error, meses)
    d = df.dropna(subset=[elemento])
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig)
    mav = float(d[f"{elemento}_MAV"].iloc[0])
    techo = max(float(d[elemento].max()), mav) * 1.15
    eg.banda(ax, mav, techo, eg.ROJO, 0.03)
    ax.axhline(mav, color=eg.ROJO, linestyle="--", linewidth=eg.lw(1.3), zorder=2)
    _serie_temporal(fig, ax, d, elemento, cfg.ETIQUETA[elemento])
    err = d[f"{elemento}_ERR"] == 1 if f"{elemento}_ERR" in d else d[elemento] > mav
    if err.any():
        pt = eg.puntos(ax, d["SAMPLE_ID"][err], d[elemento][err], eg.ROJO, tam=55, zorder=4)
        _tooltip(fig, pt, lambda i, s=d[err]: f"SAMPLE_ID: {s['SAMPLE_ID'].iloc[i]}\n"
                                              f"{cfg.ETIQUETA[elemento]}: {_fmt(s[elemento].iloc[i], 4)}")
        for r in d[err].itertuples():
            eg.rotular(ax, r.SAMPLE_ID, getattr(r, elemento), r.SAMPLE_ID, dx=5, dy=6)
    ax.set_ylim(min(0, float(d[elemento].min())), techo)
    eg.etiquetas_sin_solape(ax, [(mav, f"Máx. aceptado {_fmt(mav, 4)}", eg.ROJO)])
    ax.set_xlabel("Muestras (SAMPLE_ID)" if not meses else "")
    ax.set_ylabel(cfg.ETIQUETA[elemento])
    clase = "INACEPTABLE" if pd.notna(tasa_error) and tasa_error > cfg.UMBRAL_FALLOS_BLANCO else "ACEPTABLE"
    eg.cabecera(fig, titulo, f"Límite seguro = {_fmt(mav, 4)} · {len(d)} muestras",
                [(f"Error {_fmt(tasa_error, 2)} %", eg.color_clase(clase)), (clase.capitalize(), eg.color_clase(clase))])
    eg.pie(fig, "Rojo: sobre el máximo aceptado")
    if meses:
        _marcar_meses(ax, d)
        ax.set_xticklabels([])


def grafico_precedente(fig, df, elemento, titulo):
    prec = f"{elemento}_P"
    d = df.dropna(subset=[elemento, prec])
    if d.empty:
        return _sin_datos(fig, titulo)
    et = cfg.ETIQUETA[elemento]
    ax = fig.add_subplot(111)
    puntos = ax.scatter(d[prec], d[elemento], color="blue", label=elemento)
    ax.axhline(d[f"{elemento}_MAV"].iloc[0], color="red", label="Max Accepted Value")
    if len(d) >= 2 and d[prec].nunique() > 1:
        pendiente, intercepto = np.polyfit(d[prec], d[elemento], 1)
        x = np.array([d[prec].min(), d[prec].max()])
        ax.plot(x, intercepto + pendiente * x, color="green", linestyle="--",
                label=f"Linear {et}")
    _tooltip(fig, puntos, lambda i: f"SAMPLE_ID: {d['SAMPLE_ID'].iloc[i]}\n"
                                    f"{et} Prec: {_fmt(d[prec].iloc[i])}\n"
                                    f"{et}: {_fmt(d[elemento].iloc[i])}")
    ax.set_title(titulo, fontsize=14, pad=20)
    ax.set_ylabel("Ley Muestra Blanca")
    ax.set_xlabel("Ley Muestra Precedente")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3)
    fig.tight_layout()


# -------------------------------------------------------------- duplicados
def grafico_duplicado(fig, df, elemento, conf, tasa_error):
    if eg.clasico():
        return clasicos.grafico_duplicado(fig, df, elemento, conf, tasa_error)
    titulo = f"{conf['titulo']} {elemento}"
    d = df.dropna(subset=[f"{elemento}_ERR"])
    if d.empty:
        return _sin_datos(fig, titulo)
    et = cfg.ETIQUETA[elemento]
    ax = eg.preparar(fig, derecha=0.965)
    xmax = d[f"{elemento}_MAX"].max()
    cx, cy = curva_hiperbolica(conf, elemento, xmax)
    if eg.ACTUAL["sombreado"]:
        ax.fill_between(cx, cx, cy, color=eg.AZUL, alpha=eg.alfa(0.04), lw=0, zorder=0)
    ax.plot([0, xmax], [0, xmax], color=eg.SUAVE, linewidth=eg.lw(1), linestyle="--", zorder=1)
    ax.plot(cx, cy, color=eg.ROJO, linewidth=eg.lw(1.4), zorder=2)
    for valor in (0, 1):
        sub = d[d[f"{elemento}_ERR"] == valor]
        if sub.empty:
            continue
        if valor == 0:
            puntos = eg.puntos(ax, sub[f"{elemento}_MIN"], sub[f"{elemento}_MAX"], eg.AZUL)
        else:
            puntos = ax.scatter(sub[f"{elemento}_MIN"], sub[f"{elemento}_MAX"], s=eg.s(46), facecolor="none",
                                edgecolor=eg.ROJO, linewidth=eg.lw(1.3), zorder=4)
        # Cada grupo usa su propio sub-DataFrame (el tooltip debe mostrar el SAMPLE_ID de su fila).
        _tooltip(fig, puntos, lambda i, s=sub: (
            f"SAMPLE_ID: {s['SAMPLE_ORIG'].iloc[i]}\n"
            f"{et} MAX: {_fmt(s[f'{elemento}_MAX'].iloc[i])}\n"
            f"{et} MIN: {_fmt(s[f'{elemento}_MIN'].iloc[i])}"))
    ax.set_xlim(0, xmax * 1.03)
    ax.set_ylim(0, max(float(np.nanmax(cy)), xmax) * 1.03)
    ax.annotate("límite hiperbólico", xy=(0.97, 0.97), xycoords="axes fraction", ha="right", va="top",
                fontsize=eg.fs(8), color=eg.ROJO)
    ax.set_xlabel("Valor mínimo del par")
    ax.set_ylabel("Valor máximo del par")
    eg.cabecera(fig, titulo, f"Método hiperbólico · {len(d)} pares",
                [(f"Error {_fmt(tasa_error, 2)} %", eg.AZUL), (f"N {len(d)}", eg.SUAVE)])
    eg.pie(fig, f"{int((d[f'{elemento}_ERR'] == 1).sum())} pares fuera de la hipérbola")


def grafico_qq(fig, x, y, titulo, xlabel, ylabel, nombre_x, nombre_y,
               etiqueta="Q-Q Plot"):
    x, y = pd.Series(x).dropna(), pd.Series(y).dropna()
    if x.empty or y.empty:
        return _sin_datos(fig, titulo)
    percentiles = np.linspace(0, 100, 101)
    qx, qy = np.percentile(x, percentiles), np.percentile(y, percentiles)
    ax = fig.add_subplot(111)
    ax.plot(qx, qx, color="red", label="Y=X")
    puntos = ax.scatter(qx, qy, color="blue", marker="x", label=etiqueta)
    _tooltip(fig, puntos, lambda i: f"P{i}\n{nombre_x}: {_fmt(qx[i])}\n"
                                    f"{nombre_y}: {_fmt(qy[i])}")
    ax.set_title(titulo, fontsize=14, pad=20)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3)
    ax.grid(color="gray", linestyle="-", linewidth=0.5)
    fig.tight_layout()


def grafico_rd(fig, df, col_prom, col_rd, titulo, etiqueta, id_col="SAMPLE_ID"):
    """RD-Plot: diferencia relativa vs promedio del par + media movil del RD."""
    d = df.dropna(subset=[col_prom, col_rd]).sort_values(col_prom)
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = fig.add_subplot(111)
    puntos = ax.scatter(d[col_prom], d[col_rd], color="blue", label=f"RD Plot {etiqueta}")
    movil = d[col_rd].rolling(cfg.VENTANA_MEDIA_MOVIL_RD, min_periods=1, center=True).mean()
    ax.plot(d[col_prom], movil, color="red", label="Media Movil")
    ax.axhline(0, color="black", linewidth=0.8)
    _tooltip(fig, puntos, lambda i: f"SAMPLE_ID: {d[id_col].iloc[i]}\n"
                                    f"{etiqueta} prom: {_fmt(d[col_prom].iloc[i])}\n"
                                    f"RD {etiqueta}: {_fmt(d[col_rd].iloc[i], 2)}")
    ax.set_title(titulo, fontsize=14, pad=20)
    ax.set_xlabel("Promedio")
    ax.set_ylabel("% RD")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2)
    ax.grid(color="gray", linestyle="-", linewidth=0.5)
    fig.tight_layout()


# -------------------------------------------------------------- estandares
def grafico_estandar(fig, df, elemento, conf, meses=False):
    if eg.clasico():
        return clasicos.grafico_estandar(fig, df, elemento, conf, meses)
    et = cfg.ETIQUETA[elemento]
    mh, de, bv = conf["MH"][elemento], conf["DE"][elemento], conf["BV"].get(elemento)
    referencial = bv is not None and es_referencial(conf, elemento)
    titulo = f"{conf['titulo']} {et}" + (" (valor referencial)" if referencial else "")
    d = df.dropna(subset=[elemento])
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig)
    eg.banda(ax, mh - 3 * de, mh + 3 * de, eg.ROJO, 0.02)
    eg.banda(ax, mh - 2 * de, mh + 2 * de, eg.AMBAR, 0.04)
    ax.axhline(mh, color=eg.VERDE, linewidth=eg.lw(1.4), zorder=2)
    for v, c in ((mh + 2 * de, eg.AMBAR), (mh - 2 * de, eg.AMBAR), (mh + 3 * de, eg.ROJO), (mh - 3 * de, eg.ROJO)):
        ax.axhline(v, color=c, linestyle="--", linewidth=eg.lw(1), zorder=2)
    if bv is not None:
        ax.axhline(bv, color=eg.TINTA, linestyle=":" if not referencial else "-.", linewidth=eg.lw(1.1), zorder=2)
    _serie_temporal(fig, ax, d, elemento, et)
    z = (d[elemento] - mh).abs()
    sosp, fuera = (z > 2 * de) & (z <= 3 * de), z > 3 * de
    for mascara, color, tam in ((sosp, eg.AMBAR, 40), (fuera, eg.ROJO, 58)):
        if mascara.any():
            pt = eg.puntos(ax, d["SAMPLE_ID"][mascara], d[elemento][mascara], color, tam=tam, zorder=4)
            _tooltip(fig, pt, lambda i, s=d[mascara]: f"SAMPLE_ID: {s['SAMPLE_ID'].iloc[i]}\n"
                                                      f"{et}: {_fmt(s[elemento].iloc[i], 4)}")
    for r in d[fuera].itertuples():
        eg.rotular(ax, r.SAMPLE_ID, getattr(r, elemento), r.SAMPLE_ID)
    ax.margins(x=0.01)
    rango = 6 * de or 1
    ax.set_ylim(min(d[elemento].min(), mh - 3 * de) - 0.03 * rango, max(d[elemento].max(), mh + 3 * de) + 0.03 * rango)
    rotulos = [(mh, f"Media {_fmt(mh, 4)}", eg.VERDE), (mh + 2 * de, "+2SD", eg.AMBAR), (mh - 2 * de, "−2SD", eg.AMBAR),
               (mh + 3 * de, "+3SD", eg.ROJO), (mh - 3 * de, "−3SD", eg.ROJO)]
    if bv is not None:
        rotulos.append((bv, f"BV {_fmt(bv, 4)}", eg.TINTA))
    eg.etiquetas_sin_solape(ax, rotulos)
    ax.set_xlabel("Muestras (SAMPLE_ID)" if not meses else "")
    ax.set_ylabel(et)
    chips, sub = [], f"Carta de control · {len(d)} muestras"
    if referencial:
        cv = conf["CV"][elemento]
        sub = f"Valor referencial ({categoria_cv(cv)}): CV del BV {cv:.2f}% > {cfg.UMBRAL_CV_ESTANDAR}%"
    elif bv is not None:
        ses = sesgo_estandar(d, conf, elemento)
        clase = cfg_clase(ses)
        chips = [(f"Sesgo {_fmt(ses, 2)} %", eg.color_clase(clase)), (clase.capitalize(), eg.color_clase(clase))]
    chips.append((f"Fuera ±3SD: {int(fuera.sum())}", eg.ROJO if fuera.any() else eg.VERDE))
    eg.cabecera(fig, titulo, sub, chips)
    eg.pie(fig, "Naranja: sospechoso (±2SD) · Rojo: fuera de control (±3SD)")
    if meses:
        _marcar_meses(ax, d)
        ax.set_xticklabels([])


def cfg_clase(sesgo):
    from qaqc_calc import clasificar_sesgo
    return clasificar_sesgo(sesgo)


# --------------------------------------------------------- control externo
def grafico_rma(fig, pares, etiqueta, unidad, sesgo):
    titulo = f"External Controls ({cfg.LAB_INTERNO} vs {cfg.LAB_EXTERNO})"
    if pares.empty:
        return _sin_datos(fig, f"{titulo} - {etiqueta}")
    x, y = pares["X"], pares["Y"]
    ax = fig.add_subplot(111)
    puntos = ax.scatter(x, y, color="#339966", edgecolor="black", s=30, marker="^",
                        label="Check\nSamples")
    pendiente, intercepto = recta_rma(x, y)
    xr = np.array([x.min(), x.max()])
    if np.isfinite(pendiente):
        ax.plot(xr, intercepto + pendiente * xr, color="red", label="RMA\nTrend")
    ax.plot([0, x.max()], [0, x.max()], color="#5089BC", label="Y=X")
    _tooltip(fig, puntos, lambda i: f"SAMPLE_ID: {pares['SAMPLE_ID'].iloc[i]}\n"
                                    f"{etiqueta} SGS: {_fmt(x.iloc[i])}\n"
                                    f"{etiqueta} Cert: {_fmt(y.iloc[i])}")
    ax.set_title(titulo, fontsize=14, pad=20,
                 bbox=dict(facecolor="#FFFF99", edgecolor="black", boxstyle="round,pad=0.5"))
    ax.set_xlabel(f"{cfg.LAB_INTERNO} {etiqueta} {unidad}")
    ax.set_ylabel(f"{cfg.LAB_EXTERNO} {etiqueta} {unidad}")
    ax.legend(loc="center left", bbox_to_anchor=(1, 0.5), edgecolor="black")
    sin_borde = dict(boxstyle="round,pad=0.3", edgecolor="white", facecolor="white")
    ax.annotate("Sesgo", xy=(1.03, 0.39), xycoords="axes fraction", fontsize=15,
                fontweight="bold", bbox=sin_borde)
    ax.annotate(f"{_fmt(sesgo, 2)}%", xy=(1.03, 0.35), xycoords="axes fraction",
                fontsize=15, color="red", fontweight="bold", bbox=sin_borde)
    ax.grid(color="gray", linestyle="-", linewidth=0.5)
    fig.tight_layout()


def grafico_cuss(fig, bd_rma, incluir_cuci):
    titulo = "CuCi vs CUSS" if incluir_cuci else \
        f"CUSS {cfg.LAB_EXTERNO} vs SGS Toromocho"
    if "CUOX" not in bd_rma:
        return _sin_datos(fig, titulo)
    d = bd_rma.dropna(subset=["CUOX", "CuSS_ct"]).sort_values("SAMPLE_ID")
    if d.empty:
        return _sin_datos(fig, titulo)
    series = [("CuSS_ct", "orange", "CuSS% Certimin", "CuSS_Cert")]
    if incluir_cuci and "CuCi_ct" in d:
        series.append(("CuCi_ct", "red", "CuCi% Certimin", "CuCi_Cert"))
    series.append(("CUOX", "blue", "CuSS% SGS Toromocho", "CuSS_Toro"))
    ax = fig.add_subplot(111)
    for col, color, nombre, corto in series:
        ax.plot(d["SAMPLE_ID"], d[col], color=color, zorder=2)
        puntos = ax.scatter(d["SAMPLE_ID"], d[col], color=color, label=nombre, zorder=3)
        _tooltip(fig, puntos, lambda i, c=col, n=corto: (
            f"SAMPLE_ID: {d['SAMPLE_ID'].iloc[i]}\n{n}: {_fmt(d[c].iloc[i])}"))
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.07), shadow=True, ncol=3)
    ax.set_title(titulo)
    ax.set_xlabel("Muestras")
    ax.set_ylabel("%Cu Valores")
    ax.grid(True)
    fig.tight_layout()
