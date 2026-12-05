# -*- coding: utf-8 -*-
"""
Round Robin (comparacion interlaboratorio de los estandares).

Fuente unica: ALL_DATA_ROUND_ROBIN.xlsx (hoja ALL_DATA_ROUND_ROBIN). Columnas:
ESTANDAR (STD_BAJO/MEDIO/ALTO), Lab, Lab Code, Valor, Elemento, Unidad (ppm), Mean,
Mean +2SD, Mean -2SD, Mean + 3SD, Mean -3SD. Mean y +-SD son valores de consenso
constantes por estandar y elemento: se leen del archivo, no se recalculan.

Cu, Mo, As y Zn se muestran en % (ppm / 10 000); Ag queda en g/t (= ppm).

@author: frecines
"""
import pandas as pd

import dd_leyes as dl
import dd_params as dp

COLS_REF = ["Mean", "Mean +2SD", "Mean -2SD", "Mean + 3SD", "Mean -3SD"]
DIVISOR = dp.DIVISOR          # mismo objeto: se actualiza con dp.activar (elementos adicionales)
ESTANDAR_A_TIPO = {"STD_BAJO": dp.T_SB, "STD_MEDIO": dp.T_SM, "STD_ALTO": dp.T_SA}


def leer(ruta):
    d = ruta.copy() if isinstance(ruta, pd.DataFrame) else pd.read_excel(ruta, engine=dl._motor())
    d.columns = [str(c).strip() for c in d.columns]      # 'Mean ' trae un espacio final
    faltan = [c for c in ["ESTANDAR", "Lab Code", "Valor", "Elemento"] + COLS_REF if c not in d]
    if faltan:
        raise ValueError(f"El archivo de Round Robin no tiene las columnas {faltan}.")
    return d


def resumen_por_lab(d):
    """Por estandar, elemento y laboratorio: n, media, SD y si la media cae fuera de +-2SD/+-3SD."""
    r = d.groupby(["ESTANDAR", "Elemento", "Lab Code"]).agg(
        n=("Valor", "size"), media=("Valor", "mean"), sd=("Valor", "std"),
        ref=("Mean", "first"), p2=("Mean +2SD", "first"), m2=("Mean -2SD", "first"),
        p3=("Mean + 3SD", "first"), m3=("Mean -3SD", "first")).reset_index()
    r["fuera_2SD"] = (r.media > r.p2) | (r.media < r.m2)
    r["fuera_3SD"] = (r.media > r.p3) | (r.media < r.m3)
    return r


def referencias(d):
    """Consenso por estandar/elemento en unidades del informe (% o g/t)."""
    filas = []
    for (s, e), x in d.groupby(["ESTANDAR", "Elemento"]):
        k, f = DIVISOR.get(e, 1.0), x.iloc[0]
        filas.append({"ESTANDAR": s, "Elemento": e, "Media": f["Mean"] / k,
                      "-2SD": f["Mean -2SD"] / k, "+2SD": f["Mean +2SD"] / k,
                      "-3SD": f["Mean -3SD"] / k, "+3SD": f["Mean + 3SD"] / k,
                      "Laboratorios": x["Lab Code"].nunique(), "Valores": len(x)})
    return pd.DataFrame(filas)


def sugerir_consistencia(resumen, exactitud):
    """Sugerencia (editable) 'Consistente' / 'Inconsistente' por estandar y elemento.

    Compara la media del proyecto (tabla de exactitud, sin MFC) con el consenso del
    Round Robin +-2SD, y lista los laboratorios cuya media cae fuera de +-2SD.
    """
    filas = []
    for tipo_std, tipo in ESTANDAR_A_TIPO.items():
        for e in dp.ELEM:
            ref = resumen[(resumen.ESTANDAR == tipo_std) & (resumen.Elemento == e)]
            ex = exactitud[(exactitud["std"] == dp.NOMBRE_STD[tipo]) & (exactitud.elem == e)]
            if ref.empty or ex.empty:
                continue
            k = DIVISOR.get(e, 1.0)
            media_proy = float(ex.iloc[0]["media"])
            dentro = bool(ref.iloc[0].m2 / k <= media_proy <= ref.iloc[0].p2 / k)
            fuera = ", ".join(ref[ref.fuera_2SD]["Lab Code"].astype(str))
            filas.append({"Estándar": dp.NOMBRE_STD[tipo], "Elemento": e,
                          "Media proyecto": media_proy,
                          "Consenso": float(ref.iloc[0].ref) / k,
                          "Sugerencia": "Consistente" if dentro else "Inconsistente",
                          "Labs fuera de ±2SD": fuera or "-"})
    return pd.DataFrame(filas)
