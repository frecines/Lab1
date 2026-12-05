# -*- coding: utf-8 -*-
"""
Parametros del modulo Operacion mina que se guardan en cada proyecto: limites de deteccion por
elemento (blancos, laboratorio y duplicados), factores, pendientes, umbrales y los elementos
adicionales a los de fabrica. Los valores de fabrica son los de qaqc_config; al abrir un
proyecto se vuelven a aplicar sobre ese modulo (en el mismo objeto, para que todo el calculo
los vea).

@author: Felix Recines Trinidad
"""
import copy
import json

import qaqc_config as cfg

ARCHIVO = "mina_parametros.json"
ELEMENTOS_FABRICA = list(cfg.ELEMENTOS)
# copia de los valores de fabrica (antes de aplicar cualquier proyecto)
_F = {"ELEMENTOS": list(cfg.ELEMENTOS), "ETIQUETA": dict(cfg.ETIQUETA), "ANALITO": dict(cfg.ANALITO),
      "COLUMNA_BD": dict(cfg.COLUMNA_BD),
      "LD_BF": dict(cfg.LD_BLANCO_FINO), "LD_BG": dict(cfg.LD_BLANCO_GRUESO),
      "LD_LAB": dict(cfg.LD_LABORATORIO), "LD_DUP": dict(cfg.LD_DUPLICADO),
      "FACTOR_BLANCO": {k: v["factor"] for k, v in cfg.BLANCOS.items()},
      "FACTOR_DUP": {k: v["factor"] for k, v in cfg.DUPLICADOS.items()},
      "PENDIENTE": {k: v["pendiente"] for k, v in cfg.DUPLICADOS.items()},
      "UMBRAL_FALLOS_BLANCO": cfg.UMBRAL_FALLOS_BLANCO, "UMBRAL_FALLOS_DUPLICADO": cfg.UMBRAL_FALLOS_DUPLICADO,
      "VENTANA_RD": cfg.VENTANA_MEDIA_MOVIL_RD}
LD_CLAVES = ("LD_BF", "LD_BG", "LD_LAB", "LD_DUP")


class ErrorParametros(ValueError):
    pass


def defecto():
    d = copy.deepcopy({k: v for k, v in _F.items() if k not in ("ELEMENTOS", "ETIQUETA", "ANALITO", "COLUMNA_BD")})
    d["ELEMENTOS"] = []          # elementos adicionales: [{"clave": "AU", "columna": "AU", "etiqueta": "Au", "analito": "Au g/t"}]
    return d


def elementos(p):
    return ELEMENTOS_FABRICA + [x["clave"] for x in p.get("ELEMENTOS", [])]


def normalizar(p):
    """Completa lo que falte con los valores de fabrica y deja los numeros como numeros."""
    d = defecto()
    for k, v in (p or {}).items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            d[k].update(v)
        else:
            d[k] = v
    extras = []
    for x in d.get("ELEMENTOS") or []:
        clave = str(x.get("clave", "")).strip().upper()
        etq = str(x.get("etiqueta") or clave.capitalize()).strip()
        extras.append({"clave": clave, "columna": str(x.get("columna") or clave).strip(), "etiqueta": etq,
                       "analito": str(x.get("analito") or f"{etq} %").strip()})
    d["ELEMENTOS"] = extras
    return d


