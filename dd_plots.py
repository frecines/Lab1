# -*- coding: utf-8 -*-
"""
Graficos QAQC de perforacion diamantina.

Cada funcion dibuja sobre una matplotlib.figure.Figure ya creada (la interfaz web
la prepara con `fig._tips` para registrar los tooltips); las
figuras para exportar marcan `fig.estatica = True` y no los necesitan).

@author: frecines
"""
import numpy as np
import pandas as pd

import dd_calc as dc
import dd_params as dp
import dd_plots_clasico as clasicos
import estilo_graficos as eg

AZUL, ROJO, NARANJA, VERDE = "#2F6FB0", "#D1332E", "#E08A00", "#2E8B57"
GRIS = "#6B7280"
CAJA = dict(boxstyle="round,pad=0.35", edgecolor="#374151", facecolor="#F3F4F6")


def _tooltip(fig, artista, texto):
    """Registra el artista para los tooltips de la interfaz web: `texto(i)` recibe el
    indice del punto. Las figuras para exportar (sin `fig._tips`) no los necesitan."""
    tips = getattr(fig, "_tips", None)
    if tips is not None:
        tips.append((artista, texto))


def _sin_datos(fig, titulo, motivo="Sin datos para este control y elemento"):
    ax = fig.add_subplot(111)
    ax.set_title(titulo, fontsize=13, pad=14)
    ax.text(0.5, 0.5, motivo, ha="center", va="center", fontsize=12, color=GRIS,
            transform=ax.transAxes)
    ax.set_axis_off()


def _f(v, dec=4):
    return "-" if v is None or pd.isna(v) else f"{v:.{dec}f}".rstrip("0").rstrip(".")


def _cuadro(ax, lineas, xy=(0.02, 0.97), va="top", ha="left"):
    ax.text(xy[0], xy[1], "\n".join(lineas), transform=ax.transAxes, fontsize=9, va=va, ha=ha,
            bbox=CAJA, zorder=10)


def _estilo(ax):
    ax.grid(color="#D1D5DB", linewidth=0.6)
    ax.set_axisbelow(True)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)


# ------------------------------------------------------------------ duplicados
def grafico_duplicados(fig, d, tipo, e, p):
    if eg.clasico():
        return clasicos.grafico_duplicados(fig, d, tipo, e, p)
    titulo = f"{dp.CORTO[tipo]} - {e}"
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig, derecha=0.965)
    ok, mal = d[~d.error], d[d.error]
    xmax = float(max(d.x.max(), d.y.max()))
    cx, cy = dc.curva_hiperbolica(tipo, e, p, xmax)
    if eg.ACTUAL["sombreado"]:
        ax.fill_between(cx, cx, cy, color=eg.AZUL, alpha=eg.alfa(0.04), lw=0, zorder=0)
    ax.plot([0, xmax], [0, xmax], color=eg.SUAVE, linewidth=eg.lw(1), linestyle="--", zorder=1)
    ax.plot(cx, cy, color=eg.ROJO, linewidth=eg.lw(1.4), zorder=2)
    if len(ok):
        pt = eg.puntos(ax, ok.x, ok.y, eg.AZUL)
        _tooltip(fig, pt, lambda i: f"{ok.COD_LAB.iloc[i]} (padre {ok.PARENT.iloc[i]})\n"
                                    f"mín {_f(ok.x.iloc[i])}  máx {_f(ok.y.iloc[i])}")
    if len(mal):
        pt = ax.scatter(mal.x, mal.y, s=eg.s(46), facecolor="none", edgecolor=eg.ROJO,
                        linewidth=eg.lw(1.3), zorder=4)
        _tooltip(fig, pt, lambda i: f"{mal.COD_LAB.iloc[i]} (padre {mal.PARENT.iloc[i]})\n"
                                    f"mín {_f(mal.x.iloc[i])}  máx {_f(mal.y.iloc[i])}")
    n, fallas = len(d), int(d.error.sum())
    te = fallas / n * 100
    clase = dc.clase_te(te)
    e_pct, F = p["DUP"][tipo]
    ax.set_xlim(0, xmax * 1.03)
    ax.set_ylim(0, max(float(np.nanmax(cy)), xmax) * 1.03)
    ax.annotate("límite hiperbólico", xy=(0.97, 0.97), xycoords="axes fraction", ha="right", va="top",
                fontsize=eg.fs(8), color=eg.ROJO)
    ax.set_xlabel(f"Valor menor del par ({dp.UNIDAD[e]})")
    ax.set_ylabel(f"Valor mayor del par ({dp.UNIDAD[e]})")
    eg.cabecera(fig, f"{titulo}", f"Método hiperbólico · e = {_f(e_pct)} % · F = {_f(F)} · LPD = {_f(p['LPD'][e])}",
                [(f"TE {te:.1f} %", eg.CLASE.get(clase, eg.SUAVE)), (clase, eg.CLASE.get(clase, eg.SUAVE)),
                 (f"N {n}", eg.SUAVE)])
    eg.pie(fig, f"{fallas} errores de {n} pares")


