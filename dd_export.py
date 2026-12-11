# -*- coding: utf-8 -*-
"""
Exportacion de resultados de perforacion diamantina: catalogo de graficos,
imagenes PNG y libro de Excel con todas las tablas.

@author: frecines
"""
import functools
import os

import pandas as pd

import dd_calc as dc
import estilo_graficos as eg
import dd_params as dp
import dd_plots as plots
import dd_roundrobin as rrm


class Grafico:
    """Un grafico del catalogo: categoria, nombre de archivo y como dibujarlo."""

    def __init__(self, categoria, nombre, tamano, dibujar, tipo=None, elemento=None):
        self.categoria, self.nombre, self.tamano = categoria, nombre, tamano
        self.dibujar, self.tipo, self.elemento = dibujar, tipo, elemento


def catalogo(res, con_cambios=True, rr=None, dens=None):
    """Todos los graficos disponibles para los datos cargados.

    res: dd_calc.Resultado. rr: DataFrame de Round Robin (o None).
    dens: dict {'df', 'grupo_col', 'nombres', 'iteracion'} (o None).
    Duplicados 15 + blancos 10 + estandares 15 = los 40 graficos del informe, mas
    LPD (5), Round Robin (hasta 15) y densidad.
    """
    p, lista = res.p, []
    m = res.datos(con_cambios)
    for t in dp.TIPOS_DUP:
        for e in dp.ELEM:
            d = res.duplicados(t, e, con_cambios)
            lista.append(Grafico("Duplicados", f"DUP_{dp.CORTO[t]}_{e}".replace(" ", "_"), (8, 7),
                                 functools.partial(plots.grafico_duplicados, d=d, tipo=t, e=e, p=p), t, e))
    for t in dp.TIPOS_BLANCO:
        for e in dp.ELEM:
            d = res.blancos(t, e, con_cambios)
            lista.append(Grafico("Blancos", f"BLK_{dp.CORTO[t]}_{e}".replace(" ", "_"), (10, 5.5),
                                 functools.partial(plots.grafico_blancos, d=d, tipo=t, e=e, p=p), t, e))
    ex = res.tablas(con_cambios)["T4_Exactitud"]
    for t in dp.TIPOS_STD:
        for e in dp.ELEM:
            d = res.estandar(t, e, con_cambios)
            fila = ex[(ex["std"] == dp.NOMBRE_STD[t]) & (ex.elem == e)]
            lista.append(Grafico("Estándares", f"STD_{dp.NOMBRE_STD[t]}_{e}", (10, 5.5),
                                 functools.partial(plots.grafico_estandar, d=d, tipo=t, e=e, p=p,
                                                   exactitud=fila), t, e))
    er = dc.error_relativo_pares(m, p)
    for e in dp.ELEM:
        lista.append(Grafico("LPD", f"LPD_{e}", (9, 5.5),
                             functools.partial(plots.grafico_lpd, er=er, e=e, p=p), None, e))
    if rr is not None and len(rr):
        for s in rr.ESTANDAR.unique():
            for e in dp.ELEM:
                if ((rr.ESTANDAR == s) & (rr.Elemento == e)).any():
                    lista.append(Grafico("Round Robin", f"RR_{s}_{e}", (9, 5),
                                         functools.partial(plots.grafico_round_robin, d=rr, estandar=s, e=e,
                                                           divisor=rrm.DIVISOR[e],
                                                           unidad="%" if rrm.DIVISOR[e] > 1 else "g/t"),
                                         s, e))
    if dens is not None and len(dens["df"]):
        for it in (0, 1, 2):
            lista.append(Grafico("Densidad", f"SG_{dens['grupo_col']}_iteracion_{it}", (11, 5.5),
                                 functools.partial(plots.grafico_densidad, df=dens["df"],
                                                   grupo_col=dens["grupo_col"], nombres=dens["nombres"],
                                                   iteracion=it), None, None))
    return lista


def figura(grafico):
    """Figure de matplotlib (sin canvas Qt) lista para guardar."""
    from matplotlib.figure import Figure
    fig = Figure(figsize=grafico.tamano)
    fig.estatica = True
    eg.dibujar(lambda f: grafico.dibujar(fig=f), fig)
    return fig


def exportar_pngs(graficos, carpeta, dpi=200, avance=None):
    """Guarda cada grafico como PNG. Devuelve la lista de archivos."""
    os.makedirs(carpeta, exist_ok=True)
    rutas = []
    for i, g in enumerate(graficos, start=1):
        if avance:
            avance(i, len(graficos), g.nombre)
        ruta = os.path.join(carpeta, f"{g.nombre}.png")
        figura(g).savefig(ruta, dpi=dpi, bbox_inches="tight")
        rutas.append(ruta)
    return rutas


