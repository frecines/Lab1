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


def _tip(fig, artista, texto):
    """Registra un artista para los tooltips de la interfaz (`texto(i)` recibe el indice del punto)."""
    tips = getattr(fig, "_tips", None)
    if tips is not None:
        tips.append((artista, texto))


def _id(ids, i):
    return "" if ids is None else f"{ids[i]}\n"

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


def matriz(fig, t, filas, columnas, valor, titulo, subtitulo="", pie="", fmt="{:.1f}%", destinos=None):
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
            parche = FancyBboxPatch((j + 0.06, n - 1 - i + 0.08), 0.88, 0.84, boxstyle="round,pad=0,rounding_size=0.08",
                                    fc=eg.color_clase(r["clase"].iloc[0]), alpha=0.9, ec="none")
            ax.add_patch(parche)
            if destinos is not None and getattr(fig, "_celdas", None) is not None and (f, c) in destinos:
                fig._celdas.append((parche, destinos[(f, c)]))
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


def error_por_batch(fig, d, titulo, umbral_ambar=5, umbral_rojo=10, pie="", etiqueta="Batch"):
    """d: pares con columnas BATCH y error (bool)."""
    if d.empty:
        return _sin_datos(fig, titulo)
    g = d.groupby("BATCH").agg(n=("error", "size"), fallas=("error", "sum")).reset_index()
    g["te"] = g.fallas / g.n * 100
    ax = eg.preparar(fig)
    cols = [eg.VERDE if t <= umbral_ambar else eg.AMBAR if t <= umbral_rojo else eg.ROJO for t in g.te]
    ax.bar(g.BATCH.astype(str), g.te, color=cols, width=0.7, zorder=3)
    inv = ax.scatter(np.arange(len(g)), g.te, s=eg.s(60), alpha=0, zorder=5)
    _tip(fig, inv, lambda i: f"{etiqueta} {g.BATCH.iloc[i]}\n{int(g.fallas.iloc[i])} errores de {int(g.n.iloc[i])} pares\nTE {g.te.iloc[i]:.1f} %")
    ax.axhline(umbral_rojo, color=eg.ROJO, linestyle="--", linewidth=eg.lw(1.2))
    ax.axhline(umbral_ambar, color=eg.AMBAR, linestyle="--", linewidth=eg.lw(1))
    total = d.error.mean() * 100
    ax.axhline(total, color=eg.TINTA, linestyle=":", linewidth=eg.lw(1))
    eg.etiquetas_sin_solape(ax, [(umbral_rojo, f"{umbral_rojo} %", eg.ROJO), (umbral_ambar, f"{umbral_ambar} %", eg.AMBAR),
                                 (total, f"Total {total:.1f}%", eg.TINTA)])
    for x, (t, n) in enumerate(zip(g.te, g.n)):
        ax.text(x, t + 0.01 * (g.te.max() or 1), f"{n}", ha="center", va="bottom", fontsize=eg.fs(7), color=eg.SUAVE)
    ax.set_xlabel(f"{etiqueta}  (el número sobre cada barra es el N de pares)")
    ax.set_ylabel("Tasa de error (%)")
    ax.grid(axis="x", visible=False)
    eg.cabecera(fig, titulo, "¿Algún lote empeora? Verde ≤ 5 %, ámbar ≤ 10 %, rojo > 10 %")
    eg.pie(fig, pie)


def _cod(d, i):
    return f"{d['COD_LAB'].iloc[i]}\n" if "COD_LAB" in d else ""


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
    inv = ax.scatter(d.orden, np.where(cp >= cn, cp, -cn), s=eg.s(40), alpha=0, zorder=5)
    _tip(fig, inv, lambda i: f"{_cod(d, i)}Muestra N.º {int(d.orden.iloc[i])}\nC+ {cp[i]:.2f} · C− {cn[i]:.2f}\nz = {z[i]:+.2f}")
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
    for msk, col, tam, zo in ((normal, eg.AZUL, 20, 3), (sosp, eg.AMBAR, 40, 4), (d.b, eg.ROJO, 58, 5)):
        sub = d[msk]
        if len(sub):
            art = eg.puntos(ax, sub.orden, z[msk], col, tam=tam, zorder=zo)
            _tip(fig, art, lambda i, sub=sub, zz=z[msk]: f"{_cod(sub, i)}Muestra N.º {int(sub.orden.iloc[i])}\nvalor {sub.valor.iloc[i]:.4g}\nz = {zz.iloc[i]:+.2f}")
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


