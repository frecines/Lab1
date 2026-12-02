# -*- coding: utf-8 -*-
"""
Control de fecha limite de uso (FECHA_LIMITE en qaqc_config.py).

La fecha de referencia se toma de internet (cabecera `Date` de varios sitios) para que
retroceder el reloj de la PC no permita seguir usando la aplicacion. Si no hay conexion se
usa la fecha de la PC, pero nunca una anterior a la ultima fecha ya vista en este equipo
(se guarda en %APPDATA%/ModuloQAQC): atrasar el reloj sin internet tampoco funciona.

@author: frecines
"""
import hashlib
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import qaqc_config as cfg

FUENTES = ("https://www.microsoft.com", "https://www.google.com", "https://www.cloudflare.com",
           "https://www.wikipedia.org")
ESPERA = 4              # segundos por consulta
_SAL = "qaqc-vista-v1"


def _fecha_de(url):
    pedido = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(pedido, timeout=ESPERA) as r:      # noqa: S310 - URLs fijas https
        cabecera = r.headers.get("Date")
    f = parsedate_to_datetime(cabecera)
    return f.astimezone(timezone.utc).replace(tzinfo=None)


def fecha_web(fuentes=None, leer=_fecha_de):
    """Fecha UTC (sin zona) segun internet, o None si ninguna fuente responde."""
    fuentes = fuentes or FUENTES
    with ThreadPoolExecutor(max_workers=len(fuentes)) as pool:
        trabajos = [pool.submit(leer, u) for u in fuentes]
        try:
            for t in as_completed(trabajos, timeout=ESPERA + 1):
                try:
                    return t.result()
                except Exception:  # noqa: BLE001 - fuente caida: se prueba otra
                    continue
        except Exception:  # noqa: BLE001 - tiempo agotado
            pass
    return None


# --------------------------------------------------- ultima fecha vista (anti-retroceso)
def _ruta_vista():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    carpeta = os.path.join(base, "ModuloQAQC")
    os.makedirs(carpeta, exist_ok=True)
    return os.path.join(carpeta, "codbase.dat")


def _firma(texto):
    return hashlib.sha256((_SAL + texto).encode()).hexdigest()[:16]


def leer_vista(ruta=None):
    try:
        with open(ruta or _ruta_vista(), encoding="ascii") as f:
            texto, firma = f.read().strip().split("|")
        return datetime.fromisoformat(texto) if firma == _firma(texto) else None
    except (OSError, ValueError):
        return None


def guardar_vista(fecha, ruta=None):
    try:
        t = fecha.replace(microsecond=0).isoformat()
        with open(ruta or _ruta_vista(), "w", encoding="ascii") as f:
            f.write(f"{t}|{_firma(t)}")
    except OSError:
        pass


def fecha_actual(web=None, pc=None, ruta_vista=None):
    """(fecha, origen) con origen 'web' o 'pc'. `web` y `pc` se pueden inyectar (pruebas)."""
    w = web if web is not None else fecha_web()
    ahora = pc if pc is not None else datetime.utcnow()
    base, origen = (w, "web") if w is not None else (ahora, "pc")
    visto = leer_vista(ruta_vista)
    fecha = max(base, visto) if visto else base
    guardar_vista(fecha, ruta_vista)
    return fecha, origen


def vencida(web=None, pc=None, ruta_vista=None):
    """True si la fecha de referencia ya paso FECHA_LIMITE."""
    if cfg.FECHA_LIMITE is None:
        return False
    fecha, _ = fecha_actual(web, pc, ruta_vista)
    return fecha > cfg.FECHA_LIMITE
