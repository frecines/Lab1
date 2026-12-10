# -*- coding: utf-8 -*-
"""
API que la interfaz web (pywebview) llama: selector de modulo y proyecto, dialogos
nativos y las sesiones de cada modulo. Toda la interfaz pasa por `llamar`, que devuelve
{ok, datos} o {ok: False, error} para que un error no deje la pantalla en blanco.

@author: frecines
"""
import json
import os
import threading
import traceback
from datetime import datetime

import estilo_graficos as eg
import qaqc_proyecto as qp
import web_util as wu

ARCHIVO_ERRORES = os.path.join(os.path.expanduser("~"), "QAQC_errores.log")
FILTROS = {"db": ("Base de datos QAQC (*.db)", "Todos los archivos (*.*)"), "excel": ("Archivos Excel (*.xlsx;*.xlsm;*.xls)",), "csv": ("Archivos CSV (*.csv)",),
           "tabla": ("Archivos de datos (*.csv;*.txt;*.tsv;*.xlsx;*.xlsm;*.xls)", "Todos los archivos (*.*)"),
           "json": ("JSON (*.json)",), "pdf": ("Informe de ensayo (*.pdf)",), "todos": ("Todos los archivos (*.*)",)}


class Ajustes:
    """Preferencias del usuario (carpeta de proyectos, tema, datos del informe) en un JSON."""

    def __init__(self, ruta=None):
        self.ruta = ruta or os.path.join(wu.carpeta_usuario(), "ajustes.json")
        try:
            with open(self.ruta, encoding="utf-8") as f:
                self.datos = json.load(f)
        except (OSError, ValueError):
            self.datos = {}

    def get(self, clave, defecto=None):
        return self.datos.get(clave, defecto)

    def set(self, clave, valor):
        self.datos[clave] = valor
        try:
            with open(self.ruta, "w", encoding="utf-8") as f:
                json.dump(self.datos, f, ensure_ascii=False, indent=2)
        except OSError:
            pass


def _demos_estilo():
    """Graficos sinteticos (estandar y duplicados) para previsualizar el estilo."""
    import functools

    import numpy as np
    import pandas as pd

    import dd_params as dp
    import dd_plots
    rng = np.random.default_rng(7)
    n, mu, sd = 70, 0.241, 0.0045
    v = mu + rng.normal(0, sd * 0.9, n)
    v[[12, 40]] += 3.4 * sd
    v[[25, 55]] -= 2.4 * sd
    z = (v - mu) / sd
    est = pd.DataFrame({"orden": np.arange(1, n + 1), "valor": v, "COD_LAB": [f"L{i:05d}" for i in range(n)],
                        "a": np.abs(z) > 2, "b": np.abs(z) > 3, "c": False, "BV": 0.2411, "media": mu,
                        "mas2": mu + 2 * sd, "menos2": mu - 2 * sd, "mas3": mu + 3 * sd, "menos3": mu - 3 * sd})
    ex = pd.DataFrame({"sesgo": [0.97], "clase": ["Aceptable"], "CV": [2.06]})
    p = dp.normalizar({})
    x = np.sort(rng.lognormal(-1.6, 0.9, 90))
    y = x * (1 + rng.normal(0, 0.05, 90)) + rng.normal(0, 0.004, 90)
    y[[10, 40, 70]] *= 1.6
    dup = pd.DataFrame({"x": np.minimum(x, y), "y": np.maximum(x, y), "COD_LAB": [f"D{i:05d}" for i in range(90)],
                        "PARENT": [f"P{i:05d}" for i in range(90)]})
    cx, cy = dp_curva(dup, p)
    dup["error"] = dup.y > np.interp(dup.x, cx, cy)
    return [(functools.partial(dd_plots.grafico_estandar, d=est, tipo=dp.T_SB, e="Cu", p=p, exactitud=ex), (10, 5.2)),
            (functools.partial(dd_plots.grafico_duplicados, d=dup, tipo=dp.T_DC, e="Cu", p=p), (7, 6.4))]


def dp_curva(dup, p):
    import dd_calc as dc
    import dd_params as dp
    return dc.curva_hiperbolica(dp.T_DC, "Cu", p, float(dup.y.max()))


SUBCARPETA_MODO = {"mina": "Mina", "diamantina": "Perforacion diamantina"}


