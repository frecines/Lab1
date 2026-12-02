# -*- coding: utf-8 -*-
"""
Parametros del modulo de Perforacion diamantina.

Valores iniciales: informe QA/QC de setiembre 2026 (LD, LPD, factores de blanco,
error % y factor F de los duplicados, mejores valores BV de los estandares).
Se guardan en el proyecto (Parametros/parametros.json) y se editan desde la
aplicacion; el dato crudo nunca se modifica.

@author: frecines
"""
import copy
import json
import os

ELEM = ["Cu", "Ag", "Mo", "As", "Zn"]
UNIDAD = {"Cu": "%", "Ag": "g/t", "Mo": "%", "As": "%", "Zn": "%"}

# Tipos de muestra (canonicos). El texto que usa cada mina en la columna QC del
# batch se define en TIPOS (canonico -> texto del batch).
T_ASSAY = "ASSAY"
T_BF, T_BG = "Blanco Fino", "Blanco Grueso (Caliza)"
T_DC, T_DG, T_DP = "Duplicado Campo (ddh)", "Duplicado Grueso (Rechazo)", "Duplicado Pulpa"
T_SB, T_SM, T_SA = "STD BAJO", "STD MEDIO", "STD ALTO"
TIPOS_BLANCO = [T_BF, T_BG]
TIPOS_DUP = [T_DC, T_DG, T_DP]
TIPOS_STD = [T_SB, T_SM, T_SA]
NOMBRE_STD = {T_SB: "CHNB-16", T_SM: "CHNM-17", T_SA: "CHNA-18"}
CORTO = {T_BF: "Blanco Fino", T_BG: "Blanco Grueso", T_DC: "Duplicado de Campo",
         T_DG: "Duplicado Grueso (Rechazo)", T_DP: "Duplicado de Pulpa",
         T_SB: "STD Bajo", T_SM: "STD Medio", T_SA: "STD Alto"}

PREDETERMINADOS = {
    "LD":  {"Cu": 0.001, "Ag": 0.2, "Mo": 0.0005, "As": 0.001, "Zn": 0.001},
    "MAX": {"Cu": 1.0, "Ag": 100.0, "Mo": 0.5, "As": 1.0, "Zn": 1.0},
    "LPD": {"Cu": 0.003, "Ag": 0.3, "Mo": 0.001, "As": 0.002, "Zn": 0.004},
    "FC_BLANCO": {T_BF: 3, T_BG: 5},
    # tipo -> (error relativo e en %, factor F)
    "DUP": {T_DC: [30, 10], T_DG: [20, 5], T_DP: [10, 3]},
    "FACTOR_MIN": 0.5,      # '<x'  -> FACTOR_MIN * LD
    "FACTOR_MAX": 1.2,      # '>x'  -> FACTOR_MAX * MAX (si no hay sobrelimite)
    "BV": {T_SB: {"Cu": 0.2411, "Ag": 2.16, "Mo": 0.00416, "As": 0.0058, "Zn": 0.0199},
           T_SM: {"Cu": 0.3841, "Ag": 3.89, "Mo": 0.0101, "As": 0.0129, "Zn": 0.0452},
           T_SA: {"Cu": 0.5967, "Ag": 7.4, "Mo": 0.0165, "As": 0.0296, "Zn": 0.128}},
    # Certificado de cada estandar: 2SD del mejor valor (ppm; Ag en g/t). Solo para el informe (Tabla 7).
    "BV2SD": {T_SB: {"Cu": 98, "Ag": 0.25, "Mo": 3.2, "As": 4, "Zn": 12},
              T_SM: {"Cu": 159, "Ag": 0.44, "Mo": 5, "As": 12, "Zn": 34},
              T_SA: {"Cu": 247, "Ag": 0.88, "Mo": 6, "As": 18, "Zn": 84}},
    "control_externo": 202,           # dato manual del informe
    "batch_desde": 1, "batch_hasta": 9999,
    # Lectura del batch: columna del archivo para cada campo
    "COLUMNAS_BATCH": {"BATCH": "BATCH", "HOLE": "HOLE_NUMBER", "FROM": "Depth_From",
                       "TO": "Depth_To", "COD_MINA": "codigo mina", "QC": "QC",
                       "COD_LAB": "MUESTRA LAB2"},
    # canonico -> texto exacto que aparece en la columna QC del batch
    "TIPOS": {T_ASSAY: "ASSAY", T_BF: "Blanco Fino", T_BG: "Blanco Grueso (Caliza)",
              T_DC: "Duplicado Campo (ddh)", T_DG: "Duplicado Grueso (Rechazo)",
              T_DP: "Duplicado Pulpa", T_SA: "STD ALTO", T_SM: "STD MEDIO", T_SB: "STD BAJO"},
    # Metodos de analisis del laboratorio (fila de codigos del CSV)
    "METODO": "MA405", "METODO_SOBRELIMITE": "MA402",
    # Separador de los archivos de texto (CSV/TXT): 'auto', ',', ';', tabulacion u otro caracter
    "SEPARADOR": "auto",
    # Densidad
    "DENS": {"proyecto": "MREDP PHASE 2", "corte": "2026-09-29"},
}