def bland_altman(fig, x, y, titulo, unidad, pie="", ids=None):
    """Diferencia relativa (y - x) frente al promedio (control externo vs interno)."""
    x, y = pd.Series(x).astype(float), pd.Series(y).astype(float)
    ok = (x + y > 0) & x.notna() & y.notna()
    x, y = x[ok], y[ok]
    ids = None if ids is None else list(pd.Series(ids)[ok.values] if len(pd.Series(ids)) == len(ok) else ids)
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
    pos = np.arange(len(x))
    for msk, col, tam, zo in ((~fuera.values, eg.AZUL, 22, 3), (fuera.values, eg.ROJO, 50, 4)):
        if msk.any():
            art = eg.puntos(ax, prom[msk], dif[msk], col, tam=tam, zorder=zo)
            idx = pos[msk]
            _tip(fig, art, lambda i, idx=idx: f"{_id(ids, idx[i])}x = {x.iloc[idx[i]]:.4g}  ·  y = {y.iloc[idx[i]]:.4g}\nDiferencia relativa {dif.iloc[idx[i]]:+.1f} %")
    eg.etiquetas_sin_solape(ax, [(mu, f"Sesgo {mu:+.1f}%", eg.VERDE), (mu + 1.96 * sd, "+1.96 SD", eg.AMBAR),
                                 (mu - 1.96 * sd, "−1.96 SD", eg.AMBAR)])
    ax.set_xlabel(f"Promedio de ambos laboratorios ({unidad})")
    ax.set_ylabel("Diferencia relativa (%)")
    eg.cabecera(fig, titulo, "Concordancia entre laboratorio interno y externo",
                [(f"Sesgo {mu:+.1f} %", eg.color_clase("Aceptable" if abs(mu) <= 5 else "Cuestionable" if abs(mu) <= 10 else "Inaceptable")),
                 (f"N {len(x)}", eg.SUAVE)])
    eg.pie(fig, pie)


def precedente_blanco(fig, d, titulo, unidad, pie=""):
    """d: un registro por blanco con `prec` (ley de la muestra anterior), `valor`, `limite` y COD_LAB.
    Los blancos sobre el limite (posible contaminacion) van en rojo, con su codigo y el de la muestra anterior."""
    d = d.dropna(subset=["prec", "valor"]).reset_index(drop=True) if len(d) else d
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig, derecha=0.86)
    limite = float(d.limite.iloc[0])
    techo = max(float(d.valor.max()), limite) * 1.15
    eg.banda(ax, limite, techo, eg.ROJO, 0.03)
    ax.axhline(limite, color=eg.ROJO, linestyle="--", linewidth=eg.lw(1.3), zorder=2)
    mal = (d.valor >= limite).values
    txt = lambda s_: (lambda i: f"{s_.COD_LAB.iloc[i]}" + (f"  (precedente {s_.COD_PREC.iloc[i]})" if "COD_PREC" in s_ else "")   # noqa: E731
                      + f"\nprecedente: {s_.prec.iloc[i]:.4g}\nblanco: {s_.valor.iloc[i]:.4g}"
                      + ("\n⚠ sobre el límite: posible contaminación" if s_.valor.iloc[i] >= limite else ""))
    if (~mal).any():
        ok = d[~mal].reset_index(drop=True)
        _tip(fig, eg.puntos(ax, ok.prec, ok.valor, eg.AZUL), txt(ok))
    if mal.any():
        m = d[mal].reset_index(drop=True)
        _tip(fig, eg.puntos(ax, m.prec, m.valor, eg.ROJO, tam=55, zorder=4), txt(m))
        for r_ in m.itertuples():
            eg.rotular(ax, r_.prec, r_.valor, str(r_.COD_LAB), dx=5, dy=6)
    if len(d) >= 2 and d.prec.nunique() > 1:
        m_, b_ = np.polyfit(d.prec, d.valor, 1)
        x = np.array([d.prec.min(), d.prec.max()])
        ax.plot(x, b_ + m_ * x, color=eg.VERDE, linestyle="--", linewidth=eg.lw(1.3), zorder=2)
    ax.set_ylim(min(0, float(d.valor.min())), techo)
    eg.etiquetas_sin_solape(ax, [(limite, f"Límite {limite:.4g}", eg.ROJO)])
    ax.set_xlabel(f"Ley de la muestra precedente ({unidad})")
    ax.set_ylabel(f"Ley del blanco ({unidad})")
    eg.cabecera(fig, titulo, "¿El blanco se contamina con la ley de la muestra anterior?",
                [(f"Sobre el límite {int(mal.sum())}", eg.ROJO if mal.any() else eg.VERDE), (f"N {len(d)}", eg.SUAVE)])
    eg.pie(fig, pie or "En rojo, los blancos que superan el límite (pase el mouse para ver su código y el de la muestra anterior)")


