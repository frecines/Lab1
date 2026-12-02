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
    titulo = f"{dp.CORTO[tipo]} - {e}"
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = fig.add_subplot(111)
    ok, mal = d[~d.error], d[d.error]
    if len(ok):
        pt = ax.scatter(ok.x, ok.y, s=22, color=AZUL, label="Dentro de la hipérbola", zorder=3)
        _tooltip(fig, pt, lambda i: f"{ok.COD_LAB.iloc[i]} (padre {ok.PARENT.iloc[i]})\n"
                                    f"mín {_f(ok.x.iloc[i])}  máx {_f(ok.y.iloc[i])}")
    if len(mal):
        pt = ax.scatter(mal.x, mal.y, s=30, marker="x", color=ROJO, label="Error", zorder=4)
        _tooltip(fig, pt, lambda i: f"{mal.COD_LAB.iloc[i]} (padre {mal.PARENT.iloc[i]})\n"
                                    f"mín {_f(mal.x.iloc[i])}  máx {_f(mal.y.iloc[i])}")
    xmax = float(max(d.x.max(), d.y.max()))
    ax.plot([0, xmax], [0, xmax], color="#111827", linewidth=1, label="y = x")
    cx, cy = dc.curva_hiperbolica(tipo, e, p, xmax)
    ax.plot(cx, cy, color=ROJO, linewidth=1.3, label="Hipérbola (límite de error)")
    n, fallas = len(d), int(d.error.sum())
    te = fallas / n * 100
    e_pct, F = p["DUP"][tipo]
    _cuadro(ax, [f"N = {n}   Errores = {fallas}", f"TE = {te:.2f} %  ({dc.clase_te(te)})",
                 f"e = {_f(e_pct)} %   F = {_f(F)}   LPD = {_f(p['LPD'][e])}"])
    ax.set_title(titulo, fontsize=13, pad=14)
    ax.set_xlabel(f"Mínimo del par ({dp.UNIDAD[e]})")
    ax.set_ylabel(f"Máximo del par ({dp.UNIDAD[e]})")
    ax.legend(loc="lower right", fontsize=8, frameon=False)
    _estilo(ax)
    fig.tight_layout()


# -------------------------------------------------------------------- blancos
def grafico_blancos(fig, d, tipo, e, p):
    titulo = f"{dp.CORTO[tipo]} - {e}"
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = fig.add_subplot(111)
    x = np.arange(1, len(d) + 1)
    ax.plot(x, d.valor, color="#9CA3AF", linewidth=0.8, zorder=2)
    ok, mal = ~d.error.values, d.error.values
    pt = ax.scatter(x[ok], d.valor[ok], s=20, color=AZUL, label="OK", zorder=3)
    _tooltip(fig, pt, lambda i, s=d[ok]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
    if mal.any():
        pt = ax.scatter(x[mal], d.valor[mal], s=30, color=ROJO, label="Error (≥ límite)", zorder=4)
        _tooltip(fig, pt, lambda i, s=d[mal]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
    limite = float(d.limite.iloc[0])
    ax.axhline(limite, color=ROJO, linestyle="--", linewidth=1.2,
               label=f"Límite seguro = {p['FC_BLANCO'][tipo]} × LPD = {_f(limite)}")
    ax.axhline(p["LD"][e], color=GRIS, linestyle=":", linewidth=1, label=f"LD = {_f(p['LD'][e])}")
    n, fallos = len(d), int(d.error.sum())
    te = fallos / n * 100
    _cuadro(ax, [f"N = {n}   Fallos = {fallos}", f"TE = {te:.2f} %  ({dc.clase_blanco(te)})"],
            xy=(0.98, 0.97), ha="right")
    ax.set_title(titulo, fontsize=13, pad=14)
    ax.set_xlabel("Muestras en orden de envío")
    ax.set_ylabel(f"{e} ({dp.UNIDAD[e]})")
    ax.legend(loc="upper left", fontsize=8, frameon=False)
    _estilo(ax)
    fig.tight_layout()


# ------------------------------------------------------------------ estandares
def grafico_estandar(fig, d, tipo, e, p, exactitud=None):
    titulo = f"{dp.CORTO[tipo]} ({dp.NOMBRE_STD[tipo]}) - {e}"
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = fig.add_subplot(111)
    ax.plot(d.orden, d.valor, color="#9CA3AF", linewidth=0.8, zorder=2)
    normal = ~(d.a | d.b | d.c)
    sosp = (d.a | d.c) & ~d.b
    pt = ax.scatter(d.orden[normal], d.valor[normal], s=20, color=AZUL, label="OK", zorder=3)
    _tooltip(fig, pt, lambda i, s=d[normal]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
    if sosp.any():
        pt = ax.scatter(d.orden[sosp], d.valor[sosp], s=30, color=NARANJA,
                        label="Sospechoso (±2SD)", zorder=4)
        _tooltip(fig, pt, lambda i, s=d[sosp]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
    if d.b.any():
        pt = ax.scatter(d.orden[d.b], d.valor[d.b], s=36, color=ROJO, label="Outlier (±3SD)", zorder=5)
        _tooltip(fig, pt, lambda i, s=d[d.b]: f"{s.COD_LAB.iloc[i]}\nvalor {_f(s.valor.iloc[i])}")
    f = d.iloc[0]
    for valor, color, estilo, nombre in (
            (f.BV, "#111827", "-", f"B.V. = {_f(f.BV)}"), (f.media, VERDE, "-", f"Media = {_f(f.media)}"),
            (f.mas2, NARANJA, "--", "±2SD"), (f.menos2, NARANJA, "--", None),
            (f.mas3, ROJO, "--", "±3SD"), (f.menos3, ROJO, "--", None)):
        ax.axhline(valor, color=color, linestyle=estilo, linewidth=1.1, label=nombre)
    lineas = [f"N = {len(d)}   Outliers (MFC) = {int(d.b.sum())}"]
    if exactitud is not None and len(exactitud):
        r = exactitud.iloc[0]
        lineas.append(f"Sesgo = {r.sesgo:.2f} %  ({r.clase})   CV = {r.CV:.2f} %")
    _cuadro(ax, lineas, xy=(0.98, 0.03), va="bottom", ha="right")
    ax.set_title(titulo, fontsize=13, pad=14)
    ax.set_xlabel("Muestras en orden de envío")
    ax.set_ylabel(f"{e} ({dp.UNIDAD[e]})")
    ax.legend(loc="upper left", fontsize=8, ncol=3, frameon=False)
    _estilo(ax)
    fig.tight_layout()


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