# -------------------------------------------------------------------- blancos
def grafico_blancos(fig, d, tipo, e, p):
    if eg.clasico():
        return clasicos.grafico_blancos(fig, d, tipo, e, p)
    titulo = f"{dp.CORTO[tipo]} - {e}"
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig)
    x = np.arange(1, len(d) + 1)
    limite = float(d.limite.iloc[0])
    techo = max(float(d.valor.max()), limite) * 1.15
    eg.banda(ax, limite, techo, eg.ROJO, 0.03)
    ax.axhline(limite, color=eg.ROJO, linestyle="--", linewidth=eg.lw(1.3), zorder=2)
    ax.vlines(x, 0, d.valor, color="#C9D3E0", linewidth=eg.lw(1), zorder=1)
    ok, mal = ~d.error.values, d.error.values
    pt = eg.puntos(ax, x[ok], d.valor[ok], eg.AZUL)
    _tooltip(fig, pt, lambda i, s=d[ok]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
    if mal.any():
        pt = eg.puntos(ax, x[mal], d.valor[mal], eg.ROJO, tam=55, zorder=4)
        _tooltip(fig, pt, lambda i, s=d[mal]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
        for xi, r in zip(x[mal], d[d.error].itertuples()):
            eg.rotular(ax, xi, r.valor, r.COD_LAB, dx=5, dy=6)
    ax.set_ylim(0, techo)
    eg.etiquetas_sin_solape(ax, [(limite, f"Límite {_f(limite)}", eg.ROJO), (p["LD"][e], f"LD {_f(p['LD'][e])}", eg.SUAVE)])
    n, fallos = len(d), int(d.error.sum())
    te = fallos / n * 100
    clase = dc.clase_blanco(te)
    ax.set_xlabel("Muestras en orden de envío")
    ax.set_ylabel(f"{e} ({dp.UNIDAD[e]})")
    eg.cabecera(fig, titulo, f"Límite seguro = {p['FC_BLANCO'][tipo]} × LPD = {_f(limite)} {dp.UNIDAD[e]}",
                [(f"TE {te:.1f} %", eg.CLASE.get(clase, eg.SUAVE)), (clase, eg.CLASE.get(clase, eg.SUAVE)),
                 (f"N {n}", eg.SUAVE)])
    eg.pie(fig, f"{fallos} fallos de {n} blancos")


# ------------------------------------------------------------------ estandares
def grafico_estandar(fig, d, tipo, e, p, exactitud=None):
    if eg.clasico():
        return clasicos.grafico_estandar(fig, d, tipo, e, p, exactitud)
    titulo = f"{dp.CORTO[tipo]} ({dp.NOMBRE_STD[tipo]}) - {e}"
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig)
    f = d.iloc[0]
    eg.banda(ax, f.menos3, f.mas3, eg.ROJO, 0.02)
    eg.banda(ax, f.menos2, f.mas2, eg.AMBAR, 0.04)
    ax.axhline(f.media, color=eg.VERDE, linewidth=eg.lw(1.4), zorder=2)
    for v, c in ((f.mas2, eg.AMBAR), (f.menos2, eg.AMBAR), (f.mas3, eg.ROJO), (f.menos3, eg.ROJO)):
        ax.axhline(v, color=c, linestyle="--", linewidth=eg.lw(1), zorder=2)
    if pd.notna(f.BV):
        ax.axhline(f.BV, color=eg.TINTA, linestyle=":", linewidth=eg.lw(1.1), zorder=2)
    ax.plot(d.orden, d.valor, color="#B8BEC8", linewidth=eg.lw(0.9), zorder=2)
    normal = ~(d.a | d.b | d.c)
    sosp = (d.a | d.c) & ~d.b
    pt = eg.puntos(ax, d.orden[normal], d.valor[normal], eg.AZUL)
    _tooltip(fig, pt, lambda i, s=d[normal]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
    if sosp.any():
        pt = eg.puntos(ax, d.orden[sosp], d.valor[sosp], eg.AMBAR, tam=40, zorder=4)
        _tooltip(fig, pt, lambda i, s=d[sosp]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
    if d.b.any():
        pt = eg.puntos(ax, d.orden[d.b], d.valor[d.b], eg.ROJO, tam=58, zorder=5)
        _tooltip(fig, pt, lambda i, s=d[d.b]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
        for r in d[d.b].itertuples():
            eg.rotular(ax, r.orden, r.valor, r.COD_LAB)
    ax.margins(x=0.01)
    amp = (f.mas3 - f.menos3) if pd.notna(f.mas3 - f.menos3) and f.mas3 != f.menos3 else max(abs(f.media) * 0.1, 1e-6)
    lo, hi = min(d.valor.min(), f.menos3), max(d.valor.max(), f.mas3)
    if np.isfinite(lo) and np.isfinite(hi):
        ax.set_ylim(lo - 0.02 * amp, hi + 0.02 * amp)
    rotulos = [(f.media, f"Media {_f(f.media)}", eg.VERDE), (f.mas2, "+2SD", eg.AMBAR), (f.menos2, "−2SD", eg.AMBAR),
               (f.mas3, "+3SD", eg.ROJO), (f.menos3, "−3SD", eg.ROJO)]
    if pd.notna(f.BV):
        rotulos.append((f.BV, f"BV {_f(f.BV)}", eg.TINTA))
    eg.etiquetas_sin_solape(ax, rotulos)
    ax.set_xlabel("Muestras en orden de envío")
    ax.set_ylabel(f"{e} ({dp.UNIDAD[e]})")
    chips = []
    sub = f"Carta de control · {len(d)} muestras"
    if exactitud is not None and len(exactitud):
        r = exactitud.iloc[0]
        c = eg.CLASE.get(r.clase, eg.SUAVE)
        chips = [(f"Sesgo {r.sesgo:.2f} %", c), (r.clase, c), (f"CV {r.CV:.2f} %", eg.AZUL),
                 (f"MFC {int(d.b.sum())}", eg.AMBAR if d.b.sum() else eg.VERDE)]
        sub += f" · B.V. {_f(f.BV)}"
    eg.cabecera(fig, titulo, sub, chips)
    eg.pie(fig, "Naranja: sospechoso (±2SD) · Rojo: fuera de control (±3SD)")


# ------------------------------------------------------------------------- LPD
def grafico_lpd(fig, er, e, p):
    """Apoyo para el LPD: error relativo de cada par de pulpa contra su promedio."""
    titulo = f"Error relativo vs ley promedio (duplicados de pulpa) - {e}"
    d = er[er.elem == e].dropna(subset=["ER", "promedio"])
    d = d[d.promedio > 0]
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = fig.add_subplot(111)
    pt = ax.scatter(d.promedio, d.ER, s=20, color=AZUL, zorder=3)
    _tooltip(fig, pt, lambda i: f"{d.COD_LAB.iloc[i]}\nprom {_f(d.promedio.iloc[i])}  "
                                f"ER {_f(d.ER.iloc[i], 1)} %")
    ax.set_xscale("log")
    ax.axvline(p["LD"][e], color=GRIS, linestyle=":", linewidth=1.3, label=f"LD = {_f(p['LD'][e])}")
    ax.axvline(p["LPD"][e], color=ROJO, linestyle="--", linewidth=1.3,
               label=f"LPD (parámetro) = {_f(p['LPD'][e])}")
    _cuadro(ax, [f"Pares = {len(d)}", "ER = |orig − dup| / promedio × 100"])
    ax.set_title(titulo, fontsize=12, pad=14)
    ax.set_xlabel(f"Promedio del par ({dp.UNIDAD[e]}, escala log)")
    ax.set_ylabel("Error relativo (%)")
    ax.legend(loc="upper right", fontsize=8, frameon=False)
    _estilo(ax)
    fig.tight_layout()


def grafico_densidad_grupo(fig, df, grupo_col, grupo, nombre, iteracion=2, col="sg"):
    """SG de las muestras de un solo grupo (alteracion o litologia), con media y bandas ±2SD/±3SD."""
    import dd_densidad as dd
    marc = dd.marcar_descartes(df, grupo_col, col, iteracion)
    s = marc[marc[grupo_col] == grupo].reset_index(drop=True)
    resumen = dd.resumen_por_iteracion(df, grupo_col, col, iteracion).set_index("grupo")
    if s.empty or grupo not in resumen.index:
        return _sin_datos(fig, nombre)
    r = resumen.loc[grupo]
    ax = fig.add_subplot(111)
    x = np.arange(1, len(s) + 1)
    ok = ~s.descartada.values
    ax.scatter(x[ok], s[col][ok], s=22, color=AZUL, zorder=3, label="Muestras usadas")
    if (~ok).any():
        ax.scatter(x[~ok], s[col][~ok], s=40, color=ROJO, zorder=4, label="Descartadas")
    ax.axhline(r.Media, color="#111827", linewidth=1.8, label=f"Media = {r.Media:.3f}")
    if pd.notna(r.SD):
        ax.axhline(r["+2SD"], color=NARANJA, linestyle="--", linewidth=1.2, label="±2SD")
        ax.axhline(r["-2SD"], color=NARANJA, linestyle="--", linewidth=1.2)
        ax.axhline(r["+3SD"], color=ROJO, linestyle=":", linewidth=1.2, label="±3SD")
        ax.axhline(r["-3SD"], color=ROJO, linestyle=":", linewidth=1.2)
    ax.set_title(f"{nombre} (N = {int(r['N usado'])})", fontsize=12, pad=12)
    ax.set_xlabel("Muestra")
    ax.set_ylabel("SG (g/cm³)")
    ax.legend(loc="upper right", fontsize=8, ncol=3, frameon=False)
    _estilo(ax)
    fig.tight_layout()


# ----------------------------------------------------------------- Round Robin
def grafico_round_robin(fig, d, estandar, e, divisor, unidad):
    titulo = f"Round Robin - {estandar} - {e}"
    x = d[(d.ESTANDAR == estandar) & (d.Elemento == e)]
    if x.empty:
        return _sin_datos(fig, titulo)
    ax = fig.add_subplot(111)
    labs = list(dict.fromkeys(x["Lab Code"]))
    for i, lab in enumerate(labs):
        v = x[x["Lab Code"] == lab].Valor / divisor
        ax.scatter([i] * len(v), v, s=18, color=AZUL, zorder=3)
        ax.scatter([i], [v.mean()], marker="_", s=320, color="#111827", zorder=4)
    f = x.iloc[0]
    for col, color, estilo, nombre in (("Mean", VERDE, "-", "Media"), ("Mean +2SD", NARANJA, "--", "±2SD"),
                                       ("Mean -2SD", NARANJA, "--", None), ("Mean + 3SD", ROJO, "--", "±3SD"),
                                       ("Mean -3SD", ROJO, "--", None)):
        ax.axhline(f[col] / divisor, color=color, linestyle=estilo, linewidth=1.1, label=nombre)
    ax.set_xticks(range(len(labs)))
    ax.set_xticklabels(labs)
    ax.set_ylabel(f"{e} ({unidad})")
    ax.set_title(titulo, fontsize=13, pad=14)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, fontsize=8, frameon=False)
    _estilo(ax)
    fig.tight_layout()


# --------------------------------------------------------------------- densidad
def grafico_densidad(fig, df, grupo_col, nombres, iteracion=2, col="sg"):
    """SG por grupo: puntos usados, descartados (rojo), media y bandas ±2SD/±3SD."""
    import dd_densidad as dd
    titulo = "Densidad (SG) por " + ("alteración" if grupo_col == "alter" else "litología")
    if df.empty:
        return _sin_datos(fig, titulo)
    marc = dd.marcar_descartes(df, grupo_col, col, iteracion)
    resumen = dd.resumen_por_iteracion(df, grupo_col, col, iteracion).set_index("grupo")
    grupos = sorted(resumen.index)
    ax = fig.add_subplot(111)
    rng = np.random.default_rng(1)
    for i, g in enumerate(grupos):
        s = marc[marc[grupo_col] == g]
        jit = i + rng.uniform(-0.22, 0.22, len(s))
        ax.scatter(jit[~s.descartada.values], s[~s.descartada][col], s=12, color=AZUL, alpha=0.75, zorder=3)
        if s.descartada.any():
            ax.scatter(jit[s.descartada.values], s[s.descartada][col], s=30, color=ROJO, zorder=4)
        r = resumen.loc[g]
        if pd.notna(r.SD):
            ax.vlines(i, r["-3SD"], r["+3SD"], color=ROJO, linewidth=1, zorder=2)
            ax.vlines(i, r["-2SD"], r["+2SD"], color=NARANJA, linewidth=4, alpha=0.7, zorder=2)
        ax.hlines(r.Media, i - 0.3, i + 0.3, color="#111827", linewidth=2, zorder=5)
    ax.set_xticks(range(len(grupos)))
    ax.set_xticklabels([f"{nombres.get(g, g)}\n(N={int(resumen.loc[g, 'N usado'])})" for g in grupos],
                       fontsize=8, rotation=0)
    ax.set_ylabel("SG (g/cm³)")
    etiqueta = ("Original", "1.ª iteración", "2.ª iteración")[iteracion]
    ax.set_title(f"{titulo} - {etiqueta}", fontsize=13, pad=14)
    _cuadro(ax, ["Negro: media", "Naranja: ±2SD   Rojo: ±3SD", "Puntos rojos: descartados"],
            xy=(0.99, 0.03), va="bottom", ha="right")
    _estilo(ax)
    fig.tight_layout()