def historico_estandares(fig, d, titulo, pie=""):
    """d: BATCH, tipo, pct (media del estandar en el batch como % de su valor certificado)."""
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig)
    eg.banda(ax, 95, 105, eg.VERDE, 0.05)
    ax.axhline(100, color=eg.VERDE, linewidth=eg.lw(1.2))
    for v in (95, 105):
        ax.axhline(v, color=eg.AMBAR, linestyle="--", linewidth=eg.lw(1))
    colores = [eg.AZUL, eg.AMBAR, eg.ROJO, eg.VERDE]
    lotes = sorted(pd.unique(pd.to_numeric(d.BATCH, errors="coerce").dropna()))
    pos = {b: i for i, b in enumerate(lotes)}
    for i, (t, g) in enumerate(d.groupby("tipo", sort=False)):
        g = g.assign(_b=pd.to_numeric(g.BATCH, errors="coerce")).dropna(subset=["_b"]).sort_values("_b")
        xs = g._b.map(pos).values
        ax.plot(xs, g.pct, color=colores[i % 4], linewidth=eg.lw(1.6), zorder=2, label=t)
        art = eg.puntos(ax, xs, g.pct, colores[i % 4], tam=26, zorder=3)
        _tip(fig, art, lambda k, g=g, t=t: f"{t}\nBatch {int(g._b.iloc[k])}\nMedia {g.pct.iloc[k]:.1f} % del certificado")
    eg.etiquetas_sin_solape(ax, [(105, "105 %", eg.AMBAR), (100, "100 %", eg.VERDE), (95, "95 %", eg.AMBAR)])
    ax.legend(loc="upper left", frameon=False, fontsize=eg.fs(8.5), ncol=3)
    ax.set_xticks(range(len(lotes)))
    ax.set_xticklabels([str(int(b)) for b in lotes], rotation=60, fontsize=eg.fs(8))
    ax.set_xlim(-0.6, len(lotes) - 0.4)
    ax.set_xlabel("Batch")
    ax.set_ylabel("Media del estándar (% del valor certificado)")
    eg.cabecera(fig, titulo, "Evolución de los estándares batch a batch (banda verde: ±5 %)")
    eg.pie(fig, pie)


def error_relativo(fig, d, titulo, unidad, ld=None, lpd=None, pie=""):
    """d: pares con `promedio`, `ER` (%) y COD_LAB. ld / lpd opcionales (lineas verticales)."""
    d = d.dropna(subset=["promedio", "ER"]) if len(d) else d
    d = d[d.promedio > 0] if len(d) else d
    if d.empty:
        return _sin_datos(fig, titulo)
    ax = eg.preparar(fig, derecha=0.95)
    art = eg.puntos(ax, d.promedio, d.ER, eg.AZUL)
    _tip(fig, art, lambda i: f"{_cod(d, i)}promedio {d.promedio.iloc[i]:.4g}\nerror relativo {d.ER.iloc[i]:.1f} %")
    ax.set_xscale("log")
    marcas = [(v, t, c, ls) for v, t, c, ls in ((ld, "LD", eg.SUAVE, ":"), (lpd, "LPD", eg.ROJO, "--")) if v]
    for v, t, c, ls in marcas:
        ax.axvline(v, color=c, linestyle=ls, linewidth=eg.lw(1.3), zorder=2)
        ax.annotate(f"{t} {v:.4g}", xy=(v, 1), xycoords=("data", "axes fraction"), xytext=(4, -10), textcoords="offset points",
                    fontsize=eg.fs(8), color=c, va="top")
    ax.set_xlabel(f"Promedio del par ({unidad}, escala log)")
    ax.set_ylabel("Error relativo (%)")
    eg.cabecera(fig, titulo, "ER = |original − duplicado| / promedio × 100", [(f"Pares {len(d)}", eg.SUAVE)])
    eg.pie(fig, pie)


def serie_estandar(valores, ids=None):
    """Serie de un estandar (valores en orden) -> DataFrame con orden, valor, media, sd y banderas a/b/c como detalle_estandar."""
    v0 = pd.Series(valores, dtype=float)
    ok = v0.notna().values
    cods = None if ids is None else list(pd.Series(list(ids))[ok])
    v = v0.dropna().reset_index(drop=True)
    mu = v.mean() if len(v) else np.nan
    sd = v.std(ddof=1) if len(v) > 1 else np.nan
    mas, menos = v > mu + 2 * sd, v < mu - 2 * sd
    a = mas | menos
    b = (v > mu + 3 * sd) | (v < mu - 3 * sd)
    c = pd.Series([i > 0 and ((mas[i] and mas[i - 1]) or (menos[i] and menos[i - 1])) for i in range(len(v))], dtype=bool)
    out = pd.DataFrame({"orden": np.arange(1, len(v) + 1), "valor": v, "media": mu, "sd": sd, "a": a, "b": b, "c": c})
    if cods is not None:
        out.insert(1, "COD_LAB", cods)
    return out
