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
    if eg.clasico():
        return clasicos.grafico_lpd(fig, er, e, p)
    titulo = f"Error relativo vs ley promedio (duplicados de pulpa) - {e}"
    d = er[er.elem == e].dropna(subset=["ER", "promedio"])
    d = d[d.promedio > 0]
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig, derecha=0.95)
    pt = eg.puntos(ax, d.promedio, d.ER, eg.AZUL)
    _tooltip(fig, pt, lambda i: f"{d.COD_LAB.iloc[i]}\nprom {_f(d.promedio.iloc[i])}  ER {_f(d.ER.iloc[i], 1)} %")
    ax.set_xscale("log")
    ax.axvline(p["LD"][e], color=eg.SUAVE, linestyle=":", linewidth=eg.lw(1.3), zorder=2)
    ax.axvline(p["LPD"][e], color=eg.ROJO, linestyle="--", linewidth=eg.lw(1.3), zorder=2)
    for x, texto, c in ((p["LD"][e], f"LD {_f(p['LD'][e])}", eg.SUAVE), (p["LPD"][e], f"LPD {_f(p['LPD'][e])}", eg.ROJO)):
        ax.annotate(texto, xy=(x, 1), xycoords=("data", "axes fraction"), xytext=(4, -10), textcoords="offset points",
                    fontsize=eg.fs(8), color=c, va="top")
    ax.set_xlabel(f"Promedio del par ({dp.UNIDAD[e]}, escala log)")
    ax.set_ylabel("Error relativo (%)")
    eg.cabecera(fig, titulo, "ER = |original − duplicado| / promedio × 100", [(f"Pares {len(d)}", eg.SUAVE)])
    eg.pie(fig, "Apoyo para definir el LPD")


def grafico_densidad_grupo(fig, df, grupo_col, grupo, nombre, iteracion=2, col="sg"):
    """SG de las muestras de un grupo (alteracion o litologia) con media y bandas ±2SD/±3SD.
    Las bandas son las que DECIDEN la exclusion de esa iteracion: 1.a iteracion = estadisticos de los datos originales;
    2.a = estadisticos de las que sobrevivieron a la 1.a. En rojo, lo excluido en esa iteracion; en gris, lo excluido antes."""
    if eg.clasico():
        return clasicos.grafico_densidad_grupo(fig, df, grupo_col, grupo, nombre, iteracion, col)
    import dd_densidad as dd
    marc = dd.marcar_descartes(df, grupo_col, col, iteracion)
    previa = dd.marcar_descartes(df, grupo_col, col, max(iteracion - 1, 0)).descartada if iteracion > 1 else pd.Series(False, index=marc.index)
    marc = marc.assign(_previa=previa)
    s = marc[marc[grupo_col] == grupo].reset_index(drop=True)
    base = dd.resumen_por_iteracion(df, grupo_col, col, max(iteracion - 1, 0)).set_index("grupo")       # estadisticos que fijan las bandas
    final = dd.resumen_por_iteracion(df, grupo_col, col, iteracion).set_index("grupo")
    if s.empty or grupo not in base.index:
        return _sin_datos(fig, nombre)
    r = base.loc[grupo]
    ax = eg.preparar(fig)
    x = np.arange(1, len(s) + 1)
    excl = s.descartada.values
    anter = s._previa.values.astype(bool)
    nueva = excl & ~anter
    ok = ~excl
    rotulos = [(r.Media, f"Media {r.Media:.3f}", eg.VERDE)]
    if pd.notna(r.SD):
        eg.banda(ax, r["-3SD"], r["+3SD"], eg.ROJO, 0.02)
        eg.banda(ax, r["-2SD"], r["+2SD"], eg.AMBAR, 0.04)
        for k, c in (("2SD", eg.AMBAR), ("3SD", eg.ROJO)):
            for sg_ in ("+", "-"):
                ax.axhline(r[sg_ + k], color=c, linestyle="--", linewidth=eg.lw(1), zorder=2)
                rotulos.append((r[sg_ + k], ("+" if sg_ == "+" else "−") + k, c))
    ax.axhline(r.Media, color=eg.VERDE, linewidth=eg.lw(1.4), zorder=2)
    eg.puntos(ax, x[ok], s[col][ok], eg.AZUL)
    if anter.any():
        ax.scatter(x[anter], s[col][anter], s=eg.s(40), marker="x", color=eg.SUAVE, linewidth=eg.lw(1.3), zorder=3)
    if nueva.any():
        eg.puntos(ax, x[nueva], s[col][nueva], eg.ROJO, tam=48, zorder=4)
    ax.margins(x=0.02)
    eg.etiquetas_sin_solape(ax, rotulos)
    ax.set_xlabel("Muestra")
    ax.set_ylabel("SG (g/cm³)")
    detalle = f"{len(s)} muestras · {int(nueva.sum())} excluidas en esta iteración" + (f" · {int(anter.sum())} ya excluidas antes" if anter.any() else "")
    eg.cabecera(fig, nombre, detalle, [(f"N usado {int(final.loc[grupo, 'N usado'])}", eg.SUAVE)])
    pie = {0: "Datos originales (sin exclusiones)", 1: "Rojo: fuera de ±3SD de los datos originales (excluidas en la 1.ª iteración)",
           2: "Bandas con las muestras que quedaron tras la 1.ª iteración · rojo: excluidas en la 2.ª · gris ✕: excluidas en la 1.ª"}[min(int(iteracion), 2)]
    eg.pie(fig, pie)