def carpeta_por_defecto(modo=None):
    """Cada modulo tiene su propia carpeta de proyectos (Proyectos QAQC/Mina, .../Perforacion diamantina)."""
    base = os.path.join(os.path.expanduser("~"), "Documents", "Proyectos QAQC")
    return os.path.join(base, SUBCARPETA_MODO[modo]) if modo in SUBCARPETA_MODO else base


def seguro(funcion):
    """Convierte excepciones en {ok: False, error} y el resultado en JSON puro."""
    def envoltura(*args, **kwargs):
        try:
            return {"ok": True, "datos": wu.limpiar(funcion(*args, **kwargs))}
        except Exception as e:  # noqa: BLE001 - se informa al usuario, no se cierra la aplicacion
            detalle = traceback.format_exc()
            try:
                with open(ARCHIVO_ERRORES, "a", encoding="utf-8") as f:
                    f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {funcion.__name__}\n{detalle}")
            except OSError:
                pass
            mensaje = str(e) or e.__class__.__name__
            if isinstance(e, PermissionError):
                mensaje += " (revise que el archivo no esté abierto en Excel)"
            return {"ok": False, "error": mensaje, "detalle": detalle}
    envoltura.__name__ = funcion.__name__
    envoltura.__doc__ = funcion.__doc__
    return envoltura


class DialogosNativos:
    """Dialogos de archivo del sistema (ventana de pywebview)."""

    def __init__(self):
        self.ventana = None

    def _tipo(self, nombre):
        import webview
        enum = getattr(webview, "FileDialog", None)
        if enum is not None:
            return getattr(enum, nombre)
        return {"OPEN": webview.OPEN_DIALOG, "FOLDER": webview.FOLDER_DIALOG, "SAVE": webview.SAVE_DIALOG}[nombre]

    def archivos(self, filtro, multiple):
        r = self.ventana.create_file_dialog(self._tipo("OPEN"), allow_multiple=bool(multiple),
                                            file_types=FILTROS.get(filtro, FILTROS["todos"]))
        return list(r) if r else []

    def carpeta(self):
        r = self.ventana.create_file_dialog(self._tipo("FOLDER"))
        return r[0] if r else ""

    def guardar(self, nombre, filtro):
        r = self.ventana.create_file_dialog(self._tipo("SAVE"), save_filename=nombre,
                                            file_types=FILTROS.get(filtro, FILTROS["todos"]))
        if not r:
            return ""
        return r if isinstance(r, str) else r[0]