# ----------------------------------------------------------------------- Excel
def tabla_maestra(m):
    """Una fila por muestra con tipo, accion, padre y leyes (para la hoja Datos)."""
    cols = ["BATCH", "HOLE_NUMBER", "DEPTH_FROM", "DEPTH_TO", "COD_MINA", "COD_LAB", "QC", "TIPO",
            "PARENT", "ACCION", "LAB_JOB", "DISPATCH", "ARCHIVO"] + dp.ELEM
    return m[[c for c in cols if c in m]]


def hojas_excel(res, dens=None, rr=None, manual=None):
    """Hojas del libro de resultados, con los mismos nombres que Tablas_QAQC_reproducidas.xlsx."""
    manual = manual or {}
    hojas = {}
    con, sin = res.tablas(True), res.tablas(False)
    t4 = con["T4_Exactitud"].copy()
    t4["Round Robin"] = [manual.get("rr", {}).get(f"{s}|{e}", "") for s, e in zip(t4["std"], t4.elem)]
    t4["Estado certificado"] = [manual.get("certificado", {}).get(f"{s}|{e}", "")
                                for s, e in zip(t4["std"], t4.elem)]
    hojas.update({k: (t4 if k == "T4_Exactitud" else v) for k, v in con.items()})
    hojas["SinAjustes_T3"], hojas["SinAjustes_T4"], hojas["SinAjustes_T5"] = (
        sin["T3_Precision"], sin["T4_Exactitud"], sin["T5_Contaminacion"])
    hojas["SinAjustes_T2"] = sin["T2_RatioInsercion"]
    hojas["Ajustes"] = res.bitacora
    plano = pd.DataFrame([(k, e, v) for k in ("LD", "MAX", "LPD") for e, v in res.p[k].items()],
                         columns=["parametro", "elemento", "valor"])
    hojas["Parametros"] = plano
    if dens is not None:
        hojas["T7_Densidad_alteracion"] = dens["tabla_informe"]
        hojas["Dens_resumen_iteraciones"] = dens["resumen"]
        if dens.get("leyenda") is not None:
            hojas["Leyenda_Alteracion"] = dens["leyenda"]
        hojas["Dens_muestras_usadas"] = dens["usadas"]
    if rr is not None and len(rr):
        resumen = rrm.resumen_por_lab(rr)
        hojas["RR_Referencias"] = rrm.referencias(rr)
        hojas["RR_Resumen_por_lab"] = resumen
        hojas["RR_Sugerencia"] = rrm.sugerir_consistencia(resumen, con["T4_Exactitud"])
    hojas["Datos_ConCambios"] = tabla_maestra(res.m_ajustada)
    return hojas


def exportar_excel(hojas, ruta):
    """Escribe el libro con encabezados en negrita y columnas ajustadas."""
    with pd.ExcelWriter(ruta, engine="xlsxwriter") as w:
        negrita = w.book.add_format({"bold": True, "bg_color": "#E5E7EB", "border": 1})
        for nombre, df in hojas.items():
            df = df.copy()
            df.to_excel(w, sheet_name=nombre[:31], index=False)
            hoja = w.sheets[nombre[:31]]
            for j, c in enumerate(df.columns):
                hoja.write(0, j, str(c), negrita)
                ancho = max([len(str(c))] + [len(str(v)) for v in df.iloc[:200, j]]) + 2
                hoja.set_column(j, j, min(ancho, 45))
            hoja.freeze_panes(1, 0)
    return ruta