# ----------------------------------------------------------------- Round Robin
def grafico_round_robin(fig, d, estandar, e, divisor, unidad):
    if eg.clasico():
        return clasicos.grafico_round_robin(fig, d, estandar, e, divisor, unidad)
    titulo = f"Round Robin - {estandar} - {e}"
    x = d[(d.ESTANDAR == estandar) & (d.Elemento == e)]
    if x.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig)
    f = x.iloc[0]
    m, s2, s3 = f["Mean"] / divisor, f["Mean +2SD"] / divisor, f["Mean + 3SD"] / divisor
    eg.banda(ax, m - (s3 - m), s3, eg.ROJO, 0.02)
    eg.banda(ax, m - (s2 - m), s2, eg.AMBAR, 0.04)
    ax.axhline(m, color=eg.VERDE, linewidth=eg.lw(1.4), zorder=2)
    rotulos = [(m, f"Media {_f(m)}", eg.VERDE)]
    for col, c, nombre in (("Mean +2SD", eg.AMBAR, "+2SD"), ("Mean -2SD", eg.AMBAR, "−2SD"),
                           ("Mean + 3SD", eg.ROJO, "+3SD"), ("Mean -3SD", eg.ROJO, "−3SD")):
        ax.axhline(f[col] / divisor, color=c, linestyle="--", linewidth=eg.lw(1), zorder=2)
        rotulos.append((f[col] / divisor, nombre, c))
    labs = list(dict.fromkeys(x["Lab Code"]))
    rng = np.random.default_rng(1)
    for i, lab in enumerate(labs):
        v = x[x["Lab Code"] == lab].Valor / divisor
        eg.puntos(ax, i + rng.uniform(-0.12, 0.12, len(v)), v, eg.AZUL, tam=20)
        ax.hlines(v.mean(), i - 0.3, i + 0.3, color=eg.TINTA, linewidth=eg.lw(2), zorder=4)
    ax.set_xticks(range(len(labs)))
    ax.set_xticklabels(labs)
    ax.grid(axis="x", visible=False)
    lo, hi = min(f["Mean -3SD"] / divisor, (x.Valor / divisor).min()), max(s3, (x.Valor / divisor).max())
    ax.set_ylim(lo - 0.03 * (hi - lo), hi + 0.03 * (hi - lo))
    eg.etiquetas_sin_solape(ax, rotulos)
    ax.set_xlabel("Laboratorio")
    ax.set_ylabel(f"{e} ({unidad})")
    eg.cabecera(fig, titulo, "Resultados de cada laboratorio frente al consenso", [(f"{len(labs)} laboratorios", eg.SUAVE)])
    eg.pie(fig, "Línea negra: media del laboratorio")


# --------------------------------------------------------------------- densidad
def grafico_densidad(fig, df, grupo_col, nombres, iteracion=2, col="sg"):
    """SG por grupo: puntos usados, descartados (rojo), media y bandas ±2SD/±3SD."""
    if eg.clasico():
        return clasicos.grafico_densidad(fig, df, grupo_col, nombres, iteracion, col)
    import dd_densidad as dd
    titulo = "Densidad (SG) por " + ("alteración" if grupo_col == "alter" else "litología")
    if df.empty:
        return _sin_datos(fig, titulo)
    marc = dd.marcar_descartes(df, grupo_col, col, iteracion)
    resumen = dd.resumen_por_iteracion(df, grupo_col, col, iteracion).set_index("grupo")
    grupos = sorted(resumen.index)
    h = fig.get_figheight()
    ax = eg.preparar(fig, derecha=0.97, bajo=1.9 if h < 6 else 1.7)
    rng = np.random.default_rng(1)
    for i, g in enumerate(grupos):
        s = marc[marc[grupo_col] == g]
        jit = i + rng.uniform(-0.22, 0.22, len(s))
        eg.puntos(ax, jit[~s.descartada.values], s[~s.descartada][col], eg.AZUL, tam=12, alpha=0.8)
        if s.descartada.any():
            eg.puntos(ax, jit[s.descartada.values], s[s.descartada][col], eg.ROJO, tam=36, zorder=4)
        r = resumen.loc[g]
        if pd.notna(r.SD):
            ax.vlines(i, r["-3SD"], r["+3SD"], color=eg.ROJO, linewidth=eg.lw(1), alpha=0.5, zorder=2)
            ax.vlines(i, r["-2SD"], r["+2SD"], color=eg.AMBAR, linewidth=eg.lw(4), alpha=0.35, zorder=2)
        ax.hlines(r.Media, i - 0.3, i + 0.3, color=eg.TINTA, linewidth=eg.lw(2), zorder=5)
    ax.set_xticks(range(len(grupos)))
    ax.set_xticklabels([f"{str(nombres.get(g, g))[:24]}\n(N={int(resumen.loc[g, 'N usado'])})" for g in grupos],
                       fontsize=eg.fs(7.5), rotation=40, ha="right")
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("SG (g/cm³)")
    etiqueta = ("Original", "1.ª iteración", "2.ª iteración")[iteracion]
    eg.cabecera(fig, f"{titulo} - {etiqueta}", "Distribución por grupo", [(f"{len(grupos)} grupos", eg.SUAVE)])
    eg.pie(fig, "Negro: media · Ámbar: ±2SD · Rojo: ±3SD · Puntos rojos: descartados")
