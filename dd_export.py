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