class ErrorParametros(ValueError):
    pass


def _mezclar(base, nuevo):
    """Copia de `base` con los valores de `nuevo` (recursivo en diccionarios)."""
    salida = copy.deepcopy(base)
    for k, v in (nuevo or {}).items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict) and isinstance(salida.get(k), dict):
            salida[k] = _mezclar(salida[k], v)
        else:
            salida[k] = v
    return salida


def normalizar(p):
    """Devuelve los parametros listos para el calculo (DUP como tuplas)."""
    p = _mezclar(PREDETERMINADOS, p)
    p["DUP"] = {k: (float(v[0]), float(v[1])) for k, v in p["DUP"].items()}
    p["batch_desde"], p["batch_hasta"] = int(p["batch_desde"]), int(p["batch_hasta"])
    p["control_externo"] = int(p["control_externo"])
    return p


def validar(p):
    """Lanza ErrorParametros con un mensaje claro si hay valores invalidos."""
    for clave in ("LD", "MAX", "LPD"):
        for e in ELEM:
            v = p[clave].get(e)
            if v is None or not float(v) > 0:
                raise ErrorParametros(f"{clave} de {e} debe ser un numero mayor que 0.")
    for e in ELEM:
        if float(p["LPD"][e]) < float(p["LD"][e]):
            raise ErrorParametros(f"El LPD de {e} no puede ser menor que su LD.")
        if float(p["MAX"][e]) <= float(p["LD"][e]):
            raise ErrorParametros(f"El maximo de deteccion de {e} debe ser mayor que su LD.")
    for t, f in p["FC_BLANCO"].items():
        if not float(f) > 0:
            raise ErrorParametros(f"El factor de {t} debe ser mayor que 0.")
    for t, (e_pct, f) in p["DUP"].items():
        if not 0 < float(e_pct) < 200:
            raise ErrorParametros(f"El error % de {t} debe estar entre 0 y 200 (se usa e/100).")
        if not float(f) > 0:
            raise ErrorParametros(f"El factor F de {t} debe ser mayor que 0.")
    for t in TIPOS_STD:
        for e in ELEM:
            if not float(p["BV"][t][e]) > 0:
                raise ErrorParametros(f"El BV de {t} {e} debe ser mayor que 0.")
    sep = p.get("SEPARADOR", "auto")
    if sep != "auto" and len(sep) != 1:
        raise ErrorParametros("El separador debe ser 'auto' o un solo caracter (coma, punto y coma, tabulacion...).")
    if p["batch_desde"] > p["batch_hasta"]:
        raise ErrorParametros("El batch 'desde' no puede ser mayor que el 'hasta'.")
    if not 0 < float(p["FACTOR_MIN"]) <= 1 or float(p["FACTOR_MAX"]) < 1:
        raise ErrorParametros("FACTOR_MIN debe estar entre 0 y 1, y FACTOR_MAX debe ser >= 1.")
    return p


def leer(ruta):
    """Lee un parametros.json (completa con los valores iniciales lo que falte)."""
    if not ruta or not os.path.exists(ruta):
        return normalizar({})
    with open(ruta, encoding="utf-8") as f:
        return validar(normalizar(json.load(f)))


def guardar(ruta, p):
    p = validar(normalizar(p))
    datos = copy.deepcopy(p)
    datos["DUP"] = {k: list(v) for k, v in datos["DUP"].items()}
    datos["_nota"] = ("Unidades: % para Cu, Mo, As, Zn; g/t para Ag. Valores iniciales del "
                      "informe de setiembre 2026. Editar desde la aplicacion.")
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(temporal, ruta)
    return p


def diferencias(antes, despues):
    """[(parametro, anterior, nuevo)] entre dos conjuntos de parametros."""
    def plano(d, pref=""):
        for k, v in d.items():
            if isinstance(v, dict):
                yield from plano(v, f"{pref}{k}.")
            else:
                yield f"{pref}{k}", (list(v) if isinstance(v, tuple) else v)
    a, b = dict(plano(antes)), dict(plano(despues))
    return [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