def bloques_resumen_qaqc(res, con_cambios, manual=None):
    """Secciones del Resumen QAQC (las del Excel de referencia): [{titulo, cabecera, filas, destinos}].
    `destinos[i]` = {cat, tipo, elem} del grafico al que lleva la fila (o None)."""
    manual = manual or {}
    t = res.tablas(con_cambios)
    m = res.datos(con_cambios)
    pct = lambda v: "" if pd.isna(v) else f"{v:.2f}%"      # noqa: E731
    etq = lambda e: f"{e} {dp.UNIDAD.get(e, '%')}".replace("g/t", "g/ton")      # noqa: E731
    nombres = {dp.T_DC: "Duplicado de Campo", dp.T_DG: "Duplicado Grueso", dp.T_DP: "Duplicado de Pulpa"}
    bloques = [{"titulo": "Ratio de inserción por cada tipo de control", "cabecera": ["Tipo de Control", "N° Muestras", "RI (%)"],
                "previas": [["Total Muestras:", int(len(m))]],
                "filas": [[r[0], int(r[1]), pct(r[2])] for r in t["T2_RatioInsercion"].itertuples(index=False)], "destinos": None}]
    t3 = t["T3_Precision"]
    bloques.append({"titulo": "Resultados de Precisión", "cabecera": ["Tipo de Control", "Variable", "N° Muestras", "Muestras Fallidas", "% TE", "Precisión"],
                    "filas": [[nombres.get(r.control, r.control) if k == 0 or t3.control.iloc[k - 1] != r.control else "", etq(r.elem), int(r.N), int(r.fallas), pct(r.TE), r.clase]
                              for k, r in enumerate(t3.itertuples(index=False))],
                    "destinos": [{"cat": "Duplicados", "tipo": dp.TIPOS_DUP.index(r.control) if r.control in dp.TIPOS_DUP else 0, "elem": r.elem} for r in t3.itertuples(index=False)]})
    t4 = t["T4_Exactitud"]
    nom_std = {"CHNB": "STD Bajo", "CHNM": "STD Medio", "CHNA": "STD Alto"}
    idx_std = {"CHNB": 0, "CHNM": 1, "CHNA": 2}
    bloques.append({"titulo": "Resultados de Exactitud", "cabecera": ["Elemento", "Nombre STD", "Mejor Valor", "Media", "N° Muestra", "MFC", "Sesgo (%)", "CV (%)", "Clase",
                                                                      "Estado de certificado", "Round Robin"],
                    "filas": [[etq(r.elem) if k == 0 or t4.elem.iloc[k - 1] != r.elem else "", nom_std.get(str(r.std)[:4], r.std), r.BV, r.media, int(r.N), int(r.MFC),
                               round(float(r.sesgo), 2), round(float(r.CV), 2), r.clase,
                               manual.get("certificado", {}).get(f"{r.std}|{r.elem}", ""), manual.get("rr", {}).get(f"{r.std}|{r.elem}", "")]
                              for k, r in enumerate(t4.itertuples(index=False))],
                    "destinos": [{"cat": "Estándares", "tipo": idx_std.get(str(r.std)[:4], 0), "elem": r.elem} for r in t4.itertuples(index=False)]})
    t5 = t["T5_Contaminacion"]
    bloques.append({"titulo": "Resultado de Contaminación", "cabecera": ["Control", "Elemento", "N° Muestras", "Fallos", "% TE", "Clase"],
                    "filas": [[r.control if k == 0 or t5.control.iloc[k - 1] != r.control else "", etq(r.elem), int(r.N), int(r.fallos), pct(r.TE), r.clase]
                              for k, r in enumerate(t5.itertuples(index=False))],
                    "destinos": [{"cat": "Blancos", "tipo": dp.TIPOS_BLANCO.index(r.control) if r.control in dp.TIPOS_BLANCO else 0, "elem": r.elem} for r in t5.itertuples(index=False)]})
    bloques.append({"titulo": "Límite de Detección (LD) y Límite Práctico de Detección (LPD)", "cabecera": ["Elemento", "LD", "LPD"],
                    "filas": [[etq(r.Elemento), r.LD, r.LPD] for r in t["T6_LD_LPD"].itertuples(index=False)], "destinos": None})
    return bloques


def exportar_resumen_qaqc(ruta, res, con_cambios, manual=None, titulo_extra=""):
    """Una hoja «Resumen QAQC» con el formato de Resumen_QAQC_original.xlsx (data original o con los cambios de la bitacora)."""
    with pd.ExcelWriter(ruta, engine="xlsxwriter") as w:
        wb = w.book
        ws = wb.add_worksheet("Resumen QAQC")
        w.sheets["Resumen QAQC"] = ws
        gran = wb.add_format({"bold": True, "font_size": 14})
        sec = wb.add_format({"bold": True, "font_size": 11})
        cab = wb.add_format({"bold": True, "bg_color": "#E5E7EB", "border": 1, "align": "center"})
        cel = wb.add_format({"border": 1})
        ws.write(0, 0, "Resumen QAQC — " + ("Data con cambios (bitácora aplicada)" if con_cambios else "Data Original (sin cambios)") + titulo_extra, gran)
        fila = 2
        for b in bloques_resumen_qaqc(res, con_cambios, manual):
            ws.write(fila, 0, b["titulo"], sec)
            fila += 1
            for pv in b.get("previas", []):
                for j, v in enumerate(pv):
                    ws.write(fila, j, v, cel)
                fila += 1
            for j, v in enumerate(b["cabecera"]):
                ws.write(fila, j, v, cab)
            fila += 1
            for f in b["filas"]:
                for j, v in enumerate(f):
                    ws.write(fila, j, "" if v is None or (isinstance(v, float) and pd.isna(v)) else v, cel)
                fila += 1
            fila += 1
        ws.set_column(0, 0, 34); ws.set_column(1, 10, 16)
    return ruta