class Api:
    def __init__(self, dialogos=None, ajustes=None):
        self._ajustes = ajustes or Ajustes()
        self._dialogos = dialogos or DialogosNativos()
        self._sesion = None
        self._proyecto = None
        self._cerrojo = threading.RLock()
        eg.configurar(self._ajustes.get("estilo_graficos"))      # estilo de graficos del usuario

    # ---------------------------------------------------- estilo de graficos
    @seguro
    def estilo_leer(self):
        """Configuracion activa, la predeterminada y los limites de cada ajuste."""
        return {"actual": dict(eg.ACTUAL), "defecto": dict(eg.DEFECTO),
                "limites": {k: list(v) for k, v in eg.LIMITES.items()}}

    @seguro
    def estilo_guardar(self, cfg):
        """Guarda el estilo: se usa en pantalla, al guardar PNG y en los informes Word."""
        actual = eg.configurar(cfg)
        self._ajustes.set("estilo_graficos", actual)
        return actual

    @seguro
    def estilo_demo(self, cfg):
        """Dos graficos de ejemplo con la configuracion indicada (sin guardarla)."""
        with eg.con_config(cfg):
            return [wu.figura_web(f, tam, tips=False) for f, tam in _demos_estilo()]

    # ------------------------------------------------------------- selector
    @seguro
    def inicio(self):
        return {"tema": self._ajustes.get("tema", "claro"), "tema_color": self._ajustes.get("tema_color", "base"),
                "raices": {m: self._ajustes.get("raiz_" + m, carpeta_por_defecto(m)) for m in qp.MODOS},
                "modos": [{"clave": k, "titulo": v["titulo"], "subtitulo": v["subtitulo"]}
                          for k, v in qp.MODOS.items()]}

    @seguro
    def tour_visto(self, modo):
        """True si el usuario ya vio (o pidio no volver a ver) el recorrido inicial de ese modulo."""
        return bool(self._ajustes.get("tour_" + modo, False))

    @seguro
    def tour_marcar(self, modo, visto=True):
        self._ajustes.set("tour_" + modo, bool(visto))

    @seguro
    def set_tema_color(self, nombre):
        """Colores de la interfaz: base (azul), esmeralda, grafito o burdeos (web/temas)."""
        if nombre not in ("base", "esmeralda", "grafito", "burdeos"):
            raise ValueError("Tema de color desconocido.")
        self._ajustes.set("tema_color", nombre)

    @seguro
    def set_tema(self, tema):
        self._ajustes.set("tema", "oscuro" if tema == "oscuro" else "claro")

    @seguro
    def listar_proyectos(self, modo, raiz):
        raiz = (raiz or "").strip() or carpeta_por_defecto(modo)
        self._ajustes.set("raiz_" + modo, raiz)
        out = []
        for p in qp.Proyecto.listar(raiz, modo):
            entradas = p.resumen_entradas()
            out.append({"nombre": p.nombre, "ruta": p.ruta, "archivos": sum(entradas.values()),
                        "fecha": datetime.fromtimestamp(p.ultima_modificacion()).strftime("%d/%m/%Y %H:%M"),
                        "detalle": [[qp.MODOS[p.modo]["entradas"][t].split(" (")[0], n]
                                    for t, n in entradas.items()]})
        return out

    @seguro
    def eliminar_proyecto(self, ruta):
        """Mueve un proyecto a la carpeta _Papelera (no borra los archivos). No se puede quitar el proyecto abierto."""
        with self._cerrojo:
            if self._proyecto is not None and os.path.abspath(self._proyecto.ruta) == os.path.abspath(ruta):
                raise ValueError("Ese proyecto está abierto: ciérrelo (botón Cambiar) antes de eliminarlo.")
        destino = qp.Proyecto.mover_a_papelera(ruta)
        return {"destino": destino}

    @seguro
    def crear_proyecto(self, modo, raiz, nombre):
        raiz = (raiz or "").strip() or carpeta_por_defecto(modo)
        os.makedirs(raiz, exist_ok=True)
        proyecto = qp.Proyecto.crear(raiz, nombre, modo)
        self._ajustes.set("raiz_" + modo, raiz)
        return self._abrir(proyecto)

    @seguro
    def abrir_base_datos(self, ruta):
        """Abre un proyecto con solo su archivo .db (recrea la carpeta y la configuracion en otra PC)."""
        return self._abrir(qp.Proyecto.desde_base(ruta))

    @seguro
    def abrir_proyecto(self, ruta):
        return self._abrir(qp.Proyecto(ruta))

    def _abrir(self, proyecto):
        with self._cerrojo:
            self._proyecto = proyecto
            if proyecto.modo == "mina":
                from mina_sesion import Mina
                self._sesion = Mina(proyecto, self._ajustes)
            else:
                from dd_sesion import Diamantina
                self._sesion = Diamantina(proyecto, self._ajustes)
        return {"modo": proyecto.modo, "nombre": proyecto.nombre, "ruta": proyecto.ruta,
                "resultados": proyecto.resultados,
                "titulo": qp.MODOS[proyecto.modo]["titulo"]}

    @seguro
    def cerrar_proyecto(self):
        with self._cerrojo:
            self._sesion = self._proyecto = None

    # ------------------------------------------------------------ sesion activa
    @seguro
    def llamar(self, metodo, args=None):
        """Llama a un metodo publico de la sesion del modulo abierto."""
        with self._cerrojo:
            sesion = self._sesion
            if sesion is None or metodo not in sesion.PUBLICOS:
                raise ValueError(f"Operación no disponible: {metodo}")
            return getattr(sesion, metodo)(*(args or []))

    # -------------------------------------------------------------- sistema
    @seguro
    def dialogo_archivos(self, filtro="excel", multiple=False):
        return self._dialogos.archivos(filtro, multiple)

    @seguro
    def dialogo_carpeta(self):
        return self._dialogos.carpeta()

    @seguro
    def dialogo_guardar(self, nombre, filtro="excel"):
        return self._dialogos.guardar(nombre, filtro)

    @seguro
    def abrir_ruta(self, ruta):
        if ruta and os.path.exists(ruta):
            wu.abrir_ruta(ruta)