def validar(p):
    vistos = set(ELEMENTOS_FABRICA)
    for x in p["ELEMENTOS"]:
        c = x["clave"]
        if not c or not c.replace("_", "").isalnum() or c[0].isdigit():
            raise ErrorParametros(f"Nombre de elemento no válido: «{c}» (use letras y números, por ejemplo AU).")
        if c in vistos:
            raise ErrorParametros(f"El elemento {c} está repetido o ya existe ({', '.join(ELEMENTOS_FABRICA)}).")
        vistos.add(c)
    for clave in LD_CLAVES:
        for e in elementos(p):
            v = p[clave].get(e)
            try:
                ok = v is not None and float(v) > 0
            except (TypeError, ValueError):
                ok = False
            if not ok:
                raise ErrorParametros(f"{clave} de {e} debe ser un número mayor que 0.")
            p[clave][e] = float(v)
    for clave in ("FACTOR_BLANCO", "FACTOR_DUP", "PENDIENTE"):
        for k, v in p[clave].items():
            try:
                p[clave][k] = float(v)
            except (TypeError, ValueError):
                raise ErrorParametros(f"{clave} {k}: «{v}» no es un número.") from None
            if not p[clave][k] > 0:
                raise ErrorParametros(f"{clave} {k} debe ser mayor que 0.")
    for clave in ("UMBRAL_FALLOS_BLANCO", "UMBRAL_FALLOS_DUPLICADO"):
        try:
            p[clave] = float(p[clave])
        except (TypeError, ValueError):
            raise ErrorParametros(f"{clave} debe ser un número.") from None
        if not 0 <= p[clave] <= 100:
            raise ErrorParametros(f"{clave} debe estar entre 0 y 100 (%).")
    try:
        p["VENTANA_RD"] = int(float(p["VENTANA_RD"]))
    except (TypeError, ValueError):
        raise ErrorParametros("La ventana de la media móvil del RD-Plot debe ser un entero.") from None
    if p["VENTANA_RD"] < 1:
        raise ErrorParametros("La ventana de la media móvil del RD-Plot debe ser 1 o más.")
    return p


def activar(p):
    """Aplica los parametros sobre qaqc_config (siempre sobre los mismos objetos)."""
    p = normalizar(p)
    for dest, key in ((cfg.LD_BLANCO_FINO, "LD_BF"), (cfg.LD_BLANCO_GRUESO, "LD_BG"),
                      (cfg.LD_LABORATORIO, "LD_LAB"), (cfg.LD_DUPLICADO, "LD_DUP")):
        dest.clear()
        dest.update({e: float(p[key].get(e, _F[key].get(e, 0.001))) for e in elementos(p)})
    cfg.ELEMENTOS[:] = elementos(p)
    for dest, key in ((cfg.ETIQUETA, "ETIQUETA"), (cfg.ANALITO, "ANALITO"), (cfg.COLUMNA_BD, "COLUMNA_BD")):
        dest.clear()
        dest.update(_F[key])
    for x in p["ELEMENTOS"]:
        cfg.ETIQUETA[x["clave"]] = x["etiqueta"]
        cfg.ANALITO[x["clave"]] = x["analito"]
        cfg.COLUMNA_BD[x["clave"]] = x["columna"]
    for k, conf in cfg.BLANCOS.items():
        conf["factor"] = float(p["FACTOR_BLANCO"][k])
    for k, conf in cfg.DUPLICADOS.items():
        conf["factor"], conf["pendiente"] = float(p["FACTOR_DUP"][k]), float(p["PENDIENTE"][k])
    cfg.UMBRAL_FALLOS_BLANCO = p["UMBRAL_FALLOS_BLANCO"]
    cfg.UMBRAL_FALLOS_DUPLICADO = p["UMBRAL_FALLOS_DUPLICADO"]
    cfg.VENTANA_MEDIA_MOVIL_RD = p["VENTANA_RD"]
    return p


def leer(proyecto, texto=None):
    """Parametros del proyecto: el archivo, o `texto` (copia guardada en la base), o los de fabrica."""
    import os
    ruta = proyecto.ruta_parametros(ARCHIVO)
    try:
        if texto is not None and not os.path.exists(ruta):
            return validar(normalizar(json.loads(texto)))
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                return validar(normalizar(json.load(f)))
    except (OSError, ValueError) as e:
        raise ErrorParametros(f"parametros de mina invalidos ({e})") from None
    return normalizar({})


def guardar(proyecto, p):
    p = validar(normalizar(p))
    proyecto.guardar_json(ARCHIVO, p)
    return p


def diferencias(antes, despues):
    def plano(d, pref=""):
        for k, v in d.items():
            if isinstance(v, dict):
                yield from plano(v, f"{pref}{k}.")
            elif isinstance(v, list) and v and isinstance(v[0], dict):
                yield f"{pref}{k}", ", ".join(x["clave"] for x in v)
            else:
                yield f"{pref}{k}", v
    a, b = dict(plano(antes)), dict(plano(despues))
    return [(k, a.get(k), b.get(k)) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
