# -*- coding: utf-8 -*-
"""
Created on Sun Feb 22 17:56:52 2026

@author: frecines
"""

import sys
from datetime import datetime
import pandas as pd
import os
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
import traceback
import matplotlib.dates as mdates
import matplotlib.ticker as ticker
from matplotlib.lines import Line2D 
from scipy.interpolate import make_interp_spline
import matplotlib.patches as patches
import ezdxf
from mpl_toolkits.mplot3d import Axes3D
from matplotlib.widgets import Button
import mplcursors
from matplotlib.widgets import RangeSlider, CheckButtons
from scipy.interpolate import make_interp_spline
from matplotlib.widgets import TextBox  # Importamos el buscador de texto
from mpl_toolkits.mplot3d import Axes3D
import io
import re
import unicodedata
import colorsys

# =====================================================================================================================
# Interfaz pywebview
# =====================================================================================================================
# La interfaz es una página HTML (interfaz_web/index.html) mostrada con pywebview. Este bloque reemplaza a PyQt5:
#   - QMessageBox / QFileDialog: mismos métodos estáticos que usaba la app, pero implementados con modales HTML y los
#     diálogos de archivo de pywebview (así el resto del código no cambia).
#   - _Widget: botones/etiquetas simulados (setEnabled, setText, ...) que actualizan la página.
#   - Gráficos: matplotlib sigue dibujando igual (sliders, hover, etc. funcionan), pero con el backend WebAgg: cada
#     figura se abre en su propia ventana pywebview y plt.show() espera a que se cierren (como antes).
#   - Api: lo que llama la página (botones, observaciones y comparaciones).
try:
    import webview
except ImportError:  # sin pywebview la app solo puede usarse "sin ventana" (pruebas / scripts)
    webview = None
import threading
import time
from cycler import cycler
import json
import uuid


def _json_js(valor):
    """Serializa a literal JS seguro (UTF-8, fechas/Timestamps/NaN como texto o null)."""
    def _por_defecto(o):
        if hasattr(o, "strftime"):
            return o.strftime("%d/%m/%Y")
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return None if np.isnan(o) else float(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        return str(o)
    texto = json.dumps(_limpiar_nan(valor), ensure_ascii=False, default=_por_defecto, allow_nan=False)
    return texto.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _limpiar_nan(valor):
    if isinstance(valor, dict):
        return {str(k): _limpiar_nan(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_limpiar_nan(v) for v in valor]
    if isinstance(valor, (float, np.floating)):
        return None if (np.isnan(valor) or np.isinf(valor)) else float(valor)
    if valor is pd.NaT or (not isinstance(valor, (str, bytes)) and valor is not None and _es_na(valor)):
        return None
    return valor


def _es_na(valor):
    try:
        r = pd.isna(valor)
        return bool(r) if not hasattr(r, "__len__") else False
    except Exception:
        return False


class _Puente:
    """Estado compartido con la ventana principal (None cuando se usa la app sin interfaz, p. ej. en pruebas)."""
    ventana = None
    bloqueo = threading.RLock()   # un solo manejador de botón a la vez (se libera mientras se espera una figura)
    pendientes = {}               # id de mensaje -> [Event, respuesta]

    @classmethod
    def js(cls, codigo):
        if cls.ventana is None:
            return None
        try:
            return cls.ventana.evaluate_js(codigo)
        except Exception:
            return None

    @classmethod
    def llamar(cls, funcion, *args):
        if cls.ventana is None:
            return None
        return cls.js(f"DT.{funcion}({', '.join(_json_js(a) for a in args)})")

    _t_progreso = 0.0

    @classmethod
    def progreso(cls, fraccion=None, texto=None):
        """Barra de progreso de la página: fraccion 0..1 (None = indeterminada) y texto. Limitada a ~12 envíos/s."""
        if cls.ventana is None:
            return
        ahora = time.monotonic()
        if fraccion is not None and fraccion < 1.0 and ahora - cls._t_progreso < 0.08:
            return
        cls._t_progreso = ahora
        cls.llamar("progreso", fraccion, texto)

    @classmethod
    def responder(cls, id_mensaje, valor):
        par = cls.pendientes.get(id_mensaje)
        if par:
            par[1] = valor
            par[0].set()

    @classmethod
    def cancelar_todo(cls):
        for par in list(cls.pendientes.values()):
            par[0].set()


class QMessageBox:
    """Sustituto de PyQt5.QMessageBox: mismos métodos estáticos, mostrados como modales en la página."""
    Ok, Yes, No, Cancel = 1, 2, 4, 8

    @staticmethod
    def _mostrar(tipo, titulo, texto, botones, por_defecto):
        if _Puente.ventana is None:
            print(f"[{tipo.upper()}] {titulo}: {texto}")
            return por_defecto
        id_mensaje = uuid.uuid4().hex
        par = [threading.Event(), por_defecto]
        _Puente.pendientes[id_mensaje] = par
        try:
            _Puente.llamar("mensaje", id_mensaje, tipo, str(titulo), str(texto), botones)
            par[0].wait()
        finally:
            _Puente.pendientes.pop(id_mensaje, None)
        return par[1]

    @staticmethod
    def information(parent, titulo, texto, *args, **kwargs):
        return QMessageBox._mostrar("info", titulo, texto, ["ok"], QMessageBox.Ok)

    @staticmethod
    def warning(parent, titulo, texto, *args, **kwargs):
        return QMessageBox._mostrar("warning", titulo, texto, ["ok"], QMessageBox.Ok)

    @staticmethod
    def critical(parent, titulo, texto, *args, **kwargs):
        return QMessageBox._mostrar("error", titulo, texto, ["ok"], QMessageBox.Ok)

    @staticmethod
    def question(parent, titulo, texto, buttons=None, defaultButton=None):
        r = QMessageBox._mostrar("question", titulo, texto, ["yes", "no"], QMessageBox.No)
        return QMessageBox.Yes if r in (QMessageBox.Yes, "yes") else QMessageBox.No


def _filtros_pywebview(filtro):
    """'Excel Files (*.xlsx; *.xlsm);;Todos (*.*)' (formato Qt) -> tuplas de pywebview ('Excel Files (*.xlsx;*.xlsm)')."""
    tipos = []
    for parte in str(filtro or "").split(";;"):
        m = re.match(r"^\s*(.*?)\s*\((.*)\)\s*$", parte)
        if not m:
            continue
        descripcion = re.sub(r"[^\w ]", "", m.group(1)).strip() or "Archivos"
        patrones = [p for p in re.split(r"[;\s,]+", m.group(2)) if p]
        if patrones:
            tipos.append(f"{descripcion} ({';'.join(patrones)})")
    return tuple(tipos)


class QFileDialog:
    """Sustituto de PyQt5.QFileDialog con los diálogos nativos de pywebview. Devuelve lo mismo que Qt:
    getOpenFileName/getSaveFileName -> (ruta, filtro) y getExistingDirectory -> ruta ('' si se cancela)."""

    @staticmethod
    def _dialogo(modo, directorio="", filtro="", nombre_guardar=""):
        ventana = _Puente.ventana
        if ventana is None or webview is None:
            return ""
        try:
            tipo = {"abrir": webview.FileDialog.OPEN, "guardar": webview.FileDialog.SAVE,
                    "carpeta": webview.FileDialog.FOLDER}[modo] if hasattr(webview, "FileDialog") else \
                {"abrir": webview.OPEN_DIALOG, "guardar": webview.SAVE_DIALOG, "carpeta": webview.FOLDER_DIALOG}[modo]
        except Exception:
            return ""
        argumentos = {"directory": directorio or ""}
        if modo != "carpeta":
            tipos = _filtros_pywebview(filtro)
            if tipos:
                argumentos["file_types"] = tipos
        if modo == "guardar" and nombre_guardar:
            argumentos["save_filename"] = nombre_guardar
        try:
            resultado = ventana.create_file_dialog(tipo, **argumentos)
        except Exception:
            traceback.print_exc()
            return ""
        if not resultado:
            return ""
        if isinstance(resultado, (list, tuple)):
            resultado = resultado[0]
        return str(resultado)

    @staticmethod
    def getOpenFileName(parent=None, caption="", directory="", filter="", *args, **kwargs):
        return QFileDialog._dialogo("abrir", directory, filter), ""

    @staticmethod
    def getSaveFileName(parent=None, caption="", directory="", filter="", *args, **kwargs):
        carpeta, nombre = (os.path.split(directory) if directory and not os.path.isdir(directory) else (directory or "", ""))
        return QFileDialog._dialogo("guardar", carpeta, filter, nombre), ""

    @staticmethod
    def getExistingDirectory(parent=None, caption="", directory="", *args, **kwargs):
        return QFileDialog._dialogo("carpeta", directory)


class _Widget:
    """Botón/etiqueta de la página. Guarda su estado (para consultarlo desde Python) y lo refleja en el HTML."""

    def __init__(self, nombre, habilitado=True, texto="", oculto=False):
        self._nombre, self._habilitado, self._texto, self._oculto = nombre, habilitado, texto, oculto

    def setEnabled(self, valor):
        self._habilitado = bool(valor)
        _Puente.llamar("setEnabled", self._nombre, self._habilitado)

    def isEnabled(self):
        return self._habilitado

    def setText(self, texto):
        self._texto = str(texto)
        _Puente.llamar("setText", self._nombre, self._texto)

    def text(self):
        return self._texto

    def clear(self):
        self.setText("")

    def setStyleSheet(self, *args, **kwargs):
        pass

    def show(self):
        self._oculto = False
        _Puente.llamar("setVisible", self._nombre, True)

    def hide(self):
        self._oculto = True
        _Puente.llamar("setVisible", self._nombre, False)

    def isHidden(self):
        return self._oculto


# Botón de la página -> método de MyApp que ejecuta
ACCIONES_BOTONES = {
    "Reportes": "LoadReport", "PlanPerf": "LoadPlan", "CtrlProceso": "LoadProc", "Topografia": "LoadTopo",
    "CurvaS": "PlotS", "Plano": "PlotPlano", "Dashboard": "PlotDash", "Desviacion": "LoadDesv",
    "GrafDesv": "PlotDesv", "FileLab": "ImportLab", "PlotLab": "PlotearLab", "Paradas": "PlotParadas",
    "WordReport": "GenerateWordReport", "FileAlmacen": "LoadAlmacen", "PlotAlmacenBtn": "PlotAlmacen",
    "CarpetaPlan": "LoadCarpetaPlan", "GenerarPlan": "PlanificarPerforacion", "PlantillaPlan": "ExportarPlantillaPlan",
    "CargarPlanManual": "CargarPlanManualExcel",
}
BOTONES_INICIALMENTE_DESHABILITADOS = (
    "PlanPerf", "CtrlProceso", "CurvaS", "Plano", "Dashboard", "GrafDesv", "FileLab", "PlotLab", "Paradas",
    "WordReport", "PlotAlmacenBtn", "GenerarPlan", "PlantillaPlan", "CargarPlanManual")

_PAGINA_FIGURA = """<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<link rel="stylesheet" href="__PREFIX__/_static/css/page.css" type="text/css">
<link rel="stylesheet" href="__PREFIX__/_static/css/boilerplate.css" type="text/css">
<link rel="stylesheet" href="__PREFIX__/_static/css/fbm.css" type="text/css">
<link rel="stylesheet" href="__PREFIX__/_static/css/mpl.css" type="text/css">
<script src="__PREFIX__/_static/js/mpl_tornado.js"></script><script src="__PREFIX__/js/mpl.js"></script>
<style>html,body{margin:0;background:#fff;overflow:hidden}#figure{margin:0}</style>
<script>
function mpl_ondownload(figure, format){ try{ pywebview.api.guardar_figura(__FIG__, format); }catch(e){ window.open(figure.id ? '__PREFIX__/' + __FIG__ + '/download.' + format : '#', '_blank'); } }
document.addEventListener('DOMContentLoaded', function(){
  var ws_type = mpl.get_websocket_type();
  var websocket = new ws_type("__WS__" + __FIG__ + "/ws");
  var fig = new mpl.figure(__FIG__, websocket, mpl_ondownload, document.getElementById('figure'));
  function ajustar(){
    var barra = fig.root.querySelector('.mpl-toolbar'); var alto_barra = barra ? barra.offsetHeight : 40;
    fig.canvas_div.style.width = Math.max(300, window.innerWidth - 4) + 'px';
    fig.canvas_div.style.height = Math.max(200, window.innerHeight - alto_barra - 8) + 'px';
  }
  window.addEventListener('resize', ajustar); setTimeout(ajustar, 300); setTimeout(ajustar, 1200);
});
</script><title>Gráfico</title></head><body><div id="mpl-warnings" class="mpl-warnings"></div><div id="figure"></div></body></html>"""


class _Figuras:
    """Servidor WebAgg de matplotlib (en un hilo) + ventanas pywebview, una por figura."""
    puerto = None
    abiertas = set()
    _iniciando = threading.Lock()

    @classmethod
    def iniciar_servidor(cls):
        with cls._iniciando:
            if cls.puerto:
                return cls.puerto
            import asyncio
            import matplotlib as mpl
            import tornado.ioloop
            from matplotlib.backends.backend_webagg import WebAggApplication
            from matplotlib._pylab_helpers import Gcf
            mpl.rcParams['webagg.open_in_browser'] = False
            mpl.rcParams['webagg.address'] = '127.0.0.1'
            mpl.rcParams['webagg.port'] = 8988
            mpl.rcParams['webagg.port_retries'] = 60

            def pagina(self, fignum):
                fignum = int(fignum)
                if Gcf.get_fig_manager(fignum) is None:
                    self.set_status(404)
                    self.finish("La figura ya fue cerrada.")
                    return
                html = (_PAGINA_FIGURA.replace("__PREFIX__", self.url_prefix).replace("__FIG__", str(fignum))
                        .replace("__WS__", f"ws://{self.request.host}{self.url_prefix}/"))
                self.finish(html)
            WebAggApplication.SingleFigurePage.get = pagina
            listo = threading.Event()

            def servir():
                asyncio.set_event_loop(asyncio.new_event_loop())
                WebAggApplication.initialize()
                cls.puerto = WebAggApplication.port
                listo.set()
                tornado.ioloop.IOLoop.current().start()
            threading.Thread(target=servir, daemon=True, name="webagg").start()
            listo.wait(15)
            return cls.puerto

    @classmethod
    def cerrar(cls, numero):
        cls.abiertas.discard(numero)
        try:
            plt.close(numero)
        except Exception:
            pass


def _mostrar_figuras_web(*args, **kwargs):
    """Reemplazo de plt.show(): abre cada figura nueva en una ventana pywebview y espera a que se cierren todas
    (igual que plt.show() bloqueante: el código que sigue se ejecuta recién al cerrarlas). Mientras espera libera el
    bloqueo de botones para poder usar otras funciones de la app."""
    if webview is None or _Puente.ventana is None:
        return
    nuevas = [n for n in plt.get_fignums() if n not in _Figuras.abiertas]
    if not nuevas:
        return
    puerto = _Figuras.iniciar_servidor()
    esperas = []
    for n in nuevas:
        fig = plt.figure(n)
        titulo = (fig._suptitle.get_text() if getattr(fig, "_suptitle", None) is not None else "") or \
                 (fig.axes[0].get_title() if fig.axes else "") or f"Gráfico {n}"
        ancho, alto = (fig.get_size_inches() * fig.dpi)
        ev = threading.Event()
        _Figuras.abiertas.add(n)
        ventana = webview.create_window(
            titulo.replace("\n", " ")[:90], url=f"http://127.0.0.1:{puerto}/{n}",
            width=int(min(1500, max(700, ancho + 40))), height=int(min(950, max(500, alto + 110))), min_size=(500, 350))

        def al_cerrar(n=n, ev=ev):
            _Figuras.cerrar(n)
            ev.set()
        ventana.events.closed += al_cerrar
        esperas.append(ev)
    _Puente.llamar("progresoFin")
    liberado = False
    try:
        _Puente.bloqueo.release()
        liberado = True
    except RuntimeError:
        pass
    try:
        for ev in esperas:
            ev.wait()
    finally:
        if liberado:
            _Puente.bloqueo.acquire()


try:
    from docx import Document
    from docx.shared import Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

# Licencia / vigencia de la versión: si se abre después de esta fecha, el aplicativo avisa que
# faltan componentes y se cierra (hay que entregar una versión actualizada).
FECHA_LICENCIA = datetime(2027, 12, 31).date()
VERSION_APP = "2.0 (interfaz pywebview)"

# Las observaciones con fecha de referencia hasta este día (incluido) ya fueron pagadas: no se pueden corregir y se
# dejan solo como registro en la última hoja del revision_*.xlsx ('Obs Pagadas ...').
FECHA_CIERRE_PAGOS = datetime(2026, 9, 19).date()
NOMBRE_HOJA_OBS_PAGADAS = f"Obs Pagadas hasta {FECHA_CIERRE_PAGOS:%d-%m-%y}"
# Máquinas que salieron de perforación: su última hoja reportada es su fecha de salida, así que no se les compara
# contra la fecha de corte general (CORTE_DESIGUAL). Nombres normalizados (solo A-Z y 0-9).
MAQUINAS_RETIRADAS_SIN_CORTE = ("HYDX5A05", "HYDX5A06")

# Los sondajes del proyecto se llaman MR##### (ver reportes de turno). Un sondaje ejecutado en
# Control de Proceso con otro prefijo (ej. GTC26-05, perforado por otra área) no figura en los
# reportes digitales: sus metros se toman de Control de Proceso (ver _detectar_sondajes_externos).
PREFIJOS_SONDAJE_PROYECTO = ("MR",)

# Tolerancia (m) para marcar un turno cuyo Avance (Prof. Final - Prof. Inicial, celda G9) no coincide con el
# total de metros de su tabla BROCAS/TRICONO (ver _diferencias_avance_brocas).
TOLERANCIA_AVANCE_BROCAS_M = 0.1

# Observaciones automáticas de calidad de datos (hojas 'Observaciones' y 'Obs Detalle' del revision_*.xlsx):
# tipo -> (qué detecta, cómo corregirlo)
TIPOS_OBSERVACION = {
    'CORTE_DESIGUAL': ("Una máquina tiene su último reporte varios días antes del corte general: el Real acumulado de esos días no la incluye.",
                       "Cargar sus reportes hasta el corte, o confirmar que no operó (y marcar su salida en el comentario del turno)."),
    'SONDAJE_VACIO': ("Hoja que reporta metros perforados (G9 > 0) sin sondaje (G4) y sin plataforma (A10).", "Completar el sondaje (G4) y la plataforma (A10) en la hoja. Las hojas en blanco sin metros no se observan."),
    'AVANCE_ATIPICO': ("Avance negativo o mayor a 60 m en un turno.", "Revisar Prof. Inicial / Prof. Final de la hoja."),
    'SONDAJE_FORMATO': ("El nombre del sondaje no tiene el formato MR#####-##.", "Corregir el nombre en la hoja."),
    'HOJA_DUPLICADA': ("Dos hojas de la misma máquina, fecha y turno.", "Eliminar o corregir una de las dos."),
    'HORAS_MAYOR_12': ("Horas cargables + no cargables suman más de 12 h en un turno de 12 h (ya se descuenta Q29 cuando U38 lo incluye, "
                       "según la plantilla de la hoja).",
                       "Revisar las categorías de paradas de la hoja: distorsionan las gráficas de eficiencia y paradas."),
    'HORAS_MENOR_12': ("Horas cargables + no cargables suman menos de 12 h (o 0 h) en un turno de 12 h.", "Completar las horas de la hoja."),
    'AVANCE_SIN_HORAS': ("Turno con avance pero 0 h de perforación normal.", "Completar las horas de perforación normal (afecta horas vs metros y eficiencia)."),
    'AVANCE_VS_BROCAS': ("El avance del turno (G9) no coincide con el total de su tabla BROCAS/TRICONO.",
                         "Restaurar las fórmulas Desde/Hasta de la broca o corregir la Prof. Final (ver causa probable)."),
    'DIAS_SIN_REPORTE': ("Varios días seguidos sin ninguna hoja de la máquina dentro de su periodo de trabajo.",
                         "Si Almacén reporta metros esos días faltan reportes; si no, es una parada."),
    'DIA_UNA_HOJA': ("Día con una sola hoja de turno (falta DIA o NOCHE).", "Confirmar que la máquina no trabajó el otro turno."),
    'ALMACEN_DIFERENCIA': ("Metros del día y máquina distintos entre los reportes y Almacén.", "Corregir el reporte o actualizar Almacén."),
    'CONTROL_VS_REPORTES': ("PROF. EJECUTADA del Control de Proceso distinta de lo que suman los reportes del sondaje.",
                            "Actualizar Control de Proceso o corregir las hojas (puede haber hojas con otro sondaje)."),
    'EJECUTADO_SIN_METROS': ("Sondaje en estado Ejecutado sin metros en los reportes cargados.", "Revisar el estado o cargar su reporte."),
    'EJECUTADO_SIN_FIN': ("Sondaje Ejecutado sin fecha FIN en Control de Proceso.", "Completar INICIO / FIN (columnas Y / Z)."),
    'FECHAS_CONTROL': ("INICIO/FIN del Control de Proceso se alejan más de 3 días del primer/último avance de los reportes.",
                       "Corregir las fechas (se usan en descuentos y en sondajes sin reporte digital)."),
    'SOBRE_LENGTH': ("Los reportes suman más que el LENGTH y que PROF. EJECUTADA del Control.", "Definir cuántos metros se contabilizan y actualizar el Control."),
    'SONDAJE_NO_EN_CONTROL': ("Sondaje de los reportes que no figura en Control de Proceso (o excluido).", "Corregir el nombre en la hoja o agregarlo al Control."),
    'PERFORANDO_SIN_REPORTES': ("Sondaje en Perforando sin reportes recientes.", "Actualizar el estado o cargar los reportes."),
}

OBJETIVO_DIARIO_M = 35  # Metros objetivo por máquina por día
META_TOTAL_PROYECTO = 28000  # Meta contractual total del proyecto, en metros
STALE_DAYS = 10  # Días sin reportar avance, sin señales en comentarios, para considerar retirada

# Fechas de COMPROMISO CONTRACTUAL de ingreso de cada máquina. El ingreso físico a veces se
# demora, pero la meta contractual (Meta_Diaria_Contrato) se cuenta desde esta fecha porque es
# el compromiso de la empresa de perforación. Una máquina que no esté en este diccionario usa
# como respaldo la fecha de su primer reporte real.
FECHAS_COMPROMISO_INGRESO = {
    'HYDX-5A-05': '2026-01-04',
    'HYDX-5A-06': '2026-02-27',
    'HYDX-5A-07': '2025-12-26',
    'JINSHI YN-1500': '2026-01-20',
    'XZCR-N18A': '2026-03-25',
}

# Frases (sin tildes, minúsculas) que en el comentario de turno (celda O4) indican que la
# máquina salió realmente de operación — permiten detectar la salida el mismo día que se
# reporta, sin esperar a que pasen STALE_DAYS de silencio.
EXIT_KEYWORDS = [
    "finalizacion del contrato", "fin del contrato", "fin de contrato",
    "termino de contrato", "desmovilizacion", "retiro definitivo",
    "culminan las actividades operativas", "culmina las actividades operativas",
    "salida definitiva", "cierre de operaciones",
]

# Frases que indican que la máquina sigue activa aunque no esté perforando (traslado,
# estandarización de plataforma, etc.) — evitan "falsos retiros" cuando el silencio en los
# reportes se debe a esto y no a que la máquina realmente se fue.
STANDBY_KEYWORDS = [
    "estandarizacion", "desestandarizacion", "traslado de maquina",
    "traslado de la maquina", "movilizacion", "reubicacion", "cambio de plataforma",
]

# --- Parámetros del planificador de perforación (botones CarpetaPlan / GenerarPlan / PlantillaPlan / CargarPlanManual) ---
PLAN_BUFFER_VIAS_M = 15  # Un punto a <= esta distancia de una vía la "cierra": solo 1 máquina a la vez en esa vía
# Vias.dxf viene dibujado como cientos de flechas sueltas a ambos lados de la vía: las flechas a
# <= PLAN_UNION_FLECHAS_M entre sí se agrupan en una misma vía (componente conectada), y dos
# máquinas sobre la misma vía solo chocan si están a <= PLAN_TRAMO_VIA_M (cierran el mismo tramo).
PLAN_UNION_FLECHAS_M = 25
PLAN_TRAMO_VIA_M = 300
PLAN_DIAS_INSTALACION = 1
PLAN_DIAS_DESMOVILIZACION = 1
PLAN_DIAS_RENDIMIENTO = 15  # Ventana (días hasta la fecha de corte) para el rendimiento de cada máquina
# Un rendimiento de la ventana solo es confiable si la máquina tuvo suficientes datos en ella. Una máquina
# recién instalada (ej. YN-1800: 6 días reportados y 2 m en un solo día) daría ~0.3 m/día y alargaría todo
# su plan: en ese caso se usa el promedio (mediana) de las demás máquinas, igual que las que no tienen reportes.
PLAN_MIN_DIAS_REPORTADOS = 10  # días con reporte dentro de la ventana
PLAN_MIN_DIAS_CON_AVANCE = 5   # días con metros > 0 dentro de la ventana (y, en su historia, para usar su promedio histórico)
# Progress (material volado) que NO se mina en el mes es una ventana de oportunidad: para elegir
# el punto "más cercano" su distancia se multiplica por este factor (0.8 = se ve un 20% más cerca).
PLAN_FACTOR_PROGRESS = 0.8
# Operativamente es difícil atender muchas máquinas juntas: dentro de PLAN_RADIO_MAQUINAS_M de cualquier
# máquina no puede haber más de PLAN_MAX_MAQUINAS_RADIO máquinas trabajando a la vez (esa máquina incluida)
# y, mientras haya otra opción, se prefiere que cada zona tenga una sola (se acepta una segunda solo si no
# hay un punto libre fuera del radio al que la máquina pueda entrar sin esperar).
PLAN_RADIO_MAQUINAS_M = 400
PLAN_MAX_MAQUINAS_RADIO = 2
PLAN_PREFERIR_UNA_MAQUINA = True
_CLAVE_ZONA = "__zona__"  # en ocupacion_vias: ocupación de TODAS las máquinas (sin importar la vía)
# Status de la hoja DDH (sin tildes, minúsculas) que indican que la plataforma ya tiene máquina
# o ya se perforó; si CUALQUIER fila de una plataforma (gemelos incluidos) tiene uno de estos,
# esa plataforma no es un punto pendiente.
PLAN_STATUS_OCUPADO = ("ejecutado", "perforando", "preinicio")
PLAN_STATUS_DESCARTADO = ("anulad", "cancelad", "descartad", "suspendid", "abortad")
# "Plataforma" = plataforma construida esperando máquina: se considera pendiente aunque ya tenga DDHID.
PLAN_STATUS_PENDIENTE_EXTRA = ("plataforma",)
# Planos mensuales (como el plano de programa del proyecto): color por mes calendario y forma por máquina.
PLAN_COLORES_MES = {11: '#E0143C', 12: '#FFB000', 1: '#0033FF', 2: '#1E7B1E', 3: '#9B26B6', 4: '#00A6A6',
                    5: '#8B4513', 6: '#FF69B4', 7: '#808000', 8: '#00BFFF', 9: '#A0522D', 10: '#000080'}
PLAN_MARCADORES_MAQUINA = ['s', '^', 'D', 'v', 'P', 'h', 'X', 'p', '*', '<', '>', 'd']
MESES_ES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
            "Septiembre", "Octubre", "Noviembre", "Diciembre"]


def _leer_geometrias_dxf(ruta_dxf):
    """Lee un DXF y devuelve sus líneas en 2D (solo X, Y — los contornos de SEM/PERFO están a
    medio banco y Vias en otro nivel que la topografía, así que la cota no se usa) como una
    lista de dicts {'pts': ndarray Nx2, 'cerrada': bool, 'capa': str}. Se ignoran 3DFACE y
    HATCH (en SEM/PERFO el HATCH repite el mismo contorno que la polilínea, y las 3DFACE son
    la superficie de corte). Los bloques (INSERT, ej. flechas de las vías) se explotan."""
    from ezdxf import path as ezdxf_path
    doc = ezdxf.readfile(ruta_dxf)
    geometrias = []

    def procesar(entidad, profundidad=0):
        tipo = entidad.dxftype()
        if tipo == "INSERT" and profundidad < 3:
            try:
                for sub in entidad.virtual_entities():
                    procesar(sub, profundidad + 1)
            except Exception:
                pass
            return
        if tipo not in ("LWPOLYLINE", "POLYLINE", "LINE", "ARC", "CIRCLE", "SPLINE", "ELLIPSE"):
            return
        if tipo == "POLYLINE" and entidad.get_mode() not in ("AcDb2dPolyline", "AcDb3dPolyline"):
            return  # mallas / polyface
        try:
            pts = np.array([(v.x, v.y) for v in ezdxf_path.make_path(entidad).flattening(1)], dtype=float)
        except Exception:
            return
        if len(pts) < 2:
            return
        if tipo == "LWPOLYLINE":
            cerrada = bool(entidad.closed)
        elif tipo == "POLYLINE":
            cerrada = bool(entidad.is_closed)
        elif tipo == "CIRCLE":
            cerrada = True
        else:
            cerrada = False
        cerrada = cerrada or (len(pts) >= 4 and np.hypot(*(pts[0] - pts[-1])) < 1e-6)
        geometrias.append({'pts': pts, 'cerrada': cerrada, 'capa': entidad.dxf.get('layer', '')})

    for entidad in doc.modelspace():
        procesar(entidad)
    return geometrias


def _distancia_punto_polilinea(x, y, pts):
    """Distancia mínima (en planta) del punto (x, y) a los segmentos de la polilínea `pts`."""
    a, b = pts[:-1], pts[1:]
    ab = b - a
    largo2 = (ab ** 2).sum(axis=1)
    largo2[largo2 == 0] = 1e-12
    t = np.clip(((x - a[:, 0]) * ab[:, 0] + (y - a[:, 1]) * ab[:, 1]) / largo2, 0, 1)
    proy = a + ab * t[:, None]
    return float(np.min(np.hypot(proy[:, 0] - x, proy[:, 1] - y)))


def _fecha_ddmm(ddmm, fecha_ref):
    """Convierte 'ddmm' (de nombres como SEM01_2610-2810.dxf) en fecha, eligiendo el año
    (anterior, actual o siguiente a fecha_ref) que deje la fecha más cerca de fecha_ref."""
    dia, mes = int(ddmm[:2]), int(ddmm[2:])
    candidatas = []
    for anio in (fecha_ref.year - 1, fecha_ref.year, fecha_ref.year + 1):
        try:
            candidatas.append(pd.Timestamp(year=anio, month=mes, day=dia))
        except ValueError:
            continue
    if not candidatas:
        raise ValueError(f"'{ddmm}' no es una fecha ddmm válida")
    return min(candidatas, key=lambda f: abs((f - fecha_ref).days))


def _strip_accents(texto):
    return ''.join(c for c in unicodedata.normalize('NFKD', texto) if not unicodedata.combining(c))


# Log de errores no controlados: cualquier excepción que llegue hasta aquí se guarda en
# este archivo (además de mostrarse en pantalla), para poder revisarla después sin
# depender de tener abierta la consola de Spyder en el momento en que ocurrió.
LOG_ERRORES = "drilltracking_errores.log"


def _registrar_en_log(texto):
    try:
        with open(LOG_ERRORES, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}]\n{texto}\n")
    except Exception:
        pass


def manejar_excepcion_global(exc_type, exc_value, exc_tb):
    """Captura cualquier excepción NO controlada por un try/except en toda la app
    (sys.excepthook). Sin esto, un error inesperado en un slot de PyQt5 puede cerrar la
    aplicación sin ningún mensaje o con un error genérico que no dice en qué archivo ni
    en qué línea ocurrió (como pasaba con el ValueError de formato de fecha al cargar un
    Excel de reporte). Aquí se muestra el tipo de error, dónde ocurrió exactamente
    (archivo y línea de nuestro propio código) y se deja constancia en LOG_ERRORES."""
    texto_traceback = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    print("\n" + "#" * 60)
    print("EXCEPCIÓN NO CONTROLADA:")
    print(texto_traceback)
    print("#" * 60 + "\n")
    _registrar_en_log(texto_traceback)

    ubicacion = ""
    frames = [f for f in traceback.extract_tb(exc_tb) if f.filename.endswith(('DrillTracking.py', os.path.basename(__file__)))]
    if frames:
        ultimo = frames[-1]
        ubicacion = f"\n\nUbicación: {os.path.basename(ultimo.filename)}, línea {ultimo.lineno}, función '{ultimo.name}'"

    mensaje = (
        f"Ocurrió un error inesperado que no fue capturado por la aplicación:\n\n"
        f"Tipo: {exc_type.__name__}\n"
        f"Detalle: {exc_value}"
        f"{ubicacion}\n\n"
        f"El detalle completo (traceback) se guardó en '{LOG_ERRORES}'.\n"
        f"La aplicación intentará seguir funcionando; si vuelve a fallar, cierre y "
        f"vuelva a abrir el programa."
    )
    try:
        QMessageBox.critical(None, "Error no controlado", mensaje)
    except Exception:
        pass


# Etapas de trabajo en el almacén de núcleos (recepción, fotografía, logueos, corte y
# muestreo), y en qué hoja/columna del Excel de GeoCore se registra el avance de cada una.
# (nombre_mostrado, hoja_excel, columna_valor, unidad)
ETAPAS_ALMACEN = [
    ("Recepción", "Recepción", "Metros", "m"),
    ("Fotografía", "Fotografía", "Avance", "m"),
    ("Logueo Geotécnico", "L_Geotécnico", "Avance", "m"),
    ("Logueo Geológico", "L_Geológico", "Avance", "m"),
    ("Corte", "Corte", "AVANCE", "m"),
    ("Muestreo", "Muestreo", "MUESTRAS", "muestras"),
]


# Categorías "canónicas" de paradas, derivadas analizando TODAS las etiquetas reales usadas
# en N14:N28 (cargables) y R16:R37 (no cargables) de los reportes de ejemplo — no una lista
# inventada. Cada entrada es (nombre_mostrado, prefijo_o_prefijos): una etiqueta de fila se
# agrupa bajo `nombre_mostrado` si, normalizada (sin tildes/mayúsculas/puntuación), EMPIEZA
# con alguno de sus prefijos (si `prefijo_o_prefijos` es None, se usa el propio nombre). Esto
# es necesario porque varias filas "catch-all" (sobre todo "Otros") se usan en la práctica
# para texto libre por turno (ej. "Otros: Traslado de personal/espera por grua"), y algunas
# categorías se escriben con pequeñas variaciones entre máquinas/turnos (ej. "Reperforando"
# vs "Reperforado", "Sac. y baj. tuberia otro." vs "...otros"). Lo que no calza con NINGÚN
# prefijo cae en "Otros (sin clasificar)" y se registra en self.categorias_paradas_no_reconocidas
# para poder revisarlo (puede ser una categoría nueva, o un dato mal tipeado en esa celda).
CATEGORIAS_CARGABLES_PARADAS = [
    ("Acondicionado/Obturado", None),
    ("Pruebas de Medición", None),
    ("Colocación y Arrastre", None),
    ("Movilizacion entre Fases", None),
    ("Movilización y estandarizacion por minera", None),
    ("Espera por plataforma", None),
    ("Espera por condiciones climáticas", None),
    ("Espera por decisión de cliente", None),
    ("Espera por voladura", None),
    ("Espera por tomernta eléctrica", None),  # así está escrito en la plantilla real (typo de origen)
    ("Espera por condiciones sociales", None),
    ("Espera Otros", None),
    ("Espera por combustible", None),
    ("Espera por repuesto", None),
]

CATEGORIAS_NO_CARGABLES_PARADAS = [
    ("Check list y Charla de seguridad", None),
    ("Orden y limpieza", None),
    ("Sac. y baj. tuberia cambio de linea", None),
    ("Sacando tuberia por fin de pozo", None),
    ("Sac. y baj. tuberia para revisar broca", None),
    ("Sac. y baj. tuberia cambio de broca", None),
    ("Sac. y baj. tuberia por tubo interior", None),
    ("Sac. y baj. tuberia otros", "Sac. y baj. tuberia otro"),
    ("Acondicionamiento de sondaje", None),
    ("Rimado e Instalación de Caising", None),
    ("Desistalación de caising", None),
    ("Recuperación tuberia/herramienta atrapada", None),
    ("Recuperación y maniobra por atrapamientos", None),
    ("Reperforando", "Reperfora"),  # cubre "Reperforando", "Reperforado" y "Reperforado/ Triconeo"
    ("Traslado de materiales, accesorios y máquina", "Traslado de materiales, accesorios y"),
    ("Instalación/Desinstalación de Plataforma o Máquina", "Instalacion"),
    ("Estandarización y Desestandarizacion de Plataforma", None),
    ("Estandarización de Plataforma", None),
    ("Stand By", None),
    ("Esperando por normas de seguridad", None),
    ("Horas no trabajadas por normas del cliente", None),
    ("Mantenimiento y Reparación", ("Mantenimiento y Reparación", "Mantenimiento y/o Reparación")),
    ("Mantenimiento", None),
    ("Horas muertas", None),
    ("Refrigerio", None),
    ("Inyeccion de Obturante", None),
    ("Ensanchado/Tricono", "Ensanchado"),
    ("Otros: Traslado de personal", "Otros traslado de personal"),
    ("Otros (Problemas Operativos)", "Otros problemas operativo"),
    ("Otros", None),
]


class MyApp:
    """Lógica de la aplicación. La interfaz (botones, mensajes y observaciones) está en interfaz_web/index.html y se
    maneja desde Api; aquí los botones y etiquetas son objetos _Widget que reflejan su estado en la página."""

    def __init__(self):
        self._widgets = {n: _Widget(n, habilitado=n not in BOTONES_INICIALMENTE_DESHABILITADOS) for n in ACCIONES_BOTONES}
        for nombre, widget in self._widgets.items():
            setattr(self, nombre, widget)
        self.Mensajes = _Widget("Mensajes")
        self.aboutlabel = _Widget("aboutlabel", oculto=True)
        self.errores_carga = []  # Errores detectados al leer los Excel de reportes (LoadReport)
        self.diferencias_brocas = pd.DataFrame()  # Turnos con avance distinto del total de su tabla de brocas
        self.categorias_paradas_no_reconocidas = []  # Etiquetas de paradas sin categoría conocida

    def _progreso(self, fraccion=None, texto=None):
        """Avance de la operación en curso (0 a 1) para la barra de progreso de la interfaz."""
        _Puente.progreso(fraccion, texto)

    def verificar_licencia(self):
        """False (y avisa) si la licencia / versión instalada ya venció."""
        if datetime.now().date() > FECHA_LICENCIA:
            QMessageBox.warning(self, "Faltan componentes",
                                "Faltan componentes para ejecutar DRILLTRACKING.\n\n"
                                f"La licencia / versión instalada venció el {FECHA_LICENCIA:%d/%m/%Y}.\n"
                                "Solicite la actualización del aplicativo.")
            return False
        return True

    def _compute_machine_lifecycle(self):
        """Determina el inicio y fin de operación de cada máquina.

        - 'start': fecha de COMPROMISO CONTRACTUAL (FECHAS_COMPROMISO_INGRESO) si está
          configurada, ya que la meta contractual se cuenta desde ahí aunque el ingreso físico
          se haya demorado. Si la máquina no está en el diccionario (equipo nuevo aún no
          configurado), se usa la fecha de su primer reporte real.
        - 'end': se detecta revisando el comentario de turno (columna 'Comentario', celda O4
          de cada hoja) de los últimos reportes de la máquina:
            * si aparece una frase de EXIT_KEYWORDS -> se marca como retirada de inmediato,
              sin esperar a que pase el umbral de silencio.
            * si aparece una frase de STANDBY_KEYWORDS (traslado/estandarización) -> se
              mantiene activa aunque lleve varios días sin reportar avance, evitando "falsos
              retiros" durante paradas cortas de reubicación.
            * si no hay ninguna señal explícita, se usa STALE_DAYS de silencio como respaldo.
        """
        fecha_max_global = self.df["Fecha"].max()
        lifecycle = {}
        for maquina, grupo in self.df.groupby("Maquina"):
            fechas = grupo["Fecha"]
            inicio_compromiso = pd.to_datetime(FECHAS_COMPROMISO_INGRESO.get(maquina), errors='coerce')
            inicio = inicio_compromiso if pd.notna(inicio_compromiso) else fechas.min()

            ultimo_reporte = fechas.max()
            activa = (fecha_max_global - ultimo_reporte).days <= STALE_DAYS

            # fillna ANTES de astype(str): pandas deja los NaN como float incluso después de
            # astype(str) (no los convierte al texto "nan"), así que si el comentario de
            # turno viene vacío en alguna de las últimas hojas, " ".join(...) fallaba con
            # "TypeError: sequence item N: expected str instance, float found".
            comentarios_recientes = grupo.sort_values("Fecha").tail(8)["Comentario"].fillna("").astype(str)
            texto_reciente = _strip_accents(" ".join(comentarios_recientes).lower())

            if any(kw in texto_reciente for kw in EXIT_KEYWORDS):
                activa = False
            elif any(kw in texto_reciente for kw in STANDBY_KEYWORDS):
                activa = True

            lifecycle[maquina] = {
                "start": inicio,
                "end": None if activa else ultimo_reporte,
            }
        return lifecycle

    def _registrar_error_carga(self, archivo, hoja, tipo, detalle):
        """Guarda un error detectado al leer un reporte (archivo Excel, hoja, tipo de
        problema y detalle) para poder mostrarlo/exportarlo después, en vez de perderlo
        en la consola o interrumpir la carga de todos los demás archivos."""
        self.errores_carga.append({
            "archivo": str(archivo),
            "hoja": str(hoja),
            "tipo": str(tipo),
            "detalle": str(detalle),
        })
        print(f"[AVISO] {archivo} | hoja '{hoja}' | {tipo}: {detalle}")

    @staticmethod
    def _normalizar_para_match(texto):
        """Minúsculas, sin tildes y sin puntuación (todo lo que no sea letra/número se
        vuelve un espacio, y los espacios se colapsan). Así "Otros: Traslado de personal"
        y "Otros :Traslado de personal" (o "Otros/Traslado...") se comparan igual — la
        puntuación de estas celdas es inconsistente entre turnos, pero el texto no."""
        texto = _strip_accents(texto.lower())
        texto = re.sub(r"[^a-z0-9]+", " ", texto).strip()
        return texto

    def _canonizar_categoria_parada(self, etiqueta, categorias_canonicas):
        """Empareja `etiqueta` (texto tal cual viene de la celda) con la categoría canónica
        cuyo prefijo (normalizado, ver _normalizar_para_match) más largo calce con ella.
        `categorias_canonicas` es una lista de (nombre_mostrado, prefijo_o_prefijos); si el
        prefijo es None se usa el propio nombre. Esto agrupa correctamente variantes de
        texto libre como "Otros: Traslado de personal/espera por grua" bajo una única
        categoría, sin perder categorías legítimas cuyo texto tiene un sufijo distinto (ej.
        "Espera por decisión de cliente CIERRE DE VIAS" -> "Espera por decisión de
        cliente"). Devuelve None si no calza con ninguna."""
        etiqueta_norm = self._normalizar_para_match(etiqueta)
        mejor_nombre = None
        mejor_largo = -1
        for nombre_mostrado, prefijos in categorias_canonicas:
            if prefijos is None:
                prefijos = (nombre_mostrado,)
            elif isinstance(prefijos, str):
                prefijos = (prefijos,)
            for prefijo in prefijos:
                prefijo_norm = self._normalizar_para_match(prefijo)
                if etiqueta_norm.startswith(prefijo_norm) and len(prefijo_norm) > mejor_largo:
                    mejor_nombre = nombre_mostrado
                    mejor_largo = len(prefijo_norm)
        return mejor_nombre

    def _valor_total_horas(self, df_temp, col_label, col_valor, fila_desde, fila_hasta, fila_fija):
        """Valor de la celda 'TOTAL HORAS' de un bloque del resumen de horas (cargables: etiqueta en N, valor en Q;
        no cargables: etiqueta en R, valor en U). Se busca por la etiqueta entre `fila_desde` y `fila_hasta` (filas de
        Excel, 1-based) porque algunas hojas tienen una fila de la plantilla eliminada y el total queda una fila más
        arriba (U37/Q28 en vez de U38/Q29): leer la celda fija daba 0 h en hojas que sí tienen horas. Si no se
        encuentra la etiqueta se usa la celda fija `fila_fija` (1-based)."""
        n_filas, n_cols = df_temp.shape
        if col_label < n_cols and col_valor < n_cols:
            for fila_excel in range(fila_desde, fila_hasta + 1):
                i = fila_excel - 1
                if i >= n_filas:
                    break
                etiqueta = df_temp.iat[i, col_label]
                if pd.notna(etiqueta) and self._normalizar_para_match(str(etiqueta)).startswith("total horas"):
                    return df_temp.iat[i, col_valor]
        i = fila_fija - 1
        return df_temp.iat[i, col_valor] if i < n_filas and col_valor < n_cols else np.nan

    def _extraer_categoria_paradas(self, df_temp, fila_inicio, fila_fin, col_label, col_valor,
                                    categorias_canonicas, archivo, hoja, excluir_labels=()):
        """Lee pares (etiqueta, horas) fila a fila entre `fila_inicio` y `fila_fin` (números
        de fila de Excel, 1-based) de las columnas `col_label`/`col_valor` (0-based, iloc), y
        agrupa cada etiqueta bajo su categoría canónica más cercana (ver
        _canonizar_categoria_parada). Lo que no calza con ninguna categoría conocida se
        registra en "Otros (sin clasificar)" y se deja constancia en errores_carga, en vez de
        crear una columna nueva por cada variante de texto libre (`excluir_labels` filtra
        subtítulos de sección que no son una categoría real, ej. "Tiempo de Espera/Stand by")."""
        categorias = {}
        n_filas, n_cols = df_temp.shape
        for fila_excel in range(fila_inicio, fila_fin + 1):
            i = fila_excel - 1
            if i >= n_filas or col_label >= n_cols:
                continue
            etiqueta = df_temp.iat[i, col_label]
            if pd.isna(etiqueta):
                continue
            etiqueta = " ".join(str(etiqueta).split())
            if not etiqueta or etiqueta in excluir_labels:
                continue
            # El 'TOTAL HORAS' no es una categoría: en hojas con una fila de plantilla eliminada cae dentro del rango.
            if self._normalizar_para_match(etiqueta).startswith("total horas"):
                continue
            valor = df_temp.iat[i, col_valor] if col_valor < n_cols else np.nan
            valor = pd.to_numeric(valor, errors="coerce")
            valor = 0.0 if pd.isna(valor) else float(valor)

            categoria = self._canonizar_categoria_parada(etiqueta, categorias_canonicas)
            if categoria is None:
                categoria = "Otros (sin clasificar)"
                # Diagnóstico aparte de errores_carga: esto no es un error que impida cargar
                # el reporte, solo una etiqueta de parada que no calzó con ninguna categoría
                # conocida (posible texto libre o categoría nueva no contemplada todavía).
                self.categorias_paradas_no_reconocidas.append({
                    "archivo": archivo, "hoja": hoja, "fila": fila_excel, "etiqueta": etiqueta,
                })
            categorias[categoria] = categorias.get(categoria, 0.0) + valor
        return categorias

    def _extraer_tabla_brocas(self, df_temp, texto_ancla, col_diametro, col_desde, col_hasta, col_total,
                               ventana_inicio=26, ventana_fin=45, max_filas_datos=4):
        """Busca la fila cuya celda en `col_diametro` sea `texto_ancla` (ej. "BROCAS",
        "TRICONO") dentro de una ventana de filas de la hoja, en vez de asumir una posición
        fija: en algunos reportes esta tabla aparece corrida 1-2 filas por un encabezado
        duplicado insertado a mano (mismo tipo de inconsistencia que ya se vio con fechas y
        con la celda de Máquina). El encabezado "Diametro"/"Díametro" puede estar 1-3 filas
        debajo del ancla; se leen hasta `max_filas_datos` filas debajo de ESE encabezado.
        Una fila cuenta como dato real solo si su celda de diámetro es un código corto tipo
        HQ/NQ/PQ/BQ (2-3 letras) — así se descartan encabezados repetidos, textos sueltos
        ("USADA", etc.) u otras filas de la plantilla que caen dentro de la ventana."""
        n_filas, n_cols = df_temp.shape
        if col_diametro >= n_cols:
            return []

        fila_ancla = None
        ancla_norm = self._normalizar_para_match(texto_ancla)
        for i in range(max(0, ventana_inicio - 1), min(n_filas, ventana_fin)):
            valor = df_temp.iat[i, col_diametro]
            if pd.notna(valor) and self._normalizar_para_match(str(valor)) == ancla_norm:
                fila_ancla = i
                break
        if fila_ancla is None:
            return []

        fila_header = None
        for offset in (1, 2, 3):
            i = fila_ancla + offset
            if i >= n_filas:
                break
            valor = df_temp.iat[i, col_diametro]
            if pd.notna(valor) and self._normalizar_para_match(str(valor)).startswith("diametro"):
                fila_header = i
                break
        if fila_header is None:
            return []

        registros = []
        for offset in range(1, max_filas_datos + 1):
            i = fila_header + offset
            if i >= n_filas:
                break
            diametro = df_temp.iat[i, col_diametro]
            if pd.isna(diametro):
                continue
            diametro_txt = str(diametro).strip().upper()
            if not re.fullmatch(r"[A-Z]{2,3}", diametro_txt):
                continue
            desde = pd.to_numeric(df_temp.iat[i, col_desde], errors="coerce") if col_desde < n_cols else np.nan
            hasta = pd.to_numeric(df_temp.iat[i, col_hasta], errors="coerce") if col_hasta < n_cols else np.nan
            total = pd.to_numeric(df_temp.iat[i, col_total], errors="coerce") if col_total < n_cols else np.nan
            registros.append({
                "diametro": diametro_txt,
                "desde": float(desde) if pd.notna(desde) else np.nan,
                "hasta": float(hasta) if pd.notna(hasta) else np.nan,
                "total": float(total) if pd.notna(total) else np.nan,
            })
        return registros

    def _maquinas_validas(self, df=None, columna="Maquina"):
        """Lista ordenada de valores únicos de `columna`, ignorando vacíos/NaN. Evita el
        TypeError de sorted()/unique() al mezclar texto con NaN (float) cuando alguna
        celda de Máquina viene vacía en un reporte (ver PlotDash)."""
        origen = df if df is not None else self.df
        valores = origen[columna].dropna().astype(str).str.strip()
        valores = valores[valores != ""]
        return sorted(valores.unique())

    def _normalizar_horas_turno(self, df):
        """Deja 'Horas Operativas' = horas NO cargables del turno (incluida la perforación normal), SIN las horas
        cargables (Q29), que es lo que asumen las gráficas de eficiencia y paradas (total del turno = Q29 + Operativas).
        Hay dos versiones de la plantilla del reporte de turno:
          - Anterior: U38 'TOTAL HORAS' = SUM(U14, U16:U37...) -> NO incluye Q29.
          - Nueva (desde ~ago/sep-2026): U38 = SUM(U14, U16:U29, ..., Q29) -> YA incluye Q29.
        Sumar Q29 + U38 en la nueva contaba las horas cargables dos veces (ej. 9 + 12 = 21 h en un turno de 12 h) y
        distorsionaba la eficiencia y las paradas. Se reconoce la versión de cada hoja comparando U38 con la suma
        de sus detalles (U14 + R16:U37): si U38 = detalles + Q29 incluye las cargables. El valor original de U38 se
        conserva en 'Horas U38 Original' y la marca en 'U38 Incluye Cargables'."""
        q = pd.to_numeric(df['Horas Paradas'], errors='coerce').fillna(0.0)
        u = pd.to_numeric(df['Horas Operativas'], errors='coerce').fillna(0.0)
        pn = pd.to_numeric(df['Horas Perforacion Normal'], errors='coerce').fillna(0.0)
        detalles = df['Detalle_No_Cargables'].map(
            lambda x: float(sum(v for v in x.values() if pd.notna(v))) if isinstance(x, dict) else 0.0)
        resto = u - (pn + detalles)
        incluye = (q > 0) & ((resto - q).abs() <= 0.06) & (resto.abs() > 0.06)
        df = df.copy()
        df['Horas U38 Original'] = df['Horas Operativas']
        df['U38 Incluye Cargables'] = incluye
        df['Horas Operativas'] = df['Horas Operativas'].astype(float)
        df.loc[incluye, 'Horas Operativas'] = (u - q)[incluye]
        return df

    def _diferencias_avance_brocas(self, tolerancia=TOLERANCIA_AVANCE_BROCAS_M):
        """Turnos cuyo AVANCE (celda G9: Prof. Final - Prof. Inicial, lo que suma el Excel de revisión) no
        coincide con los metros de su tabla BROCAS/TRICONO (lo que suma la tabla de brocas del Word). Las
        diferencias suelen venir de la hoja de origen: celdas Desde/Hasta de la broca escritas a mano
        (se pisó la fórmula =MIN/=MAX), una Prof. Final que no coincide con el último tramo perforado, o un
        turno sin tabla de brocas. Devuelve un DataFrame por turno con la diferencia (Avance - Brocas) y la
        causa probable, ordenado por fecha. Los metros se calculan igual que en _build_resumen_brocas."""
        columnas = ['Archivo', 'Hoja', 'Fecha', 'Turno', 'Maquina', 'Sondaje', 'Avance_Turno', 'Metros_Brocas',
                    'Diferencia', 'Mes_Periodo', 'Causa']
        filas = []
        for _, fila in self.df.iterrows():
            brocas = fila['Detalle_Brocas'] if isinstance(fila['Detalle_Brocas'], list) else []
            triconos = fila['Detalle_Tricono'] if isinstance(fila['Detalle_Tricono'], list) else []
            metros_brocas = 0.0
            for broca in brocas:
                metros_brocas += sum(self._distribuir_en_buckets(broca['desde'], broca['hasta']).values())
            for tricono in triconos:
                metros = tricono['total']
                if pd.isna(metros) and pd.notna(tricono['desde']) and pd.notna(tricono['hasta']):
                    metros = tricono['hasta'] - tricono['desde']
                if pd.notna(metros) and metros > 0:
                    metros_brocas += metros
            avance = float(fila['Avance Turno']) if pd.notna(fila['Avance Turno']) else 0.0
            diferencia = round(avance - metros_brocas, 3)
            if abs(diferencia) <= tolerancia:
                continue
            if not brocas and not triconos:
                causa = "El turno no tiene tabla BROCAS/TRICONO con datos: sus metros no entran a la tabla de brocas."
            elif avance > 0 and metros_brocas == 0:
                causa = ("La tabla BROCAS no registra metros (Desde = Hasta, total 0) pero el avance del turno es "
                         f"{avance:,.2f} m: revisar si se pisaron las fórmulas Desde/Hasta de la broca.")
            elif avance == 0:
                causa = (f"La tabla de brocas registra {metros_brocas:,.2f} m pero el avance del turno "
                         "(Prof. Final - Prof. Inicial) es 0.")
            elif diferencia > 0:
                causa = (f"El avance supera en {diferencia:,.2f} m al total de brocas: la Prof. Final es mayor que el "
                         "último tramo perforado o falta un tramo en la tabla de perforación.")
            else:
                causa = (f"El total de brocas supera en {-diferencia:,.2f} m al avance: revisar Prof. Inicial/Final o "
                         "tramos repetidos en la hoja.")
            fecha = pd.Timestamp(fila['Fecha']).normalize()
            filas.append({'Archivo': fila['Archivo'], 'Hoja': fila['Hoja'], 'Fecha': fecha, 'Turno': fila['Turno'],
                          'Maquina': fila['Maquina'], 'Sondaje': fila['Sondaje'], 'Avance_Turno': round(avance, 3),
                          'Metros_Brocas': round(metros_brocas, 3), 'Diferencia': diferencia,
                          'Mes_Periodo': self._mes_personalizado(fecha), 'Causa': causa})
        if not filas:
            return pd.DataFrame(columns=columnas)
        return pd.DataFrame(filas)[columnas].sort_values(['Fecha', 'Maquina', 'Hoja']).reset_index(drop=True)

    def _exportar_reporte_errores(self, carpeta):
        """Exporta a Word (o a texto plano si no hay python-docx instalado) el listado de
        errores detectados durante la carga de reportes: en qué archivo Excel, en qué
        hoja y por qué falló, para poder ubicarlos y corregirlos sin depender de tener
        abierta la consola de Spyder."""
        diferencias = getattr(self, 'diferencias_brocas', None)
        if diferencias is None:
            diferencias = pd.DataFrame()
        if not self.errores_carga and diferencias.empty:
            return None

        fecha_hoy = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        try:
            if DOCX_AVAILABLE:
                nombre_archivo = os.path.join(carpeta, f"Errores_Carga_Reportes_{fecha_hoy}.docx")
                doc = Document()
                titulo = doc.add_heading('Errores Detectados al Cargar Reportes de Perforación', level=0)
                titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
                doc.add_paragraph(f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}")
                if self.errores_carga:
                    doc.add_paragraph(
                        f"Se detectaron {len(self.errores_carga)} inconsistencia(s) durante la lectura de "
                        f"los archivos Excel de la carpeta seleccionada. Las filas afectadas fueron "
                        f"excluidas del análisis para que el resto de la información sí se pueda usar; "
                        f"corrija el Excel indicado (archivo y hoja) y vuelva a cargar la carpeta."
                    )

                    tabla = doc.add_table(rows=1, cols=4)
                    tabla.style = 'Light Grid Accent 1'
                    hdr = tabla.rows[0].cells
                    hdr[0].text, hdr[1].text, hdr[2].text, hdr[3].text = (
                        'Archivo Excel', 'Hoja', 'Tipo de Error', 'Detalle'
                    )
                    for err in self.errores_carga:
                        row = tabla.add_row().cells
                        row[0].text = err["archivo"]
                        row[1].text = err["hoja"]
                        row[2].text = err["tipo"]
                        row[3].text = err["detalle"]

                if not diferencias.empty:
                    doc.add_heading('Diferencias entre el Avance del turno y la tabla de brocas', level=1)
                    doc.add_paragraph(
                        f"{len(diferencias)} turno(s) tienen un Avance (celda G9 = Prof. Final - Prof. Inicial, lo que "
                        f"suma el Excel de revisión) distinto del total de su tabla BROCAS/TRICONO (lo que suma la "
                        f"tabla de brocas del reporte semanal) en más de {TOLERANCIA_AVANCE_BROCAS_M} m. Estas filas NO "
                        f"se excluyeron del análisis: los metros del reporte se mantienen; corrija la hoja indicada "
                        f"para que ambas cifras coincidan. Diferencia = Avance - Brocas."
                    )
                    tabla_dif = doc.add_table(rows=1, cols=8)
                    tabla_dif.style = 'Light Grid Accent 1'
                    cab = tabla_dif.rows[0].cells
                    for c, texto in zip(cab, ('Archivo Excel', 'Hoja', 'Fecha', 'Máquina', 'Avance (m)', 'Brocas (m)',
                                              'Diferencia (m)', 'Causa probable')):
                        c.text = texto
                    for r in diferencias.itertuples():
                        row = tabla_dif.add_row().cells
                        row[0].text = str(r.Archivo)
                        row[1].text = str(r.Hoja)
                        row[2].text = r.Fecha.strftime('%d/%m/%Y')
                        row[3].text = str(r.Maquina)
                        row[4].text = f"{r.Avance_Turno:,.2f}"
                        row[5].text = f"{r.Metros_Brocas:,.2f}"
                        row[6].text = f"{r.Diferencia:+,.2f}"
                        row[7].text = r.Causa

                doc.save(nombre_archivo)
                return nombre_archivo
            else:
                nombre_archivo = os.path.join(carpeta, f"Errores_Carga_Reportes_{fecha_hoy}.txt")
                with open(nombre_archivo, "w", encoding="utf-8") as f:
                    f.write("ERRORES DETECTADOS AL CARGAR REPORTES DE PERFORACIÓN\n")
                    f.write(f"Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}\n\n")
                    for err in self.errores_carga:
                        f.write(f"Archivo: {err['archivo']}\n")
                        f.write(f"Hoja: {err['hoja']}\n")
                        f.write(f"Tipo: {err['tipo']}\n")
                        f.write(f"Detalle: {err['detalle']}\n")
                        f.write("-" * 60 + "\n")
                    if not diferencias.empty:
                        f.write("\nDIFERENCIAS ENTRE EL AVANCE DEL TURNO Y LA TABLA DE BROCAS (no se excluyen)\n")
                        for r in diferencias.itertuples():
                            f.write(f"{r.Archivo} | {r.Hoja} | {r.Maquina} | Avance {r.Avance_Turno:,.2f} | "
                                    f"Brocas {r.Metros_Brocas:,.2f} | Dif {r.Diferencia:+,.2f} | {r.Causa}\n")
                return nombre_archivo
        except Exception as e:
            print(f"No se pudo exportar el reporte de errores: {e}")
            return None

    def LoadReport(self):
            self.PlanPerf.setEnabled(False)
            self.CtrlProceso.setEnabled(False)
            self.CurvaS.setEnabled(False)
            self.Plano.setEnabled(False)
            self.Dashboard.setEnabled(False)      
            self.FileLab.setEnabled(False) 
            self.PlotLab.setEnabled(False) 
            self.Mensajes.clear()
            self.errores_carga = []
            self.diferencias_brocas = pd.DataFrame()
            self.categorias_paradas_no_reconocidas = []
            # 1. Obtener ruta y validar
            dir_path = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta")
            if not dir_path:
                return

            ruta = Path(dir_path)
            archivos = list(ruta.glob("*.xlsx"))

            if not archivos:
                QMessageBox.information(self, "Aviso", "No se encontraron archivos .xlsx en la carpeta.")
                return

            avance_archivos = {'i': 0, 'n': max(1, len(archivos))}

            def leer_reporte(ruta_archivo):
                datos = []
                try:
                    xls = pd.ExcelFile(ruta_archivo)
                except Exception as e:
                    self._registrar_error_carga(ruta_archivo.name, "-", "No se pudo abrir el archivo", e)
                    return datos

                n_hojas = max(1, len(xls.sheet_names))
                for k_hoja, hoja in enumerate(xls.sheet_names):
                    self._progreso(0.85 * (avance_archivos['i'] + k_hoja / n_hojas) / avance_archivos['n'],
                                   f"Leyendo {ruta_archivo.name} ({avance_archivos['i'] + 1} de {avance_archivos['n']})")
                    try:
                        # Usamos el objeto xls para mayor velocidad
                        df_temp = pd.read_excel(xls, sheet_name=hoja, header=None)

                        # Horas Perforación Normal (R14/U14): están DENTRO del rango que suma
                        # "Horas Operativas" (U38, Hrs Paradas no-cargables), mezcladas con el
                        # tiempo muerto real. Se extraen aparte para poder mostrarlas como su
                        # propia categoría (ver _build_resumen_paradas_detallado).
                        horas_perf_normal = pd.to_numeric(df_temp.iloc[13, 20], errors="coerce")
                        horas_perf_normal = 0.0 if pd.isna(horas_perf_normal) else float(horas_perf_normal)

                        # Detalle por categoría de paradas: se lee la etiqueta y el valor de
                        # cada fila del rango y se agrupa bajo su categoría canónica más
                        # cercana (ver _canonizar_categoria_parada), porque algunas filas se
                        # usan para texto libre por turno. "Tiempo de Espera/Stand by" es un
                        # subtítulo de sección dentro de N14:N28, no una categoría real.
                        cat_cargables = self._extraer_categoria_paradas(
                            df_temp, fila_inicio=14, fila_fin=28, col_label=13, col_valor=16,
                            categorias_canonicas=CATEGORIAS_CARGABLES_PARADAS,
                            archivo=ruta_archivo.name, hoja=hoja,
                            excluir_labels={"Tiempo de Espera/Stand by"}
                        )
                        cat_no_cargables = self._extraer_categoria_paradas(
                            df_temp, fila_inicio=16, fila_fin=37, col_label=17, col_valor=20,
                            categorias_canonicas=CATEGORIAS_NO_CARGABLES_PARADAS,
                            archivo=ruta_archivo.name, hoja=hoja,
                        )

                        # Tablas de brocas/tricono (A29:F32 y G29:L32 aprox.) para el resumen
                        # de metros por diámetro de broca. Se buscan por ancla ("BROCAS"/
                        # "TRICONO") en vez de posición fija: algunas hojas tienen esta tabla
                        # corrida por un encabezado duplicado insertado a mano.
                        detalle_brocas = self._extraer_tabla_brocas(
                            df_temp, "BROCAS", col_diametro=0, col_desde=3, col_hasta=4, col_total=5
                        )
                        detalle_tricono = self._extraer_tabla_brocas(
                            df_temp, "TRICONO", col_diametro=6, col_desde=7, col_hasta=9, col_total=11
                        )

                        # Extraemos datos (basado en tu lógica original). "Hoja" se conserva
                        # sin recortar para poder ubicar el error exacto más abajo, aunque
                        # "Turno" luego se recorte para quedarse solo con el nombre del turno.
                        datos.append([
                            ruta_archivo.name,    # Archivo de origen
                            hoja,                 # Hoja (nombre real de la pestaña en Excel)
                            hoja,                 # Turno (se recorta más abajo)
                            df_temp.iloc[5, 4],   # Maquina
                            df_temp.iloc[3, 6],   # Sondaje
                            df_temp.iloc[9, 6],   # Prof Programada
                            df_temp.iloc[8, 6],   # Avance
                            self._valor_total_horas(df_temp, 13, 16, 22, 36, 29), # Hrs Paradas (Horas Operativas Cargables, Q29; Q28 si la hoja tiene una fila menos)
                            self._valor_total_horas(df_temp, 17, 20, 30, 45, 38), # U38 TOTAL HORAS (U37 si la hoja tiene una fila menos) (no cargables incl. Perf. Normal; en la plantilla nueva incluye además Q29 -> ver _normalizar_horas_turno)
                            df_temp.iloc[3, 14],  # Comentario de turno (O4)
                            horas_perf_normal,     # Horas Perforacion Normal (U14)
                            cat_cargables,         # Detalle por categoría cargable (N14:N28 / Q14:Q28)
                            cat_no_cargables,      # Detalle por categoría no cargable (R16:R37 / U16:U37)
                            detalle_brocas,        # Lista de {diametro,desde,hasta,total} (tabla BROCAS)
                            detalle_tricono,       # Lista de {diametro,desde,hasta,total} (tabla TRICONO)
                            df_temp.iloc[9, 0],    # A10 ZONA / Plataforma de la hoja (solo para revisión: SONDAJE_VACIO)
                        ])
                    except Exception as e:
                        self._registrar_error_carga(
                            ruta_archivo.name, hoja,
                            "No se pudo leer la hoja (estructura/celdas inesperadas)", e
                        )
                        continue
                return datos

            # 2. Procesar archivos
            data_total = []
            self._progreso(0.0, f"Leyendo {len(archivos)} archivo(s) de reportes…")
            for i_archivo, archivo in enumerate(archivos):
                avance_archivos['i'] = i_archivo
                data_total.extend(leer_reporte(archivo))
            self._progreso(0.86, "Ordenando y validando los datos…")

            if not data_total:
                mensaje = "No se pudo extraer información válida de los reportes, compruebe que la carpeta contenga los reportes correctos."
                if self.errores_carga:
                    archivo_errores = self._exportar_reporte_errores(str(ruta))
                    mensaje += f"\n\nSe detectaron {len(self.errores_carga)} error(es) al leer los Excel."
                    if archivo_errores:
                        mensaje += f"\nDetalle exportado a:\n{archivo_errores}"
                QMessageBox.warning(self, "Error", mensaje)
                return

            try:
                # 3. Crear DataFrame
                columnas = ["Archivo", "Hoja", "Turno", "Maquina", "Sondaje", "Profundidad Programada",
                            "Avance Turno", "Horas Paradas", "Horas Operativas", "Comentario",
                            "Horas Perforacion Normal", "Detalle_Cargables", "Detalle_No_Cargables",
                            "Detalle_Brocas", "Detalle_Tricono", "Plataforma Hoja"]

                self.df = pd.DataFrame(data_total, columns=columnas)

                # --- Fecha: se parsea con el formato esperado (dd-mm-aa) y, para las filas
                # que no calcen (p.ej. una hoja nombrada con "_" en vez de "-", o con otro
                # separador), se intenta un segundo parseo más flexible ANTES de descartarlas.
                # Antes, un solo pd.to_datetime(..., format="%d-%m-%y") sin errors="coerce"
                # lanzaba un ValueError sin capturar y cerraba/colgaba la aplicación entera
                # (ej. "ValueError: time data '04_09-26' doesn't match format '%d-%m-%y'"),
                # sin decir en qué archivo/hoja estaba el problema.
                fecha_texto = self.df["Turno"].astype(str).str[:8]
                fecha_parseada = pd.to_datetime(fecha_texto, format="%d-%m-%y", errors="coerce")

                pendientes = fecha_parseada.isna()
                if pendientes.any():
                    fecha_alternativa = fecha_texto[pendientes].str.replace("_", "-", regex=False).str.strip()
                    fecha_parseada.loc[pendientes] = pd.to_datetime(
                        fecha_alternativa, dayfirst=True, errors="coerce"
                    )

                self.df["Fecha"] = fecha_parseada

                sin_fecha = self.df["Fecha"].isna()
                if sin_fecha.any():
                    for _, fila in self.df[sin_fecha].iterrows():
                        self._registrar_error_carga(
                            fila["Archivo"], fila["Hoja"],
                            "Fecha de la hoja no reconocida",
                            f'El nombre de la hoja empieza con "{fila["Hoja"][:8]}", que no coincide '
                            f'con el formato esperado dd-mm-aa (ej. "04-09-26"); la fila fue excluida.'
                        )
                    self.df = self.df[~sin_fecha].copy()

                # --- Fecha fuera de rango: una pestaña con el año mal tipeado (ej. "02-09-02"
                # en vez de "02-09-26") pasa el parseo SIN error, pero arruina las agrupaciones
                # por semana/mes y los rangos de los sliders (PlotDash, Curva S, etc.). Se marca
                # como sospechosa y se excluye si cae muy fuera de la ventana razonable.
                if not self.df.empty:
                    fecha_min_valida = pd.Timestamp("2020-01-01")
                    fecha_max_valida = pd.Timestamp.now() + pd.DateOffset(days=30)
                    fecha_fuera_rango = (self.df["Fecha"] < fecha_min_valida) | (self.df["Fecha"] > fecha_max_valida)
                    if fecha_fuera_rango.any():
                        for _, fila in self.df[fecha_fuera_rango].iterrows():
                            self._registrar_error_carga(
                                fila["Archivo"], fila["Hoja"],
                                "Fecha fuera de rango (posible año mal escrito)",
                                f'La hoja "{fila["Hoja"]}" se interpretó como '
                                f'{fila["Fecha"].strftime("%d/%m/%Y")}, fuera del rango esperado del '
                                f'proyecto; probablemente el año en el nombre de la pestaña está mal '
                                f'escrito. La fila fue excluida.'
                            )
                        self.df = self.df[~fecha_fuera_rango].copy()

                if self.df.empty:
                    archivo_errores = self._exportar_reporte_errores(str(ruta))
                    mensaje = f"No quedó ninguna fila válida: las {len(self.errores_carga)} hojas leídas tuvieron errores."
                    if archivo_errores:
                        mensaje += f"\n\nDetalle exportado a:\n{archivo_errores}"
                    QMessageBox.critical(self, "Error", mensaje)
                    return

                self.df["Turno"] = self.df["Turno"].str[9:]

                # --- Máquina: una celda vacía (NaN) mezclada con texto rompe cualquier
                # sorted()/unique() posterior con "TypeError: '<' not supported between
                # instances of 'float' and 'str'" (ver PlotDash). Se detecta y excluye aquí,
                # dejando constancia de en qué archivo/hoja está la celda vacía.
                maquina_vacia = self.df["Maquina"].isna() | (self.df["Maquina"].astype(str).str.strip() == "")
                if maquina_vacia.any():
                    for _, fila in self.df[maquina_vacia].iterrows():
                        self._registrar_error_carga(
                            fila["Archivo"], fila["Hoja"],
                            "Celda de Máquina vacía",
                            "La celda de Máquina (fila 6, columna E de la hoja) está vacía; la fila fue excluida del análisis."
                        )
                    self.df = self.df[~maquina_vacia].copy()
                self.df["Maquina"] = self.df["Maquina"].astype(str).str.strip()

                if self.df.empty:
                    archivo_errores = self._exportar_reporte_errores(str(ruta))
                    mensaje = f"No quedó ninguna fila válida después de limpiar Fecha/Máquina ({len(self.errores_carga)} error(es))."
                    if archivo_errores:
                        mensaje += f"\n\nDetalle exportado a:\n{archivo_errores}"
                    QMessageBox.critical(self, "Error", mensaje)
                    return

                self._progreso(0.90, "Normalizando horas de los turnos…")
                self.df = self._normalizar_horas_turno(self.df)
                excluidos_ed = self.df[self.df['Sondaje'].astype(str).str.startswith('ED')]
                self.excluidos_ed = {'hojas': len(excluidos_ed),
                                     'metros': float(pd.to_numeric(excluidos_ed['Avance Turno'], errors='coerce').fillna(0).sum()),
                                     'detalle': (excluidos_ed.assign(**{'Avance Turno': pd.to_numeric(excluidos_ed['Avance Turno'], errors='coerce').fillna(0.0),
                                                                        'Fecha': pd.to_datetime(excluidos_ed['Fecha'])})
                                                 .groupby(['Sondaje', 'Maquina'])
                                                 .agg(Hojas=('Hoja', 'count'), Metros=('Avance Turno', 'sum'), Desde=('Fecha', 'min'),
                                                      Hasta=('Fecha', 'max'), Programada=('Profundidad Programada', 'max'))
                                                 .reset_index())}
                self.df = self.df[~self.df['Sondaje'].astype(str).str.startswith('ED')]
                self.df = self.df.sort_values("Fecha")

                df_agrupado = self.df.groupby(['Fecha', 'Maquina'])['Avance Turno'].sum().reset_index()
                self.df_final = df_agrupado.pivot(index='Fecha', columns='Maquina', values='Avance Turno')
                self.df_final['Total Dia'] = self.df_final.sum(axis=1)

                self.df_final = self.df_final.reset_index()
                self.df_final.columns.name = None

                self.df_final = self.df_final.fillna(0)

                self.df["Fecha"] = pd.to_datetime(self.df["Fecha"])
                self._progreso(0.93, "Detectando el ciclo de vida de las máquinas…")
                self.machine_lifecycle = self._compute_machine_lifecycle()
                self._progreso(0.96, "Generando revision_*.xlsx y las observaciones…")
                self._actualizar_revision_con_validacion_almacen()  # después del ciclo de vida: las observaciones lo usan
                self._progreso(1.0, "Reportes cargados")

                print("Datos cargados exitosamente:")
                print(self.df.head())

                mensaje_exito = f"Se cargaron {len(self.df)} registros."
                try:
                    self.diferencias_brocas = self._diferencias_avance_brocas()
                except Exception as e_dif:
                    traceback.print_exc()
                    self.diferencias_brocas = pd.DataFrame()
                    print(f"No se pudo comparar el avance con la tabla de brocas: {e_dif}")
                if self.errores_carga or not self.diferencias_brocas.empty:
                    archivo_errores = self._exportar_reporte_errores(str(ruta))
                    if self.errores_carga:
                        mensaje_exito += (
                            f"\n\nSe detectaron {len(self.errores_carga)} inconsistencia(s) en los Excel de "
                            f"origen (filas excluidas del análisis)."
                        )
                    if not self.diferencias_brocas.empty:
                        mensaje_exito += (
                            f"\n\n{len(self.diferencias_brocas)} turno(s) tienen un avance distinto del total de su "
                            f"tabla de brocas (netos {self.diferencias_brocas['Diferencia'].sum():+,.2f} m): no se "
                            f"excluyen, pero hay que corregir esas hojas para que cuadren."
                        )
                    if archivo_errores:
                        mensaje_exito += f"\nDetalle exportado a:\n{archivo_errores}"
                    else:
                        mensaje_exito += "\nRevise la consola para el detalle."

                QMessageBox.information(self, "Éxito", mensaje_exito)
                self.Mensajes.setText(
                    "Reportes Cargados" +
                    (f" — {len(self.errores_carga)} error(es), ver reporte exportado" if self.errores_carga else "") +
                    (f" — {len(self.diferencias_brocas)} turno(s) con avance distinto de brocas, ver reporte"
                     if not self.diferencias_brocas.empty else "")
                )
                self.CtrlProceso.setEnabled(True)

            except Exception as e:
                # --- MANEJO CON TRACEBACK: si algo más adelante (pivot, groupby, etc.)
                # falla, se muestra el error detallado (incluyendo dónde ocurrió exactamente)
                # en vez de cerrar la aplicación o dejar al usuario sin ninguna pista.
                print("\n" + "="*50)
                print("ERROR DETECTADO EN LOADREPORT:")
                traceback.print_exc()
                print("="*50 + "\n")

                ubicacion = ""
                frames = traceback.extract_tb(e.__traceback__)
                if frames:
                    ultimo = frames[-1]
                    ubicacion = f"\nUbicación: {os.path.basename(ultimo.filename)}, línea {ultimo.lineno}, función '{ultimo.name}'"

                error_detallado = f"Tipo de error: {type(e).__name__}\nDetalle: {str(e)}{ubicacion}"
                mensaje = f"Error al procesar los reportes: {error_detallado}\n\nRevise la consola para más detalles."

                # Si ya se habían detectado inconsistencias en filas anteriores antes de que
                # este error interrumpiera el resto del procesamiento, se exportan igual: no
                # tiene sentido perder ese diagnóstico solo porque un paso posterior falló.
                if self.errores_carga:
                    archivo_errores = self._exportar_reporte_errores(str(ruta))
                    if archivo_errores:
                        mensaje += f"\n\nAdemás se habían detectado {len(self.errores_carga)} inconsistencia(s) antes del error; detalle exportado a:\n{archivo_errores}"

                QMessageBox.critical(self, "Error de Ejecución", mensaje)
                self.Mensajes.setText(mensaje)
            
    def LoadPlan(self):
            self.Mensajes.clear()
            file_path, _ = QFileDialog.getOpenFileName(
                self, "Seleccionar Avance de perforacion planeado", "", "Excel Files (*.xlsx; *.xlsm)"
            )
            
            if file_path:
                try:
                    # 1. Cargar el archivo Excel
                    self.plan = pd.read_excel(file_path)
                    
                    # Aseguramos que las fechas en ambos DF sean datetime para evitar errores de merge
                    if hasattr(self, 'df'):
                        self.df["Fecha"] = pd.to_datetime(self.df["Fecha"])
                    else:
                        raise Exception("No se han cargado los reportes previos (self.df no existe).")
    
                    self.BD_Union["INICIO.1"] = self._parse_fechas_control(self.BD_Union["INICIO.1"])
                    self.BD_Union["FIN.1"] = self._parse_fechas_control(self.BD_Union["FIN.1"])
                    # FIN anterior a INICIO (error de digitación en Control de Proceso): se invierten para que el
                    # "Metraje Descontado" no se pierda en silencio (date_range vacío / días negativos).
                    invertido = self.BD_Union["FIN.1"] < self.BD_Union["INICIO.1"]
                    if invertido.any():
                        self.BD_Union.loc[invertido, ["INICIO.1", "FIN.1"]] = self.BD_Union.loc[invertido, ["FIN.1", "INICIO.1"]].values
                        print("Fechas INICIO/FIN invertidas en Control de Proceso (se corrigieron): "
                              + ", ".join(self.BD_Union.loc[invertido, "Sondaje"].astype(str)))
                    
                    # Calculamos la cantidad de días del rango (incluyente)
                    self.BD_Union["Dias_Rango"] = (self.BD_Union["FIN.1"] - self.BD_Union["INICIO.1"]).dt.days + 1
                    
                    # Calculamos el descuento diario por cada Identificador
                    self.BD_Union["Descuento_Diario"] = self.BD_Union["Metraje Descontado"] / self.BD_Union["Dias_Rango"]
                    
                    # 2. Crear un dataframe de descuentos expandido por fecha
                    descuentos_lista = []
                    
                    for _, fila in self.BD_Union.iterrows():
                        if fila["Metraje Descontado"] > 0:
                            # Generar rango de fechas para este descuento
                            rango_fechas = pd.date_range(start=fila["INICIO.1"], end=fila["FIN.1"])
                            
                            df_temp = pd.DataFrame({
                                "Fecha": rango_fechas,
                                "Descuento_Valor": fila["Descuento_Diario"]
                            })
                            descuentos_lista.append(df_temp)
                    
                    # Consolidar todos los descuentos por fecha
                    if descuentos_lista:
                        df_descuentos_total = pd.concat(descuentos_lista)
                        df_descuentos_diarios = df_descuentos_total.groupby("Fecha")["Descuento_Valor"].sum().reset_index()
                    else:
                        df_descuentos_diarios = pd.DataFrame(columns=["Fecha", "Descuento_Valor"])
                    
                    # 3. Procesar el avance real (tu código base)
                    self.df["Fecha"] = pd.to_datetime(self.df["Fecha"])
                    real_diario = (
                        self.df.groupby("Fecha")["Avance Turno"]
                        .sum()
                        .reset_index()
                    )
                    real_diario.rename(columns={"Avance Turno": "Avance_Real_Bruto"}, inplace=True)

                    # Metros de sondajes sin reporte digital (perforados por otra área, ej. GTC26-05):
                    # se suman al avance del día en que se perforaron (según Control de Proceso).
                    real_diario = real_diario.merge(self._avance_externo_diario(), on="Fecha", how="outer").fillna(0)
                    real_diario["Avance_Real_Bruto"] = real_diario["Avance_Real_Bruto"] + real_diario["Avance_Externo"]
                    
                    # 4. Unir Avance Real con Descuentos y calcular el Neto
                    real_diario = real_diario.merge(df_descuentos_diarios, on="Fecha", how="left").fillna(0)
                    
                    # Restamos el descuento prorrateado al avance del día
                    real_diario["Avance_Real_Diario"] = real_diario["Avance_Real_Bruto"] - real_diario["Descuento_Valor"]
                    
                    # 5. Generar Acumulados y Curva S
                    real_diario = real_diario.sort_values("Fecha")
                    real_diario["Real_Acumulado"] = real_diario["Avance_Real_Diario"].cumsum()
                    
                    # Si el plan termina ANTES que los reportes (ej. el plan llega a 28,000 m el 22/10 y hay reportes
                    # hasta el 01/11), el merge por fecha cortaba la Curva S real —y la "Fecha de corte" del Word—
                    # en la última fecha del plan. Se extiende el plan con su último acumulado (queda plano) hasta
                    # la última fecha con avance real, para que el corte sea el del último reporte cargado.
                    plan_curva = self.plan.copy()
                    plan_curva["Fecha"] = pd.to_datetime(plan_curva["Fecha"])
                    ultima_plan, ultima_real = plan_curva["Fecha"].max(), real_diario["Fecha"].max()
                    aviso_plan = ""
                    if ultima_real > ultima_plan:
                        ultimo_acumulado = plan_curva.sort_values("Fecha")["Plan_Acumulado"].dropna().iloc[-1]
                        extension = pd.DataFrame({"Fecha": pd.date_range(ultima_plan + pd.Timedelta(days=1), ultima_real),
                                                  "Plan_Acumulado": ultimo_acumulado})
                        plan_curva = pd.concat([plan_curva, extension], ignore_index=True)
                        aviso_plan = (f"\n\nEl plan termina el {ultima_plan:%d/%m/%Y} pero hay avance real hasta el "
                                      f"{ultima_real:%d/%m/%Y}: se mantuvo el plan en {ultimo_acumulado:,.0f} m desde esa "
                                      f"fecha para que la Curva S y la fecha de corte lleguen al último reporte.")
                    curva_s = plan_curva.merge(
                        real_diario,
                        on="Fecha",
                        how="left"
                    )
                    
                    # --- El resto de tu lógica de etiquetas y marcadores se mantiene igual ---
                    curva_s["es_miercoles"] = curva_s["Fecha"].dt.weekday == 2
                    curva_s["label_plan"] = curva_s.apply(
                        lambda r: f'{r["Plan_Acumulado"]:,.0f}' if r["es_miercoles"] else "", axis=1
                    )
                    curva_s["label_real"] = curva_s.apply(
                        lambda r: f'{r["Real_Acumulado"]:,.0f}' 
                        if r["es_miercoles"] and not pd.isna(r["Real_Acumulado"]) else "", axis=1
                    )
                    curva_s["marker_plan"] = curva_s["es_miercoles"].map(lambda x: 7 if x else 3)
                    curva_s["marker_real"] = (
                        curva_s["es_miercoles"] & curva_s["Real_Acumulado"].notna()
                    ).map(lambda x: 7 if x else 3)
    
                    # Guardamos el resultado en el objeto de la clase
                    self.curva_s = curva_s
                    self._actualizar_revision_con_validacion_almacen()  # la conciliación compara con la Curva S
                    
                    QMessageBox.information(self, "Éxito", "Se importó y procesó correctamente el archivo." + aviso_plan)
                    print(self.curva_s)
                    self.Mensajes.setText("Se cargo el Plan para Curva S")
                    self.CurvaS.setEnabled(True)
                    self.Plano.setEnabled(True)
                    self.Dashboard.setEnabled(True)
                    self.FileLab.setEnabled(True)
                    self.Paradas.setEnabled(True)
                    self.WordReport.setEnabled(True)

                    
    
                except Exception as e:
                    # --- AQUÍ ESTÁ EL MANEJO CON TRACEBACK ---
                    print("\n" + "="*50)
                    print("ERROR DETECTADO EN LOADPLAN:")
                    traceback.print_exc() # Esto imprime el error completo con línea exacta en la consola
                    print("="*50 + "\n")
    
                    # Mensaje para el usuario final en la interfaz
                    error_detallado = f"Tipo de error: {type(e).__name__}\nDetalle: {str(e)}"
                    mensaje = f"Error al procesar: {error_detallado}\n\nRevise la consola para más detalles."
                    QMessageBox.critical(self, "Error de Ejecución", mensaje)
                    self.Mensajes.setText(mensaje)
                    
    def _build_df_clean(self):
        """Aplica el ciclo de vida detectado de cada máquina (self.machine_lifecycle) al
        avance diario (self.df_final), y calcula la meta contractual diaria de forma
        dinámica: Maquinas_Activas(fecha) * OBJETIVO_DIARIO_M. Reemplaza los antiguos
        diccionarios de fechas y umbrales fijos por metraje planificado."""
        lifecycle_config = self.machine_lifecycle
        exclude_cols = ['Fecha', 'Total Dia', 'Semana_Label', 'Promedio_Diario_Maquinas']
        machine_cols = [col for col in self.df_final.columns if col not in exclude_cols]

        self.df_final['Fecha'] = pd.to_datetime(self.df_final['Fecha'])
        df_clean = self.df_final.copy()

        # Limpieza de datos basada en el ciclo de vida (Asignar NaN fuera de operación)
        for machine in machine_cols:
            if machine in lifecycle_config:
                start_dt = lifecycle_config[machine]['start']
                df_clean.loc[df_clean['Fecha'] < start_dt, machine] = np.nan

                end_dt = lifecycle_config[machine]['end']
                if end_dt is not None:
                    df_clean.loc[df_clean['Fecha'] > end_dt, machine] = np.nan

        def _maquinas_activas_meta(fecha):
            # La meta contractual cuenta las 5 máquinas contratadas (FECHAS_COMPROMISO_INGRESO)
            # desde el inicio del proyecto, sin importar cuándo ingresaron físicamente cada una
            # (el compromiso de metraje aplica igual desde el día 1). Solo la SALIDA detectada
            # automáticamente (cfg['end']) reduce la cantidad de máquinas contadas.
            return sum(
                1 for maquina, cfg in lifecycle_config.items()
                if maquina in FECHAS_COMPROMISO_INGRESO and (cfg['end'] is None or fecha <= cfg['end'])
            )

        df_clean['Maquinas_Activas'] = df_clean['Fecha'].apply(_maquinas_activas_meta)
        df_clean['Meta_Diaria_Contrato'] = df_clean['Maquinas_Activas'] * OBJETIVO_DIARIO_M
        # Agrupación Semanal (Miércoles a Martes)
        df_clean['Semana_Label'] = df_clean['Fecha'].dt.to_period('W-TUE')
        return df_clean, machine_cols

    def _build_resumen_semanal(self, df_clean, machine_cols):
        """Agregación semanal: suma total vs meta contractual, y promedio diario por máquina."""
        resumen_semanal_1 = df_clean.groupby('Semana_Label').agg(
            Suma_Semanal=('Total Dia', 'sum'),
            Meta_Semanal=('Meta_Diaria_Contrato', 'sum'),
            Fecha_Inicio=('Fecha', 'min'),
            Fecha_Fin=('Fecha', 'max')
        ).reset_index()
        resumen_semanal_1['Eje_X'] = (resumen_semanal_1['Fecha_Inicio'].dt.strftime('%d%b') + "-" +
                                      resumen_semanal_1['Fecha_Fin'].dt.strftime('%d%b'))

        # Al promediar las columnas de máquinas limpias, los NaN (máquinas fuera de operación) se ignoran automáticamente
        df_prom = df_clean.copy()
        df_prom['Promedio_Diario_Maquinas'] = df_prom[machine_cols].mean(axis=1)
        resumen_semanal_2 = df_prom.groupby('Semana_Label').agg(
            Promedio_Semanal=('Promedio_Diario_Maquinas', 'mean'),
            Fecha_Inicio=('Fecha', 'min'),
            Fecha_Fin=('Fecha', 'max')
        ).reset_index()
        resumen_semanal_2['Eje_X'] = (resumen_semanal_2['Fecha_Inicio'].dt.strftime('%d%b') + "-" +
                                      resumen_semanal_2['Fecha_Fin'].dt.strftime('%d%b'))
        return resumen_semanal_1, resumen_semanal_2

    def _build_resumen_paradas(self):
        """Agregación semanal POR MÁQUINA de horas operativas vs horas paradas y % de
        eficiencia. Se calcula por máquina (en vez de un total de la flota) porque un equipo
        con muchas horas paradas puede quedar oculto al promediar con el resto."""
        df_horas = self.df.copy()
        df_horas['Fecha'] = pd.to_datetime(df_horas['Fecha'])
        df_horas['Semana_Label'] = df_horas['Fecha'].dt.to_period('W-TUE')

        resumen_paradas = df_horas.groupby(['Semana_Label', 'Maquina']).agg(
            Horas_Operativas=('Horas Operativas', 'sum'),
            Horas_Paradas=('Horas Paradas', 'sum'),
        ).reset_index()
        # Eje_X se deriva de los límites propios de la semana (miércoles a martes), NO de las
        # fechas realmente reportadas por cada máquina: si se usara min/max de lo reportado,
        # dos máquinas en la MISMA semana calendario podían terminar con una etiqueta o fecha
        # de inicio ligeramente distinta (según qué día exacto reportaron turno), y eso rompía
        # la alineación de columnas entre subplots de distintas máquinas.
        resumen_paradas['Fecha_Inicio'] = resumen_paradas['Semana_Label'].dt.start_time.dt.normalize()
        resumen_paradas['Fecha_Fin'] = resumen_paradas['Semana_Label'].dt.end_time.dt.normalize()
        resumen_paradas['Eje_X'] = (resumen_paradas['Fecha_Inicio'].dt.strftime('%d%b') + "-" +
                                    resumen_paradas['Fecha_Fin'].dt.strftime('%d%b'))
        total_horas = resumen_paradas['Horas_Operativas'] + resumen_paradas['Horas_Paradas']
        resumen_paradas['Pct_Eficiencia'] = np.where(
            total_horas > 0, resumen_paradas['Horas_Operativas'] / total_horas * 100, np.nan
        )
        return resumen_paradas

    def _build_resumen_paradas_detallado(self, fecha_inicio=None, fecha_fin=None):
        """Resumen DIARIO por máquina de las 3 categorías pedidas: Horas Cargables (Q29 de
        cada turno: paradas facturables como Pruebas de Medición o Espera por tormenta
        eléctrica), Horas No Cargables sin Perforación Normal (tiempo muerto real) y Horas
        Perforación Normal (U14: tiempo productivo, que estaba mezclado dentro del total de
        "Horas Operativas"/U38 y por eso no se veía aparte). `fecha_inicio`/`fecha_fin`
        acotan el rango (ej. el Desde-Hasta del gráfico/exportable)."""
        df = self.df.copy()
        df['Fecha'] = pd.to_datetime(df['Fecha']).dt.normalize()
        if fecha_inicio is not None:
            df = df[df['Fecha'] >= pd.Timestamp(fecha_inicio).normalize()]
        if fecha_fin is not None:
            df = df[df['Fecha'] <= pd.Timestamp(fecha_fin).normalize()]

        resumen = df.groupby(['Fecha', 'Maquina']).agg(
            Horas_Cargables=('Horas Paradas', 'sum'),
            Horas_No_Cargables_Total=('Horas Operativas', 'sum'),
            Horas_Perforacion_Normal=('Horas Perforacion Normal', 'sum'),
        ).reset_index()
        resumen['Horas_No_Cargables'] = (
            resumen['Horas_No_Cargables_Total'] - resumen['Horas_Perforacion_Normal']
        ).clip(lower=0)
        resumen['Total_Horas'] = resumen['Horas_Cargables'] + resumen['Horas_No_Cargables_Total']

        for col_pct, col_horas in [
            ('Pct_Cargables', 'Horas_Cargables'),
            ('Pct_No_Cargables', 'Horas_No_Cargables'),
            ('Pct_Perforacion_Normal', 'Horas_Perforacion_Normal'),
        ]:
            resumen[col_pct] = np.where(
                resumen['Total_Horas'] > 0, resumen[col_horas] / resumen['Total_Horas'] * 100, np.nan
            )
        return resumen

    def _build_reporte_categorias_paradas(self, fecha_inicio=None, fecha_fin=None):
        """Reporte 'por medición y operativo': una fila por Fecha+Máquina con una columna
        por cada categoría real encontrada en los reportes (Pruebas de Medición, Espera por
        tormenta eléctrica, Mantenimiento y Reparación, etc.), más Perforación Normal y el
        Total del turno — el mismo desglose que el encabezado de referencia, pero calculado
        directamente desde lo que cada Excel trae en N14:N28/Q14:Q28 y R16:R37/U16:U37."""
        df = self.df.copy()
        df['Fecha'] = pd.to_datetime(df['Fecha']).dt.normalize()
        if fecha_inicio is not None:
            df = df[df['Fecha'] >= pd.Timestamp(fecha_inicio).normalize()]
        if fecha_fin is not None:
            df = df[df['Fecha'] <= pd.Timestamp(fecha_fin).normalize()]

        filas = []
        for _, fila in df.iterrows():
            registro = {'Fecha': fila['Fecha'], 'Maquina': fila['Maquina']}
            registro.update(fila['Detalle_Cargables'] or {})
            registro['Perforacion Normal'] = fila['Horas Perforacion Normal']
            registro.update(fila['Detalle_No_Cargables'] or {})
            registro['Total'] = fila['Horas Paradas'] + fila['Horas Operativas']
            filas.append(registro)

        if not filas:
            return pd.DataFrame(columns=['Fecha', 'Maquina', 'Total'])

        reporte = pd.DataFrame(filas)
        # "Total" se agrega al final de cada registro, pero si una fila posterior introduce
        # una categoría nueva que las anteriores no tenían (ej. "Otros (sin clasificar)"),
        # pd.DataFrame la agrega DESPUÉS de "Total" por orden de aparición. Se reordena
        # explícitamente para que "Total" quede siempre como última columna.
        columnas_categoria = [c for c in reporte.columns if c not in ('Fecha', 'Maquina', 'Total')]
        reporte[columnas_categoria + ['Total']] = reporte[columnas_categoria + ['Total']].fillna(0.0)
        reporte = reporte.groupby(['Fecha', 'Maquina'], as_index=False)[columnas_categoria + ['Total']].sum()
        reporte = reporte[['Fecha', 'Maquina'] + columnas_categoria + ['Total']]
        return reporte.sort_values(['Fecha', 'Maquina']).reset_index(drop=True)

    def _build_reporte_cargables_paradas(self, fecha_inicio=None, fecha_fin=None):
        """Versión reducida de _build_reporte_categorias_paradas: solo las categorías de
        Horas Cargables (N14:N28/Q14:Q28) más su subtotal, una fila por Fecha+Máquina —
        la hoja "solo cargables con el detalle" pedida para el Excel exportable."""
        df = self.df.copy()
        df['Fecha'] = pd.to_datetime(df['Fecha']).dt.normalize()
        if fecha_inicio is not None:
            df = df[df['Fecha'] >= pd.Timestamp(fecha_inicio).normalize()]
        if fecha_fin is not None:
            df = df[df['Fecha'] <= pd.Timestamp(fecha_fin).normalize()]

        filas = []
        for _, fila in df.iterrows():
            registro = {'Fecha': fila['Fecha'], 'Maquina': fila['Maquina']}
            registro.update(fila['Detalle_Cargables'] or {})
            registro['Total Cargables'] = fila['Horas Paradas']
            filas.append(registro)

        if not filas:
            return pd.DataFrame(columns=['Fecha', 'Maquina', 'Total Cargables'])

        reporte = pd.DataFrame(filas)
        columnas_categoria = [c for c in reporte.columns if c not in ('Fecha', 'Maquina', 'Total Cargables')]
        reporte[columnas_categoria + ['Total Cargables']] = reporte[columnas_categoria + ['Total Cargables']].fillna(0.0)
        reporte = reporte.groupby(['Fecha', 'Maquina'], as_index=False)[columnas_categoria + ['Total Cargables']].sum()
        reporte = reporte[['Fecha', 'Maquina'] + columnas_categoria + ['Total Cargables']]
        return reporte.sort_values(['Fecha', 'Maquina']).reset_index(drop=True)

    def _mes_personalizado(self, fecha):
        """Periodo mensual 'operativo' del proyecto: cada mes va del día 20 del mes anterior
        al día 19 del mes actual (ej. Marzo = 20-Feb a 19-Mar), EXCEPTO en el cruce de año:
        Diciembre se extiende hasta el 31 (20-Nov a 31-Dic, no rueda a Enero del año
        siguiente) y por eso Enero empieza limpio el 01 (01-Ene a 19-Ene). Devuelve un
        pd.Period mensual (año-mes) que se usa como llave de agrupación."""
        fecha = pd.Timestamp(fecha)
        if fecha.month == 12 and fecha.day >= 20:
            return pd.Period(year=fecha.year, month=12, freq="M")
        if fecha.day >= 20:
            return (fecha + pd.DateOffset(months=1)).to_period("M")
        return fecha.to_period("M")

    @staticmethod
    def _mes_plan(fecha):
        """Mes de PLANIFICACIÓN (distinto del 20-19 de los reportes): cada mes va del 26 del mes anterior al
        25 del mes (Noviembre = 26/10 a 25/11), EXCEPTO Diciembre, que va del 26/11 al 31/12 (no pasa a
        Enero) y Enero, que va del 01/01 al 25/01. Devuelve un pd.Period mensual. Un punto cuenta en el mes
        en que EMPIEZA (su fecha de inicio)."""
        f = pd.Timestamp(fecha)
        if f.month == 12:
            return pd.Period(year=f.year, month=12, freq="M")
        if f.day >= 26:
            return (f + pd.DateOffset(months=1)).to_period("M")
        return f.to_period("M")

    def _distribuir_en_buckets(self, desde, hasta, ancho_bucket=100, num_buckets=5):
        """Reparte los metros perforados en un turno (de `desde` a `hasta`, metraje
        ACUMULADO de esa broca específica) entre los tramos de `ancho_bucket` metros de su
        vida útil ("0-100", "101-200", ..., y ">500" para lo que exceda `num_buckets`),
        prorrateando cuando el rango de un turno cruza el límite entre dos tramos (ej. de
        95 a 110: 5 m para "0-100" y 5 m para "101-200")."""
        resultado = {}
        if pd.isna(desde) or pd.isna(hasta) or hasta <= desde:
            return resultado
        cursor = float(desde)
        fin = float(hasta)
        while cursor < fin:
            idx_bucket = int(cursor // ancho_bucket)
            limite_bucket = (idx_bucket + 1) * ancho_bucket
            siguiente = min(fin, limite_bucket)
            metros = siguiente - cursor
            if idx_bucket < num_buckets:
                nombre = "0-100" if idx_bucket == 0 else f"{idx_bucket * ancho_bucket + 1}-{limite_bucket}"
            else:
                nombre = f">{num_buckets * ancho_bucket}"
            resultado[nombre] = resultado.get(nombre, 0.0) + metros
            cursor = siguiente
        return resultado

    def _build_resumen_brocas(self, fecha_inicio=None, fecha_fin=None):
        """Resumen de metros perforados por diámetro de broca (HQ/NQ/PQ/...) y tramo de vida
        útil (0-100, 101-200, ..., >500), día a día: cada turno se atribuye al tramo en que
        cayó el metraje ACUMULADO de esa broca (self.df['Detalle_Brocas']), prorrateando si
        el turno cruzó un límite de tramo (ver _distribuir_en_buckets). El tricono
        (self.df['Detalle_Tricono']) no se desglosa por tramo, solo se suma como categoría
        "Tricono". Devuelve un DataFrame largo: Fecha, Maquina, Mes_Periodo, Categoria,
        Metros — listo para pivotear por máquina/global y por mes."""
        df = self.df.copy()
        df['Fecha'] = pd.to_datetime(df['Fecha']).dt.normalize()
        if fecha_inicio is not None:
            df = df[df['Fecha'] >= pd.Timestamp(fecha_inicio).normalize()]
        if fecha_fin is not None:
            df = df[df['Fecha'] <= pd.Timestamp(fecha_fin).normalize()]

        filas = []
        for _, fila in df.iterrows():
            mes_periodo = self._mes_personalizado(fila['Fecha'])
            for broca in (fila['Detalle_Brocas'] or []):
                buckets = self._distribuir_en_buckets(broca['desde'], broca['hasta'])
                for tramo, metros in buckets.items():
                    if metros <= 0:
                        continue
                    filas.append({
                        'Fecha': fila['Fecha'], 'Maquina': fila['Maquina'], 'Mes_Periodo': mes_periodo,
                        'Categoria': f"{broca['diametro']} {tramo}", 'Metros': metros,
                    })
            for tricono in (fila['Detalle_Tricono'] or []):
                metros = tricono['total']
                if pd.isna(metros) and pd.notna(tricono['desde']) and pd.notna(tricono['hasta']):
                    metros = tricono['hasta'] - tricono['desde']
                if pd.isna(metros) or metros <= 0:
                    continue
                filas.append({
                    'Fecha': fila['Fecha'], 'Maquina': fila['Maquina'], 'Mes_Periodo': mes_periodo,
                    'Categoria': 'Tricono', 'Metros': metros,
                })

        columnas = ['Fecha', 'Maquina', 'Mes_Periodo', 'Categoria', 'Metros']
        if not filas:
            return pd.DataFrame(columns=columnas)
        return pd.DataFrame(filas)[columnas]

    def _orden_categorias_brocas(self, categorias):
        """Ordena las categorías de brocas para las tablas/gráficos: primero por diámetro
        (alfabético) y dentro de cada diámetro por tramo de vida útil ascendente, con
        "Tricono" siempre al final (fila 2.11 en la plantilla de referencia)."""
        def clave(categoria):
            if categoria == 'Tricono':
                return (1, '', 0)
            diametro, _, tramo = categoria.rpartition(' ')
            inicio_tramo = int(tramo.split('-')[0].lstrip('>') or 0)
            return (0, diametro, inicio_tramo)
        return sorted(categorias, key=clave)

    def _tabla_brocas_pivote(self, resumen_brocas, maquina=None):
        """Tabla con una fila por categoría (diámetro+tramo, más Tricono) y una columna por
        mes operativo (ver _mes_personalizado), igual a la plantilla de referencia. Si
        `maquina` es None, agrega TODAS las máquinas (tabla "Global")."""
        datos = resumen_brocas if maquina is None else resumen_brocas[resumen_brocas['Maquina'] == maquina]
        if datos.empty:
            return pd.DataFrame()

        tabla = datos.groupby(['Categoria', 'Mes_Periodo'])['Metros'].sum().unstack('Mes_Periodo', fill_value=0.0)
        tabla = tabla.reindex(self._orden_categorias_brocas(tabla.index), axis=0)
        tabla = tabla.reindex(sorted(tabla.columns), axis=1)
        tabla.columns = [p.strftime('%b-%y') for p in tabla.columns]
        tabla['Total'] = tabla.sum(axis=1)
        return tabla

    def _draw_brocas_bar_figure(self, resumen_brocas, figsize=(12, 6)):
        """Barras de metros totales por categoría (diámetro+tramo, más Tricono), coloreadas
        por diámetro de broca — vista global (todas las máquinas, todo el periodo cargado)."""
        totales = resumen_brocas.groupby('Categoria')['Metros'].sum()
        categorias = self._orden_categorias_brocas(totales.index)
        valores = [totales[c] for c in categorias]
        colores_diametro = {'HQ': '#5B84C1', 'NQ': '#2E7D32', 'PQ': '#C62828', 'Tricono': '#7A7A7A'}
        colores = [colores_diametro.get(c.split(' ')[0] if c != 'Tricono' else 'Tricono', '#F09440')
                   for c in categorias]

        fig, ax = plt.subplots(figsize=figsize)
        barras = ax.bar(categorias, valores, color=colores, width=0.65)
        for barra, valor in zip(barras, valores):
            if valor > 0:
                ax.text(barra.get_x() + barra.get_width() / 2, valor, f'{valor:,.0f}',
                        ha='center', va='bottom', fontsize=8)

        ax.set_title('Metros Perforados por Diámetro de Broca y Tramo de Vida Útil',
                     fontweight='bold', fontsize=13)
        ax.set_ylabel('Metros')
        plt.setp(ax.get_xticklabels(), rotation=40, ha='right', fontsize=8)
        ax.grid(axis='y', linestyle='--', alpha=0.4)
        for s in ['top', 'right']:
            ax.spines[s].set_visible(False)

        legend_elements = [patches.Patch(facecolor=color, label=diametro)
                            for diametro, color in colores_diametro.items()]
        ax.legend(handles=legend_elements, loc='upper right', frameon=False, fontsize=9)
        fig.tight_layout()
        return fig

    def _render_brocas_bar_png(self, resumen_brocas):
        fig = self._draw_brocas_bar_figure(resumen_brocas)
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    def _figsize_estatico(self, num_subplots, alto_por_subplot=1.6, alto_base=1.0, alto_maximo=9.0, ancho=9):
        """Tamaño de figura para las imágenes ESTÁTICAS del reporte Word: crece con la cantidad
        de subplots pero con un tope, para que un gráfico con muchos subplots (5 máquinas, 6
        etapas, etc.) no genere una imagen desproporcionadamente alta que en Word termina
        ocupando una hoja casi en blanco al escalarse al ancho de página."""
        alto = min(alto_por_subplot * num_subplots + alto_base, alto_maximo)
        return (ancho, alto)

    def _periodos_comunes(self, resumen, col_periodo='Semana_Label', meses_recientes=2, max_sin_filtrar=10):
        """Lista de periodos (columna `col_periodo` + Eje_X) únicos de `resumen`, para usar
        como eje X común entre subplots de distintas categorías (máquinas, etapas de almacén,
        etc.): así la misma columna siempre corresponde al mismo periodo calendario, en vez de
        que cada categoría muestre solo sus propios periodos (lo que antes daba la falsa
        impresión de que todas operaron todo el tiempo). Si hay muchos periodos en total y
        `meses_recientes` no es None, se limita a los últimos `meses_recientes` para que las
        barras sigan siendo legibles; con `meses_recientes=None` no se recorta (útil para vistas
        mensuales, que ya tienen pocos periodos)."""
        periodos = (resumen[[col_periodo, 'Eje_X']]
                    .drop_duplicates()
                    .sort_values(col_periodo))
        if meses_recientes is not None and len(periodos) > max_sin_filtrar:
            fecha_corte = periodos[col_periodo].dt.end_time.max() - pd.DateOffset(months=meses_recientes)
            periodos = periodos[periodos[col_periodo].dt.end_time > fecha_corte]
        return periodos

    def _draw_paradas_figure(self, resumen_paradas, figsize):
        """Dibuja un subplot de Horas Operativas vs Paradas + % Eficiencia por cada máquina
        (mismo patrón visual que PlotDash). Reutilizado por PlotParadas (interactivo) y
        _render_paradas_png (versión estática para el reporte Word)."""
        maquinas = self._maquinas_validas(resumen_paradas)
        num_maquinas = len(maquinas)
        fig, axes = plt.subplots(num_maquinas, 1, figsize=figsize, sharex=True)
        if num_maquinas == 1:
            axes = [axes]

        # Eje X común a TODAS las máquinas (ver _periodos_comunes). Con sharex=True +
        # label_outer(), las etiquetas de semana solo se dibujan una vez, en el subplot de
        # abajo, y todas las máquinas quedan alineadas bajo esas mismas columnas.
        semanas_comunes = self._periodos_comunes(resumen_paradas)

        for ax, maquina in zip(axes, maquinas):
            datos_m = semanas_comunes.merge(
                resumen_paradas[resumen_paradas['Maquina'] == maquina],
                on=['Semana_Label', 'Eje_X'], how='left'
            )
            ax.bar(datos_m['Eje_X'], datos_m['Horas_Operativas'], color='#2E7D32', width=0.6)
            ax.bar(datos_m['Eje_X'], datos_m['Horas_Paradas'],
                   bottom=datos_m['Horas_Operativas'], color='#C62828', width=0.6)

            ax2 = ax.twinx()
            ax2.plot(datos_m['Eje_X'], datos_m['Pct_Eficiencia'], color='#F09440', linewidth=2, marker='o')
            ax2.set_ylim(0, 110)
            ax2.yaxis.set_major_formatter(ticker.PercentFormatter())

            ax.set_title(f'Máquina: {maquina}', fontweight='bold', loc='left', fontsize=10)
            ax.set_ylabel('Horas', fontsize=9)
            ax.grid(axis='y', linestyle='--', alpha=0.4)
            ax.label_outer()

        plt.setp(axes[-1].get_xticklabels(), rotation=40, ha='right', fontsize=7)

        legend_elements = [
            patches.Patch(facecolor='#2E7D32', label='Horas Operativas'),
            patches.Patch(facecolor='#C62828', label='Horas Paradas'),
            Line2D([0], [0], color='#F09440', lw=2, marker='o', label='% Eficiencia'),
        ]
        fig.suptitle('Resumen Semanal - Horas Operativas vs Paradas por Máquina',
                     fontsize=14, fontweight='bold', y=1.08)
        fig.legend(handles=legend_elements, loc='upper center', bbox_to_anchor=(0.5, 1.02),
                   ncol=3, frameon=False, fontsize=10)
        fig.tight_layout()
        return fig

    def _build_resumen_disponibilidad(self):
        """Disponibilidad REAL de cada máquina: horas operativas reportadas frente al total de
        horas de calendario posibles en cada semana (días dentro de su ventana operativa ×
        24 h), no solo frente a las horas que llegaron a reportarse. El % de 'Eficiencia' de
        _build_resumen_paradas solo compara Operativas vs Paradas DENTRO de lo reportado, así
        que un día sin ningún turno reportado (parada no registrada) no lo penaliza — por eso
        da porcentajes altos (>90%) que no reflejan la disponibilidad real de la máquina."""
        HORAS_POR_DIA = 24
        fecha_max_global = self.df["Fecha"].max()

        df_horas = self.df.copy()
        df_horas['Fecha'] = pd.to_datetime(df_horas['Fecha'])
        df_horas['Semana_Label'] = df_horas['Fecha'].dt.to_period('W-TUE')
        horas_reportadas = df_horas.groupby(['Semana_Label', 'Maquina']).agg(
            Horas_Operativas=('Horas Operativas', 'sum'),
            Horas_Paradas_Reportadas=('Horas Paradas', 'sum'),
        ).reset_index()

        filas_calendario = []
        for maquina, cfg in self.machine_lifecycle.items():
            fin = cfg['end'] if cfg['end'] is not None else fecha_max_global
            if fin < cfg['start']:
                continue
            dias = pd.Series(pd.date_range(cfg['start'], fin))
            semanas = dias.dt.to_period('W-TUE')
            for semana, grupo_dias in dias.groupby(semanas):
                filas_calendario.append({
                    'Semana_Label': semana,
                    'Maquina': maquina,
                    'Fecha_Inicio': grupo_dias.min(),
                    'Fecha_Fin': grupo_dias.max(),
                    'Horas_Calendario': len(grupo_dias) * HORAS_POR_DIA,
                })
        calendario = pd.DataFrame(filas_calendario)

        resumen = calendario.merge(horas_reportadas, on=['Semana_Label', 'Maquina'], how='left')
        resumen[['Horas_Operativas', 'Horas_Paradas_Reportadas']] = \
            resumen[['Horas_Operativas', 'Horas_Paradas_Reportadas']].fillna(0)
        resumen['Pct_Disponibilidad'] = np.where(
            resumen['Horas_Calendario'] > 0,
            resumen['Horas_Operativas'] / resumen['Horas_Calendario'] * 100,
            np.nan
        )
        # Eje_X se deriva de los límites propios de la semana (miércoles a martes), no de
        # Fecha_Inicio/Fecha_Fin (que sí quedan recortadas a la ventana operativa de cada
        # máquina para calcular Horas_Calendario correctamente, pero no deben usarse para la
        # etiqueta visible: dos máquinas en la misma semana calendario deben mostrar el mismo
        # texto de columna para poder alinearse entre subplots).
        resumen['Eje_X'] = (resumen['Semana_Label'].dt.start_time.dt.strftime('%d%b') + "-" +
                            resumen['Semana_Label'].dt.end_time.dt.strftime('%d%b'))
        return resumen

    def _draw_disponibilidad_figure(self, resumen_disp, figsize):
        """Un subplot por máquina con el % de disponibilidad real semanal (horas operativas
        sobre horas de calendario posibles). Las barras se colorean por severidad para que los
        porcentajes bajos, típicos de este indicador, se lean de un vistazo."""
        maquinas = self._maquinas_validas(resumen_disp)
        num_maquinas = len(maquinas)
        fig, axes = plt.subplots(num_maquinas, 1, figsize=figsize, sharex=True)
        if num_maquinas == 1:
            axes = [axes]

        def color_por_valor(v):
            if pd.isna(v): return '#CCCCCC'
            if v < 40: return '#C62828'
            if v < 65: return '#F09440'
            return '#2E7D32'

        # Eje X común a todas las máquinas (ver _periodos_comunes). Con sharex=True +
        # label_outer(), las etiquetas de semana solo se dibujan una vez, en el subplot de abajo.
        semanas_comunes = self._periodos_comunes(resumen_disp)

        for ax, maquina in zip(axes, maquinas):
            datos_m = semanas_comunes.merge(
                resumen_disp[resumen_disp['Maquina'] == maquina],
                on=['Semana_Label', 'Eje_X'], how='left'
            )
            colores = datos_m['Pct_Disponibilidad'].apply(color_por_valor)
            ax.bar(datos_m['Eje_X'], datos_m['Pct_Disponibilidad'], color=colores, width=0.6)

            for x, v in zip(datos_m['Eje_X'], datos_m['Pct_Disponibilidad']):
                if pd.notna(v):
                    ax.text(x, v + 2, f'{v:.0f}%', ha='center', va='bottom', fontsize=7)

            ax.set_title(f'Máquina: {maquina}', fontweight='bold', loc='left', fontsize=10)
            ax.set_ylabel('% Disponibilidad', fontsize=9)
            ax.set_ylim(0, 110)
            ax.grid(axis='y', linestyle='--', alpha=0.4)
            ax.label_outer()

        plt.setp(axes[-1].get_xticklabels(), rotation=40, ha='right', fontsize=7)

        legend_elements = [
            patches.Patch(facecolor='#C62828', label='< 40%'),
            patches.Patch(facecolor='#F09440', label='40% - 65%'),
            patches.Patch(facecolor='#2E7D32', label='> 65%'),
        ]
        fig.suptitle('Disponibilidad Semanal Real (Horas Operativas / Horas de Calendario)',
                     fontsize=14, fontweight='bold', y=1.09)
        fig.legend(handles=legend_elements, loc='upper center', bbox_to_anchor=(0.5, 1.02),
                   ncol=3, frameon=False, fontsize=10, title='Disponibilidad')
        fig.tight_layout()
        return fig

    def PlotS(self):
        self.Mensajes.clear()
        try:
            # =============================
            # 1. PREPARACIÓN DE DATOS
            # =============================
            # Nota: Asegúrate de que 'curva_s' sea tu DataFrame original con las columnas 'Fecha', 'Plan_Acumulado' y 'Real_Acumulado'
            df_real_valid = self.curva_s.dropna(subset=["Real_Acumulado"])
            ultima_fecha = df_real_valid["Fecha"].max()
            plan_acum_val = self.curva_s.loc[self.curva_s["Fecha"] == ultima_fecha, "Plan_Acumulado"].values[0]
            real_acum_val = self.curva_s.loc[self.curva_s["Fecha"] == ultima_fecha, "Real_Acumulado"].values[0]
            cumplimiento = (real_acum_val / plan_acum_val) * 100 if plan_acum_val > 0 else 0
            
            meses_unicos = pd.to_datetime(self.curva_s['Fecha'].dt.strftime('%Y-%m-01')).unique()
            meses_nums = np.arange(len(meses_unicos))
            
            # =============================
            # 2. CONFIGURACIÓN DE FIGURA
            # =============================
            fig, ax = plt.subplots(figsize=(15, 8))
            plt.subplots_adjust(bottom=0.25, top=0.9, left=0.1)
            
            def dibujar_grafico(idx_inicio, idx_fin):
                ax.clear()
                
                # Rango de fechas basado en el slider
                fecha_inicio = meses_unicos[int(idx_inicio)]
                fecha_fin = meses_unicos[int(idx_fin)] + pd.offsets.MonthEnd(0)
                data_plot = self.curva_s[(self.curva_s['Fecha'] >= fecha_inicio) & (self.curva_s['Fecha'] <= fecha_fin)]
            
                def plot_linea(df_sub, col_y, color, is_real=False):
                    temp = df_sub.dropna(subset=[col_y])
                    if temp.empty: return
                    
                    x_num = mdates.date2num(temp['Fecha'])
                    y_val = temp[col_y].values
                    
                    # Dibujar la línea suavizada (Spline)
                    if len(x_num) > 3:
                        x_new = np.linspace(x_num.min(), x_num.max(), 300)
                        spl = make_interp_spline(x_num, y_val, k=3)
                        ax.plot(mdates.num2date(x_new), spl(x_new), color=color, lw=2.5, alpha=0.8, zorder=2)
                    else:
                        ax.plot(temp['Fecha'], y_val, color=color, lw=2.5, alpha=0.8, zorder=2)
            
                    # Definir tamaños de puntos y colores
                    sizes = []
                    for f in temp['Fecha']:
                        if f == ultima_fecha: sizes.append(80) # Punto de corte actual (Negro)
                        elif f == temp['Fecha'].max() and not is_real: sizes.append(60) # Punto final Plan
                        elif f.weekday() == 2: sizes.append(40) # Miércoles
                        else: sizes.append(15) # Días normales
                    
                    colors = ['black' if f == ultima_fecha else color for f in temp['Fecha']]
                    ax.scatter(temp['Fecha'], y_val, s=sizes, c=colors, edgecolors='white', lw=0.6, zorder=3)
            
                    # Etiquetas de valores numéricos
                    max_fecha_plan = temp['Fecha'].max()
                    for i, row in temp.iterrows():
                        f, v = row['Fecha'], row[col_y]
                        
                        # Etiqueta de avance real actual (punto negro)
                        if f == ultima_fecha:
                            offset = -1400 if not is_real else 1000
                            lbl_color = 'blue' if not is_real else 'red'
                            ax.text(f, v + offset, f'{v:,.0f}', color=lbl_color, fontweight='bold', ha='center', fontsize=11)
                        
                        # Etiqueta del valor final (Ej. 28,000)
                        elif f == max_fecha_plan and not is_real:
                            ax.text(f, v + 900, f'{v:,.0f}', color='blue', fontweight='bold', ha='center', fontsize=9)
                        
                        # Hitos semanales (Miércoles)
                        elif f.weekday() == 2:
                            ax.text(f, v + 800, f'{v:,.0f}', color='black', fontsize=8, ha='center', alpha=0.7)
            
                # Dibujar ambas curvas
                plot_linea(data_plot, "Plan_Acumulado", "blue")
                plot_linea(data_plot, "Real_Acumulado", "#d62728", is_real=True)
            
                # --- Cuadro Resumen (Avance) ---
                texto_box = (
                    f"$\mathbf{{Avance \ ({ultima_fecha.strftime('%d/%m/%y')})}}$\n"
                    f"Plan Acum.: {plan_acum_val:,.0f} mts\n"
                    f"Real Acum.: {real_acum_val:,.0f} mts\n"
                    f"Cumplimiento: {cumplimiento:.1f}%"
                )
                ax.annotate(texto_box, xy=(0.98, 0.05), xycoords='axes fraction',
                            fontsize=11, ha='right', va='bottom', multialignment='left',
                            bbox=dict(boxstyle="round,pad=0.8", facecolor="white", edgecolor="black", lw=1))
            
                # --- AJUSTES DE EJES Y TÍTULOS ---
                ax.set_title("Curva S — Avance de Perforación Diamantina", loc='center', fontweight='bold', fontsize=16, pad=20)
                ax.xaxis.set_major_formatter(mdates.DateFormatter('%d-%m-%Y'))
                plt.xticks(rotation=45)
                
                ax.set_ylabel("Metros perforados", fontweight='bold', fontsize=12)
                # Límite en 31k para que el texto de 28k no se corte
                ax.set_ylim(-500, 31000) 
                ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, p: f'{x:,.0f}'))
                
                ax.grid(True, which='major', color='#dddddd', linestyle='--', alpha=0.7)
                for s in ['top', 'right']: ax.spines[s].set_visible(False)
            
                # Leyenda personalizada
                legend_elements = [
                    Line2D([0], [0], color='blue', lw=2, label='Plan acumulado', marker='o', markersize=5),
                    Line2D([0], [0], color='#d62728', lw=2, label='Real acumulado', marker='o', markersize=5)
                ]
                ax.legend(handles=legend_elements, loc='upper left', frameon=False, fontsize=10)
                
                fig.canvas.draw_idle()
            
            # =============================
            # 3. RANGE SLIDER
            # =============================
            ax_slider = plt.axes([0.20, 0.05, 0.60, 0.03], facecolor='#f0f0f0')
            slider_meses = RangeSlider(ax_slider, 'Rango Meses ', meses_nums[0], meses_nums[-1], 
                                      valinit=(meses_nums[0], meses_nums[-1]), valstep=1)
            
            def actualizar_labels_slider(val):
                inicio_str = meses_unicos[int(val[0])].strftime('%b %y')
                fin_str = meses_unicos[int(val[1])].strftime('%b %y')
                slider_meses.valtext.set_text(f'{inicio_str} - {fin_str}')
                dibujar_grafico(val[0], val[1])
            
            slider_meses.on_changed(actualizar_labels_slider)
            
            # Inicializar gráfico
            actualizar_labels_slider((meses_nums[0], meses_nums[-1]))
            
            plt.show()
            
            
            # =============================
            # 1. PREPARACIÓN DE DATOS
            # =============================
            META_TOTAL = META_TOTAL_PROYECTO
            
            df_real_valid = self.curva_s.dropna(subset=["Real_Acumulado"])
            ultima_fecha = df_real_valid["Fecha"].max()
            
            # Valores actuales para el cuadro de resumen
            plan_acum_val = self.curva_s.loc[self.curva_s["Fecha"] == ultima_fecha, "Plan_Acumulado"].values[0]
            real_acum_val = self.curva_s.loc[self.curva_s["Fecha"] == ultima_fecha, "Real_Acumulado"].values[0]
            cumplimiento = (real_acum_val / plan_acum_val) * 100 if plan_acum_val > 0 else 0
            
            meses_unicos = pd.to_datetime(self.curva_s['Fecha'].dt.strftime('%Y-%m-01')).unique()
            meses_nums = np.arange(len(meses_unicos))
            
            # =============================
            # 2. CONFIGURACIÓN DE FIGURA
            # =============================
            fig, ax = plt.subplots(figsize=(15, 8))
            plt.subplots_adjust(bottom=0.25, top=0.9, left=0.1)
            
            def dibujar_grafico_porcentaje(idx_inicio, idx_fin):
                ax.clear()
                
                fecha_inicio = meses_unicos[int(idx_inicio)]
                fecha_fin = meses_unicos[int(idx_fin)] + pd.offsets.MonthEnd(0)
                data_plot = self.curva_s[(self.curva_s['Fecha'] >= fecha_inicio) & (self.curva_s['Fecha'] <= fecha_fin)]
            
                def plot_linea_pct(df_sub, col_y, color, is_real=False):
                    temp = df_sub.dropna(subset=[col_y])
                    if temp.empty: return
                    
                    x_num = mdates.date2num(temp['Fecha'])
                    # CONVERSIÓN A PORCENTAJE
                    y_val = (temp[col_y].values / META_TOTAL) * 100
                    
                    if len(x_num) > 3:
                        x_new = np.linspace(x_num.min(), x_num.max(), 300)
                        spl = make_interp_spline(x_num, y_val, k=3)
                        ax.plot(mdates.num2date(x_new), spl(x_new), color=color, lw=2.5, alpha=0.8, zorder=2)
                    else:
                        ax.plot(temp['Fecha'], y_val, color=color, lw=2.5, alpha=0.8, zorder=2)
            
                    # Puntos
                    sizes = [80 if f == ultima_fecha else (40 if f.weekday() == 2 else 15) for f in temp['Fecha']]
                    colors = ['black' if f == ultima_fecha else color for f in temp['Fecha']]
                    ax.scatter(temp['Fecha'], y_val, s=sizes, c=colors, edgecolors='white', lw=0.6, zorder=3)
            
                    # Etiquetas (en %)
                    for f, v in zip(temp['Fecha'], y_val):
                        if f == ultima_fecha:
                            offset = -5 if not is_real else 4
                            lbl_color = 'blue' if not is_real else 'red'
                            ax.text(f, v + offset, f'{v:.1f}%', color=lbl_color, fontweight='bold', ha='center', fontsize=10)
                        elif f.weekday() == 2 or f == temp['Fecha'].max():
                            ax.text(f, v + 3, f'{v:.0f}%', color='black', fontsize=8, ha='center', alpha=0.7)
            
                plot_linea_pct(data_plot, "Plan_Acumulado", "blue")
                plot_linea_pct(data_plot, "Real_Acumulado", "#d62728", is_real=True)
            
                # --- Cuadro Resumen ---
                texto_box = (
                    f"$\mathbf{{Estado \ al \ {ultima_fecha.strftime('%d/%m/%y')}}}$\n"
                    f"Plan Acum.: {plan_acum_val:,.0f} mts\n"
                    f"Real Acum.: {real_acum_val:,.0f} mts\n"
                    f"Cumplimiento: {cumplimiento:.1f}%"
                )
                ax.annotate(texto_box, xy=(0.98, 0.05), xycoords='axes fraction',
                            fontsize=11, ha='right', va='bottom',
                            bbox=dict(boxstyle="round,pad=0.8", facecolor="white", edgecolor="black", lw=1))
            
                # --- AJUSTES DE EJES ---
                ax.set_title(f"Curva S — Porcentaje de Avance (Meta: {META_TOTAL:,.0f} mts)", fontweight='bold', fontsize=16, pad=20)
                ax.xaxis.set_major_formatter(mdates.DateFormatter('%d-%m-%Y'))
                plt.xticks(rotation=45)
                
                ax.set_ylabel("Porcentaje de Avance (%)", fontweight='bold', fontsize=12)
                ax.set_ylim(-5, 110) # Límite hasta 110% para visualizar etiquetas
                ax.yaxis.set_major_formatter(ticker.PercentFormatter()) # Formato 0%
                
                ax.grid(True, which='major', color='#dddddd', linestyle='--', alpha=0.7)
                for s in ['top', 'right']: ax.spines[s].set_visible(False)
            
                legend_elements = [
                    Line2D([0], [0], color='blue', lw=2, label='% Plan acumulado'),
                    Line2D([0], [0], color='#d62728', lw=2, label='% Real acumulado')
                ]
                ax.legend(handles=legend_elements, loc='upper left', frameon=False)
                
                fig.canvas.draw_idle()
            
            # =============================
            # 3. RANGE SLIDER
            # =============================
            ax_slider = plt.axes([0.20, 0.05, 0.60, 0.03], facecolor='#f0f0f0')
            slider_meses = RangeSlider(ax_slider, 'Rango Meses ', meses_nums[0], meses_nums[-1], 
                                      valinit=(meses_nums[0], meses_nums[-1]), valstep=1)
            
            def actualizar(val):
                inicio_str = meses_unicos[int(val[0])].strftime('%b %y')
                fin_str = meses_unicos[int(val[1])].strftime('%b %y')
                slider_meses.valtext.set_text(f'{inicio_str} - {fin_str}')
                dibujar_grafico_porcentaje(val[0], val[1])
            
            slider_meses.on_changed(actualizar)
            actualizar((meses_nums[0], meses_nums[-1]))
            
            plt.show()  
            
            # Reportes semanales: ciclo de vida de máquinas (automático) y meta contractual dinámica
            df_clean, machine_cols = self._build_df_clean()
            resumen_semanal_1, resumen_semanal_2 = self._build_resumen_semanal(df_clean, machine_cols)

            # Extraer valor de la meta actual (Última semana)
            meta_actual_valor = resumen_semanal_1['Meta_Semanal'].iloc[-1]
            
            # Generación del Gráfico 1
            plt.figure(figsize=(15, 8))
            
            # Barras de producción real acumulada
            ax1 = plt.bar(resumen_semanal_1['Eje_X'], resumen_semanal_1['Suma_Semanal'], color='#5B84C1', width=0.6, label='Suma Semanal')
            
            # Línea de Meta Contractual
            plt.plot(resumen_semanal_1['Eje_X'], resumen_semanal_1['Meta_Semanal'], color='#B04848', linewidth=3, 
                     marker='o', label=f'Objetivo Semanal actual ({int(meta_actual_valor)} m)')
            
            # Línea de Media Total Real obtenida
            media_total_1 = resumen_semanal_1['Suma_Semanal'].mean()
            plt.axhline(y=media_total_1, color='#F09440', linewidth=3, label=f'Media Semanal Real ({media_total_1:.1f} m)')
            
            # Etiquetas de datos sobre las barras
            for bar in ax1:
                yval = bar.get_height()
                if not np.isnan(yval):
                    plt.text(bar.get_x() + bar.get_width()/2, yval + 10, f'{yval:.1f}', ha='center', va='bottom', fontsize=10, 
                             bbox=dict(facecolor='white', edgecolor='#cccccc', boxstyle='round,pad=0.2'))
            
            # Configuración de Ejes y Títulos
            plt.title('Resumen Semanal - Metros Perforados (Suma Total vs Meta Contractual)', fontsize=16, fontweight='bold', pad=25, color='#444444')
            plt.xticks(rotation=40, ha='right')
            plt.ylabel('METRAJE SEMANAL (MTS)', fontsize=11, fontweight='bold')
            plt.xlabel('FECHA SEMANAL', fontsize=11, fontweight='bold')
            
            plt.legend(loc='upper center', bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=False, fontsize=11)
            plt.grid(axis='y', linestyle='--', alpha=0.4)
            plt.tight_layout()
            plt.show()
            
            
            # =========================================================================
            # ## REPORTE SEMANAL 2: PROMEDIO POR MÁQUINA (ya calculado en _build_resumen_semanal)
            # =========================================================================
            # Generación del Gráfico 2
            plt.figure(figsize=(15, 8))
            ax2 = resumen_semanal_2['Promedio_Semanal'].plot(kind='bar', color='#5B84C1', width=0.6, label='Promedio Semanal')
            
            objetivo_diario = 35
            media_total_2 = resumen_semanal_2['Promedio_Semanal'].mean()
            
            plt.axhline(y=objetivo_diario, color='#B04848', linewidth=3, label=f'Objetivo Diario ({objetivo_diario} m)')
            plt.axhline(y=media_total_2, color='#F09440', linewidth=3, label=f'Media Total ({media_total_2:.2f} m)')
            
            # Etiquetas de datos sobre las barras
            for i, v in enumerate(resumen_semanal_2['Promedio_Semanal']):
                if not np.isnan(v):
                    ax2.text(i, v + 0.5, f'{v:.1f}', ha='center', va='bottom', fontsize=10, 
                             bbox=dict(facecolor='white', edgecolor='#cccccc', boxstyle='round,pad=0.2'))
            
            plt.title('Resumen Semanal - Promedio Perforados Semanal-Maquina', fontsize=16, fontweight='bold', pad=25, color='#444444')
            plt.xticks(range(len(resumen_semanal_2)), resumen_semanal_2['Eje_X'], rotation=40, ha='right')
            plt.ylabel('METRAJE PROMEDIO SEMANAL (MTS)', fontsize=11, fontweight='bold')
            plt.xlabel('FECHA SEMANAL', fontsize=11, fontweight='bold')
            plt.legend(loc='upper center', bbox_to_anchor=(0.5, -0.15), ncol=3, frameon=False, fontsize=11)
            plt.grid(axis='y', linestyle='--', alpha=0.4)
            plt.tight_layout()
            plt.show()
            self.Mensajes.setText("Curva S Ploteada")
            self.PlanPerf.setEnabled(False)
            self.CtrlProceso.setEnabled(False)

        except Exception as e:
            print(f"Error al plotear revisa los archivos {e}")
         
    def LoadProc(self):
            self.Mensajes.clear()
            # 1. Seleccionar el archivo de Control de Proceso
            file_path, _ = QFileDialog.getOpenFileName(
                self, "Seleccionar Control de Proceso (DDH Avance Plan)", "", "Excel Files (*.xlsx; *.xlsm)"
            )
            
            if file_path:
                try:
                    # --- PROCESAMIENTO DE EQUIVALENCIAS ---
                    # sheet_name="Control de Proceso", fila 3 (header=2)
                    # usecols="D,E,AE,AF,AG" -> Equivalen a índices o nombres
                    Equivalencias = pd.read_excel(
                        file_path,
                        sheet_name="Control de Proceso",
                        header=2,
                        usecols="B,D,E,Y,Z,AE,AF,AG,BD" 
                    )
                    
                    # Limpiar espacios en nombres de columnas por seguridad
                    #Equivalencias.columns = Equivalencias.columns.astype(str).str.strip()
                    
                    # Renombrar columnas según tu lógica
                    Equivalencias = Equivalencias.rename(columns={
                        "IDENTIFICADOR": "Identificador", # Columna B
                        "ESTE.2": "Este_Rep",
                        "NORTE.2": "Norte_Rep",
                        "COTA.2": "Cota_Rep",
                        "PLATAFORMA": "Plataforma",
                        "DDH": "Sondaje",
                        "INICIO": "Inicio",             # Columna Y
                        "FIN": "Fin",                   # Columna Z
                        "METRAJE DESCONTADO": "Metraje_Descontado" # Columna BD
                    })

    
                    # --- PROCESAMIENTO DE BD_TOTAL ---
                    # sheet_name="DDH", fila 2 (header=1)
                    BD_Total = pd.read_excel(
                        file_path,
                        sheet_name="DDH",
                        header=1,
                        usecols="A,B,F,G,H,I,V"
                    )
                    
                    #BD_Total.columns = BD_Total.columns.astype(str).str.strip()
                    BD_Total = BD_Total.rename(columns={BD_Total.columns[0]: "Identificador"})
                    BD_Union = pd.merge(
                        BD_Total,
                        Equivalencias,
                        on="Identificador",
                        how="left",
                        suffixes=('', '_Equiv') # Maneja columnas duplicadas si las hay
                    )
                    
                    # Opcional: Limpiar columnas repetidas de plataforma si existen en ambas hojas
                    if 'Plataforma_Equiv' in BD_Union.columns:
                        BD_Union = BD_Union.drop(columns=['Plataforma_Equiv'])
                    self.BD_Union = BD_Union
                    # Resultado final
                    print(BD_Union.head())
                    
                    # Éxito
                    print("--- BD_Union Cargada Correctamente ---")
                    print(self.BD_Union.head())
                    
                    resumen = self.df.groupby("Sondaje").agg(Maquina=("Maquina", "last"), Avance_Actual=("Avance Turno", "sum")).reset_index()
                    resumen["Sondaje"] = resumen["Sondaje"].replace("MR25015-11", "MR26015-11")
                    self.BD_Union_total = pd.merge(self.BD_Union, resumen, on="Sondaje", how="left")
                    self.BD_Union_total["Metro_Faltante"] = (self.BD_Union_total["LENGTH"] - self.BD_Union_total["Avance_Actual"]).clip(lower=0)
                    self.BD_Union_total["Estado"] = self.BD_Union_total["Status"].fillna("Programado").astype(str).str.strip()
                    # Sondaje ABORTADO (ej. EE-45/MR26060-11 por corte de tubería, EM-47/MR26069-11 por medio ambiente): ya no
                    # se continúa, así que no tiene metros faltantes; sus metros perforados sí cuentan (vienen de los reportes).
                    self.BD_Union_total.loc[self.BD_Union_total["Estado"].str.lower() == "abortado", "Metro_Faltante"] = 0.0
                    aviso_externos = self._incorporar_sondajes_externos(file_path)
                    
                    # 2.1 Cálculos de Proyección
                    avance_diario = self.df.groupby(["Sondaje", "Fecha"])["Avance Turno"].sum().reset_index()
                    promedio_2dias = avance_diario.sort_values(["Sondaje", "Fecha"]).groupby("Sondaje").tail(2).groupby("Sondaje")["Avance Turno"].mean().rename("Avance_2dias_Prom").reset_index()
                    dias_perforando = avance_diario.groupby("Sondaje")["Fecha"].agg(lambda x: (x.max() - x.min()).days + 1).rename("Dias_Perforando_Count").reset_index()
                    
                    self.BD_Union_total = self.BD_Union_total.merge(promedio_2dias, on="Sondaje", how="left").merge(dias_perforando, on="Sondaje", how="left")
                    self.BD_Union_total["Proyeccion_Dias"] = self.BD_Union_total.apply(
                        lambda r: round(r["Metro_Faltante"] / r["Avance_2dias_Prom"], 1) if (r["Estado"] == "Perforando" and r.get("Avance_2dias_Prom", 0) > 0) else np.nan, axis=1
                    )
                    
                    df_plot = self.BD_Union_total.copy()
                    df_plot["Proyeccion_fmt"] = df_plot["Proyeccion_Dias"].apply(lambda x: f"{x:.1f}" if pd.notna(x) else "-")
                    df_plot["Sondaje_fmt"] = df_plot["Sondaje"].fillna("-").astype(str)
                    df_plot["Maquina_fmt"] = df_plot["Maquina"].fillna("S/M").astype(str)
                    QMessageBox.information(self, "Éxito", "Control de proceso (BD_Union) cargado y vinculado correctamente."
                                            + (f"\n\n{aviso_externos}" if aviso_externos else ""))
                    self.Mensajes.setText("Se cargo el Archivo con el control de procesos \nrevisar que sea el actualizado"
                                          + (f"\n{aviso_externos.splitlines()[0]}" if aviso_externos else ""))
                    self.PlanPerf.setEnabled(True)
                    self.ruta_ctrl_proceso = file_path  # el planificador relee la hoja DDH (columnas C y W)
                    self._actualizar_revision_con_validacion_almacen()  # agrega la conciliación de sondajes al revision_*.xlsx
                    self.GenerarPlan.setEnabled(hasattr(self, 'zonas_plan'))
                    self.PlantillaPlan.setEnabled(True)
                    self.CargarPlanManual.setEnabled(hasattr(self, 'zonas_plan'))

    
                except Exception as e:
                    # --- MANEJO DE ERRORES CON TRACEBACK ---
                    print("\n" + "!"*50)
                    print("ERROR EN LOADPROC:")
                    traceback.print_exc()
                    print("!"*50 + "\n")
    
                    error_type = type(e).__name__
                    mensaje = (f"Ocurrió un error al procesar el archivo:\n\n"
                               f"Tipo: {error_type}\n"
                               f"Detalle: {str(e)}\n\n"
                               f"Verifique que las hojas 'Control de Proceso' y 'DDH' existan y tengan el formato correcto.")
                    QMessageBox.critical(self, "Error de Procesamiento", mensaje)
                    self.Mensajes.setText(mensaje)
        
    @staticmethod
    def _parse_fechas_control(valores):
        """Fechas de Control de Proceso (INICIO.1 / FIN.1) a datetime. Las que vienen como TEXTO
        (ej. '14/10/26') se leen con el DÍA primero (dd/mm/aa): sin esto pandas leería '03/11/26'
        como 11 de marzo. Las que ya son fecha de Excel se respetan. Lo no interpretable -> NaT."""
        def convertir(v):
            if isinstance(v, str):
                return pd.to_datetime(v.strip(), dayfirst=True, errors='coerce')
            return pd.to_datetime(v, errors='coerce')
        if isinstance(valores, pd.Series):
            return valores.map(convertir).astype('datetime64[ns]')
        return convertir(valores)

    def _detectar_sondajes_externos(self, file_path):
        """Sondajes EJECUTADOS en Control de Proceso que no figuran en los reportes de turno
        digitales porque los perforó otra área (ej. WK-26 / GTC26-05: la perforó Hidrogeología
        hasta 400 m y el proyecto cubre los 151 m presupuestados con la máquina H600). Criterio,
        los tres a la vez: Status Ejecutado en la hoja DDH, sin ningún avance en los reportes y
        nombre de sondaje que NO empieza con un prefijo del proyecto (PREFIJOS_SONDAJE_PROYECTO).
        No basta "ejecutado y sin reporte": con una carpeta de reportes incompleta se sumarían
        metros de más. Metros = 'PROF. EJECUTADA' de Control de Proceso (si no, el LENGTH de la
        hoja DDH). Fechas = INICIO.1 / FIN.1 de Control de Proceso (los mismos que usa el
        'Metraje Descontado'); sin fechas, se usa la fecha de corte de los reportes."""
        columnas = ['Identificador', 'Plataforma', 'Sondaje', 'Maquina', 'Metros', 'Fecha_Inicio', 'Fecha_Fin',
                    'Fuente_Fecha', 'Comentario', 'Largo_DDH']
        bd = self.BD_Union_total
        candidatos = bd[(bd['Estado'] == 'Ejecutado') & bd['Avance_Actual'].isna() & bd['Sondaje'].notna()]
        prefijos = tuple(p.upper() for p in PREFIJOS_SONDAJE_PROYECTO)
        candidatos = candidatos[~candidatos['Sondaje'].astype(str).str.strip().str.upper().str.startswith(prefijos)]
        if candidatos.empty:
            return pd.DataFrame(columns=columnas)

        try:
            cp = pd.read_excel(file_path, sheet_name="Control de Proceso", header=2,
                               usecols=lambda c: str(c).strip() in ("Identificador", "PROF. EJECUTADA", "COMENTARIOS", "MAQUINA"))
            cp['_id'] = cp['Identificador'].astype(str).str.strip()
            cp = cp.drop_duplicates('_id').set_index('_id')
        except Exception as e:
            print(f"No se pudo leer PROF. EJECUTADA / COMENTARIOS de Control de Proceso: {e}")
            cp = pd.DataFrame(columns=['PROF. EJECUTADA', 'COMENTARIOS', 'MAQUINA'])

        fecha_corte = pd.to_datetime(self.df['Fecha'], errors='coerce').max().normalize()
        filas = []
        for _, r in candidatos.iterrows():
            clave = str(r['Identificador']).strip()
            ejecutado = pd.to_numeric(cp['PROF. EJECUTADA'].get(clave), errors='coerce') if clave in cp.index else np.nan
            metros = float(ejecutado) if pd.notna(ejecutado) and ejecutado > 0 else float(r['LENGTH'] or 0)
            if metros <= 0:
                continue
            ini, fin = self._parse_fechas_control(r.get('INICIO.1')), self._parse_fechas_control(r.get('FIN.1'))
            if pd.notna(ini) and pd.notna(fin):
                ini, fin, fuente = min(ini, fin), max(ini, fin), "INICIO.1 / FIN.1 de Control de Proceso"
            elif pd.notna(ini) or pd.notna(fin):
                ini = fin = ini if pd.notna(ini) else fin
                fuente = "Fecha única de Control de Proceso"
            else:
                ini = fin = fecha_corte
                fuente = "Fecha de corte de los reportes (Control de Proceso no tiene fechas)"
            maquina = str(cp['MAQUINA'].get(clave) or "").strip() if clave in cp.index else ""
            maquina = maquina if maquina and maquina.lower() != "nan" else (str(r['Maquina']) if pd.notna(r.get('Maquina')) else "S/M")
            comentario = cp['COMENTARIOS'].get(clave) if clave in cp.index else ""
            filas.append({'Identificador': r['Identificador'], 'Plataforma': r['Plataforma'], 'Sondaje': r['Sondaje'],
                          'Maquina': maquina, 'Metros': metros, 'Fecha_Inicio': ini.normalize(), 'Fecha_Fin': fin.normalize(),
                          'Fuente_Fecha': fuente, 'Comentario': "" if pd.isna(comentario) else str(comentario),
                          'Largo_DDH': float(r['LENGTH'] or 0)})
        return pd.DataFrame(filas, columns=columnas)

    def _incorporar_sondajes_externos(self, file_path):
        """Detecta los sondajes sin reporte digital (ver _detectar_sondajes_externos) y los
        incorpora a BD_Union_total como perforados (Avance_Actual = metros, Metro_Faltante = 0),
        para que el plano, el dashboard, el Word y el planificador los den por ejecutados. Los
        metros por día para la Curva S los entrega _avance_externo_diario. Devuelve un texto
        para el usuario (vacío si no hay ninguno)."""
        self.sondajes_externos = self._detectar_sondajes_externos(file_path)
        if self.sondajes_externos.empty:
            return ""
        bd = self.BD_Union_total
        lineas = []
        for _, r in self.sondajes_externos.iterrows():
            filtro = (bd['Identificador'] == r['Identificador']) & (bd['Sondaje'] == r['Sondaje'])
            bd.loc[filtro, 'Avance_Actual'] = r['Metros']
            bd.loc[filtro, 'Maquina'] = bd.loc[filtro, 'Maquina'].fillna(r['Maquina'])
            bd.loc[filtro, 'Metro_Faltante'] = (bd.loc[filtro, 'LENGTH'] - r['Metros']).clip(lower=0)
            rango = (f"{r['Fecha_Inicio']:%d/%m/%Y}" if r['Fecha_Inicio'] == r['Fecha_Fin']
                     else f"{r['Fecha_Inicio']:%d/%m/%Y} a {r['Fecha_Fin']:%d/%m/%Y}")
            linea = f"- {r['Plataforma']} / {r['Sondaje']}: {r['Metros']:,.0f} m ({r['Maquina']}) — {rango}"
            if abs(r['Metros'] - r['Largo_DDH']) > 0.01:
                linea += (f"\n  ⚠ PROF. EJECUTADA de Control de Proceso ({r['Metros']:,.0f} m) difiere del LENGTH de la hoja "
                          f"DDH ({r['Largo_DDH']:,.0f} m): se usó PROF. EJECUTADA.")
            lineas.append(linea)
        total = self.sondajes_externos['Metros'].sum()
        texto = (f"Se sumaron {total:,.0f} m de sondajes sin reporte digital (perforados por otra área, tomados de "
                 f"Control de Proceso):\n" + "\n".join(lineas))
        if self.sondajes_externos['Fuente_Fecha'].str.startswith("Fecha de corte").any():
            texto += ("\nSin fechas en Control de Proceso se contaron en la fecha de corte: para ubicarlos en su "
                      "periodo complete INICIO.1 / FIN.1 de esa fila.")
        return texto

    def _avance_externo_diario(self):
        """Metros por día de los sondajes sin reporte digital (reparto uniforme entre su fecha de
        inicio y fin). Devuelve DataFrame Fecha / Avance_Externo (vacío si no hay)."""
        vacio = pd.DataFrame({'Fecha': pd.Series(dtype='datetime64[ns]'), 'Avance_Externo': pd.Series(dtype=float)})
        externos = getattr(self, 'sondajes_externos', None)
        if externos is None or externos.empty:
            return vacio
        partes = []
        for _, r in externos.iterrows():
            fechas = pd.date_range(r['Fecha_Inicio'], r['Fecha_Fin'])
            partes.append(pd.DataFrame({'Fecha': fechas, 'Avance_Externo': r['Metros'] / len(fechas)}))
        return pd.concat(partes).groupby('Fecha', as_index=False)['Avance_Externo'].sum()

    def LoadTopo(self):
            self.Mensajes.clear()
            """
            Selecciona una carpeta, valida la presencia de archivos DXF y 
            guarda la ruta para su posterior uso en PlotPlano.
            """
            dir_path = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta con archivos DXF")
            
            if not dir_path:
                return
    
            try:
                # 1. Definir la ruta y buscar archivos DXF (ignorando mayúsculas/minúsculas)
                ruta = Path(dir_path)
                archivos_dxf = list(ruta.glob("*.[dD][xX][fF]"))
    
                if not archivos_dxf:
                    QMessageBox.warning(self, "Aviso", "No se encontraron archivos .dxf en la carpeta seleccionada.")
                    return
    
                # 2. OPTIMIZACIÓN: Validamos los archivos rápidamente
                # En lugar de abrirlos todos aquí (que puede ser lento), 
                # verificamos que sean legibles y guardamos la lista.
                self.datos_topografia = []
                for archivo in archivos_dxf:
                    # Una validación rápida: ¿Es un archivo real y no está vacío?
                    if archivo.is_file() and archivo.stat().st_size > 0:
                        self.datos_topografia.append(archivo)
    
                # 3. ASIGNACIÓN CRÍTICA PARA PlotPlano
                # Guardamos la ruta como string para compatibilidad con os.path y ezdxf
                self.ruta_topo = str(ruta)
    
                QMessageBox.information(
                    self, 
                    "Éxito", 
                    f"Carpeta vinculada correctamente.\nArchivos DXF detectados: {len(self.datos_topografia)}"
                )
                
                print(f"Ruta de topografía establecida en: {self.ruta_topo}")
                self.Mensajes.setText("Carpeta con topografia cargada")
    
            except Exception as e:
                print("\n" + "!"*50)
                print("ERROR EN LOADTOPO:")
                traceback.print_exc()
                print("!"*50 + "\n")
                QMessageBox.critical(self, "Error", f"Ocurrió un fallo al procesar la carpeta: {e}")
                self.Mensajes.setText("Ocurrio algun error")
                
    def ImportLab(self):
            self.Mensajes.clear()

            # 1. Abrir el cuadro de diálogo para seleccionar UN solo archivo DXF
            file_path, _ = QFileDialog.getOpenFileName(
                self, 
                "Seleccionar archivo DXF de Labores", 
                "", 
                "Archivos DXF (*.dxf *.DXF)"
            )
            
            if not file_path:
                return  # El usuario canceló la selección
            
            try:
                ruta_archivo = Path(file_path)
                
                # 2. Validación rápida: ¿Es un archivo real y no está vacío?
                if not ruta_archivo.is_file() or ruta_archivo.stat().st_size == 0:
                    QMessageBox.warning(self, "Aviso", "El archivo seleccionado no es válido o está vacío.")
                    return
    
                # 3. ASIGNACIÓN CRÍTICA PARA PlotPlano / ezdxf
                # Guardamos la ruta absoluta del archivo como string para evitar conflictos de compatibilidad
                self.labdxf = str(ruta_archivo.resolve())
                
                # Si mantienes lógica de listas en otra sección, puedes guardar el objeto Path aquí:
                self.datos_lab = [ruta_archivo]
    
                QMessageBox.information(
                    self, 
                    "Éxito", 
                    f"Archivo DXF seleccionado correctamente:\n{ruta_archivo.name}"
                )
                
                print(f"Ruta del archivo de labores establecida en: {self.labdxf}")
                self.Mensajes.setText("Archivo de labores cargado exitosamente")
                self.PlotLab.setEnabled(True) 

    
            except Exception as e:
                print("\n" + "!"*50)
                print("ERROR EN LOADTOPO:")
                traceback.print_exc()
                print("!"*50 + "\n")
                QMessageBox.critical(self, "Error", f"Ocurrió un fallo al procesar el archivo DXF: {e}")
                self.Mensajes.setText("Ocurrió algún error al cargar el archivo")
                
    def PlotearLab(self):
            # 1. Inicializar variables de estado como ATRIBUTOS DE INSTANCIA (self)
            # Esto garantiza que no se pierdan al salir del método.
            self.ruta_dxf = self.labdxf 
            self.sondaje_actual_idx = 0
            self.indice_scroll_lista = 0
            self.max_visibles_lista = 20
            self.texto_filtro = ""  # Almacena lo que el usuario escribe en el buscador
            
            def cargar_labores_dxf(ruta_dxf):
                try:
                    doc = ezdxf.readfile(ruta_dxf)
                    msp = doc.modelspace()
                except IOError:
                    print(f"No se pudo abrir el archivo {ruta_dxf}")
                    return []
                except ezdxf.DXFStructureError:
                    print(f"Archivo DXF inválido.")
                    return []
            
                lineas_labores = []
                for entity in msp.query('LINE POLYLINE LWPOLYLINE 3DFACE'):
                    if entity.dxftype() == 'LINE':
                        p1 = np.array(entity.dxf.start)
                        p2 = np.array(entity.dxf.end)
                        lineas_labores.append((p1, p2))
                    elif entity.dxftype() in ('POLYLINE', 'LWPOLYLINE'):
                        puntos = [np.array(p) for p in entity.points()]
                        for i in range(len(puntos) - 1):
                            lineas_labores.append((puntos[i], puntos[i+1]))
                return lineas_labores
            
            def calcular_intersecciones(sondaje_inicio, sondaje_fin, lineas_labores, radio_halo=30.0):
                A = sondaje_inicio
                B = sondaje_fin
                u = B - A
                u_len = np.linalg.norm(u)
                if u_len == 0: return []
                u_hat = u / u_len
            
                labores_cercanas = []
                for p1, p2 in lineas_labores:
                    for p in (p1, p2):
                        v = p - A
                        dist_proyectada = np.dot(v, u_hat)
                        
                        if 0 <= dist_proyectada <= u_len:
                            punto_recta = A + dist_proyectada * u_hat
                            dist_perpendicular = np.linalg.norm(p - punto_recta)
                            
                            if dist_perpendicular <= radio_halo:
                                labores_cercanas.append({
                                    'punto_labor': p,
                                    'metraje_sondaje': dist_proyectada,
                                    'distancia': dist_perpendicular,
                                    'tramo': (p1, p2)
                                })
                                break 
                return labores_cercanas
            
            # Cargar los datos iniciales
            self.lineas_labores = cargar_labores_dxf(self.ruta_dxf)
            
            # =========================================================================
            # 3. ACTUALIZACIÓN DEL GRÁFICO (Modificado para usar self)
            # =========================================================================
            def actualizar_grafico():
                ax2d.clear()
                ax3d.clear()
                
                # Obtener el registro actual usando self
                row = self.BD_Union.iloc[self.sondaje_actual_idx]
                nombre = row['Plataforma']
                
                collar = np.array([row['ESTE'], row['NORTE'], row['ELEV']])
                fin_sondaje = collar - np.array([0, 0, row['LENGTH']])
                
                cruces = calcular_intersecciones(collar, fin_sondaje, self.lineas_labores, radio_halo=30.0)
                
                # 2D View
                ax2d.plot([0, 0], [collar[2], fin_sondaje[2]], color='darkred', lw=3, label=f'Sondaje {nombre}')
                ax2d.scatter(0, collar[2], color='red', s=100, zorder=5)
                ax2d.axvspan(-30, 30, color='orange', alpha=0.08, label='Halo ±30m')
                
                cruces_por_nivel = {}
                for cruce in cruces:
                    p_lab = cruce['punto_labor']
                    nivel_clave = round(p_lab[2] / 5.0) * 5
                    if nivel_clave not in cruces_por_nivel or cruce['distancia'] < cruces_por_nivel[nivel_clave]['distancia']:
                        cruces_por_nivel[nivel_clave] = cruce
            
                for nivel, cruce in cruces_por_nivel.items():
                    p_lab = cruce['punto_labor']
                    metraje = cruce['metraje_sondaje']
                    dist_perpend = cruce['distancia']
                    elev_labor = p_lab[2]
                    
                    x_plot = dist_perpend if (p_lab[0] > collar[0]) else -dist_perpend
                    
                    ax2d.scatter(x_plot, elev_labor, color='blue', s=80, marker='s', zorder=4)
                    ax2d.plot([0, x_plot], [collar[2] - metraje, elev_labor], 'b:', alpha=0.6)
                    
                    ax2d.text(x_plot + (4 if x_plot >= 0 else -24), elev_labor, 
                              f"CRUCE A: {metraje:.1f} m\nDist: {dist_perpend:.1f}m", 
                              fontsize=8, bbox=dict(facecolor='yellow', alpha=0.85, boxstyle='round,pad=0.2'))
            
                ax2d.set_title(f"Sección Vertical Control: {nombre}", fontsize=10, fontweight='bold')
                ax2d.set_xlabel("Distancia a la Labor (m)")
                ax2d.set_ylabel("Elevación (msnm)")
                ax2d.set_xlim(-55, 55)
                ax2d.set_ylim(fin_sondaje[2] - 15, collar[2] + 15)
                ax2d.grid(True, linestyle='--', alpha=0.4)
                ax2d.legend(loc='upper right', fontsize=8)
                
                # 3D View
                ax3d.plot([collar[0], fin_sondaje[0]], [collar[1], fin_sondaje[1]], [collar[2], fin_sondaje[2]], 
                          color='darkred', lw=4, label=nombre)
                ax3d.scatter(collar[0], collar[1], collar[2], color='red', s=100)
                
                tramos_dibujados = set()
                for cruce in cruces:
                    p1, p2 = cruce['tramo']
                    id_tramo = (p1.tobytes(), p2.tobytes())
                    if id_tramo not in tramos_dibujados:
                        ax3d.plot([p1[0], p2[0]], [p1[1], p2[1]], [p1[2], p2[2]], color='blue', lw=2.5)
                        tramos_dibujados.add(id_tramo)
                        
                ax3d.set_title("Visualización Operacional 3D", fontsize=10, fontweight='bold')
                ax3d.set_xlabel("Este (X)")
                ax3d.set_ylabel("Norte (Y)")
                ax3d.set_zlabel("Elevación (Z)")
                
                ax3d.set_xlim(collar[0] - 60, collar[0] + 60)
                ax3d.set_ylim(collar[1] - 60, collar[1] + 60)
                ax3d.set_zlim(fin_sondaje[2] - 10, collar[2] + 10)
                
                dibujar_lista_lateral()
                fig.canvas.draw_idle()
            
            # =========================================================================
            # 4. MANEJO DE BUSQUEDA Y FILTRADO DINÁMICO
            # =========================================================================
            def obtener_sondajes_filtrados():
                nombres_completos = self.BD_Union['Plataforma'].tolist()
                filtrados = []
                for i, nom in enumerate(nombres_completos):
                    if self.texto_filtro.upper() in nom.upper():
                        filtrados.append((i, nom))
                return filtrados
            
            def dibujar_lista_lateral():
                ax_lista.clear()
                ax_lista.set_axis_off()
                
                sondajes_visibles = obtener_sondajes_filtrados()
                ax_lista.text(0.05, 0.96, f"Resultados ({len(sondajes_visibles)})", fontsize=9, fontweight='bold', transform=ax_lista.transAxes)
                
                for i in range(self.max_visibles_lista):
                    idx_lista_filtrada = self.indice_scroll_lista + i
                    if idx_lista_filtrada >= len(sondajes_visibles): break
                    
                    idx_original, nombre_sondaje = sondajes_visibles[idx_lista_filtrada]
                    y_pos = 0.88 - (i * 0.045)
                    
                    if idx_original == self.sondaje_actual_idx:
                        ax_lista.text(0.05, y_pos, f"▶ {nombre_sondaje}", color='blue', fontweight='bold', fontsize=9, transform=ax_lista.transAxes, bbox=dict(facecolor='lightblue', alpha=0.5, boxstyle='round,pad=0.15'))
                    else:
                        ax_lista.text(0.05, y_pos, f"  {nombre_sondaje}", color='black', fontsize=9, transform=ax_lista.transAxes)
            
            def al_escribir_buscador(texto):
                # Se eliminó 'global', ahora modifica los atributos de la instancia 'self'
                self.texto_filtro = texto
                self.indice_scroll_lista = 0  
                
                sondajes_visibles = obtener_sondajes_filtrados()
                if len(sondajes_visibles) > 0:
                    self.sondaje_actual_idx = sondajes_visibles[0][0]
                    actualizar_grafico()
                else:
                    dibujar_lista_lateral()
                    fig.canvas.draw_idle()
            
            def al_hacer_click_lista(event):
                if event.inaxes == ax_lista:
                    y_click = event.ydata
                    linea_presionada = int((0.90 - y_click) / 0.045)
                    
                    sondajes_visibles = obtener_sondajes_filtrados()
                    idx_lista_filtrada = self.indice_scroll_lista + linea_presionada
                    
                    if 0 <= idx_lista_filtrada < len(sondajes_visibles):
                        self.sondaje_actual_idx = sondajes_visibles[idx_lista_filtrada][0]
                        actualizar_grafico() # <-- Ahora llamará con el nuevo index guardado en self
            
            def al_usar_scroll(event):
                if event.inaxes == ax_lista:
                    sondajes_visibles = obtener_sondajes_filtrados()
                    if event.button == 'up' and self.indice_scroll_lista > 0:
                        self.indice_scroll_lista -= 1
                    elif event.button == 'down' and self.indice_scroll_lista < len(sondajes_visibles) - self.max_visibles_lista:
                        self.indice_scroll_lista += 1
                    dibujar_lista_lateral()
                    fig.canvas.draw_idle()
            
            # =========================================================================
            # 5. INICIALIZACIÓN DEL ENTORNO
            # =========================================================================
            fig = plt.subplots(figsize=(11, 8.5))[0]
            plt.subplots_adjust(left=0.22, bottom=0.08, right=0.95, top=0.90, wspace=0.25)
            
            ax_lista = plt.axes([0.01, 0.05, 0.18, 0.78])
            ax2d = plt.axes([0.24, 0.08, 0.33, 0.80])
            ax3d = plt.axes([0.62, 0.08, 0.35, 0.80], projection='3d')
            
            ax_box = plt.axes([0.02, 0.88, 0.16, 0.04])
            box_buscar = TextBox(ax_box, 'Buscar: ', initial="", label_pad=0.05)
            box_buscar.on_submit(al_escribir_buscador)
            box_buscar.on_text_change(al_escribir_buscador) 
            
            fig.canvas.mpl_connect('button_press_event', al_hacer_click_lista)
            fig.canvas.mpl_connect('scroll_event', al_usar_scroll)
            
            # Guardar referencias de los objetos interactivos de Matplotlib en self 
            # para que el Garbage Collector de Python no los destruya en el entorno PyQt.
            self.fig = fig
            self.box_buscar = box_buscar 
            
            actualizar_grafico()
            plt.show()
                
    def _limpiar_saltos_de_un_turno(self, sondajes):
        """Colapsa saltos de un solo turno que vuelven inmediatamente al sondaje anterior
        (secuencia A, A, B, A, A -> la "B" aislada se trata como A). Un cambio de sondaje
        real dura varios turnos; una sola hoja distinta rodeada del mismo sondaje antes y
        después es casi siempre una celda mal tipeada en esa hoja (a menudo con 0 m
        perforados), no un traslado de la máquina ida y vuelta el mismo día."""
        lista = list(sondajes)
        for i in range(1, len(lista) - 1):
            if lista[i] != lista[i - 1] and lista[i - 1] == lista[i + 1]:
                lista[i] = lista[i - 1]
        return lista

    def _build_movimientos_maquina(self):
        """Detecta, para cada máquina, los cambios de sondaje entre turnos consecutivos
        (terminó uno y pasó a otro) y calcula la distancia en línea recta entre las
        coordenadas de collar de ambos (self.BD_Union: ESTE/NORTE/ELEV, la misma fuente que
        usa la Vista en Planta — más completa que Este_Rep/Norte_Rep/Cota_Rep de "Control de
        Proceso"). Es un APROXIMADO: la distancia real de traslado depende del camino/accesos
        entre plataformas, no de la línea recta. Requiere haber cargado Control de Proceso
        (LoadProc); si no está disponible devuelve un DataFrame vacío."""
        if not hasattr(self, 'BD_Union'):
            return pd.DataFrame(columns=['Fecha', 'Maquina', 'Sondaje_Origen', 'Sondaje_Destino', 'Distancia_Aprox_m'])

        coords = (
            self.BD_Union[['Sondaje', 'ESTE', 'NORTE', 'ELEV']]
            .dropna(subset=['Sondaje'])
            .drop_duplicates(subset='Sondaje')
            .set_index('Sondaje')
        )

        df = self.df.copy()
        df['Fecha'] = pd.to_datetime(df['Fecha']).dt.normalize()
        # A nivel de turno (no de día) para no perderse un cambio de sondaje ocurrido entre
        # el turno DIA y NOCHE del mismo día. "DIA" ordena antes que "NOCHE" alfabéticamente,
        # que además coincide con el orden cronológico real de los turnos.
        secuencia = (df[['Maquina', 'Fecha', 'Turno', 'Sondaje']]
                     .dropna(subset=['Sondaje'])
                     .sort_values(['Maquina', 'Fecha', 'Turno']))

        movimientos = []
        for maquina, grupo in secuencia.groupby('Maquina'):
            grupo = grupo.reset_index(drop=True)
            # Se limpia la secuencia ANTES de comparar turno a turno: una sola hoja con el
            # sondaje mal tipeado (ej. HYDX-5A-05 con una hoja suelta de "MR26061-11" en
            # medio de varias semanas seguidas en "MR26065-11", con 0 m perforados esa hoja)
            # generaba un "movimiento" de ida y vuelta el mismo día que nunca ocurrió, y de
            # paso ensuciaba las coordenadas de otras máquinas que sí trabajaron ese sondaje
            # de verdad. Ver _limpiar_saltos_de_un_turno.
            sondajes_limpios = self._limpiar_saltos_de_un_turno(grupo['Sondaje'].tolist())
            sondaje_anterior = None
            for idx, sondaje_actual in enumerate(sondajes_limpios):
                fila = grupo.loc[idx]
                if sondaje_anterior is not None and sondaje_actual != sondaje_anterior:
                    c1 = coords.loc[sondaje_anterior] if sondaje_anterior in coords.index else None
                    c2 = coords.loc[sondaje_actual] if sondaje_actual in coords.index else None
                    distancia = np.nan
                    if c1 is not None and c2 is not None:
                        distancia = float(np.sqrt(
                            (c2['ESTE'] - c1['ESTE']) ** 2 +
                            (c2['NORTE'] - c1['NORTE']) ** 2 +
                            (c2['ELEV'] - c1['ELEV']) ** 2
                        ))
                    movimientos.append({
                        'Fecha': fila['Fecha'], 'Maquina': maquina,
                        'Sondaje_Origen': sondaje_anterior, 'Sondaje_Destino': sondaje_actual,
                        'Distancia_Aprox_m': distancia,
                    })
                sondaje_anterior = sondaje_actual

        columnas = ['Fecha', 'Maquina', 'Sondaje_Origen', 'Sondaje_Destino', 'Distancia_Aprox_m']
        if not movimientos:
            return pd.DataFrame(columns=columnas)
        return pd.DataFrame(movimientos)[columnas].sort_values(['Fecha', 'Maquina']).reset_index(drop=True)

    def _resumen_taladros(self):
        """Taladros perforados vs planeados del proyecto, contando por SONDAJE (una fila de la hoja DDH):
        - Los sondajes ABORTADOS no son puntos planeados ni perforados: ni suman en "planeados" ni en "perforados"
          (sus metros sí cuentan en el avance, vienen de los reportes). Ej. EM-47/MR26069-11 (abortado por medio
          ambiente, metros pagados) y EE-45/MR26060-11 (se cortó la tubería y se perforó un gemelo: el gemelo
          MR26061-11 es el punto planeado de esa plataforma).
        - Los gemelos que sí se perforaron para obtener muestras (ej. EE-20 y EG-21, 2 sondajes cada una) cuentan
          cada uno como un punto planeado. Antes se contaba por plataforma y los gemelos contaban una sola vez.
        "Perforados" = sondajes en estado "Ejecutado". Requiere Control de Proceso cargado (self.BD_Union_total);
        si no está disponible devuelve None."""
        if not hasattr(self, 'BD_Union_total'):
            return None
        sondajes = self.BD_Union_total.dropna(subset=['Plataforma'])
        sondajes = sondajes[sondajes['Estado'].astype(str).str.strip().str.lower() != 'abortado']
        planeados = len(sondajes)
        perforados = int((sondajes['Estado'].astype(str).str.strip().str.lower() == 'ejecutado').sum())
        return perforados, planeados

    def _detalle_taladros(self):
        """Detalle para explicar el conteo de _resumen_taladros: sondajes abortados (con sus metros perforados) y
        plataformas con más de un sondaje contado (gemelos). Devuelve (abortados: DataFrame, gemelos: dict
        plataforma -> lista de sondajes) o (None, None) si no hay Control de Proceso."""
        if not hasattr(self, 'BD_Union_total'):
            return None, None
        bd = self.BD_Union_total.dropna(subset=['Plataforma']).copy()
        abortado = bd['Estado'].astype(str).str.strip().str.lower() == 'abortado'
        abortados = bd.loc[abortado, ['Plataforma', 'Sondaje', 'Avance_Actual']].copy()
        abortados['Avance_Actual'] = abortados['Avance_Actual'].fillna(0.0)
        contados = bd[~abortado]
        gemelos = {plat: list(g['Sondaje'].dropna().astype(str)) for plat, g in contados.groupby('Plataforma') if len(g) > 1}
        return abortados.reset_index(drop=True), gemelos

    def _build_df_plot_plano(self):
        """Prepara df_plot para la Vista en Planta: proyección de días restantes, jittering de
        coordenadas duplicadas y campos formateados para el hover / las etiquetas. Reutilizado
        por PlotPlano (interactivo) y _render_plano_png (versión estática para el reporte Word)."""
        self.df['Fecha'] = pd.to_datetime(self.df['Fecha'])
        avance_diario = self.df.groupby(["Sondaje", "Fecha"])["Avance Turno"].sum().reset_index()

        promedio_2dias = avance_diario.sort_values(["Sondaje", "Fecha"]).groupby("Sondaje").tail(2).groupby("Sondaje")["Avance Turno"].mean().rename("Avance_2dias_Prom").reset_index()
        dias_perforando = avance_diario.groupby("Sondaje")["Fecha"].agg(lambda x: (x.max() - x.min()).days + 1).rename("Dias_Perforando_Count").reset_index()

        self.BD_Union_total = self.BD_Union_total.drop(columns=["Avance_2dias_Prom", "Dias_Perforando_Count", "Proyeccion_Dias"], errors='ignore')
        self.BD_Union_total = self.BD_Union_total.merge(promedio_2dias, on="Sondaje", how="left").merge(dias_perforando, on="Sondaje", how="left")

        self.BD_Union_total["Proyeccion_Dias"] = self.BD_Union_total.apply(
            lambda r: round(r["Metro_Faltante"] / r["Avance_2dias_Prom"], 1)
            if (r["Estado"] == "Perforando" and r.get("Avance_2dias_Prom", 0) > 0) else np.nan, axis=1
        )

        df_plot = self.BD_Union_total.copy().reset_index(drop=True)

        # --- OPTIMIZACIÓN PARA GEMELOS (JITTERING) ---
        # Identificamos duplicados en coordenadas para desplazarlos visualmente
        df_plot['coord_group'] = df_plot.groupby(['ESTE', 'NORTE']).cumcount()
        # Desplazamos 6 metros en X por cada duplicado para que no se solapen los puntos de 30s
        df_plot['ESTE_PLOT'] = df_plot['ESTE'] + (df_plot['coord_group'] * 6)
        df_plot['NORTE_PLOT'] = df_plot['NORTE']

        # Formateo para Hover
        df_plot["Proyeccion_fmt"] = df_plot["Proyeccion_Dias"].apply(lambda x: f"{x:.1f}" if pd.notna(x) else "-")
        df_plot["Longitud_fmt"] = df_plot["LENGTH"].apply(lambda x: f"{x:.1f}" if pd.notna(x) and x > 0 else "-")
        df_plot["Avance_fmt"] = df_plot["Avance_Actual"].apply(lambda x: f"{x:.1f}" if pd.notna(x) else "0.0")
        df_plot["Faltante_fmt"] = df_plot["Metro_Faltante"].apply(lambda x: f"{x:.1f}" if pd.notna(x) else "0.0")
        df_plot["Sondaje_fmt"] = df_plot["Sondaje"].fillna("-").astype(str)
        df_plot["Maquina_fmt"] = df_plot["Maquina"].fillna("S/M").astype(str)

        def get_despl(row):
            if pd.isna(row["Este_Rep"]) or pd.isna(row["ESTE"]): return "-"
            dist = np.sqrt((row["ESTE"]-row["Este_Rep"])**2 + (row["NORTE"]-row["Norte_Rep"])**2)
            de, dn = row["Este_Rep"] - row["ESTE"], row["Norte_Rep"] - row["NORTE"]
            ang = (np.degrees(np.arctan2(de, dn)) + 360) % 360
            dirs = [(22.5, 67.5, "NE"), (67.5, 112.5, "E"), (112.5, 157.5, "SE"),
                    (157.5, 202.5, "S"), (202.5, 247.5, "SW"), (247.5, 292.5, "W"), (292.5, 337.5, "NW")]
            d_label = next((lab for low, high, lab in dirs if low <= ang < high), "N")
            return f"{dist:.2f} m ({d_label})"

        df_plot["Despl_fmt"] = df_plot.apply(get_despl, axis=1)
        return df_plot

    def _color_map_por_categoria(self, categorias, saturacion=0.45, brillo=0.88):
        """Genera un color distinto por categoría (p.ej. por sondaje) avanzando el matiz en
        pasos de la proporción áurea en vez de pasos lineales (i/n). Con pasos lineales,
        categorías con IDs correlativos (p.ej. los sondajes de una misma máquina, que suelen
        numerarse en secuencia) terminan adyacentes en la lista y reciben matices casi idénticos
        (todo en la franja roja/magenta, como se vio en el dashboard). Los pasos áureos evitan
        ese amontonamiento incluso entre categorías consecutivas. Se usa saturación/brillo
        moderados (en vez de HSV puro) para obtener tonos pastel más apropiados para un reporte,
        en vez de colores primarios muy saturados."""
        GOLDEN_RATIO_CONJUGATE = 0.6180339887498949
        color_map = {}
        hue = 0.0
        for categoria in categorias:
            color_map[categoria] = colorsys.hsv_to_rgb(hue, saturacion, brillo)
            hue = (hue + GOLDEN_RATIO_CONJUGATE) % 1.0
        return color_map

    def _dibujar_topografia(self, ax):
        """Dibuja las líneas de topografía (DXF) sobre `ax`, si hay una carpeta configurada.
        Devuelve la lista de líneas dibujadas (para poder ocultarlas como capa)."""
        lineas = []
        if hasattr(self, 'ruta_topo') and self.ruta_topo and os.path.exists(self.ruta_topo):
            try:
                for archivo in os.listdir(self.ruta_topo):
                    if archivo.lower().endswith(".dxf"):
                        try:
                            ruta_completa = os.path.join(self.ruta_topo, archivo)
                            doc = ezdxf.readfile(ruta_completa)
                            for e in doc.modelspace():
                                if e.dxftype() in ("POLYLINE", "LWPOLYLINE"):
                                    if e.dxftype() == "LWPOLYLINE":
                                        p = e.get_points()
                                    else:
                                        p = [v.dxf.location for v in e.vertices]
                                    if p:
                                        lineas.extend(ax.plot([pt[0] for pt in p], [pt[1] for pt in p],
                                                              color="#E0E0E0", lw=0.5, zorder=1))
                        except Exception as e_dxf:
                            print(f"Error leyendo archivo DXF {archivo}: {e_dxf}")
                            continue
            except Exception as e_topo:
                print(f"No se pudo procesar la carpeta de topografía: {e_topo}")
        else:
            print("Topografía omitida: Ruta no definida o no encontrada.")
        return lineas

    def _etiquetar_puntos_plano(self, ax, sub, fontsize, offset_paso=25, mostrar_avance=False):
        """Etiqueta TODOS los puntos de `sub` (ya filtrado a un solo estado) con su
        plataforma y, si hay una máquina asociada, el nombre de la máquina — separando
        verticalmente los que comparten coordenadas (gemelos perforados por una falla
        operativa, ver _build_resumen_sondajes) para que no se superpongan las etiquetas.
        Antes esto solo se hacía para "Perforando"; "Preinicio" quedaba sin ninguna
        etiqueta porque el agrupamiento de coordenadas duplicadas se calculaba una sola vez
        de forma GLOBAL en _build_df_plot_plano (coord_group), así que un gemelo en
        Preinicio con las mismas coordenadas que su par en otro estado (ej. uno ya
        "Perforando") nunca caía en el primer lugar del grupo y no se etiquetaba. Aquí el
        agrupamiento se recalcula DENTRO del propio subconjunto de `sub`, así que cada
        estado etiqueta sus propios puntos sin depender de qué otro estado haya tomado el
        primer lugar en esa coordenada. Devuelve la lista de Text creados (para poder
        mostrarlos/ocultarlos junto con la capa, ver PlotPlano). Con `mostrar_avance` se agrega, debajo del
        nombre (plataforma y máquina), el % de avance del sondaje (Avance_Actual / LENGTH) — para los que
        están en perforación."""
        if mostrar_avance:
            offset_paso = max(offset_paso, 38)  # la etiqueta tiene una línea más
        sub = sub.copy()
        sub['n_en_plataforma'] = sub.groupby(['ESTE', 'NORTE'])['Sondaje_fmt'].transform('count')
        sub['idx_en_plataforma'] = sub.groupby(['ESTE', 'NORTE']).cumcount()
        textos = []
        for _, r in sub.iterrows():
            texto = r['Plataforma'] if r['n_en_plataforma'] == 1 else f"{r['Plataforma']} ({r['Sondaje_fmt']})"
            if r['Maquina_fmt'] not in ('S/M', '-', ''):
                texto += f"\n{r['Maquina_fmt']}"
            if mostrar_avance and pd.notna(r.get('LENGTH')) and r.get('LENGTH', 0) > 0:
                avance = r.get('Avance_Actual')
                texto += f"\n{(avance if pd.notna(avance) else 0.0) / r['LENGTH'] * 100:.0f}%"
            offset_y = r['idx_en_plataforma'] * offset_paso
            txt = ax.text(r["ESTE"] - 12, r["NORTE"] + offset_y, texto, fontsize=fontsize,
                          ha='right', va='center', color='#333333', zorder=5, fontweight='bold')
            txt.set_clip_on(True)
            textos.append(txt)
        return textos

    def PlotPlano(self):
            self.Mensajes.clear()
            try:
                df_plot = self._build_df_plot_plano()

                # =====================================================
                # 2. FIGURA Y CONFIGURACIÓN
                # =====================================================
                fig, ax = plt.subplots(figsize=(16, 9))
                # Ajuste de márgenes: más espacio abajo para la leyenda y derecha para progreso
                plt.subplots_adjust(right=0.72, top=0.88, left=0.06, bottom=0.15) 
                ax.set_facecolor('white')
                color_map = {"Programado": "gray", "Ejecutado": "green", "Perforando": "red", "Plataforma": "orange", "Preinicio": "magenta",
                             "Abortado": "black"}
                
                ax.grid(True, which='major', color='#EEEEEE', linestyle='-', linewidth=0.8, zorder=0)
                ax.minorticks_on()
                # --- 3.1 TOPOGRAFÍA ---
                self._dibujar_topografia(ax)
                # Capas de Sondajes
                capas_dict = {}
                for estado, color in color_map.items():
                    sub = df_plot[df_plot["Estado"] == estado].copy()
                    if not sub.empty:
                        # Se grafican los puntos usando las coordenadas con desplazamiento (PLOT)
                        if estado == "Abortado":  # sondaje abortado: se dibuja con una X (sus metros cuentan, no es punto planeado)
                            sc = ax.scatter(sub["ESTE_PLOT"], sub["NORTE_PLOT"], c=color, s=45, linewidths=1.6, marker='x', zorder=4, label=estado)
                        else:
                            sc = ax.scatter(sub["ESTE_PLOT"], sub["NORTE_PLOT"], c=color, s=30, lw=0.5, zorder=4, label=estado)
                        
                        # Las etiquetas de texto se mantienen en la coordenada REAL para no duplicar nombres
                        lbls = []
                        if estado in ("Perforando", "Preinicio", "Abortado"):
                            # Muy pocos sondajes están "Perforando"/"Preinicio" a la vez, así
                            # que aquí SÍ etiquetamos todos con plataforma + máquina (ver
                            # _etiquetar_puntos_plano), en vez de solo el resto de estados
                            # (Programado/Ejecutado/Plataforma, con decenas de puntos) que se
                            # dejan sin etiqueta para que el mapa no se sature.
                            lbls = self._etiquetar_puntos_plano(ax, sub, fontsize=6, mostrar_avance=(estado == "Perforando"))
                        else:
                            for _, r in sub.iterrows():
                                # Solo dibujar etiqueta si es el primer sondaje del grupo en esa coordenada para evitar amontonamiento
                                if r["coord_group"] == 0:
                                    txt = ax.text(r["ESTE"]-12, r["NORTE"], r["Plataforma"], fontsize=6,
                                                  ha='right', va='center', color='#333333', zorder=5, fontweight='bold')
                                    txt.set_clip_on(True)
                                    lbls.append(txt)

                        capas_dict[sc] = {'estado': estado, 'labels': lbls, 'df': sub}
                
                linea_real, = ax.plot([], [], 'gray', linestyle='--', lw=1, zorder=3, visible=False)
                punto_real, = ax.plot([], [], 'ro', markersize=5, markeredgecolor='white', zorder=6, visible=False)
                
                annot = ax.annotate("", xy=(0,0), xytext=(20,20), textcoords="offset points",
                                    bbox=dict(boxstyle="round,pad=0.5", fc="white", ec="green", lw=1.5),
                                    arrowprops=dict(arrowstyle="->", color='gray'), zorder=10, fontsize=10)
                annot.set_visible(False)
                # =====================================================
                # 3. INTERACTIVIDAD Y LEYENDA HORIZONTAL
                # =====================================================
                def update_annot(sc, ind, estado):
                    idx = ind["ind"][0]
                    row = capas_dict[sc]['df'].iloc[idx]
                    pos = sc.get_offsets()[idx]
                    text = (f"Plataforma: {row['Plataforma']}\nSondaje: {row['Sondaje_fmt']}\n"
                            f"Desplazamiento: {row['Despl_fmt']}\nMetraje Programado: {row['Longitud_fmt']} m\n"
                            f"Avance: {row['Avance_fmt']} m\n"
                            f"Faltante: {row['Faltante_fmt']} m\nEstado: {estado}\nMaquina: {row['Maquina_fmt']}")
                    annot.xy = pos
                    annot.set_text(text)
                    annot.get_bbox_patch().set_edgecolor(color_map[estado])
                    if pd.notna(row["Este_Rep"]):
                        linea_real.set_data([pos[0], row["Este_Rep"]], [pos[1], row["Norte_Rep"]])
                        punto_real.set_data([row["Este_Rep"]], [row["Norte_Rep"]])
                        linea_real.set_visible(True); punto_real.set_visible(True)
                
                def hover(event):
                    if event.inaxes == ax:
                        for sc, data in capas_dict.items():
                            if not sc.get_visible(): continue
                            cont, ind = sc.contains(event)
                            if cont:
                                update_annot(sc, ind, data['estado'])
                                annot.set_visible(True); fig.canvas.draw_idle(); return
                    if annot.get_visible():
                        annot.set_visible(False); linea_real.set_visible(False); punto_real.set_visible(False); fig.canvas.draw_idle()
                
                # --- LEYENDA ABAJO Y HORIZONTAL ---
                leg = ax.legend(loc='upper center', bbox_to_anchor=(0.38, 0.08), bbox_transform=fig.transFigure,
                                ncol=3, title="Estado (Clic para ocultar)", frameon=True, shadow=True, fontsize=10)
                map_leg = {leg_line: sc for leg_line, sc in zip(leg.legend_handles, capas_dict.keys())}
                
                def on_pick(event):
                    if event.artist in map_leg:
                        sc = map_leg[event.artist]
                        vis = not sc.get_visible()
                        sc.set_visible(vis)
                        for t in capas_dict[sc]['labels']: t.set_visible(vis)
                        event.artist.set_alpha(1.0 if vis else 0.2); fig.canvas.draw_idle()
                
                fig.canvas.mpl_connect("motion_notify_event", hover)
                fig.canvas.mpl_connect("pick_event", on_pick)
                for line in leg.legend_handles: line.set_picker(True)
                
                # =====================================================
                # 4. PANEL DE PROGRESO CORREGIDO
                # =====================================================
                df_bar = df_plot[df_plot["Estado"] == "Perforando"].head(5)
                fig.text(0.86, 0.91, 'PROGRESO DE PERFORACIÓN', fontsize=11, fontweight='bold', ha='center')
                
                for i in range(5):
                    ax_card = fig.add_axes([0.74, 0.76 - (i * 0.16), 0.24, 0.13])
                    ax_card.axis('off')
                    
                    card_bg = patches.FancyBboxPatch((0, 0), 1, 1, boxstyle="round,pad=0.02", 
                                                     facecolor='#F9F9F9', edgecolor='#CCCCCC', linewidth=0.8, transform=ax_card.transAxes)
                    ax_card.add_patch(card_bg)
                
                    if i < len(df_bar):
                        r = df_bar.iloc[i]
                        total = r["LENGTH"] if r["LENGTH"] > 0 else (r["Avance_Actual"] + r["Metro_Faltante"])
                        avance, porc = r["Avance_Actual"], (r["Avance_Actual"] / total * 100) if total > 0 else 0
                        col = "#2E7D32" if porc >= 95 else "#E53935"
                        
                        ax_inner = fig.add_axes([0.76, 0.795 - (i * 0.16), 0.20, 0.035])
                        ax_inner.barh(0, total, color="#EEEEEE", height=0.8)
                        ax_inner.barh(0, avance, color=col, height=0.8)
                        ax_inner.set_xlim(0, total * 1.05)
                        ax_inner.axis('off')
                
                        ax_card.text(0.08, 0.82, f"{r['Plataforma']} / {r['Sondaje_fmt']}", fontsize=8.5, fontweight='bold', va='top')
                        ax_card.text(0.92, 0.82, f"{porc:.1f}%", fontsize=8.5, fontweight='bold', ha='right', va='top', color=col)
                        
                        # --- SOLUCIÓN AL ERROR DE NAN ---
                        # Validamos si el valor es nulo antes de convertir a entero
                        dias_val = int(r['Dias_Perforando_Count']) if pd.notna(r['Dias_Perforando_Count']) else 0
                        
                        footer = f"Máquina: {r['Maquina_fmt']} | Días: {dias_val} | Dias Restantes (Proy): {r['Proyeccion_fmt']} d"
                        ax_card.text(0.08, 0.22, footer, fontsize=7.5, color='#555555', va='top')
                    else:
                        ax_card.text(0.5, 0.5, "Espacio Disponible", ha='center', va='center', alpha=0.3, fontsize=8)
                # Título y Ejes
                fig.suptitle("ESTADO DE PERFORACIÓN - MREDP 2026", fontsize=16, fontweight='bold', y=0.96)
                ax.xaxis.set_major_formatter(ticker.FormatStrFormatter('%0.0f'))
                ax.yaxis.set_major_formatter(ticker.FormatStrFormatter('%0.0f'))
                ax.set_xlabel("Este (m)", fontweight='bold'); ax.set_ylabel("Norte (m)", fontweight='bold')
                ax.set_xlim(374400, 376800); ax.set_ylim(8715600, 8718580); ax.set_aspect('equal')
                
                plt.show()
                self.Mensajes.setText("Ploteo de plano Completa")
                self.PlanPerf.setEnabled(False)
                self.CtrlProceso.setEnabled(False)
    
            except Exception as e:
                traceback.print_exc()
                QMessageBox.critical(self, "Error al Graficar", f"Error crítico: {str(e)}")
                self.Mensajes.setText("Ocurrio algun error")

    def PlotDash(self):
            self.Mensajes.clear()
            try:
            
                # ======================================================
                # 1. PREPARACIÓN DE DATA
                # ======================================================
                # Aseguramos el formato de fecha y normalizamos a medianoche
                self.df['Fecha'] = pd.to_datetime(self.df['Fecha'])
                self.df['Dia_dt'] = self.df['Fecha'].dt.normalize()
                
                # Variables globales para el dashboard
                maquinas = self._maquinas_validas()
                num_maquinas = len(maquinas)
                sondajes_unicos = self.df['Sondaje'].unique()
                
                # Límites numéricos para el slider (Matplotlib usa floats para fechas)
                date_nums = mdates.date2num(self.df['Dia_dt'].unique())
                d_min, d_max = date_nums.min(), date_nums.max()
                
                # Mapa de colores persistente para los sondajes (ver _color_map_por_categoria).
                color_map_sondaje = self._color_map_por_categoria(sondajes_unicos)
                
                # Función para el formato de fecha en la etiqueta del slider
                def formato_fecha_slider(val):
                    d1 = mdates.num2date(val[0]).strftime('%d/%m/%y')
                    d2 = mdates.num2date(val[1]).strftime('%d/%m/%y')
                    return f'{d1} a {d2}'
                
                # ======================================================
                # 2. FIGURA Y LOGICA DEL DASHBOARD
                # ======================================================
                fig1, axes = plt.subplots(num_maquinas, 1, figsize=(15, 2.5 * num_maquinas + 1.5), sharex=True)
                if num_maquinas == 1: axes = [axes]
                
                # Ajuste de márgenes para leyendas y sliders
                plt.subplots_adjust(bottom=0.18, hspace=0.5, right=0.82, top=0.92)
                
                def actualizar_avance(val):
                    f_min = mdates.num2date(val[0]).replace(tzinfo=None)
                    f_max = mdates.num2date(val[1]).replace(tzinfo=None)
                    
                    # Rango de días que se mostrarán en el eje X
                    rango_visible = pd.date_range(start=f_min, end=f_max).normalize()
                    
                    for i, maquina in enumerate(maquinas):
                        ax = axes[i]
                        ax.clear()
                        
                        # Filtro de datos por máquina y fecha
                        df_m = self.df[(self.df['Maquina'] == maquina) & (self.df['Dia_dt'] >= f_min) & (self.df['Dia_dt'] <= f_max)]
                        
                        if not df_m.empty:
                            # Pivotar datos: Filas=Días, Columnas=Sondajes
                            data_pivot = df_m.groupby(['Dia_dt', 'Sondaje'])['Avance Turno'].sum().unstack(fill_value=0)
                            data_pivot = data_pivot.reindex(rango_visible, fill_value=0)
                            
                            bottom = np.zeros(len(data_pivot))
                            sondajes_en_rango = data_pivot.columns[data_pivot.sum() > 0]
                            
                            # Dibujar barras apiladas
                            for sondaje in data_pivot.columns:
                                values = data_pivot[sondaje].values
                                ax.bar(data_pivot.index, values, bottom=bottom, 
                                       color=color_map_sondaje.get(sondaje), 
                                       label=sondaje if sondaje in sondajes_en_rango else None, 
                                       edgecolor='black', lw=0.3, width=0.8)
                                bottom += values
                            
                            # Etiquetas de totales (Metros acumulados por día)
                            totales = data_pivot.sum(axis=1)
                            for x, total in zip(data_pivot.index, totales):
                                if total > 0:
                                    ax.text(x, total + 1, f'{total:.1f}', ha='center', va='bottom', 
                                            fontsize=7, fontweight='bold', rotation=90, clip_on=True)
                
                            # --- AJUSTE DE ESCALA DINÁMICA ---
                            # Buscamos el máximo valor en este rango para que la barra no se corte
                            max_avance = totales.max()
                            # Margen del 15% para que quepa el texto del total arriba de la barra
                            ax.set_ylim(0, max(60, max_avance * 1.15)) 
                            
                            # Leyenda filtrada por máquina
                            handles, labels = ax.get_legend_handles_labels()
                            if handles:
                                ax.legend(handles, labels, title="Sondajes", bbox_to_anchor=(1.01, 1), 
                                          loc='upper left', fontsize=7, frameon=False)
                
                        # Configuración estética por subplot
                        ax.set_title(f'Máquina: {maquina}', fontweight='bold', loc='left', fontsize=10)
                        ax.axhline(35, color='red', linestyle='--', alpha=0.4, label="Meta (35m)")
                        ax.grid(True, axis='y', linestyle=':', alpha=0.6)
                
                    # Formateo del eje X (Fechas)
                    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter('%d-%m'))
                    # Evitar saturación de etiquetas en el eje X
                    paso = max(1, len(rango_visible) // 35)
                    axes[-1].set_xticks(rango_visible[::paso])
                    plt.setp(axes[-1].get_xticklabels(), rotation=90, fontsize=8)
                    
                    fig1.canvas.draw_idle()
                
                # ======================================================
                # 3. CONFIGURACIÓN DEL SLIDER
                # ======================================================
                ax_slider_av = plt.axes([0.3, 0.05, 0.4, 0.025])
                # Iniciamos mostrando los últimos 30 días
                self.slider_av = RangeSlider(ax_slider_av, 'Rango Fecha ', d_min, d_max, valinit=(d_max-30, d_max))
                
                # Inyección de la función de formato para mostrar fechas reales
                self.slider_av._format = formato_fecha_slider
                self.slider_av.valtext.set_text(formato_fecha_slider(self.slider_av.val))
                self.slider_av.on_changed(actualizar_avance)
                
                # Ejecución inicial
                actualizar_avance((d_max-30, d_max))
                plt.show()
                self.Mensajes.setText("Resumen grafico Ploteada")


                # 1. PREPARACIÓN Y CONFIGURACIÓN
                self.df['Fecha'] = pd.to_datetime(self.df['Fecha'])
                self.df['Dia_dt'] = self.df['Fecha'].dt.normalize()
                
                # Fechas de inicio detectadas automáticamente (self.machine_lifecycle)
                start_dates_config = {m: cfg['start'] for m, cfg in self.machine_lifecycle.items()}

                maquinas = self._maquinas_validas()
                date_nums = mdates.date2num(self.df['Dia_dt'].unique())
                d_min, d_max = date_nums.min(), date_nums.max()
                
                colores_m = plt.colormaps['Set1'](np.linspace(0, 1, len(maquinas)))
                color_map_maquina = {m: colores_m[i] for i, m in enumerate(maquinas)}
        
                # 2. CÁLCULO DE % DE CUMPLIMIENTO (KPI)
                stats_labels = []
                for maq in maquinas:
                    f_inicio = pd.to_datetime(start_dates_config.get(maq, '2000-01-01'))
                    df_maq = self.df[(self.df['Maquina'] == maq) & (self.df['Dia_dt'] >= f_inicio) & (self.df['Avance Turno'] > 0)]
                    if not df_maq.empty:
                        diario = df_maq.groupby('Dia_dt')['Avance Turno'].sum()
                        cumple = (diario > 35).sum()
                        porcentaje = (cumple / len(diario)) * 100
                        stats_labels.append(f"{maq} ({porcentaje:.1f}%)")
                    else:
                        stats_labels.append(f"{maq} (0%)")
        
                # 3. FIGURA
                fig, ax = plt.subplots(figsize=(15, 8))
                plt.subplots_adjust(bottom=0.2, right=0.72, left=0.07)
                
                self.lineas_dict = {}
                self.scatters_dict = {}
                
                annot = ax.annotate("", xy=(0,0), xytext=(10,10), textcoords="offset points",
                                    bbox=dict(boxstyle="round", fc="w", alpha=0.9, ec="gray"),
                                    arrowprops=dict(arrowstyle="->"))
                annot.set_visible(False)
                
                def actualizar_tendencia(val):
                    f_min_dt = mdates.num2date(val[0]).replace(tzinfo=None)
                    f_max_dt = mdates.num2date(val[1]).replace(tzinfo=None)
                    
                    ax.clear()
                    ax.axhline(35, color='red', linestyle='--', alpha=0.4)
                    
                    # Ajuste CRÍTICO: Forzar el límite del eje X al rango del slider
                    ax.set_xlim(f_min_dt, f_max_dt)
                    
                    for i, maq in enumerate(maquinas):
                        f_init_maq = pd.to_datetime(start_dates_config.get(maq, '2000-01-01'))
                        
                        # FILTRADO: Rango de fecha Y Avance > 0 para evitar ruidos
                        mask = (self.df['Maquina'] == maq) & \
                               (self.df['Dia_dt'] >= f_min_dt) & \
                               (self.df['Dia_dt'] <= f_max_dt) & \
                               (self.df['Dia_dt'] >= f_init_maq) & \
                               (self.df['Avance Turno'] > 0)
                        
                        df_plot = self.df[mask].groupby('Dia_dt')['Avance Turno'].sum().reset_index()
                        
                        if not df_plot.empty:
                            x_vals = mdates.date2num(df_plot['Dia_dt'])
                            y_vals = df_plot['Avance Turno'].values
                            color = color_map_maquina[maq]
                            
                            if len(x_vals) > 3:
                                x_new = np.linspace(x_vals.min(), x_vals.max(), 300)
                                spline = make_interp_spline(x_vals, y_vals, k=3)
                                y_smooth = spline(x_new).clip(min=0)
                                ln, = ax.plot(mdates.num2date(x_new), y_smooth, color=color, lw=2.5, alpha=0.8)
                            else:
                                ln, = ax.plot(df_plot['Dia_dt'], y_vals, color=color, lw=2.5, alpha=0.8)
                            
                            sc = ax.scatter(df_plot['Dia_dt'], y_vals, color=color, s=40, zorder=3, edgecolors='white')
                            
                            if hasattr(self, 'check_maquinas'):
                                vis = self.check_maquinas.get_status()[i]
                                ln.set_visible(vis); sc.set_visible(vis)
                            
                            self.lineas_dict[maq] = ln
                            self.scatters_dict[maq] = sc
                    
                    # Configuración de Ejes
                    ax.set_title('Tendencia de Avance Diario y % de Cumplimiento (>35m)', fontweight='bold', fontsize=14, loc='left')
                    ax.xaxis.set_major_locator(mdates.AutoDateLocator())
                    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d-%m'))
                    plt.setp(ax.get_xticklabels(), rotation=0, ha='center')
                    ax.grid(True, linestyle=':', alpha=0.5)
                    ax.add_artist(annot)
                    fig.canvas.draw_idle()
        
                # 4. CONTROLES
                rax = plt.axes([0.73, 0.3, 0.25, 0.5], frameon=False)
                self.check_maquinas = CheckButtons(rax, stats_labels, [True]*len(maquinas))
                for i, m in enumerate(maquinas):
                    self.check_maquinas.labels[i].set_color(color_map_maquina[m])
                    self.check_maquinas.labels[i].set_fontweight('bold')
        
                def func_visibilidad(label):
                    nombre_maq = label.split(' (')[0]
                    if nombre_maq in self.lineas_dict:
                        idx = [s.split(' (')[0] for s in stats_labels].index(nombre_maq)
                        vis = self.check_maquinas.get_status()[idx]
                        self.lineas_dict[nombre_maq].set_visible(vis)
                        self.scatters_dict[nombre_maq].set_visible(vis)
                        fig.canvas.draw_idle()
        
                self.check_maquinas.on_clicked(func_visibilidad)
        
                ax_slider = plt.axes([0.25, 0.05, 0.4, 0.03])
                self.slider = RangeSlider(ax_slider, 'Rango Fecha ', d_min, d_max, valinit=(d_max-30, d_max))
                self.slider.on_changed(actualizar_tendencia)
        
                actualizar_tendencia(self.slider.val)
                plt.show()

                # ======================================================
                # 5. SCATTERPLOT: HORAS PERFORACIÓN NORMAL vs METROS PERFORADOS
                # ======================================================
                fig3, ax3, scatters_maquina = self._draw_scatter_perfnormal_figure()

                cursor_scatter = mplcursors.cursor(list(scatters_maquina.keys()), hover=True)
                @cursor_scatter.connect("add")
                def on_add_scatter(sel):
                    maquina = scatters_maquina.get(sel.artist, '')
                    sel.annotation.get_bbox_patch().set(fc="white", alpha=0.9, ec="black")
                    sel.annotation.set_text(
                        f"{maquina}\nHoras Perf. Normal: {sel.target[0]:.1f}\nMetros: {sel.target[1]:.1f}"
                    )

                plt.show()

            except Exception as e:
                traceback.print_exc()
                QMessageBox.critical(self, "Error al Graficar", f"Error crítico: {str(e)}")
                self.Mensajes.setText("Ocurrio algun error")

    def _draw_scatter_perfnormal_figure(self, figsize=(11, 7), dias_recientes=30):
        """Un punto por día+máquina: cuánto se avanzó (Avance Turno) frente a cuántas horas
        de perforación efectiva (Horas Perforacion Normal, U14) tomó lograrlo, para ver de
        un vistazo si una máquina rinde más o menos metros por hora que las demás. Los
        últimos `dias_recientes` días se resaltan (punto más grande, opaco y con borde)
        sobre el resto (tenue) para ver de un vistazo si el rendimiento reciente mejoró o
        empeoró frente al histórico. Devuelve (fig, ax, {scatter_artist: maquina}) —
        reutilizado por PlotDash (interactivo, con hover) y _render_scatter_perfnormal_png
        (estático para el reporte Word)."""
        self.df['Dia_dt'] = pd.to_datetime(self.df['Fecha']).dt.normalize()
        resumen_dia_maq = self.df.groupby(['Dia_dt', 'Maquina']).agg(
            Metros=('Avance Turno', 'sum'),
            Horas_Perf_Normal=('Horas Perforacion Normal', 'sum'),
        ).reset_index()
        resumen_dia_maq = resumen_dia_maq[
            (resumen_dia_maq['Horas_Perf_Normal'] > 0) | (resumen_dia_maq['Metros'] > 0)
        ]

        fecha_max = resumen_dia_maq['Dia_dt'].max()
        fecha_corte = fecha_max - pd.Timedelta(days=dias_recientes - 1)
        es_reciente = resumen_dia_maq['Dia_dt'] >= fecha_corte

        fig, ax = plt.subplots(figsize=figsize)
        maquinas_scatter = self._maquinas_validas(resumen_dia_maq)
        colores_scatter = plt.colormaps['Set1'](np.linspace(0, 1, len(maquinas_scatter)))
        color_map_scatter = {m: colores_scatter[i] for i, m in enumerate(maquinas_scatter)}

        scatters_maquina = {}
        for maquina in maquinas_scatter:
            datos_m = resumen_dia_maq[resumen_dia_maq['Maquina'] == maquina]
            datos_viejos = datos_m[~es_reciente.loc[datos_m.index]]
            datos_recientes = datos_m[es_reciente.loc[datos_m.index]]

            if not datos_viejos.empty:
                sc_v = ax.scatter(datos_viejos['Horas_Perf_Normal'], datos_viejos['Metros'],
                                   label=maquina, color=color_map_scatter[maquina],
                                   alpha=0.25, s=22, edgecolors='none', zorder=2)
                scatters_maquina[sc_v] = maquina
            if not datos_recientes.empty:
                sc_r = ax.scatter(datos_recientes['Horas_Perf_Normal'], datos_recientes['Metros'],
                                   label=maquina if datos_viejos.empty else None,
                                   color=color_map_scatter[maquina],
                                   alpha=0.9, s=55, edgecolors='black', lw=0.6, zorder=3)
                scatters_maquina[sc_r] = maquina

        ax.set_title('Horas de Perforación Normal vs Metros Perforados (por día y máquina)',
                     fontweight='bold', fontsize=13)
        ax.set_xlabel('Horas Perforación Normal', fontweight='bold')
        ax.set_ylabel('Metros Perforados (Avance Turno)', fontweight='bold')
        ax.grid(True, linestyle=':', alpha=0.5)
        for s in ['top', 'right']:
            ax.spines[s].set_visible(False)

        leyenda_maquinas = ax.legend(title='Máquina', frameon=False, fontsize=9, loc='upper left')
        ax.add_artist(leyenda_maquinas)
        leyenda_periodo = [
            Line2D([0], [0], marker='o', color='none', markerfacecolor='gray',
                   markeredgecolor='black', markeredgewidth=0.6, markersize=8, alpha=0.9,
                   label=f'Últimos {dias_recientes} días'),
            Line2D([0], [0], marker='o', color='none', markerfacecolor='gray',
                   markeredgecolor='none', markersize=6, alpha=0.3, label='Anterior'),
        ]
        ax.legend(handles=leyenda_periodo, title='Periodo', frameon=False, fontsize=9, loc='lower right')

        fig.tight_layout()
        return fig, ax, scatters_maquina

    def _render_scatter_perfnormal_png(self):
        fig, _, _ = self._draw_scatter_perfnormal_figure()
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    def PlotParadas(self):
            self.Mensajes.clear()
            try:
                resumen_paradas = self._build_resumen_paradas()
                self.resumen_paradas = resumen_paradas

                num_maquinas = resumen_paradas['Maquina'].nunique()
                self._draw_paradas_figure(resumen_paradas, figsize=(15, 3.2 * num_maquinas + 1.5))
                plt.show()

                resumen_disp = self._build_resumen_disponibilidad()
                self.resumen_disponibilidad = resumen_disp
                num_maquinas_disp = resumen_disp['Maquina'].nunique()
                self._draw_disponibilidad_figure(resumen_disp, figsize=(15, 3.2 * num_maquinas_disp + 1.5))
                plt.show()

                self._plot_eficiencia_detallada()

                self.Mensajes.setText("Gráficos de Paradas / Eficiencia y Disponibilidad Ploteados")

            except Exception as e:
                traceback.print_exc()
                QMessageBox.critical(self, "Error al Graficar", f"Error crítico: {str(e)}")
                self.Mensajes.setText("Ocurrio algun error")

    def _dibujar_eficiencia_detallada_barras(self, axes, resumen_completo, maquinas, fecha_min, fecha_max):
        """Dibuja, en los `axes` dados (uno por máquina), las barras apiladas al 100% de las
        3 categorías (Horas Cargables / No Cargables sin Perforación Normal / Perforación
        Normal) para el rango [fecha_min, fecha_max]. Cuerpo compartido entre la ventana
        interactiva (_plot_eficiencia_detallada) y la versión estática para Word
        (_render_eficiencia_detallada_png). Devuelve el rango de fechas dibujado."""
        colores = {'cargables': '#5B84C1', 'no_cargables': '#C62828', 'perf_normal': '#2E7D32'}
        rango_visible = pd.date_range(start=fecha_min, end=fecha_max).normalize()

        for ax, maquina in zip(axes, maquinas):
            ax.clear()
            datos_m = resumen_completo[resumen_completo['Maquina'] == maquina]
            datos_m = pd.DataFrame({'Fecha': rango_visible}).merge(datos_m, on='Fecha', how='left')
            cols_pct = ['Pct_Cargables', 'Pct_No_Cargables', 'Pct_Perforacion_Normal']
            datos_m[cols_pct] = datos_m[cols_pct].fillna(0.0)

            ax.bar(datos_m['Fecha'], datos_m['Pct_Cargables'], color=colores['cargables'],
                   width=0.8, label='Horas Cargables')
            ax.bar(datos_m['Fecha'], datos_m['Pct_No_Cargables'], bottom=datos_m['Pct_Cargables'],
                   color=colores['no_cargables'], width=0.8, label='No Cargables (sin Perf. Normal)')
            ax.bar(datos_m['Fecha'], datos_m['Pct_Perforacion_Normal'],
                   bottom=datos_m['Pct_Cargables'] + datos_m['Pct_No_Cargables'],
                   color=colores['perf_normal'], width=0.8, label='Perforación Normal')

            # Etiqueta encima de cada barra con el % que representa la Perforación Normal
            # frente al total del turno (la categoría que más le importa a EDP a simple
            # vista). Rotada 90° porque con ~60 barras por subplot no entra horizontal sin
            # que se encimen entre sí; para que no se corte hay que darle bastante más
            # margen superior del que ocupa la barra (el texto rotado "gasta" a lo alto lo
            # que gastaría a lo ancho si no estuviera rotado).
            alturas = datos_m['Pct_Cargables'] + datos_m['Pct_No_Cargables'] + datos_m['Pct_Perforacion_Normal']
            for x, pct_pn, alto in zip(datos_m['Fecha'], datos_m['Pct_Perforacion_Normal'], alturas):
                if alto > 0:
                    ax.text(x, alto + 3, f'{pct_pn:.0f}%', ha='center', va='bottom',
                            fontsize=5, rotation=90, clip_on=True)

            ax.set_ylim(0, 150)
            ax.set_yticks([0, 25, 50, 75, 100])
            ax.yaxis.set_major_formatter(ticker.PercentFormatter())
            ax.set_title(f'Máquina: {maquina}', fontweight='bold', loc='left', fontsize=10)
            ax.grid(axis='y', linestyle=':', alpha=0.5)
            ax.label_outer()

        axes[-1].xaxis.set_major_formatter(mdates.DateFormatter('%d-%m'))
        paso = max(1, len(rango_visible) // 35)
        axes[-1].set_xticks(rango_visible[::paso])
        plt.setp(axes[-1].get_xticklabels(), rotation=90, fontsize=8)
        return rango_visible

    def _render_eficiencia_detallada_png(self, dias=60):
        """Versión estática (últimos `dias` días, sin slider ni botón) del gráfico de
        eficiencia diaria por máquina, para el reporte Word."""
        resumen_completo = self._build_resumen_paradas_detallado()
        if resumen_completo.empty:
            return None
        maquinas = self._maquinas_validas(resumen_completo)
        num_maquinas = len(maquinas)

        f_max = resumen_completo['Fecha'].max()
        f_min = f_max - pd.Timedelta(days=dias - 1)

        # Tamaño acotado (igual que el resto de imágenes estáticas del Word, ver
        # _figsize_estatico): sin el tope, con 4-5 máquinas la imagen salía tan alta que no
        # cabía debajo del encabezado en la página y Word la empujaba entera a la siguiente,
        # dejando la primera casi en blanco.
        fig, axes = plt.subplots(num_maquinas, 1, figsize=self._figsize_estatico(num_maquinas), sharex=True)
        if num_maquinas == 1:
            axes = [axes]
        plt.subplots_adjust(hspace=0.55, top=0.88)

        self._dibujar_eficiencia_detallada_barras(axes, resumen_completo, maquinas, f_min, f_max)
        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(0.5, 1.04),
                   ncol=3, frameon=False, fontsize=9)
        fig.suptitle(f'Eficiencia Operativa Diaria por Máquina — Últimos {dias} días (%)',
                     fontweight='bold', fontsize=13, y=1.1)

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    def _plot_eficiencia_detallada(self):
        """Gráfico DIARIO por máquina, en %, de las 3 categorías pedidas (Horas Cargables /
        Horas No Cargables sin Perforación Normal / Horas Perforación Normal), con un
        slider Desde-Hasta para acotar el rango visible y un botón para exportar ese mismo
        rango a Excel (reporte por categoría + resumen de 3 categorías)."""
        resumen_completo = self._build_resumen_paradas_detallado()
        if resumen_completo.empty:
            return

        maquinas = self._maquinas_validas(resumen_completo)
        num_maquinas = len(maquinas)

        date_nums = mdates.date2num(resumen_completo['Fecha'].unique())
        d_min, d_max = date_nums.min(), date_nums.max()

        fig, axes = plt.subplots(num_maquinas, 1, figsize=(15, 2.6 * num_maquinas + 2), sharex=True)
        if num_maquinas == 1:
            axes = [axes]
        plt.subplots_adjust(bottom=0.24, hspace=0.5, right=0.82, top=0.88)

        def actualizar(val):
            f_min = mdates.num2date(val[0]).replace(tzinfo=None)
            f_max = mdates.num2date(val[1]).replace(tzinfo=None)
            self._dibujar_eficiencia_detallada_barras(axes, resumen_completo, maquinas, f_min, f_max)

            handles, labels = axes[0].get_legend_handles_labels()
            fig.legend(handles, labels, loc='upper center', bbox_to_anchor=(0.5, 0.95),
                       ncol=3, frameon=False, fontsize=9)
            fig.canvas.draw_idle()

        ax_slider = plt.axes([0.22, 0.08, 0.4, 0.025])
        self.slider_eficiencia = RangeSlider(ax_slider, 'Rango Fecha ', d_min, d_max,
                                              valinit=(max(d_min, d_max - 30), d_max))
        self.slider_eficiencia.on_changed(actualizar)

        self.ax_btn_export_eficiencia = plt.axes([0.85, 0.075, 0.12, 0.045])
        self.btn_export_eficiencia = Button(self.ax_btn_export_eficiencia, 'Exportar Excel',
                                             color='#f0f0f0', hovercolor='skyblue')

        def exportar(event):
            val = self.slider_eficiencia.val
            f_min = mdates.num2date(val[0]).replace(tzinfo=None)
            f_max = mdates.num2date(val[1]).replace(tzinfo=None)
            self._exportar_excel_eficiencia(f_min, f_max)

        self.btn_export_eficiencia.on_clicked(exportar)

        fig.suptitle('Eficiencia Operativa Diaria por Máquina (%)', fontweight='bold', fontsize=14)
        actualizar(self.slider_eficiencia.val)
        plt.show()

    def _exportar_excel_eficiencia(self, fecha_inicio, fecha_fin):
        """Exporta a Excel, para el rango de fechas seleccionado en el slider, el reporte
        detallado de paradas por categoría (medición, tormenta eléctrica, mantenimiento,
        etc.) y el resumen de las 3 categorías en horas y %."""
        try:
            reporte_categorias = self._build_reporte_categorias_paradas(fecha_inicio, fecha_fin)
            reporte_cargables = self._build_reporte_cargables_paradas(fecha_inicio, fecha_fin)
            resumen_3cat = self._build_resumen_paradas_detallado(fecha_inicio, fecha_fin)

            default_name = (
                f"Reporte_Paradas_{fecha_inicio.strftime('%Y-%m-%d')}_a_"
                f"{fecha_fin.strftime('%Y-%m-%d')}.xlsx"
            )
            file_path, _ = QFileDialog.getSaveFileName(
                self, "Guardar Reporte de Paradas", default_name, "Excel Files (*.xlsx)"
            )
            if not file_path:
                return

            with pd.ExcelWriter(file_path) as writer:
                reporte_categorias.to_excel(writer, sheet_name='Detalle por Categoria', index=False)
                reporte_cargables.to_excel(writer, sheet_name='Detalle Cargables', index=False)
                resumen_3cat.to_excel(writer, sheet_name='Resumen 3 Categorias', index=False)

            QMessageBox.information(self, "Éxito", f"Reporte de paradas exportado a:\n{file_path}")
            self.Mensajes.setText("Reporte de paradas exportado")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Error al exportar", f"Error crítico: {str(e)}")
            self.Mensajes.setText("Ocurrio algun error al exportar el reporte de paradas")

    def _dibujar_curva_s_serie(self, ax, df, col_y, color, ultima_fecha, es_real, es_porcentaje, meta_total):
        """Dibuja UNA serie de la Curva S (spline suavizado + marcadores + etiquetas semanales
        de los miércoles + etiqueta destacada del punto de corte actual), replicando el estilo
        de la ventana interactiva de PlotS. Reutilizado por las versiones estática en metros y
        en porcentaje que se embeben en el reporte Word."""
        temp = df.dropna(subset=[col_y])
        if temp.empty:
            return
        x_num = mdates.date2num(temp['Fecha'])
        y_val = temp[col_y].values.astype(float)
        if es_porcentaje:
            y_val = y_val / meta_total * 100

        if len(x_num) > 3:
            x_new = np.linspace(x_num.min(), x_num.max(), 300)
            spl = make_interp_spline(x_num, y_val, k=3)
            ax.plot(mdates.num2date(x_new), spl(x_new), color=color, lw=2.5, alpha=0.8, zorder=2)
        else:
            ax.plot(temp['Fecha'], y_val, color=color, lw=2.5, alpha=0.8, zorder=2)

        max_fecha = temp['Fecha'].max()
        sizes = []
        for f in temp['Fecha']:
            if f == ultima_fecha: sizes.append(80)
            elif f == max_fecha and not es_real: sizes.append(60)
            elif f.weekday() == 2: sizes.append(40)
            else: sizes.append(15)
        colores_pts = ['black' if f == ultima_fecha else color for f in temp['Fecha']]
        ax.scatter(temp['Fecha'], y_val, s=sizes, c=colores_pts, edgecolors='white', lw=0.6, zorder=3)

        fmt = (lambda v: f'{v:.0f}%') if es_porcentaje else (lambda v: f'{v:,.0f}')
        for f, v in zip(temp['Fecha'], y_val):
            if f == ultima_fecha:
                offset = (-5 if es_porcentaje else -1400) if not es_real else (4 if es_porcentaje else 1000)
                lbl_color = 'red' if es_real else 'blue'
                ax.text(f, v + offset, fmt(v), color=lbl_color, fontweight='bold', ha='center', fontsize=11)
            elif f == max_fecha and not es_real:
                offset = 3 if es_porcentaje else 900
                ax.text(f, v + offset, fmt(v), color='blue', fontweight='bold', ha='center', fontsize=9)
            elif f.weekday() == 2:
                offset = 3 if es_porcentaje else 800
                ax.text(f, v + offset, fmt(v), color='black', fontsize=8, ha='center', alpha=0.7)

    def _render_curva_s_png(self):
        """Versión estática (sin slider) de la Curva S en metros, con el mismo estilo de
        etiquetas semanales que la ventana interactiva, para el reporte Word."""
        df = self.curva_s
        df_real_valid = df.dropna(subset=["Real_Acumulado"])
        ultima_fecha = df_real_valid["Fecha"].max()
        plan_val = df.loc[df["Fecha"] == ultima_fecha, "Plan_Acumulado"].values[0]
        real_val = df.loc[df["Fecha"] == ultima_fecha, "Real_Acumulado"].values[0]
        cumplimiento = (real_val / plan_val * 100) if plan_val > 0 else 0
        avance_total_pct = (real_val / META_TOTAL_PROYECTO * 100) if META_TOTAL_PROYECTO > 0 else 0

        fig, ax = plt.subplots(figsize=(13, 7))
        self._dibujar_curva_s_serie(ax, df, "Plan_Acumulado", "blue", ultima_fecha,
                                     es_real=False, es_porcentaje=False, meta_total=META_TOTAL_PROYECTO)
        self._dibujar_curva_s_serie(ax, df, "Real_Acumulado", "#d62728", ultima_fecha,
                                     es_real=True, es_porcentaje=False, meta_total=META_TOTAL_PROYECTO)

        texto_box = (
            f"Estado al {ultima_fecha.strftime('%d/%m/%y')}\n"
            f"Plan Acum.: {plan_val:,.0f} mts\n"
            f"Real Acum.: {real_val:,.0f} mts\n"
            f"Cumplimiento: {cumplimiento:.1f}%"
        )
        ax.annotate(texto_box, xy=(0.98, 0.05), xycoords='axes fraction', fontsize=10,
                    ha='right', va='bottom', multialignment='left',
                    bbox=dict(boxstyle="round,pad=0.6", facecolor="white", edgecolor="black", lw=1))

        ax.set_title("Curva S — Avance de Perforación Diamantina", fontweight='bold', fontsize=15, pad=15)
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%d-%m-%Y'))
        plt.setp(ax.get_xticklabels(), rotation=45)
        ax.set_ylabel("Metros perforados", fontweight='bold')
        ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, p: f'{x:,.0f}'))
        ax.grid(True, linestyle='--', alpha=0.5)
        for s in ['top', 'right']:
            ax.spines[s].set_visible(False)
        legend_elements = [
            Line2D([0], [0], color='blue', lw=2, label='Plan acumulado', marker='o', markersize=5),
            Line2D([0], [0], color='#d62728', lw=2, label='Real acumulado', marker='o', markersize=5),
        ]
        ax.legend(handles=legend_elements, loc='upper left', frameon=False, fontsize=9)
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150)
        plt.close(fig)
        buf.seek(0)
        return buf, ultima_fecha, plan_val, real_val, cumplimiento, avance_total_pct

    def _render_curva_s_pct_png(self):
        """Versión estática de la Curva S en porcentaje de la meta total del proyecto
        (META_TOTAL_PROYECTO), con el mismo estilo de etiquetas semanales, para el reporte Word."""
        df = self.curva_s
        df_real_valid = df.dropna(subset=["Real_Acumulado"])
        ultima_fecha = df_real_valid["Fecha"].max()
        plan_val = df.loc[df["Fecha"] == ultima_fecha, "Plan_Acumulado"].values[0]
        real_val = df.loc[df["Fecha"] == ultima_fecha, "Real_Acumulado"].values[0]
        cumplimiento = (real_val / plan_val * 100) if plan_val > 0 else 0

        fig, ax = plt.subplots(figsize=(13, 7))
        self._dibujar_curva_s_serie(ax, df, "Plan_Acumulado", "blue", ultima_fecha,
                                     es_real=False, es_porcentaje=True, meta_total=META_TOTAL_PROYECTO)
        self._dibujar_curva_s_serie(ax, df, "Real_Acumulado", "#d62728", ultima_fecha,
                                     es_real=True, es_porcentaje=True, meta_total=META_TOTAL_PROYECTO)

        texto_box = (
            f"Estado al {ultima_fecha.strftime('%d/%m/%y')}\n"
            f"Plan Acum.: {plan_val:,.0f} mts\n"
            f"Real Acum.: {real_val:,.0f} mts\n"
            f"Cumplimiento: {cumplimiento:.1f}%"
        )
        ax.annotate(texto_box, xy=(0.98, 0.05), xycoords='axes fraction', fontsize=10,
                    ha='right', va='bottom', multialignment='left',
                    bbox=dict(boxstyle="round,pad=0.6", facecolor="white", edgecolor="black", lw=1))

        ax.set_title(f"Curva S — Porcentaje de Avance (Meta: {META_TOTAL_PROYECTO:,.0f} mts)",
                     fontweight='bold', fontsize=15, pad=15)
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%d-%m-%Y'))
        plt.setp(ax.get_xticklabels(), rotation=45)
        ax.set_ylabel("Porcentaje de Avance (%)", fontweight='bold')
        ax.set_ylim(-5, 110)
        ax.yaxis.set_major_formatter(ticker.PercentFormatter())
        ax.grid(True, linestyle='--', alpha=0.5)
        for s in ['top', 'right']:
            ax.spines[s].set_visible(False)
        legend_elements = [
            Line2D([0], [0], color='blue', lw=2, label='% Plan acumulado'),
            Line2D([0], [0], color='#d62728', lw=2, label='% Real acumulado'),
        ]
        ax.legend(handles=legend_elements, loc='upper left', frameon=False, fontsize=9)
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150)
        plt.close(fig)
        buf.seek(0)
        return buf

    def _render_semanal_meta_png(self, resumen_semanal_1):
        fig, ax = plt.subplots(figsize=(9, 4.8))
        ax.bar(resumen_semanal_1['Eje_X'], resumen_semanal_1['Suma_Semanal'], color='#5B84C1', width=0.6)
        ax.plot(resumen_semanal_1['Eje_X'], resumen_semanal_1['Meta_Semanal'], color='#B04848',
                linewidth=2.5, marker='o', label='Meta Semanal')
        ax.set_title('Avance Semanal vs Meta Contractual', fontweight='bold')
        ax.set_ylabel('Metros', fontweight='bold')
        plt.setp(ax.get_xticklabels(), rotation=40, ha='right', fontsize=8)
        ax.grid(axis='y', linestyle='--', alpha=0.4)
        ax.legend(loc='upper left', frameon=True, facecolor='white', edgecolor='#555555', fontsize=9)
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150)
        plt.close(fig)
        buf.seek(0)
        return buf

    def _render_promedio_maquina_png(self, resumen_semanal_2):
        fig, ax = plt.subplots(figsize=(9, 4.8))
        ax.bar(resumen_semanal_2['Eje_X'], resumen_semanal_2['Promedio_Semanal'], color='#5B84C1', width=0.6)
        ax.axhline(y=OBJETIVO_DIARIO_M, color='#B04848', linewidth=2.5, label=f'Objetivo ({OBJETIVO_DIARIO_M} m)')
        ax.set_title('Promedio Semanal por Máquina', fontweight='bold')
        ax.set_ylabel('Metros/día', fontweight='bold')
        plt.setp(ax.get_xticklabels(), rotation=40, ha='right', fontsize=8)
        ax.grid(axis='y', linestyle='--', alpha=0.4)
        ax.legend(loc='upper left', frameon=True, facecolor='white', edgecolor='#555555', fontsize=9)
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150)
        plt.close(fig)
        buf.seek(0)
        return buf

    def _render_dashboard_por_maquina(self, dias=30):
        """Versión estática del 'Avance metros x Día' (Dashboard), acotada a los últimos `dias`
        días, para el reporte Word. Devuelve una lista [(maquina, BytesIO), ...] con UNA imagen
        por máquina en vez de un solo mosaico con todas juntas: las máquinas ya retiradas no
        tienen actividad en la ventana y antes quedaban como subplots en blanco, restándole
        espacio y claridad al gráfico de las máquinas que sí están operando."""
        df = self.df.copy()
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        df['Dia_dt'] = df['Fecha'].dt.normalize()

        f_max = df['Dia_dt'].max()
        f_min = f_max - pd.Timedelta(days=dias - 1)
        rango_visible = pd.date_range(start=f_min, end=f_max).normalize()

        df_ventana = df[(df['Dia_dt'] >= f_min) & (df['Dia_dt'] <= f_max)]
        maquinas_activas = sorted(df_ventana.loc[df_ventana['Avance Turno'] > 0, 'Maquina'].unique())

        resultados = []
        for maquina in maquinas_activas:
            df_m = df_ventana[df_ventana['Maquina'] == maquina]
            sondajes_unicos = df_m['Sondaje'].unique()
            color_map_sondaje = self._color_map_por_categoria(sondajes_unicos)

            data_pivot = df_m.groupby(['Dia_dt', 'Sondaje'])['Avance Turno'].sum().unstack(fill_value=0)
            data_pivot = data_pivot.reindex(rango_visible, fill_value=0)

            fig, ax = plt.subplots(figsize=(9, 3.4))
            bottom = np.zeros(len(data_pivot))
            sondajes_en_rango = data_pivot.columns[data_pivot.sum() > 0]
            for sondaje in data_pivot.columns:
                values = data_pivot[sondaje].values
                ax.bar(data_pivot.index, values, bottom=bottom,
                       color=color_map_sondaje.get(sondaje),
                       label=sondaje if sondaje in sondajes_en_rango else None,
                       edgecolor='#555555', lw=0.3, width=0.8)
                bottom += values

            totales = data_pivot.sum(axis=1)
            max_avance = totales.max()
            ax.set_ylim(0, max(60, max_avance * 1.15))

            for dia, total in zip(data_pivot.index, totales):
                if total > 0:
                    ax.text(dia, total + max_avance * 0.015, f'{total:.1f}', ha='center', va='bottom',
                            fontsize=6.5, fontweight='bold', rotation=90, clip_on=True)

            handles, labels = ax.get_legend_handles_labels()
            if handles:
                ax.legend(handles, labels, title="Sondajes", bbox_to_anchor=(1.01, 1),
                          loc='upper left', fontsize=8, frameon=False)

            ax.set_title(f'Máquina: {maquina} (últimos {dias} días)', fontweight='bold', fontsize=11)
            ax.axhline(35, color='#C62828', linestyle='--', alpha=0.5)
            ax.grid(True, axis='y', linestyle=':', alpha=0.6)
            ax.xaxis.set_major_formatter(mdates.DateFormatter('%d-%m'))
            plt.setp(ax.get_xticklabels(), rotation=45, fontsize=7)
            fig.tight_layout()

            buf = io.BytesIO()
            fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
            plt.close(fig)
            buf.seek(0)
            resultados.append((maquina, buf))
        return resultados

    def _render_plano_png(self, df_plot):
        """Versión estática de la Vista en Planta para el reporte Word. A diferencia de la
        ventana interactiva (que usa hover + tarjetas de progreso), aquí solo se etiquetan los
        sondajes en estado 'Perforando' para que el mapa siga siendo legible con muchos puntos;
        el resto de estados se distinguen solo por color y la leyenda. El detalle de avance de
        cada sondaje en ejecución se agrega como tabla junto a la imagen (ver GenerateWordReport)."""
        color_map = {"Programado": "gray", "Ejecutado": "green", "Perforando": "red",
                     "Plataforma": "orange", "Preinicio": "magenta", "Abortado": "black"}

        fig, ax = plt.subplots(figsize=(9, 6))
        plt.subplots_adjust(right=0.97, top=0.90, left=0.10, bottom=0.16)
        ax.set_facecolor('white')
        ax.grid(True, which='major', color='#EEEEEE', linestyle='-', linewidth=0.8, zorder=0)
        ax.minorticks_on()

        self._dibujar_topografia(ax)

        for estado, color in color_map.items():
            sub = df_plot[df_plot["Estado"] == estado]
            if sub.empty:
                continue
            if estado == "Abortado":
                ax.scatter(sub["ESTE_PLOT"], sub["NORTE_PLOT"], c=color, s=40, linewidths=1.5, marker='x', zorder=4, label=estado)
            else:
                ax.scatter(sub["ESTE_PLOT"], sub["NORTE_PLOT"], c=color, s=25, lw=0.5, zorder=4, label=estado)
            if estado in ("Perforando", "Preinicio", "Abortado"):
                # Etiquetamos TODOS los sondajes en Perforando/Preinicio (normalmente muy
                # pocos a la vez), con plataforma + máquina (ver _etiquetar_puntos_plano);
                # el resto de estados (Programado/Ejecutado/Plataforma) se dejan sin
                # etiqueta para que el mapa siga siendo legible con decenas de puntos.
                self._etiquetar_puntos_plano(ax, sub, fontsize=6.5, mostrar_avance=(estado == "Perforando"))

        ax.legend(loc='upper center', bbox_to_anchor=(0.5, -0.13), ncol=6, title="Estado",
                  frameon=True, fontsize=8)
        fig.suptitle("Estado de Perforación - MREDP 2026", fontsize=13, fontweight='bold')
        ax.xaxis.set_major_formatter(ticker.FormatStrFormatter('%0.0f'))
        ax.yaxis.set_major_formatter(ticker.FormatStrFormatter('%0.0f'))
        ax.set_xlabel("Este (m)", fontweight='bold')
        ax.set_ylabel("Norte (m)", fontweight='bold')
        ax.set_xlim(374400, 376800)
        ax.set_ylim(8715600, 8718580)
        ax.set_aspect('equal')

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    def _render_progreso_perforando_png(self, df_perforando):
        """Barra de avance por sondaje en perforación (mismo lenguaje visual que las tarjetas de
        progreso de la vista en planta interactiva: barra gris de fondo = metraje total,
        relleno de color = avance actual), para incluir en el reporte Word."""
        df_bar = df_perforando.copy()
        df_bar["Total_m"] = df_bar.apply(
            lambda r: r["LENGTH"] if r["LENGTH"] > 0 else (r["Avance_Actual"] + r["Metro_Faltante"]),
            axis=1
        )
        df_bar["Pct"] = np.where(df_bar["Total_m"] > 0, df_bar["Avance_Actual"] / df_bar["Total_m"] * 100, 0)
        df_bar = df_bar.sort_values("Pct", ascending=True).reset_index(drop=True)
        df_bar["Etiqueta"] = df_bar["Plataforma"] + " / " + df_bar["Sondaje_fmt"]

        fig, ax = plt.subplots(figsize=(9, max(1.2, 0.6 * len(df_bar) + 0.8)))
        y_pos = np.arange(len(df_bar))
        ax.barh(y_pos, df_bar["Total_m"], color="#EEEEEE", height=0.6, label="Metraje Programado")
        colores = ["#2E7D32" if p >= 95 else "#E53935" for p in df_bar["Pct"]]
        ax.barh(y_pos, df_bar["Avance_Actual"], color=colores, height=0.6, label="Avance")

        for i, (avance, total, pct) in enumerate(zip(df_bar["Avance_Actual"], df_bar["Total_m"], df_bar["Pct"])):
            ax.text(total + max(total, 1) * 0.02, i, f"{avance:.1f} / {total:.1f} m ({pct:.1f}%)",
                    va='center', fontsize=8)

        ax.set_yticks(y_pos)
        ax.set_yticklabels(df_bar["Etiqueta"], fontsize=8)
        ax.set_xlabel("Metros", fontweight='bold')
        ax.set_title("Progreso de Perforación — Sondajes Activos", fontweight='bold', fontsize=12)
        ax.legend(loc='lower right', fontsize=8, frameon=True, edgecolor='#555555', facecolor='white')
        ax.grid(axis='x', linestyle='--', alpha=0.4)
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    def _agregar_observaciones_word(self, doc, max_filas_detalle=30):
        """Apartado final 'Observaciones' del reporte semanal: (1) diferencias de metros contra Almacén
        (si se cargó) y (2) diferencias entre los metros del reporte y la tabla de brocas: cuadro por mes (con
        el mismo mes 20-19 de la tabla de brocas, para que se vea de dónde sale cada diferencia) y detalle de los
        turnos de los 3 meses más recientes. No modifica ningún dato: solo señala qué corregir en el origen."""
        doc.add_heading('Observaciones', level=1)
        doc.add_paragraph(
            "Diferencias detectadas al contrastar los reportes de turno con otras fuentes. Los metros de este "
            "reporte NO se modificaron: se listan para corregirlos en los reportes de origen o en Almacén."
        )

        def tabla(columnas, filas):
            t = doc.add_table(rows=1, cols=len(columnas))
            t.style = 'Light Grid Accent 1'
            for c, texto in zip(t.rows[0].cells, columnas):
                c.text = texto
            for fila in filas:
                for c, texto in zip(t.add_row().cells, fila):
                    c.text = str(texto)

        # 1) Almacén
        doc.add_heading('1. Diferencias de metros frente a Almacén', level=2)
        if not hasattr(self, 'almacen_perforacion_equipo'):
            doc.add_paragraph("No se cargó el Excel de Almacén: no se pudo contrastar los metros por día y máquina.")
        else:
            try:
                validacion = self._validar_metros_vs_almacen()
            except Exception as e:
                validacion = pd.DataFrame()
                doc.add_paragraph(f"No se pudo validar contra Almacén: {e}")
            diferencias = validacion[validacion['Estado'] == 'DIFERENCIA'] if not validacion.empty else validacion
            if validacion.empty:
                pass
            elif diferencias.empty:
                doc.add_paragraph("Los metros por día y máquina de los reportes coinciden con Almacén "
                                  "(diferencias menores a 0.05 m).")
            else:
                total = len(validacion)
                doc.add_paragraph(
                    f"{len(diferencias)} de {total} combinaciones día-máquina difieren de Almacén en más de 0.05 m "
                    f"(neto {diferencias['Diferencia'].sum():+,.2f} m; Diferencia = Reportes - Almacén). El detalle "
                    f"completo está en el Excel de revisión (hojas 'Validacion vs Almacen' y 'Validacion Matriz')."
                )
                ordenadas = diferencias.sort_values('Fecha', ascending=False)
                tabla(['Fecha', 'Máquina', 'Reportes (m)', 'Almacén (m)', 'Diferencia (m)'],
                      [(r.Fecha.strftime('%d/%m/%Y'), r.Maquina_Reportes, f"{r.Metros_Reportes:,.2f}",
                        f"{r.Metros_Almacen:,.2f}", f"{r.Diferencia:+,.2f}") for r in ordenadas.head(40).itertuples()])
                if len(ordenadas) > 40:
                    doc.add_paragraph(f"Se muestran las 40 más recientes de {len(ordenadas)}.")

        # 2) Reporte vs tabla de brocas
        doc.add_heading('2. Metros del reporte vs tabla de brocas', level=2)
        diferencias_brocas = getattr(self, 'diferencias_brocas', None)
        if diferencias_brocas is None or not hasattr(self, 'df'):
            doc.add_paragraph("No hay datos para comparar.")
            return
        doc.add_paragraph(
            "El avance de cada turno (celda G9 = Prof. Final - Prof. Inicial) es lo que suman la Curva S, el Excel "
            "de revisión y los demás gráficos; la tabla de brocas suma, en cambio, el tramo Desde - Hasta registrado "
            "en la tabla BROCAS de cada hoja. Cuando ambas cifras no coinciden en un turno, el total de la tabla de "
            "brocas queda distinto de los metros reportados del mismo mes."
        )
        df = self.df.copy()
        df['Mes_Periodo'] = pd.to_datetime(df['Fecha']).map(self._mes_personalizado)
        por_mes = pd.DataFrame({'Reportes': df.groupby('Mes_Periodo')['Avance Turno'].sum()})
        resumen_brocas = self._build_resumen_brocas()
        por_mes['Brocas'] = resumen_brocas.groupby('Mes_Periodo')['Metros'].sum() if not resumen_brocas.empty else 0.0
        por_mes = por_mes.fillna(0.0)
        por_mes['Dif'] = por_mes['Reportes'] - por_mes['Brocas']
        if not diferencias_brocas.empty:
            por_mes['Turnos'] = diferencias_brocas.groupby('Mes_Periodo').size()
        por_mes['Turnos'] = por_mes.get('Turnos', 0)
        por_mes['Turnos'] = por_mes['Turnos'].fillna(0).astype(int)
        con_diferencia = por_mes[(por_mes['Dif'].abs() > 0.05) | (por_mes['Turnos'] > 0)].sort_index()
        if con_diferencia.empty:
            doc.add_paragraph("En todos los meses el total de la tabla de brocas coincide con los metros reportados.")
            return

        total_dif = con_diferencia['Dif'].sum()
        doc.add_paragraph(
            f"Meses con diferencia (mes operativo, igual que la tabla de brocas): neto {total_dif:+,.2f} m en "
            f"{int(con_diferencia['Turnos'].sum())} turno(s). Diferencia = Reportes - Brocas."
        )
        tabla(['Mes', 'Reportes (m)', 'Tabla de brocas (m)', 'Diferencia (m)', 'Turnos con diferencia'],
              [(p.strftime('%b-%y'), f"{r.Reportes:,.2f}", f"{r.Brocas:,.2f}", f"{r.Dif:+,.2f}", int(r.Turnos))
               for p, r in con_diferencia.iterrows()])

        recientes = sorted(diferencias_brocas['Mes_Periodo'].unique())[-3:] if not diferencias_brocas.empty else []
        detalle = diferencias_brocas[diferencias_brocas['Mes_Periodo'].isin(recientes)].copy()
        if not detalle.empty:
            detalle['abs'] = detalle['Diferencia'].abs()
            detalle = detalle.sort_values('abs', ascending=False).head(max_filas_detalle).sort_values('Fecha')
            doc.add_paragraph(
                f"Detalle de los turnos de {' y '.join(p.strftime('%b-%y') for p in recientes)} (los de mayor "
                f"diferencia, máx. {max_filas_detalle}). La lista completa de todos los meses está en el reporte "
                f"'Errores_Carga_Reportes_*.docx' que se exporta al cargar los reportes."
            )
            tabla(['Fecha', 'Máquina', 'Hoja', 'Avance (m)', 'Brocas (m)', 'Dif. (m)', 'Causa probable'],
                  [(r.Fecha.strftime('%d/%m/%Y'), r.Maquina, r.Hoja, f"{r.Avance_Turno:,.2f}", f"{r.Metros_Brocas:,.2f}",
                    f"{r.Diferencia:+,.2f}", r.Causa) for r in detalle.itertuples()])

    def _generar_word_report(self):
            self.Mensajes.clear()
            if not DOCX_AVAILABLE:
                QMessageBox.critical(self, "Falta dependencia",
                    "No se encontró la librería 'python-docx'.\nInstálala con:\n\npip install python-docx")
                return

            if not hasattr(self, 'curva_s') or not hasattr(self, 'df_final'):
                QMessageBox.warning(self, "Faltan datos", "Primero carga el Plan de Perforación (Curva S).")
                return

            try:
                df_clean, machine_cols = self._build_df_clean()
                resumen_semanal_1, resumen_semanal_2 = self._build_resumen_semanal(df_clean, machine_cols)
                self._progreso(0.05, 'Preparando gráficos del reporte…')
                img_curva, ultima_fecha, plan_val, real_val, cumplimiento, avance_total_pct = self._render_curva_s_png()
                img_curva_pct = self._render_curva_s_pct_png()
                img_semanal = self._render_semanal_meta_png(resumen_semanal_1)
                img_promedio = self._render_promedio_maquina_png(resumen_semanal_2)
                img_eficiencia_detallada = self._render_eficiencia_detallada_png()
                img_scatter_perfnormal = self._render_scatter_perfnormal_png()

                doc = Document()
                titulo = doc.add_heading('Reporte Semanal de Avance de Perforación', level=0)
                titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
                sub = doc.add_paragraph(f"MREDP 2026 — Generado el {datetime.now().strftime('%d/%m/%Y %H:%M')}")
                sub.alignment = WD_ALIGN_PARAGRAPH.CENTER

                self._progreso(0.3, 'Reporte Word: resumen general')
                doc.add_heading('Resumen General', level=1)
                maquinas_activas = ', '.join(m for m, cfg in self.machine_lifecycle.items() if cfg['end'] is None)
                tabla = doc.add_table(rows=1, cols=2)
                tabla.style = 'Light Grid Accent 1'
                hdr = tabla.rows[0].cells
                hdr[0].text = 'Indicador'
                hdr[1].text = 'Valor'
                for k, v in [
                    ('Fecha de corte', ultima_fecha.strftime('%d/%m/%Y')),
                    ('Plan acumulado', f'{plan_val:,.0f} m'),
                    ('Real acumulado', f'{real_val:,.0f} m'),
                    ('% Cumplimiento (Real vs Plan a la fecha)', f'{cumplimiento:.1f}%'),
                    ('Avance Total del Proyecto', f'{avance_total_pct:.1f}% ({real_val:,.0f} de {META_TOTAL_PROYECTO:,.0f} m)'),
                    ('Máquinas activas', maquinas_activas or '-'),
                ]:
                    row = tabla.add_row().cells
                    row[0].text = k
                    row[1].text = v

                resumen_taladros = self._resumen_taladros()
                if resumen_taladros is not None:
                    perforados, planeados = resumen_taladros
                    pct_taladros = (perforados / planeados * 100) if planeados > 0 else 0
                    row = tabla.add_row().cells
                    row[0].text = 'Taladros Perforados'
                    row[1].text = f'{perforados} de {planeados} ({pct_taladros:.0f}%)'
                    abortados, gemelos = self._detalle_taladros()
                    if abortados is not None and not abortados.empty:
                        row = tabla.add_row().cells
                        row[0].text = 'Sondajes abortados (no planeados)'
                        row[1].text = '; '.join(f"{r.Plataforma} / {r.Sondaje}: {r.Avance_Actual:,.1f} m"
                                                for r in abortados.itertuples())
                    nota = ("Criterio de conteo: cada sondaje planeado cuenta como un taladro. "
                            + (("Los gemelos cuentan cada uno como punto planeado (" + "; ".join(
                                f"{plat}: {', '.join(sond)}" for plat, sond in gemelos.items()) + "). ") if gemelos else "")
                            + ("Los sondajes abortados no son puntos planeados ni perforados, pero sus metros sí suman al "
                               "avance." if abortados is not None and not abortados.empty else ""))
                    doc.add_paragraph(nota)

                self._progreso(0.38, 'Reporte Word: Curva S')
                doc.add_heading('Curva S — Plan vs Real', level=1)
                doc.add_picture(img_curva, width=Inches(6.3))
                doc.add_paragraph(
                    f"Al {ultima_fecha.strftime('%d/%m/%Y')} se registran {real_val:,.0f} m reales frente a "
                    f"{plan_val:,.0f} m planificados ({cumplimiento:.1f}% de cumplimiento respecto al plan a la fecha). "
                    f"Frente a la meta total del proyecto ({META_TOTAL_PROYECTO:,.0f} m), el avance representa un "
                    f"{avance_total_pct:.1f}% de perforación."
                )
                doc.add_picture(img_curva_pct, width=Inches(6.3))

                self._progreso(0.45, 'Reporte Word: avance semanal')
                doc.add_heading('Avance Semanal vs Meta Contractual', level=1)
                doc.add_picture(img_semanal, width=Inches(6.3))
                ultima_semana = resumen_semanal_1.iloc[-1]
                cumpl_semana = (ultima_semana['Suma_Semanal'] / ultima_semana['Meta_Semanal'] * 100) \
                    if ultima_semana['Meta_Semanal'] > 0 else 0
                doc.add_paragraph(
                    f"En la última semana ({ultima_semana['Eje_X']}) se perforaron "
                    f"{ultima_semana['Suma_Semanal']:,.1f} m frente a una meta de "
                    f"{ultima_semana['Meta_Semanal']:,.0f} m ({cumpl_semana:.1f}% de la meta semanal)."
                )

                tabla2 = doc.add_table(rows=1, cols=3)
                tabla2.style = 'Light Grid Accent 1'
                hdr2 = tabla2.rows[0].cells
                hdr2[0].text, hdr2[1].text, hdr2[2].text = 'Semana', 'Metros Perforados', 'Meta (m)'
                for _, r in resumen_semanal_1.tail(8).iterrows():
                    row = tabla2.add_row().cells
                    row[0].text = str(r['Eje_X'])
                    row[1].text = f"{r['Suma_Semanal']:,.1f}"
                    row[2].text = f"{r['Meta_Semanal']:,.0f}"

                doc.add_heading('Promedio Semanal por Máquina', level=1)
                doc.add_picture(img_promedio, width=Inches(6.3))
                doc.add_paragraph(
                    f"El promedio semanal de perforación por máquina activa fue de "
                    f"{resumen_semanal_2['Promedio_Semanal'].mean():.1f} m/día frente al objetivo de "
                    f"{OBJETIVO_DIARIO_M} m/día."
                )

                self._progreso(0.55, 'Reporte Word: avance diario por máquina')
                doc.add_heading('Avance Diario por Máquina (Último Mes)', level=1)
                doc.add_paragraph(
                    "Metros perforados por día y por sondaje en cada máquina durante los últimos "
                    "30 días. La línea roja marca la meta diaria de referencia (35 m). Solo se "
                    "incluyen las máquinas con actividad en este periodo."
                )
                dashboards_por_maquina = self._render_dashboard_por_maquina(dias=30)
                for maquina, img_maquina in dashboards_por_maquina:
                    doc.add_heading(maquina, level=2)
                    doc.add_picture(img_maquina, width=Inches(6.3))

                self._progreso(0.68, 'Reporte Word: eficiencia operativa')
                doc.add_heading('Eficiencia Operativa Diaria por Máquina', level=1)
                if img_eficiencia_detallada is not None:
                    doc.add_picture(img_eficiencia_detallada, width=Inches(6.3))
                    resumen_detallado_word = self._build_resumen_paradas_detallado()
                    prom = resumen_detallado_word[
                        ['Pct_Cargables', 'Pct_No_Cargables', 'Pct_Perforacion_Normal']
                    ].mean()
                    doc.add_paragraph(
                        f"Del total de horas reportadas por turno en todo el periodo, en promedio "
                        f"{prom['Pct_Cargables']:.1f}% corresponden a paradas facturables (Horas "
                        f"Cargables: Pruebas de Medición, Espera por tormenta eléctrica, etc.), "
                        f"{prom['Pct_No_Cargables']:.1f}% a tiempo muerto no facturable y "
                        f"{prom['Pct_Perforacion_Normal']:.1f}% a Perforación Normal efectiva. El "
                        f"gráfico muestra el detalle día a día por máquina de los últimos 60 días."
                    )
                else:
                    doc.add_paragraph("No se encontraron datos suficientes para este gráfico.")

                self._progreso(0.76, 'Reporte Word: horas de perforación normal')
                doc.add_heading('Horas de Perforación Normal vs Metros Perforados', level=1)
                doc.add_picture(img_scatter_perfnormal, width=Inches(6.3))
                doc.add_paragraph(
                    "Cada punto es un día de una máquina: cuántas horas de Perforación Normal tomó "
                    "lograr los metros perforados ese día. Una nube de puntos más arriba (o más a la "
                    "izquierda) que las demás indica una máquina que rinde más metros por hora."
                )

                if hasattr(self, 'BD_Union_total'):
                    self._progreso(0.82, 'Reporte Word: vista en planta')
                    doc.add_heading('Vista en Planta — Sondajes en Ejecución', level=1)
                    df_plot_plano = self._build_df_plot_plano()
                    img_plano = self._render_plano_png(df_plot_plano)
                    doc.add_picture(img_plano, width=Inches(6.3))
                    doc.add_paragraph(
                        "Solo se etiquetan los sondajes en estado 'Perforando'; el resto de "
                        "plataformas se distingue por color (ver leyenda) para mantener el mapa "
                        "legible. El detalle de avance de cada sondaje en ejecución se muestra "
                        "en la tabla siguiente."
                    )

                    df_perforando = df_plot_plano[df_plot_plano["Estado"] == "Perforando"].copy()
                    if not df_perforando.empty:
                        df_perforando["Total_m"] = df_perforando.apply(
                            lambda r: r["LENGTH"] if r["LENGTH"] > 0 else (r["Avance_Actual"] + r["Metro_Faltante"]),
                            axis=1
                        )
                        df_perforando["Pct_Avance"] = np.where(
                            df_perforando["Total_m"] > 0,
                            df_perforando["Avance_Actual"] / df_perforando["Total_m"] * 100, 0
                        )

                        img_progreso = self._render_progreso_perforando_png(df_perforando)
                        doc.add_picture(img_progreso, width=Inches(6.3))

                        tabla3 = doc.add_table(rows=1, cols=6)
                        tabla3.style = 'Light Grid Accent 1'
                        hdr3 = tabla3.rows[0].cells
                        for c, titulo_col in zip(hdr3, ['Plataforma', 'Sondaje', 'Máquina', '% Avance', 'Días', 'Proy. Restante (d)']):
                            c.text = titulo_col
                        for _, r in df_perforando.sort_values("Pct_Avance", ascending=False).iterrows():
                            row = tabla3.add_row().cells
                            dias_val = int(r['Dias_Perforando_Count']) if pd.notna(r['Dias_Perforando_Count']) else 0
                            row[0].text = str(r['Plataforma'])
                            row[1].text = str(r['Sondaje_fmt'])
                            row[2].text = str(r['Maquina_fmt'])
                            row[3].text = f"{r['Pct_Avance']:.1f}%"
                            row[4].text = str(dias_val)
                            row[5].text = str(r['Proyeccion_fmt'])
                    else:
                        doc.add_paragraph("No hay sondajes en estado 'Perforando' actualmente.")

                    self._progreso(0.88, 'Reporte Word: movimientos de máquina')
                    doc.add_heading('Movimientos de Máquina entre Sondajes', level=1)
                    movimientos = self._build_movimientos_maquina()
                    if not movimientos.empty:
                        doc.add_paragraph(
                            "Cada fila es un cambio de sondaje detectado para una máquina (terminó "
                            "uno y pasó a otro). La distancia es un APROXIMADO: se calcula en línea "
                            "recta entre las coordenadas de collar de ambos sondajes, no es la "
                            "distancia real que recorrió la máquina (que depende del camino/accesos "
                            "de la plataforma)."
                        )
                        resumen_mov = movimientos.groupby('Maquina').agg(
                            Movimientos=('Distancia_Aprox_m', 'size'),
                            Distancia_Total_Aprox_m=('Distancia_Aprox_m', 'sum'),
                        ).reset_index()

                        tabla_mov_resumen = doc.add_table(rows=1, cols=3)
                        tabla_mov_resumen.style = 'Light Grid Accent 1'
                        hdr_mr = tabla_mov_resumen.rows[0].cells
                        for c, titulo_col in zip(hdr_mr, ['Máquina', 'N° Movimientos', 'Distancia Total Aprox. (m)']):
                            c.text = titulo_col
                        for _, r in resumen_mov.iterrows():
                            row = tabla_mov_resumen.add_row().cells
                            row[0].text = str(r['Maquina'])
                            row[1].text = str(int(r['Movimientos']))
                            row[2].text = f"{r['Distancia_Total_Aprox_m']:,.0f}"

                        tabla_mov = doc.add_table(rows=1, cols=5)
                        tabla_mov.style = 'Light Grid Accent 1'
                        hdr_m = tabla_mov.rows[0].cells
                        for c, titulo_col in zip(hdr_m, ['Fecha', 'Máquina', 'De (Sondaje)', 'A (Sondaje)', 'Distancia Aprox. (m)']):
                            c.text = titulo_col
                        for _, r in movimientos.iterrows():
                            row = tabla_mov.add_row().cells
                            row[0].text = r['Fecha'].strftime('%d/%m/%Y')
                            row[1].text = str(r['Maquina'])
                            row[2].text = str(r['Sondaje_Origen'])
                            row[3].text = str(r['Sondaje_Destino'])
                            row[4].text = f"{r['Distancia_Aprox_m']:,.0f}" if pd.notna(r['Distancia_Aprox_m']) else "s/coordenadas"
                    else:
                        doc.add_paragraph("No se detectaron cambios de sondaje en el periodo cargado.")

                if hasattr(self, 'almacen_data'):
                    self._progreso(0.92, 'Reporte Word: almacén')
                    doc.add_heading('Avance de Trabajos en Almacén', level=1)
                    doc.add_paragraph(
                        "Metros (o número de muestras, en el caso de Muestreo) procesados por "
                        "etapa: recepción, fotografía, logueo geológico, logueo geotécnico, "
                        "corte y muestreo."
                    )

                    resumen_total_almacen = self._build_almacen_resumen_total()
                    doc.add_picture(self._render_almacen_resumen_png(resumen_total_almacen), width=Inches(6.3))
                    doc.add_paragraph(
                        "Vista rápida del metraje acumulado en cada etapa a la fecha. El "
                        "'WIP' bajo cada flecha es la diferencia entre etapas consecutivas: "
                        "cuánto ya pasó por una etapa pero todavía no llega a la siguiente."
                    )

                    doc.add_heading('Diagrama de Flujo Acumulativo (CFD)', level=2)
                    doc.add_paragraph(
                        "Cada línea es el metraje acumulado de una etapa; el área sombreada "
                        "entre dos líneas consecutivas es el WIP entre ellas — mientras más "
                        "ancha la banda, más metraje esperando pasar de una etapa a la "
                        "siguiente."
                    )
                    cfd_sem = self._build_almacen_cfd(freq='W-TUE')
                    if not cfd_sem.empty:
                        doc.add_picture(self._render_almacen_cfd_png(cfd_sem, freq='W-TUE'), width=Inches(6.3))
                    cfd_mes = self._build_almacen_cfd(freq='M')
                    if not cfd_mes.empty:
                        doc.add_picture(self._render_almacen_cfd_png(cfd_mes, freq='M'), width=Inches(6.3))

                    resumen_almacen_sem = self._build_resumen_almacen(freq='W-TUE')
                    if not resumen_almacen_sem.empty:
                        doc.add_heading('Vista Semanal (miércoles a martes)', level=2)
                        img_almacen_sem = self._render_almacen_png(resumen_almacen_sem, freq='W-TUE')
                        doc.add_picture(img_almacen_sem, width=Inches(6.3))

                        doc.add_heading('Vista Mensual', level=2)
                        resumen_almacen_mes = self._build_resumen_almacen(freq='M')
                        img_almacen_mes = self._render_almacen_png(resumen_almacen_mes, freq='M')
                        doc.add_picture(img_almacen_mes, width=Inches(6.3))
                    else:
                        doc.add_paragraph("No se encontraron datos de avance de almacén para graficar.")

                    wip_sem = self._build_almacen_wip(freq='W-TUE')
                    if not wip_sem.empty:
                        doc.add_heading('Trabajo en Proceso (WIP) por Transición', level=2)
                        doc.add_paragraph(
                            "Metros que ya pasaron por una etapa pero aún no llegan a la "
                            "siguiente (acumulado, no solo lo del periodo). Una transición con "
                            "WIP creciente indica un cuello de botella formándose ahí."
                        )
                        doc.add_picture(self._render_almacen_wip_png(wip_sem, freq='W-TUE'), width=Inches(6.3))
                        wip_mes = self._build_almacen_wip(freq='M')
                        doc.add_picture(self._render_almacen_wip_png(wip_mes, freq='M'), width=Inches(6.3))

                    ciclo_sem = self._build_almacen_ciclo(freq='W-TUE')
                    if not ciclo_sem.empty:
                        doc.add_heading('Tiempo de Ciclo entre Etapas', level=2)
                        doc.add_paragraph(
                            "Días promedio entre la última fecha reportada de un sondaje en "
                            "una etapa y en la siguiente. Un tiempo de ciclo que aumenta con el "
                            "tiempo en una transición específica es otra señal de cuello de "
                            "botella, independiente del WIP acumulado."
                        )
                        doc.add_picture(self._render_almacen_ciclo_png(ciclo_sem, freq='W-TUE'), width=Inches(6.3))
                        ciclo_mes = self._build_almacen_ciclo(freq='M')
                        doc.add_picture(self._render_almacen_ciclo_png(ciclo_mes, freq='M'), width=Inches(6.3))

                doc.add_heading('Brocas — Metros por Diámetro y Tramo de Vida Útil', level=1)
                resumen_brocas = self._build_resumen_brocas()
                if not resumen_brocas.empty:
                    doc.add_picture(self._render_brocas_bar_png(resumen_brocas), width=Inches(6.3))
                    doc.add_paragraph(
                        "Cada turno se atribuye al tramo de 100 m en que se encontraba el metraje "
                        "acumulado de la broca usada ese día (BROCAS, A29:F32 de cada hoja de turno), "
                        "prorrateando los metros si el turno cruza el límite entre dos tramos. El "
                        "Tricono se muestra como categoría aparte, sin desglose por tramo. Los meses "
                        "van del día 20 del mes anterior al 19 del mes indicado (excepto Diciembre, "
                        "que se extiende hasta el 31, y Enero, que empieza el 01)."
                    )

                    def _agregar_tabla_brocas(titulo, tabla_pivote):
                        doc.add_heading(titulo, level=2)
                        if tabla_pivote.empty:
                            doc.add_paragraph("Sin datos de brocas para esta máquina en el periodo.")
                            return
                        tabla_doc = doc.add_table(rows=1, cols=len(tabla_pivote.columns) + 1)
                        tabla_doc.style = 'Light Grid Accent 1'
                        hdr = tabla_doc.rows[0].cells
                        hdr[0].text = 'Categoría'
                        for j, col in enumerate(tabla_pivote.columns, start=1):
                            hdr[j].text = str(col)
                        for categoria, fila_tabla in tabla_pivote.iterrows():
                            row = tabla_doc.add_row().cells
                            row[0].text = categoria
                            for j, valor in enumerate(fila_tabla, start=1):
                                row[j].text = f'{valor:,.1f}' if valor else '-'

                    _agregar_tabla_brocas('Global (todas las máquinas)', self._tabla_brocas_pivote(resumen_brocas))
                    for maquina in self._maquinas_validas():
                        _agregar_tabla_brocas(
                            f'Máquina: {maquina}', self._tabla_brocas_pivote(resumen_brocas, maquina=maquina)
                        )
                else:
                    doc.add_paragraph("No se encontraron datos de brocas (tabla BROCAS) en los reportes cargados.")

                self._agregar_observaciones_word(doc)

                fecha_hoy = datetime.now().strftime("%Y-%m-%d")
                default_name = f"Reporte_Semanal_{fecha_hoy}.docx"
                file_path, _ = QFileDialog.getSaveFileName(
                    self, "Guardar Reporte Semanal", default_name, "Word Files (*.docx)"
                )
                if not file_path:
                    return

                doc.save(file_path)
                QMessageBox.information(self, "Éxito", f"Reporte guardado en:\n{file_path}")
                self.Mensajes.setText("Reporte Semanal en Word generado")

            except Exception as e:
                traceback.print_exc()
                QMessageBox.critical(self, "Error al generar reporte", f"Error crítico: {str(e)}")
                self.Mensajes.setText("Ocurrio algun error al generar el reporte")

    def LoadDesv(self):
            self.GrafDesv.setEnabled(False)
            self.Mensajes.clear()
            """
            Selecciona un archivo CSV y realiza el procesamiento de trayectorias
            comparando los datos de entrada y salida (In/Out).
            """
            # 1. Seleccionar el archivo CSV
            file_path, _ = QFileDialog.getOpenFileName(
                self, "Seleccionar archivo de Control Standard Rep", "", "CSV Files (*.csv)"
            )
            
            if not file_path:
                return
    
            try:
                # 2. Cargar el dataframe
                df = pd.read_csv(file_path)
                
                # --- PROCESAMIENTO DE DATOS ---
                # Conversión de hora y ordenamiento
                df["Hora_dt"] = pd.to_datetime(df["Hora"], format="%H:%M:%S", errors="coerce")
                df = df.sort_values(by="Hora_dt", ascending=True).reset_index(drop=True)
    
                # Redondeo para asegurar coincidencia en el merge
                df['Profundidad'] = df['Profundidad'].round(1)
    
                # Identificar punto de retorno (Profundidad Máxima)
                idx_max = df['Profundidad'].idxmax()
                df_entrada = df.iloc[:idx_max + 1].copy()
                df_salida = df.iloc[idx_max:].copy()
    
                # Cruce de datos (Merge) para comparar entrada vs salida
                self.df_comp = pd.merge(
                    df_entrada[['Profundidad', 'Norte', 'Este', 'Elevación']], 
                    df_salida[['Profundidad', 'Norte', 'Este', 'Elevación']], 
                    on='Profundidad', 
                    suffixes=('_in', '_out')
                )
    
                # Cálculo de distancia (Error 3D Euclidiano)
                self.df_comp['Dist'] = np.sqrt(
                    (self.df_comp['Norte_in'] - self.df_comp['Norte_out'])**2 +
                    (self.df_comp['Este_in'] - self.df_comp['Este_out'])**2 +
                    (self.df_comp['Elevación_in'] - self.df_comp['Elevación_out'])**2
                )
    
                # --- CÁLCULO DE MÉTRICAS CON VALIDACIÓN ---
    
                # 1. Error de Cierre (Metraje 0)
                filas_cierre = self.df_comp[self.df_comp['Profundidad'] == 0]
    
                if not filas_cierre.empty:
                    self.error_cierre = filas_cierre['Dist'].iloc[0]
                    msg_cierre = f"{self.error_cierre:.3f} m"
                else:
                    self.error_cierre = 0.0
                    msg_cierre = "No encontrado"
                    print("⚠️ Aviso: No se encontró metraje '0'.")
    
                # 2. Desviación Máxima
                if not self.df_comp.empty:
                    self.error_max = self.df_comp['Dist'].max()
                    msg_max = f"{self.error_max:.3f} m"
                else:
                    self.error_max = 0.0
                    msg_max = "Sin datos"
    
                # Éxito: Guardamos el dataframe original por si se necesita
                self.df_csv = df
                
                # Mensaje de confirmación
                mensaje_exito = (f"Procesamiento completado:\n\n"
                                f"Archivo: {Path(file_path).name}\n"
                                f"Error de Cierre: {msg_cierre}\n"
                                f"Desviación Máxima: {msg_max}")
                
                QMessageBox.information(self, "Proceso Exitoso", mensaje_exito)
                self.Mensajes.setText(f"Archivo cargado {mensaje_exito}")
                self.GrafDesv.setEnabled(True)
    
            except Exception as e:
                print("\n" + "!"*50)
                print("ERROR EN LOADCSV:")
                traceback.print_exc()
                print("!"*50 + "\n")
                QMessageBox.critical(self, "Error de Procesamiento", f"No se pudo procesar el CSV:\n{str(e)}")
                self.Mensajes.setText("Ocurrio algun error, revisar que el archivo sea el correcto")
                
    def PlotDesv(self):
            self.Mensajes.clear()
            try:
                # 1. VALIDACIÓN DE DATOS
                if not hasattr(self, 'df_csv') or self.df_csv.empty:
                    QMessageBox.warning(self, "Faltan Datos", "Primero debe cargar y procesar un archivo CSV.")
                    return
    
                df = self.df_csv
                # Recuperamos los dataframes de entrada/salida calculados en LoadCSV
                idx_max = df['Profundidad'].idxmax()
                df_entrada = df.iloc[:idx_max + 1].copy()
                df_salida = df.iloc[idx_max:].copy()
                
                # Identificador del pozo
                id_hoyo = df['ID del Hoyo'].iloc[0] if 'ID del Hoyo' in df.columns else "N/A"
    
                # ======================================================
                # FIGURA 1: TRAYECTORIA 3D (COMPARATIVA)
                # ======================================================
                fig1 = plt.figure(figsize=(10, 8))
                ax3d = fig1.add_subplot(111, projection='3d')
    
                # Trayectoria Planeada (Ideal vertical)
                z_planeado = -df_entrada['Profundidad']
                ax3d.plot(np.zeros(len(z_planeado)), np.zeros(len(z_planeado)), z_planeado, 
                        label='Planeado (Dip -90°)', color='black', linestyle='--', linewidth=2, alpha=0.7)
    
                # Entrada y Salida
                ax3d.plot(df_entrada['Este'], df_entrada['Norte'], df_entrada['Elevación'], 
                        label='Entrada (Bajada)', color='#2ECC71', linewidth=2, marker='o', markersize=2)
                ax3d.plot(df_salida['Este'], df_salida['Norte'], df_salida['Elevación'], 
                        label='Salida (Subida)', color='#E74C3C', linewidth=2, marker='o', markersize=2)
    
                ax3d.set_xlabel('Este (m)')
                ax3d.set_ylabel('Norte (m)')
                ax3d.set_zlabel('Elevación (m)')
                ax3d.set_title(f"Trayectoria 3D - Pozo: {id_hoyo}", pad=20)
                ax3d.set_box_aspect([1, 1, 2])
    
                # Lógica de Botones (Guardados en self para evitar que desaparezcan)
                self.ax_btn_iso = plt.axes([0.55, 0.05, 0.1, 0.04])
                self.ax_btn_plan = plt.axes([0.66, 0.05, 0.1, 0.04])
                self.ax_btn_der = plt.axes([0.77, 0.05, 0.1, 0.04])
    
                self.btn_iso = Button(self.ax_btn_iso, 'ISO', color='#f0f0f0', hovercolor='skyblue')
                self.btn_plan = Button(self.ax_btn_plan, 'Planta', color='#f0f0f0', hovercolor='skyblue')
                self.btn_der = Button(self.ax_btn_der, 'Derecha', color='#f0f0f0', hovercolor='skyblue')
    
                self.btn_iso.on_clicked(lambda e: (ax3d.view_init(elev=30, azim=45), fig1.canvas.draw_idle()))
                self.btn_plan.on_clicked(lambda e: (ax3d.view_init(elev=90, azim=-90), fig1.canvas.draw_idle()))
                self.btn_der.on_clicked(lambda e: (ax3d.view_init(elev=0, azim=0), fig1.canvas.draw_idle()))
    
                info_txt = f"Error Cierre: {getattr(self, 'error_cierre', 0):.3f} m\nDesv. Máx: {getattr(self, 'error_max', 0):.3f} m"
                fig1.text(0.12, 0.12, info_txt, fontsize=9, bbox=dict(facecolor='white', alpha=0.8, boxstyle='round'))
                ax3d.legend()
    
                # ======================================================
                # FIGURA 2: ANÁLISIS QA/QC INCLINACIÓN (2D)
                # ======================================================
                fig2, ax2d = plt.subplots(figsize=(12, 6))
    
                def get_smooth_data(sub_df):
                    clean_df = sub_df.drop_duplicates(subset=['Profundidad']).sort_values('Profundidad')
                    x = clean_df['Profundidad'].values
                    y = clean_df['Inclinación'].values
                    x_new = np.linspace(x.min(), x.max(), 300)
                    spl = make_interp_spline(x, y, k=3)
                    return x_new, spl(x_new)
    
                # Alertas
                df_alerts = df_entrada.copy().reset_index(drop=True)
                df_alerts['diff_10m'] = df_alerts['Inclinación'].diff().abs()
                df_alerts['diff_100m'] = df_alerts['Inclinación'].diff(periods=10).abs()
                al_10m = df_alerts[df_alerts['diff_10m'] > 1.0]
                al_100m = df_alerts[df_alerts['diff_100m'] > 1.0]
    
                ax2d.axhline(y=-90, color='black', linestyle='--', alpha=0.3, label='Target -90°')
                
                # Graficar líneas suavizadas
                xi, yi = get_smooth_data(df_entrada)
                xo, yo = get_smooth_data(df_salida)
                line_in, = ax2d.plot(xi, yi, color='#2ECC71', lw=3, label='Entrada')
                line_out, = ax2d.plot(xo, yo, color='#E74C3C', lw=2, ls=':', label='Salida')
    
                # Scatter de alertas
                s10 = ax2d.scatter(al_10m['Profundidad'], al_10m['Inclinación'], color='orange', marker='x', label='Alerta >1° (10m)', zorder=5)
                s100 = ax2d.scatter(al_100m['Profundidad'], al_100m['Inclinación'], color='red', marker='x', s=100, lw=3, label='Alerta >1° (100m)', zorder=6)
    
                # Cursor Interactivo
                cursor = mplcursors.cursor([line_in, line_out, s10, s100], hover=True)
                @cursor.connect("add")
                def on_add(sel):
                    sel.annotation.get_bbox_patch().set(fc="white", alpha=0.9, ec="black")
                    sel.annotation.set_text(f"Prof: {sel.target[0]:.2f}m\nInc: {sel.target[1]:.2f}°")
    
                ax2d.set_title(f"QA/QC Inclinación - {id_hoyo}")
                ax2d.set_xlabel("Profundidad (m)"); ax2d.set_ylabel("Inclinación (°)")
                ax2d.set_ylim(-95, -85)
                ax2d.grid(True, alpha=0.3)
                ax2d.legend(loc='lower right', fontsize=8)
    
                plt.tight_layout()
                plt.show()
                self.Mensajes.setText("Ploteo de desviacion realizada")
    
            except Exception as e:
                traceback.print_exc()
                QMessageBox.critical(self, "Error", f"Error al graficar desviaciones: {e}")
                self.Mensajes.setText("ocurrio algun error")

    def _emparejar_nombres_maquina(self, nombres_a, nombres_b):
        """Empareja nombres de máquina entre dos fuentes que no siempre coinciden exactamente
        (ej. "JINSHI YN-1500" en los reportes de turno vs "YN-1500" en el Excel de Almacén).
        Primero intenta coincidencia exacta; lo que no calza, lo empareja si el nombre
        normalizado (sin tildes/mayúsculas/espacios) de uno contiene al del otro. Devuelve un
        dict nombre_a -> nombre_b (o None si no se encontró equivalencia)."""
        resultado = {}
        usados_b = set()
        for a in nombres_a:
            if a in nombres_b:
                resultado[a] = a
                usados_b.add(a)
        for a in nombres_a:
            if a in resultado:
                continue
            a_norm = re.sub(r"[^A-Z0-9]", "", _strip_accents(a).upper())  # 'H-600' == 'H600' == 'H 600'
            mejor = None
            for b in nombres_b:
                if b in usados_b:
                    continue
                b_norm = re.sub(r"[^A-Z0-9]", "", _strip_accents(b).upper())
                if a_norm and b_norm and (a_norm in b_norm or b_norm in a_norm):
                    mejor = b
                    break
            resultado[a] = mejor
            if mejor:
                usados_b.add(mejor)
        return resultado

    def _validar_metros_vs_almacen(self, tolerancia=0.05):
        """Compara, para cada Fecha+Máquina, los metros calculados desde los reportes de
        turno (self.df_final) contra los reportados independientemente en la hoja
        'Perforación por Equipo' del Excel de Almacén (self.almacen_perforacion_equipo).
        Marca "DIFERENCIA" cuando la diferencia absoluta supera `tolerancia` (m)."""
        maquinas_reportes = [c for c in self.df_final.columns if c not in ('Fecha', 'Total Dia')]
        maquinas_almacen = sorted(self.almacen_perforacion_equipo['Maquina'].dropna().unique())
        mapa = self._emparejar_nombres_maquina(maquinas_reportes, maquinas_almacen)

        filas = []
        for maquina_rep, maquina_alm in mapa.items():
            serie = self.df_final[['Fecha', maquina_rep]].rename(columns={maquina_rep: 'Metros_Reportes'})
            if maquina_alm is None:
                serie['Metros_Almacen'] = np.nan
                serie['Estado'] = 'Sin equivalencia en Almacén'
            else:
                serie_alm = self.almacen_perforacion_equipo[
                    self.almacen_perforacion_equipo['Maquina'] == maquina_alm
                ][['Fecha', 'Metros']].rename(columns={'Metros': 'Metros_Almacen'})
                serie = serie.merge(serie_alm, on='Fecha', how='outer')
                serie['Metros_Reportes'] = serie['Metros_Reportes'].fillna(0.0)
                serie['Metros_Almacen'] = serie['Metros_Almacen'].fillna(0.0)
                diferencia = (serie['Metros_Reportes'] - serie['Metros_Almacen']).abs()
                serie['Estado'] = np.where(diferencia > tolerancia, 'DIFERENCIA', 'OK')
            serie['Maquina_Reportes'] = maquina_rep
            serie['Maquina_Almacen'] = maquina_alm if maquina_alm is not None else '(sin equivalencia)'
            filas.append(serie)

        columnas = ['Fecha', 'Maquina_Reportes', 'Maquina_Almacen',
                    'Metros_Reportes', 'Metros_Almacen', 'Estado']
        if not filas:
            return pd.DataFrame(columns=columnas + ['Diferencia'])

        validacion = pd.concat(filas, ignore_index=True)
        validacion['Diferencia'] = validacion['Metros_Reportes'] - validacion['Metros_Almacen']
        validacion = validacion[columnas[:-1] + ['Diferencia', 'Estado']]
        return validacion.sort_values(['Maquina_Reportes', 'Fecha']).reset_index(drop=True)

    def _build_matriz_diferencias_almacen(self, validacion):
        """Matriz Fecha (filas) x Máquina (columnas) con la Diferencia (Metros_Reportes -
        Metros_Almacen) de cada combinación, para escanear de un vistazo dónde corregir
        metros en vez de recorrer la hoja larga fila por fila (ver
        _aplicar_formato_matriz_diferencias, que resalta en rojo lo que está fuera de
        tolerancia directamente sobre esta matriz)."""
        if validacion.empty:
            return pd.DataFrame()
        matriz = validacion.pivot_table(
            index='Fecha', columns='Maquina_Reportes', values='Diferencia', aggfunc='sum'
        )
        return matriz.sort_index()

    def _aplicar_formato_matriz_diferencias(self, hoja, matriz_export, tolerancia=0.05):
        """Resalta en rojo las celdas de la matriz Fecha x Máquina cuya diferencia (Reportes
        - Almacén) supera `tolerancia` en valor absoluto, y en verde las que sí cuadran —
        para poder ver de un vistazo dónde hay que corregir metros, sin leer la hoja larga
        'Validacion vs Almacen' fila por fila."""
        from openpyxl.styles import PatternFill
        from openpyxl.formatting.rule import FormulaRule
        from openpyxl.utils import get_column_letter

        n_filas, n_cols = matriz_export.shape
        if n_filas == 0 or n_cols <= 1:
            return

        primera_fila, ultima_fila = 2, n_filas + 1
        col_b, col_ultima = get_column_letter(2), get_column_letter(n_cols)
        rango = f"{col_b}{primera_fila}:{col_ultima}{ultima_fila}"
        celda_ref = f"{col_b}{primera_fila}"

        rojo = PatternFill(start_color='F8CBCB', end_color='F8CBCB', fill_type='solid')
        verde = PatternFill(start_color='C6E7C8', end_color='C6E7C8', fill_type='solid')
        hoja.conditional_formatting.add(
            rango, FormulaRule(formula=[f'ABS({celda_ref})>{tolerancia}'], fill=rojo)
        )
        hoja.conditional_formatting.add(
            rango, FormulaRule(formula=[f'AND({celda_ref}<>"",ABS({celda_ref})<={tolerancia})'], fill=verde)
        )

        hoja.column_dimensions['A'].width = 12
        for col_idx in range(2, n_cols + 1):
            hoja.column_dimensions[get_column_letter(col_idx)].width = 15
        for row in hoja.iter_rows(min_row=primera_fila, max_row=ultima_fila, min_col=2, max_col=n_cols):
            for celda in row:
                if isinstance(celda.value, (int, float)):
                    celda.number_format = '0.00'

    def _leer_control_proceso_metros(self):
        """PROF. EJECUTADA, MAQUINA y COMENTARIOS de la hoja 'Control de Proceso', por Identificador (texto).
        Se leen por NOMBRE de columna. Devuelve un DataFrame vacío si no se puede leer."""
        vacio = pd.DataFrame(columns=['PROF. EJECUTADA', 'COMENTARIOS', 'MAQUINA'])
        ruta = getattr(self, 'ruta_ctrl_proceso', None)
        if not ruta or not os.path.exists(ruta):
            return vacio
        try:
            cp = pd.read_excel(ruta, sheet_name="Control de Proceso", header=2,
                               usecols=lambda c: str(c).strip() in ("Identificador", "PROF. EJECUTADA", "COMENTARIOS", "MAQUINA"))
            cp['_id'] = cp['Identificador'].astype(str).str.strip()
            return cp.drop_duplicates('_id').set_index('_id')
        except Exception as e:
            print(f"No se pudo leer PROF. EJECUTADA de Control de Proceso: {e}")
            return vacio

    def _construir_conciliacion_sondajes(self, tolerancia=0.1):
        """Conciliación de metros por sondaje: cruza lo que SUMAN los reportes de turno (self.df, base de la Curva S
        y del Excel de revisión) contra lo que dice Control de Proceso para cada sondaje/plataforma (PROF. EJECUTADA,
        estado, metraje descontado, sondajes sin reporte digital) y explica por qué un sondaje suma, suma con
        descuento o no suma. Devuelve (detalle, sin_control, resumen) — tres DataFrames — o None si falta el
        Control de Proceso o los reportes.
          - detalle: una fila por sondaje de Control de Proceso con plataforma.
          - sin_control: sondajes de los reportes que NO figuran en Control de Proceso (suman igual).
          - resumen: cómo se llega a los metros netos del proyecto y si cuadran con la Curva S."""
        if not hasattr(self, 'BD_Union_total') or not hasattr(self, 'df'):
            return None
        df = self.df.copy()
        df['Sondaje'] = df['Sondaje'].astype(str).str.strip().replace({'MR25015-11': 'MR26015-11'})
        df['Avance Turno'] = pd.to_numeric(df['Avance Turno'], errors='coerce').fillna(0.0)
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        df['Prog'] = pd.to_numeric(df['Profundidad Programada'], errors='coerce')
        por_sondaje = df.groupby('Sondaje').agg(Metros=('Avance Turno', 'sum'), Hojas=('Hoja', 'count'),
                                                 Desde=('Fecha', 'min'), Hasta=('Fecha', 'max'),
                                                 Maquinas=('Maquina', lambda x: ", ".join(sorted(set(map(str, x))))))

        # (sondaje, máquina) -> profundidad programada predominante de sus hojas (ponderada por metros)
        grupos = {}
        for (sond, maq), g in df.groupby(['Sondaje', 'Maquina']):
            if g['Avance Turno'].sum() <= 1:
                continue
            pesos = g.groupby('Prog')['Avance Turno'].sum()
            pesos = pesos[pesos.index.notna()]
            if pesos.empty:
                continue
            prog = float(pesos.idxmax())
            sel = g[g['Prog'] == prog]
            grupos[(sond, str(maq))] = {'prog': prog, 'metros': float(sel['Avance Turno'].sum()),
                                        'desde': sel['Fecha'].min(), 'hasta': sel['Fecha'].max()}

        cp = self._leer_control_proceso_metros()
        externos = getattr(self, 'sondajes_externos', None)
        externos = {str(r.Sondaje).strip(): r for r in externos.itertuples()} if externos is not None and not externos.empty else {}
        bd = self.BD_Union_total.dropna(subset=['Plataforma']).copy()

        info = {}  # sondaje -> datos de su fila de Control de Proceso (para buscar candidatos)
        for _, r in bd.iterrows():
            sond = str(r['Sondaje']).strip() if pd.notna(r['Sondaje']) else ""
            if sond:
                info[sond] = {'plat': r['Plataforma'], 'largo': float(r['LENGTH']) if pd.notna(r['LENGTH']) else np.nan,
                              'metros': float(por_sondaje['Metros'].get(sond, 0.0)),
                              'maq': str(cp['MAQUINA'].get(str(r['Identificador']).strip(), "")) if len(cp) else ""}

        def candidatos(prog, excluir, maquina):
            """Sondajes de Control de Proceso cuyo LENGTH coincide con la profundidad programada de unas hojas y
            que tienen pocos metros en los reportes (posible destino de hojas mal rotuladas)."""
            c = [(sd, d) for sd, d in info.items() if sd != excluir and pd.notna(d['largo']) and abs(d['largo'] - prog) <= 0.5
                 and d['metros'] < d['largo'] * 0.5]
            con_maquina = [x for x in c if maquina and maquina in x[1]['maq']]
            return con_maquina or c

        inversas = {}  # candidato -> textos "posible destino de metros rotulados con otro sondaje"
        filas = []
        for _, r in bd.iterrows():
            sond = str(r['Sondaje']).strip() if pd.notna(r['Sondaje']) else ""
            ident = str(r['Identificador']).strip()
            estado = str(r['Estado']).strip()
            est = estado.lower()
            metros_rep = float(por_sondaje['Metros'].get(sond, 0.0)) if sond else 0.0
            hojas = int(por_sondaje['Hojas'].get(sond, 0)) if sond else 0
            maquinas_rep = por_sondaje['Maquinas'].get(sond, "") if sond else ""
            cp_ej = pd.to_numeric(cp['PROF. EJECUTADA'].get(ident), errors='coerce') if ident in cp.index else np.nan
            maq_cp = str(cp['MAQUINA'].get(ident, "")) if ident in cp.index else ""
            maq_cp = "" if maq_cp.lower() == 'nan' else maq_cp
            descontado = float(r['Metraje Descontado']) if pd.notna(r.get('Metraje Descontado')) else 0.0
            ext = float(externos[sond].Metros) if sond in externos else 0.0
            neto = metros_rep + ext - descontado
            com, revisar = [], False

            if est == 'abortado':
                com.append("Abortado: sus metros SÍ suman al avance (no es punto planeado).")
            if ext > 0:
                e = externos[sond]
                com.append(f"Sin reporte digital: se suman {ext:,.1f} m tomados de PROF. EJECUTADA de Control de Proceso, "
                           f"repartidos del {e.Fecha_Inicio:%d/%m/%Y} al {e.Fecha_Fin:%d/%m/%Y} (solo en la Curva S).")
            if metros_rep == 0 and ext == 0:
                if est == 'ejecutado':
                    com.append("Ejecutado pero SIN metros en los reportes cargados: NO suma. Revise si falta cargar su "
                               "reporte o si sus hojas tienen otro nombre de sondaje.")
                    revisar = True
                elif est in ('perforando', 'preinicio'):
                    com.append("En ejecución, todavía sin metros reportados.")
                elif est == 'plataforma':
                    com.append("Plataforma construida, aún sin metros.")
                elif est != 'abortado':
                    com.append("Programado: aún sin metros.")
            elif metros_rep > 0 and est in ('programado', 'plataforma', ''):
                com.append(f"Tiene {metros_rep:,.1f} m en los reportes aunque su estado es '{estado}': SÍ suman; conviene actualizar el estado.")
            elif est in ('perforando', 'preinicio') and metros_rep > 0:
                com.append("En ejecución: suma lo reportado a la fecha.")
            if descontado > 0:
                ini, fin = pd.to_datetime(r.get('INICIO.1'), errors='coerce'), pd.to_datetime(r.get('FIN.1'), errors='coerce')
                rango = f" entre el {min(ini, fin):%d/%m/%Y} y el {max(ini, fin):%d/%m/%Y}" if pd.notna(ini) and pd.notna(fin) else ""
                com.append(f"Valorización parcial: se descuentan {descontado:,.2f} m de la Curva S{rango} (Metraje Descontado).")

            dif = np.nan
            if pd.notna(cp_ej) and (sond in por_sondaje.index or ext > 0 or est == 'ejecutado'):
                dif = metros_rep + ext - float(cp_ej)
                if abs(dif) > tolerancia:
                    revisar = True
                    texto = f"Reportes {metros_rep + ext:,.1f} m vs PROF. EJECUTADA {float(cp_ej):,.1f} m de Control de Proceso (dif {dif:+,.1f} m)."
                    largo = float(r['LENGTH']) if pd.notna(r['LENGTH']) else np.nan
                    for (s2, maq), g in grupos.items():
                        if s2 == sond and pd.notna(largo) and abs(g['prog'] - largo) > 0.5:
                            cands = candidatos(g['prog'], sond, maq)
                            pista = (f" Las hojas de {maq} del {g['desde']:%d/%m} al {g['hasta']:%d/%m} ({g['metros']:,.1f} m) rotuladas "
                                     f"{sond} tienen Profundidad Programada {g['prog']:,.1f} m, distinta del LENGTH de este sondaje "
                                     f"({largo:,.1f} m)")
                            if cands:
                                nombres = ", ".join(f"{sd} ({d['plat']}, LENGTH {d['largo']:,.1f} m, {d['metros']:,.1f} m en reportes)" for sd, d in cands[:3])
                                pista += f"; coincide con {nombres}: probable error de digitación del sondaje en esas hojas."
                                for sd, _ in cands[:3]:
                                    inversas.setdefault(sd, []).append(
                                        f"Posible destino de {g['metros']:,.1f} m que las hojas de {maq} del {g['desde']:%d/%m} al "
                                        f"{g['hasta']:%d/%m} rotulan como {sond} (su Profundidad Programada, {g['prog']:,.1f} m, coincide con el LENGTH de este sondaje).")
                                texto += pista
                    if est in ('perforando', 'preinicio') and dif > 0:
                        texto += " En ejecución: es probable que Control de Proceso esté desactualizado."
                    com.append(texto)
            elif est == 'ejecutado' and pd.isna(cp_ej) and (metros_rep > 0):
                com.append("Control de Proceso no tiene PROF. EJECUTADA: no se pudo validar.")

            if ext > 0:
                se_suma = "SÍ (sin reporte digital)"
            elif metros_rep == 0:
                se_suma = "NO"
            elif descontado > 0:
                se_suma = "SÍ (con descuento)"
            else:
                se_suma = "SÍ"
            filas.append({'Plataforma': r['Plataforma'], 'Identificador': ident, 'Sondaje': sond or "(sin DDHID)", 'Estado': estado,
                          'Maquina_Control': maq_cp, 'Maquinas_Reportes': maquinas_rep,
                          'LENGTH_Programado': float(r['LENGTH']) if pd.notna(r['LENGTH']) else np.nan,
                          'Hojas_Reportes': hojas, 'Metros_Reportes': round(metros_rep, 2),
                          'PROF_EJECUTADA_Control': float(cp_ej) if pd.notna(cp_ej) else np.nan,
                          'Dif_Reportes_vs_Control': round(dif, 2) if pd.notna(dif) else np.nan,
                          'Metros_Sin_Reporte': round(ext, 2), 'Metraje_Descontado': round(descontado, 2),
                          'Metros_Netos_Proyecto': round(neto, 2), 'Se_Suma': se_suma,
                          'Validacion': 'REVISAR' if revisar else 'OK', 'Comentario': " ".join(com)})
        detalle = pd.DataFrame(filas)
        for sond, textos in inversas.items():
            idx = detalle.index[detalle['Sondaje'] == sond]
            if len(idx):
                detalle.loc[idx[0], 'Comentario'] = (detalle.loc[idx[0], 'Comentario'] + " " + " ".join(textos)).strip()
                detalle.loc[idx[0], 'Validacion'] = 'REVISAR'
        detalle = detalle.sort_values(['Validacion', 'Plataforma', 'Sondaje'], ascending=[False, True, True]).reset_index(drop=True)

        # Sondajes en reportes que no están en Control de Proceso
        en_control = set(info.keys())
        faltan = por_sondaje[~por_sondaje.index.isin(en_control)]
        filas_sc = []
        import difflib
        for sond, r in faltan.iterrows():
            comentario = "No figura en Control de Proceso: SÍ suma a la Curva S (viene de los reportes) pero no se puede validar."
            parecidos = difflib.get_close_matches(sond, list(en_control), n=2, cutoff=0.85)
            if parecidos:
                comentario += f" El nombre se parece a {', '.join(parecidos)}: posible error de digitación."
            for (s2, maq), g in grupos.items():
                if s2 == sond:
                    cands = candidatos(g['prog'], sond, maq)
                    if cands:
                        comentario += (f" Las hojas de {maq} ({g['metros']:,.1f} m) tienen Profundidad Programada {g['prog']:,.1f} m: "
                                       f"posible error de digitación de " + ", ".join(sd for sd, _ in cands[:3]) + ".")
            filas_sc.append({'Sondaje': sond, 'Maquinas_Reportes': r['Maquinas'], 'Hojas_Reportes': int(r['Hojas']),
                             'Metros_Reportes': round(float(r['Metros']), 2), 'Desde': r['Desde'].date(), 'Hasta': r['Hasta'].date(),
                             'Se_Suma': 'SÍ', 'Comentario': comentario})
        excluidos_ed = getattr(self, 'excluidos_ed', None) or {}
        if excluidos_ed.get('detalle') is not None and not excluidos_ed['detalle'].empty:
            for r in excluidos_ed['detalle'].itertuples():
                filas_sc.append({'Sondaje': r.Sondaje, 'Maquinas_Reportes': r.Maquina, 'Hojas_Reportes': int(r.Hojas),
                                 'Metros_Reportes': round(float(r.Metros), 2), 'Desde': r.Desde.date(), 'Hasta': r.Hasta.date(),
                                 'Se_Suma': 'NO (excluido)',
                                 'Comentario': (f"EXCLUIDO: los sondajes que empiezan con 'ED' no se cargan (regla del aplicativo desde su origen): "
                                                f"sus {r.Metros:,.1f} m NO suman a la Curva S ni al avance. Profundidad programada en las hojas: "
                                                f"{r.Programada:,.0f} m. Confirme que no pertenece al proyecto.")})
        sin_control = pd.DataFrame(filas_sc, columns=['Sondaje', 'Maquinas_Reportes', 'Hojas_Reportes', 'Metros_Reportes',
                                                      'Desde', 'Hasta', 'Se_Suma', 'Comentario'])

        # Resumen: de los reportes a los metros netos del proyecto
        total_reportes = float(df['Avance Turno'].sum())
        en_ctrl = float(detalle['Metros_Reportes'].sum())
        fuera = float(sin_control.loc[sin_control['Se_Suma'] == 'SÍ', 'Metros_Reportes'].sum()) if not sin_control.empty else 0.0
        total_desc = float(detalle['Metraje_Descontado'].sum())
        total_ext = float(detalle['Metros_Sin_Reporte'].sum())
        netos = total_reportes - total_desc + total_ext
        filas_r = [
            ("Metros en los reportes de turno cargados", total_reportes, "Suma de Avance Turno (celda G9): base de la Curva S, del Excel de revisión y de los gráficos."),
            ("   de sondajes que figuran en Control de Proceso", en_ctrl, f"{int((detalle['Hojas_Reportes'] > 0).sum())} sondajes con metros."),
            ("   de sondajes que NO figuran en Control de Proceso", fuera, f"{int((sin_control['Se_Suma'] == 'SÍ').sum()) if not sin_control.empty else 0} sondaje(s): ver hoja 'Reportes sin Control'."),
            ("   Diferencia (debe ser 0)", total_reportes - en_ctrl - fuera, "Si no es 0, hay sondajes que no se pudieron asignar."),
            ("(-) Metraje descontado (valorización parcial)", -total_desc, "Se resta de la Curva S entre las fechas INICIO.1 / FIN.1 de cada sondaje."),
            ("(+) Metros sin reporte digital", total_ext, "Perforados por otra área; se toman de PROF. EJECUTADA de Control de Proceso."),
            ("Metros netos del proyecto (reportes - descuentos + sin reporte)", netos, "Lo que debería indicar el Real acumulado de la Curva S."),
        ]
        curva = getattr(self, 'curva_s', None)
        if curva is not None and 'Real_Acumulado' in curva.columns and curva['Real_Acumulado'].notna().any():
            fila_c = curva.dropna(subset=['Real_Acumulado']).iloc[-1]
            real = float(fila_c['Real_Acumulado'])
            filas_r.append((f"Real acumulado en la Curva S al {pd.Timestamp(fila_c['Fecha']):%d/%m/%Y}", real, "Calculado por la Curva S (LoadPlan)."))
            dif_c = real - netos
            filas_r.append(("   Diferencia Curva S vs metros netos", dif_c,
                            "OK" if abs(dif_c) <= 0.05 else
                            "Un descuento cuyas fechas caen en días sin reporte cargado no se resta en la Curva S (o hay avance con fecha fuera del rango del plan)."))
        ed = getattr(self, 'excluidos_ed', None)
        if ed and ed.get('hojas'):
            nombres_ed = ", ".join(f"{r.Sondaje} ({r.Maquina})" for r in ed['detalle'].itertuples()) if ed.get('detalle') is not None else ""
            filas_r.append(("NO SUMAN: sondajes con prefijo 'ED' excluidos", ed['metros'], f"{ed['hojas']} hoja(s) de {nombres_ed}: no se cargan ni suman (ver 'Reportes sin Control')."))
        if self.errores_carga:
            filas_r.append(("Hojas excluidas por errores de lectura", float(len(self.errores_carga)), "Cantidad de hojas/archivos con error; sus metros NO suman (ver Errores_Carga_Reportes_*.docx)."))
        por_estado = detalle.groupby('Estado')['Metros_Netos_Proyecto'].sum()
        for estado, valor in por_estado.items():
            filas_r.append((f"Metros netos de sondajes en estado {estado}", float(valor), ""))
        resumen = pd.DataFrame(filas_r, columns=['Concepto', 'Metros', 'Comentario'])
        resumen['Metros'] = resumen['Metros'].round(2)
        return detalle, sin_control, resumen

    def _construir_observaciones_datos(self, conciliacion=None):
        """Revisión automática de calidad de los datos cargados. Devuelve (resumen, detalle): `detalle` tiene un
        caso por fila (prioridad, tipo, nivel, máquina, sondaje, hoja, fecha, valor y qué revisar) y `resumen` una
        fila por tipo con cantidad y cómo corregirlo (ver TIPOS_OBSERVACION). Los controles con Control de Proceso
        se agregan cuando `conciliacion` (ver _construir_conciliacion_sondajes) está disponible; los de Almacén,
        cuando se cargó ese Excel. Las observaciones con fecha hasta FECHA_CIERRE_PAGOS (ya pagadas) no van en
        `resumen`/`detalle`: se devuelven aparte como tercer valor (`archivadas`) para registrarlas en la última hoja.
        No modifica ningún dato."""
        df = self.df.copy()
        df['Fecha'] = pd.to_datetime(df['Fecha']).dt.normalize()
        df['Avance Turno'] = pd.to_numeric(df['Avance Turno'], errors='coerce')
        df['Avance'] = df['Avance Turno']  # nombre simple para usarlo como atributo en itertuples
        sondaje_txt = df['Sondaje'].astype(str).str.strip()
        vacio = df['Sondaje'].isna() | sondaje_txt.isin(['', 'nan', 'NaN', 'None'])
        plat_txt = (df['Plataforma Hoja'] if 'Plataforma Hoja' in df.columns else pd.Series(np.nan, index=df.index)).astype(str).str.strip()
        plat_vacia = df['Plataforma Hoja'].isna() | plat_txt.isin(['', 'nan', 'NaN', 'None']) if 'Plataforma Hoja' in df.columns else vacio
        ultima_hoja_sondaje = df[~vacio].groupby(sondaje_txt[~vacio])['Fecha'].max()
        obs = []

        def agregar(prioridad, tipo, nivel, detalle, maquina="", plataforma="", sondaje="", archivo="", hoja="", fecha=None,
                    valor=None, metros=None, ref=None):
            # `ref` = fecha de referencia para decidir si la observación ya fue pagada (ver FECHA_CIERRE_PAGOS):
            # por defecto la fecha de la observación; en las de sondaje, la fecha de su última hoja.
            if ref is None:
                ref = fecha
            if ref is None and sondaje and sondaje in ultima_hoja_sondaje.index and tipo != 'PERFORANDO_SIN_REPORTES':
                ref = ultima_hoja_sondaje[sondaje]
            obs.append({'_ref': pd.Timestamp(ref).date() if ref is not None and not pd.isna(ref) else None, '_archivo': archivo,'Prioridad': prioridad, 'Tipo': tipo, 'Nivel': nivel, 'Maquina': maquina, 'Plataforma': plataforma,
                        'Sondaje': sondaje, 'Archivo': str(archivo)[9:] if len(str(archivo)) > 9 and str(archivo)[8] == '-' else archivo,
                        'Hoja': hoja, 'Fecha': fecha.date() if isinstance(fecha, pd.Timestamp) else fecha,
                        'Valor': valor, 'Metros': metros, 'Detalle': detalle, 'Que_Revisar': TIPOS_OBSERVACION[tipo][1]})

        # --- por máquina: desfase de corte
        ultimo = df.groupby('Maquina')['Fecha'].max()
        corte = ultimo.max()
        ciclo = getattr(self, 'machine_lifecycle', None) or {}
        for maq, f in ultimo.items():
            lag = (corte - f).days
            # HYDX-5A-05 / HYDX-5A-06 salieron de perforación: su última hoja es su fecha de salida, no un desfase.
            if re.sub(r"[^A-Z0-9]", "", str(maq).upper()) in MAQUINAS_RETIRADAS_SIN_CORTE:
                continue
            if lag > 3:
                retirada = maq in ciclo and ciclo[maq].get('end') is not None
                agregar('Baja' if retirada else 'Alta', 'CORTE_DESIGUAL', 'Máquina',
                        f"Último reporte {f:%d/%m/%Y}; el corte general es {corte:%d/%m/%Y} ({lag} días de desfase)"
                        + (". El aplicativo ya la considera retirada." if retirada else
                           ": el Real acumulado de esos días no incluye esta máquina."), maquina=maq, fecha=f, valor=lag)

        # --- por hoja
        # SONDAJE_VACIO solo cuando la hoja reporta metros perforados (G9 > 0) y no tiene sondaje (G4) ni plataforma (A10);
        # las hojas en blanco sin metros (equipo que ya salió, turnos sin operar) no se observan.
        for r in df[vacio & plat_vacia & (df['Avance Turno'] > 0)].itertuples():
            agregar('Alta', 'SONDAJE_VACIO', 'Hoja',
                    f"Hoja con {r.Avance:,.2f} m perforados sin sondaje (G4) ni plataforma (A10).",
                    maquina=r.Maquina, archivo=r.Archivo, hoja=r.Hoja, fecha=r.Fecha, metros=r.Avance)
        raro = df[~vacio & ~sondaje_txt.str.match(r"^MR\d{5}-\d{2}$")]
        for r in raro.itertuples():
            agregar('Media', 'SONDAJE_FORMATO', 'Hoja', f"Sondaje '{r.Sondaje}' fuera del formato MR#####-##.", maquina=r.Maquina,
                    sondaje=str(r.Sondaje), archivo=r.Archivo, hoja=r.Hoja, fecha=r.Fecha)
        for r in df[(df['Avance Turno'] < 0) | (df['Avance Turno'] > 60)].itertuples():
            agregar('Alta', 'AVANCE_ATIPICO', 'Hoja', f"Avance {r.Avance:,.2f} m en un turno.", maquina=r.Maquina, sondaje=str(r.Sondaje),
                    archivo=r.Archivo, hoja=r.Hoja, fecha=r.Fecha, valor=r.Avance, metros=r.Avance)
        turno = df['Turno'].astype(str).str.upper().str.replace('Í', 'I').str.strip()
        for r in df[df.assign(T=turno).duplicated(['Maquina', 'Fecha', 'T'], keep=False)].itertuples():
            agregar('Alta', 'HOJA_DUPLICADA', 'Hoja', "Hay otra hoja de la misma máquina, fecha y turno.", maquina=r.Maquina,
                    sondaje=str(r.Sondaje), archivo=r.Archivo, hoja=r.Hoja, fecha=r.Fecha, metros=r.Avance)
        horas = df['Horas Paradas'].fillna(0) + df['Horas Operativas'].fillna(0)
        for r, h in zip(df[horas > 12.5].itertuples(), horas[horas > 12.5]):
            agregar('Media', 'HORAS_MAYOR_12', 'Hoja', f"Cargables + no cargables = {h:,.1f} h en un turno de 12 h.", maquina=r.Maquina,
                    sondaje=str(r.Sondaje), archivo=r.Archivo, hoja=r.Hoja, fecha=r.Fecha, valor=round(h, 2))
        for r, h in zip(df[horas < 11.5].itertuples(), horas[horas < 11.5]):
            agregar('Alta' if h == 0 and (r.Avance or 0) > 0 else 'Media', 'HORAS_MENOR_12', 'Hoja',
                    f"Cargables + no cargables = {h:,.1f} h en un turno de 12 h.", maquina=r.Maquina, sondaje=str(r.Sondaje),
                    archivo=r.Archivo, hoja=r.Hoja, fecha=r.Fecha, valor=round(h, 2))
        for r in df[(df['Avance Turno'] > 0) & (df['Horas Perforacion Normal'].fillna(0) <= 0)].itertuples():
            agregar('Media', 'AVANCE_SIN_HORAS', 'Hoja', f"Avance {r.Avance:,.2f} m con 0 h de perforación normal.", maquina=r.Maquina,
                    sondaje=str(r.Sondaje), archivo=r.Archivo, hoja=r.Hoja, fecha=r.Fecha, metros=r.Avance)
        try:
            dif_brocas = self._diferencias_avance_brocas()
        except Exception:
            dif_brocas = pd.DataFrame()
        for r in dif_brocas.itertuples():
            agregar('Alta' if abs(r.Diferencia) >= 5 else 'Media', 'AVANCE_VS_BROCAS', 'Hoja',
                    f"Avance {r.Avance_Turno:,.2f} m vs brocas {r.Metros_Brocas:,.2f} m (dif {r.Diferencia:+,.2f}). {r.Causa}",
                    maquina=r.Maquina, sondaje=str(r.Sondaje), archivo=r.Archivo, hoja=r.Hoja, fecha=r.Fecha, valor=r.Diferencia, metros=r.Diferencia)

        # --- Almacén (si se cargó): días sin hoja, días con una hoja y diferencias
        validacion = None
        if hasattr(self, 'almacen_perforacion_equipo'):
            try:
                validacion = self._validar_metros_vs_almacen()
            except Exception:
                validacion = None

        def metros_almacen(maq, fechas):
            if validacion is None or validacion.empty:
                return None
            v = validacion[(validacion['Maquina_Reportes'] == maq) & (validacion['Fecha'].isin(list(fechas)))]
            return float(v['Metros_Almacen'].fillna(0).sum()) if not v.empty else 0.0

        for maq, g in df.groupby('Maquina'):
            dias_con = set(g['Fecha'].unique())
            todos = pd.date_range(g['Fecha'].min(), g['Fecha'].max())
            faltan = [d_ for d_ in todos if d_ not in dias_con]
            # bloques de días consecutivos sin hoja
            bloques, actual = [], []
            for d_ in faltan:
                if actual and (d_ - actual[-1]).days == 1:
                    actual.append(d_)
                else:
                    if actual:
                        bloques.append(actual)
                    actual = [d_]
            if actual:
                bloques.append(actual)
            for b_ in [b_ for b_ in bloques if len(b_) >= 2]:
                alm = metros_almacen(maq, b_)
                if alm is None:
                    prio, txt = 'Baja', "Sin Excel de Almacén cargado: confirmar que la máquina estuvo parada."
                elif alm > 0.05:
                    prio, txt = 'Alta', f"Almacén reporta {alm:,.1f} m en esos días: FALTAN reportes."
                else:
                    prio, txt = 'Baja', "Almacén no reporta metros esos días: parada."
                agregar(prio, 'DIAS_SIN_REPORTE', 'Máquina', f"{len(b_)} días sin ninguna hoja ({b_[0]:%d/%m/%Y} a {b_[-1]:%d/%m/%Y}). {txt}",
                        maquina=maq, fecha=b_[0], valor=len(b_), metros=alm)
            por_dia = g.groupby('Fecha').size()
            for f in por_dia[por_dia < 2].index:
                alm = metros_almacen(maq, [f])
                rep = float(g[g['Fecha'] == f]['Avance Turno'].fillna(0).sum())
                dif = None if alm is None else round(alm - rep, 2)
                prio = 'Alta' if dif is not None and abs(dif) > 0.05 else 'Baja'
                agregar(prio, 'DIA_UNA_HOJA', 'Máquina', "Una sola hoja ese día" + (
                    f"; Almacén {alm:,.2f} m vs reportes {rep:,.2f} m: " + ("FALTA un turno." if prio == 'Alta' else "coincide.") if alm is not None else "."),
                        maquina=maq, fecha=f, metros=dif)
        if validacion is not None and not validacion.empty:
            for r in validacion[validacion['Estado'] == 'DIFERENCIA'].itertuples():
                agregar('Alta' if abs(r.Diferencia) >= 10 else 'Media', 'ALMACEN_DIFERENCIA', 'Máquina',
                        f"Reportes {r.Metros_Reportes:,.2f} m vs Almacén {r.Metros_Almacen:,.2f} m (dif {r.Diferencia:+,.2f}).",
                        maquina=r.Maquina_Reportes, fecha=r.Fecha, valor=round(r.Diferencia, 2), metros=round(r.Diferencia, 2))

        # --- con Control de Proceso
        if conciliacion is not None and hasattr(self, 'BD_Union_total'):
            detalle_c, sin_control, _ = conciliacion
            for r in detalle_c[detalle_c['Validacion'] == 'REVISAR'].itertuples():
                if r.Estado.lower() == 'ejecutado' and r.Metros_Reportes == 0 and r.Metros_Sin_Reporte == 0:
                    agregar('Alta', 'EJECUTADO_SIN_METROS', 'Sondaje', r.Comentario, plataforma=r.Plataforma, sondaje=r.Sondaje, valor=0)
                if pd.notna(r.Dif_Reportes_vs_Control) and abs(r.Dif_Reportes_vs_Control) > 0.1:
                    agregar('Alta' if abs(r.Dif_Reportes_vs_Control) >= 10 else 'Media', 'CONTROL_VS_REPORTES', 'Sondaje', r.Comentario,
                            plataforma=r.Plataforma, sondaje=r.Sondaje, valor=r.Dif_Reportes_vs_Control, metros=r.Dif_Reportes_vs_Control)
            for r in sin_control.itertuples():
                agregar('Media', 'SONDAJE_NO_EN_CONTROL', 'Sondaje', r.Comentario, maquina=r.Maquinas_Reportes, sondaje=r.Sondaje,
                        valor=r.Hojas_Reportes, metros=r.Metros_Reportes)
            bd = self.BD_Union_total.dropna(subset=['Plataforma'])
            avance = df[df['Avance Turno'] > 0].groupby(sondaje_txt).agg(ini=('Fecha', 'min'), fin=('Fecha', 'max'))
            total_sond = df.groupby(sondaje_txt)['Avance Turno'].sum()
            cp = self._leer_control_proceso_metros()
            for _, r in bd.iterrows():
                sond = str(r['Sondaje']).strip() if pd.notna(r['Sondaje']) else ""
                est = str(r['Estado']).strip().lower()
                i, f = pd.to_datetime(r.get('INICIO.1'), errors='coerce'), pd.to_datetime(r.get('FIN.1'), errors='coerce')
                if est == 'ejecutado' and pd.isna(f):
                    agregar('Media', 'EJECUTADO_SIN_FIN', 'Sondaje', "Estado Ejecutado y la fecha FIN (columna Z) está vacía.",
                            plataforma=r['Plataforma'], sondaje=sond)
                if sond in avance.index:
                    problemas = []
                    if pd.notna(i) and abs((i - avance.loc[sond, 'ini']).days) > 3:
                        problemas.append(f"INICIO {i:%d/%m/%Y} vs primer avance {avance.loc[sond, 'ini']:%d/%m/%Y} ({(i - avance.loc[sond, 'ini']).days:+d} d)")
                    if pd.notna(f) and abs((f - avance.loc[sond, 'fin']).days) > 3:
                        problemas.append(f"FIN {f:%d/%m/%Y} vs último avance {avance.loc[sond, 'fin']:%d/%m/%Y} ({(f - avance.loc[sond, 'fin']).days:+d} d)")
                    if problemas:
                        agregar('Media', 'FECHAS_CONTROL', 'Sondaje', "; ".join(problemas), plataforma=r['Plataforma'], sondaje=sond)
                    largo = float(r['LENGTH']) if pd.notna(r['LENGTH']) else np.nan
                    ej = pd.to_numeric(cp['PROF. EJECUTADA'].get(str(r['Identificador']).strip()), errors='coerce') if len(cp) else np.nan
                    if pd.notna(largo) and total_sond.get(sond, 0) > largo + 0.5 and pd.notna(ej) and ej <= largo + 0.5:
                        agregar('Media', 'SOBRE_LENGTH', 'Sondaje', f"Reportes {total_sond[sond]:,.2f} m, LENGTH {largo:,.1f} m y PROF. EJECUTADA {ej:,.1f} m: "
                                f"{total_sond[sond] - largo:,.2f} m por encima del planeado.", plataforma=r['Plataforma'], sondaje=sond,
                                valor=round(total_sond[sond] - largo, 2), metros=round(total_sond[sond] - largo, 2))
                if est == 'perforando' and sond:
                    ult = df[sondaje_txt == sond]['Fecha'].max() if (sondaje_txt == sond).any() else pd.NaT
                    if pd.isna(ult) or (corte - ult).days > 5:
                        agregar('Media', 'PERFORANDO_SIN_REPORTES', 'Sondaje',
                                "Sin hojas en los reportes cargados." if pd.isna(ult) else f"Última hoja {ult:%d/%m/%Y} ({(corte - ult).days} días antes del corte).",
                                plataforma=r['Plataforma'], sondaje=sond)

        columnas = ['Prioridad', 'Tipo', 'Nivel', 'Maquina', 'Plataforma', 'Sondaje', 'Archivo', 'Hoja', 'Fecha', 'Valor', 'Metros',
                    'Detalle', 'Que_Revisar']
        todas = pd.DataFrame(obs, columns=['_ref', '_archivo'] + columnas)
        orden = {'Alta': 0, 'Media': 1, 'Baja': 2}
        todas['_o'] = todas['Prioridad'].map(orden)
        todas = todas.sort_values(['_o', 'Tipo', 'Maquina', 'Fecha'], na_position='last').drop(columns='_o').reset_index(drop=True)
        # Ya pagadas (fecha de referencia <= FECHA_CIERRE_PAGOS): no se pueden corregir, solo se dejan registradas.
        pagada = pd.Series([d is not None and not pd.isna(d) and d <= FECHA_CIERRE_PAGOS for d in todas['_ref']],
                           index=todas.index, dtype=bool)
        archivadas = todas.loc[pagada].drop(columns=['_ref', '_archivo']).reset_index(drop=True)
        detalle = todas.loc[~pagada].drop(columns=['_ref', '_archivo']).reset_index(drop=True)
        # Caché para la interfaz (lista de observaciones y comparación al hacer clic: ver obs_listar / obs_comparacion)
        self._obs_cache = {'todas': todas.assign(Pagada=pagada.values).reset_index(drop=True), 'df': df, 'corte': corte,
                           'conciliacion': conciliacion, 'validacion': validacion}
        filas = []
        for tipo, g in detalle.groupby('Tipo'):
            filas.append({'Prioridad': min(g['Prioridad'], key=lambda p: orden[p]), 'Tipo': tipo, 'Cantidad': len(g),
                          'Alta': int((g['Prioridad'] == 'Alta').sum()), 'Media': int((g['Prioridad'] == 'Media').sum()),
                          'Baja': int((g['Prioridad'] == 'Baja').sum()),
                          'Metros_Afectados': round(float(g['Metros'].fillna(0).sum()), 2),
                          'Que_Detecta': TIPOS_OBSERVACION[tipo][0], 'Como_Corregirlo': TIPOS_OBSERVACION[tipo][1]})
        resumen = pd.DataFrame(filas, columns=['Prioridad', 'Tipo', 'Cantidad', 'Alta', 'Media', 'Baja', 'Metros_Afectados', 'Que_Detecta', 'Como_Corregirlo'])
        if not resumen.empty:
            resumen['_o'] = resumen['Prioridad'].map(orden)
            resumen = resumen.sort_values(['_o', 'Cantidad'], ascending=[True, False]).drop(columns='_o').reset_index(drop=True)
        return resumen, detalle, archivadas

    # ------------------------------------------------------------------------------------------------------------------
    # Interfaz web: observaciones, comparaciones y panel visual (los usa Api; devuelven solo datos simples -> JSON)
    # ------------------------------------------------------------------------------------------------------------------
    COLORES_SERIES = ["#2f6fb0", "#e0803a", "#3a9a5b", "#b5483f", "#7e5bb0", "#4aa3b5", "#a08a2c", "#777777"]

    @staticmethod
    def _n(v, nd=2):
        """Número redondeado o None (NaN/vacío)."""
        try:
            if v is None or (not isinstance(v, str) and pd.isna(v)):
                return None
            return round(float(v), nd)
        except (TypeError, ValueError):
            return v

    @staticmethod
    def _f(v):
        """Fecha como dd/mm/aaaa ('' si no hay)."""
        try:
            if v is None or pd.isna(v):
                return ""
            return pd.Timestamp(v).strftime("%d/%m/%Y")
        except Exception:
            return str(v)

    @staticmethod
    def _bloque_kv(titulo, pares, nota=None):
        return {'tipo': 'kv', 'titulo': titulo, 'filas': [[k, v] for k, v in pares], 'nota': nota}

    @staticmethod
    def _bloque_tabla(titulo, columnas, filas, resaltar=None, nota=None):
        return {'tipo': 'tabla', 'titulo': titulo, 'columnas': columnas, 'filas': filas, 'resaltar': list(resaltar or []), 'nota': nota}

    @staticmethod
    def _bloque_comparar(titulo, filas, col_a="Reporte", col_b="Referencia", nota=None):
        """filas: (concepto, a, b[, tolerancia]) -> se agrega la diferencia y si coincide ('ok') o no ('dif')."""
        salida = []
        for fila in filas:
            concepto, a, b = fila[0], fila[1], fila[2]
            tol = fila[3] if len(fila) > 3 else 0.05
            dif, estado = None, 'info'
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and a is not None and b is not None:
                dif = round(a - b, 2)
                estado = 'ok' if abs(dif) <= tol else 'dif'
            elif isinstance(a, str) and isinstance(b, str) and a and b:
                estado = 'ok' if a == b else 'dif'
            salida.append([concepto, a, b, dif, estado])
        return {'tipo': 'comparar', 'titulo': titulo, 'col_a': col_a, 'col_b': col_b, 'filas': salida, 'nota': nota}

    def _bloque_grafico(self, titulo, tipo_grafico, etiquetas, series, refs=None, unidad="m", nota=None):
        """tipo_grafico: 'barras' (agrupadas), 'apiladas', 'lineas' o 'barras_h'. El dibujo lo hace la página (SVG)."""
        for i, s_ in enumerate(series):
            s_.setdefault('color', self.COLORES_SERIES[i % len(self.COLORES_SERIES)])
        return {'tipo': 'grafico', 'titulo': titulo, 'kind': tipo_grafico, 'etiquetas': etiquetas, 'series': series,
                'refs': list(refs or []), 'unidad': unidad, 'nota': nota}

    @staticmethod
    def _orden_turno(t):
        return 0 if str(t).upper().replace('Í', 'I').strip().startswith('DIA') else 1

    def _obs_df(self):
        """Reportes ordenados por máquina/fecha/turno (los de la última carga de observaciones)."""
        c = getattr(self, '_obs_cache', None)
        if not c:
            return None
        d = c['df'].copy()
        d['_t'] = d['Turno'].map(self._orden_turno)
        return d.sort_values(['Maquina', 'Fecha', '_t']).reset_index(drop=True)

    def obs_conteo(self):
        c = getattr(self, '_obs_cache', None)
        if not c or c['todas'].empty:
            return {'total': 0, 'alta': 0, 'media': 0, 'baja': 0, 'pagadas': 0}
        t = c['todas']
        v = t[~t['Pagada']]
        return {'total': int(len(v)), 'alta': int((v['Prioridad'] == 'Alta').sum()), 'media': int((v['Prioridad'] == 'Media').sum()),
                'baja': int((v['Prioridad'] == 'Baja').sum()), 'pagadas': int(t['Pagada'].sum())}

    def obs_listar(self):
        """Todas las observaciones (vigentes y ya pagadas) para la tabla de la página; `id` abre su comparación."""
        c = getattr(self, '_obs_cache', None)
        if not c:
            return {'conteo': self.obs_conteo(), 'filas': [], 'tipos': {}, 'corte': ''}
        t = c['todas']
        filas = []
        for i, r in enumerate(t.itertuples(index=False)):
            filas.append({'id': i, 'prioridad': r.Prioridad, 'tipo': r.Tipo, 'nivel': r.Nivel, 'maquina': r.Maquina or "",
                          'plataforma': r.Plataforma or "", 'sondaje': r.Sondaje or "", 'hoja': str(r.Hoja or "").strip(),
                          'fecha': self._f(r.Fecha), 'metros': self._n(r.Metros), 'detalle': r.Detalle, 'pagada': bool(r.Pagada)})
        tipos = {k: {'detecta': v[0], 'corregir': v[1]} for k, v in TIPOS_OBSERVACION.items()}
        return {'conteo': self.obs_conteo(), 'filas': filas, 'tipos': tipos, 'corte': self._f(c['corte']),
                'cierre_pagos': self._f(FECHA_CIERRE_PAGOS)}

    # ---- comparaciones ------------------------------------------------------------------------------------------------
    def obs_comparacion(self, i):
        c = getattr(self, '_obs_cache', None)
        if not c:
            return {'error': "Cargue los reportes para generar observaciones."}
        r = c['todas'].iloc[i]
        tipo = r['Tipo']
        d = self._obs_df()
        salida = {'id': int(i), 'tipo': tipo, 'prioridad': r['Prioridad'], 'nivel': r['Nivel'], 'maquina': r['Maquina'] or "",
                  'sondaje': r['Sondaje'] or "", 'plataforma': r['Plataforma'] or "", 'fecha': self._f(r['Fecha']),
                  'detalle': r['Detalle'], 'que_detecta': TIPOS_OBSERVACION[tipo][0], 'que_revisar': r['Que_Revisar'],
                  'pagada': bool(r['Pagada']), 'bloques': [], 'acciones': []}
        hoja_tipos = ('HORAS_MAYOR_12', 'HORAS_MENOR_12', 'AVANCE_SIN_HORAS', 'AVANCE_VS_BROCAS', 'HOJA_DUPLICADA',
                      'SONDAJE_VACIO', 'SONDAJE_FORMATO', 'AVANCE_ATIPICO')
        almacen_tipos = ('DIAS_SIN_REPORTE', 'DIA_UNA_HOJA', 'ALMACEN_DIFERENCIA')
        sondaje_tipos = ('CONTROL_VS_REPORTES', 'EJECUTADO_SIN_METROS', 'EJECUTADO_SIN_FIN', 'FECHAS_CONTROL', 'SOBRE_LENGTH',
                         'SONDAJE_NO_EN_CONTROL', 'PERFORANDO_SIN_REPORTES')
        if tipo in hoja_tipos:
            fila = d[(d['Archivo'] == r['_archivo']) & (d['Hoja'] == r['Hoja'])]
            if fila.empty:
                salida['bloques'].append(self._bloque_kv("Hoja", [("Aviso", "No se encontró la hoja en los reportes cargados.")]))
            else:
                salida['bloques'] += self._comparacion_hoja(tipo, fila.iloc[0], d, c)
            salida['acciones'] = [{'texto': 'Paradas / Eficiencia', 'boton': 'Paradas'}] if tipo.startswith('HORAS') else \
                                 [{'texto': 'Avance metros x Día', 'boton': 'Dashboard'}]
        elif tipo in almacen_tipos:
            salida['bloques'] += self._comparacion_almacen(tipo, r, d, c)
            salida['acciones'] = [{'texto': 'Avance Almacén', 'boton': 'PlotAlmacenBtn'}]
        elif tipo == 'CORTE_DESIGUAL':
            salida['bloques'] += self._comparacion_corte(r, d, c)
            salida['acciones'] = [{'texto': 'Curva S', 'boton': 'CurvaS'}]
        elif tipo in sondaje_tipos:
            salida['bloques'] += self._comparacion_sondaje(tipo, r, d, c)
            salida['acciones'] = [{'texto': 'Vista en Planta', 'boton': 'Plano'}]
        return salida

    def _kv_hoja(self, f):
        return self._bloque_kv("Hoja de reporte", [
            ("Archivo", str(f['Archivo'])), ("Hoja", str(f['Hoja']).strip()), ("Máquina", f['Maquina']), ("Fecha", self._f(f['Fecha'])),
            ("Sondaje (G4)", "" if pd.isna(f['Sondaje']) else str(f['Sondaje'])),
            ("Plataforma (A10)", "" if pd.isna(f.get('Plataforma Hoja')) else str(f.get('Plataforma Hoja')).strip()),
            ("Profundidad programada (G10)", self._n(f['Profundidad Programada'])), ("Avance del turno (G9)", self._n(f['Avance Turno'])),
            ("Horas perforación normal (U14)", self._n(f['Horas Perforacion Normal'], 1)),
            ("Comentario del turno (O4)", "" if pd.isna(f['Comentario']) else str(f['Comentario']))])

    def _tabla_vecinas(self, d, f, n=3):
        g = d[d['Maquina'] == f['Maquina']].reset_index(drop=True)
        pos = g.index[(g['Archivo'] == f['Archivo']) & (g['Hoja'] == f['Hoja'])]
        if len(pos) == 0:
            return None
        p = int(pos[0])
        ventana = g.iloc[max(0, p - n):p + n + 1]
        columnas, filas = self._tabla_hojas_simple(ventana)
        return self._bloque_tabla(f"Hojas vecinas de {f['Maquina']} (±{n} turnos)", columnas, filas, resaltar=[p - max(0, p - n)])

    def _tabla_hojas_simple(self, g):
        columnas = ['Fecha', 'Hoja', 'Sondaje', 'Plataforma (A10)', 'Prof. prog. (m)', 'Avance (m)', 'H. perf. normal', 'H. cargables', 'H. no cargables']
        filas = []
        for _, x in g.iterrows():
            filas.append([self._f(x['Fecha']), str(x['Hoja']).strip(), "" if pd.isna(x['Sondaje']) else str(x['Sondaje']),
                          "" if pd.isna(x.get('Plataforma Hoja')) else str(x.get('Plataforma Hoja')).strip(),
                          self._n(x['Profundidad Programada']), self._n(x['Avance Turno']), self._n(x['Horas Perforacion Normal'], 1),
                          self._n(x['Horas Paradas'], 1), self._n(x['Horas Operativas'], 1)])
        return columnas, filas

    def _comparacion_hoja(self, tipo, f, d, c):
        bloques = [self._kv_hoja(f)]
        if tipo in ('HORAS_MAYOR_12', 'HORAS_MENOR_12', 'AVANCE_SIN_HORAS'):
            q = float(f['Horas Paradas']) if pd.notna(f['Horas Paradas']) else 0.0
            u = float(f['Horas Operativas']) if pd.notna(f['Horas Operativas']) else 0.0
            pn = float(f['Horas Perforacion Normal']) if pd.notna(f['Horas Perforacion Normal']) else 0.0
            det_no = f['Detalle_No_Cargables'] if isinstance(f['Detalle_No_Cargables'], dict) else {}
            det_si = f['Detalle_Cargables'] if isinstance(f['Detalle_Cargables'], dict) else {}
            suma_det_no = round(sum(v for v in det_no.values() if pd.notna(v)), 2)
            suma_det_si = round(sum(v for v in det_si.values() if pd.notna(v)), 2)
            u38 = self._n(f.get('Horas U38 Original'))
            filas = [("Horas del turno: cargables + no cargables", round(q + u, 2), 12.0, 0.6),
                     ("Total horas cargables (Q) vs suma de su detalle", round(q, 2), suma_det_si),
                     ("Total horas no cargables vs suma de su detalle (U14 + filas)", round(u, 2), round(suma_det_no, 2))]
            if tipo == 'AVANCE_SIN_HORAS':
                filas = [("Avance del turno (G9) vs horas de perforación normal (U14)", self._n(f['Avance Turno']), self._n(pn, 1), 0)] + filas
            bloques.append(self._bloque_comparar("Horas del turno vs 12 h", filas, col_a="En la hoja", col_b="Esperado",
                nota=f"TOTAL HORAS (U38) escrito en la hoja: {u38}. " + ("Esta hoja usa la plantilla nueva (U38 ya incluye las cargables)." if bool(f.get('U38 Incluye Cargables')) else "")))
            etiquetas = [k for k, v in det_si.items() if pd.notna(v) and v > 0] + [k for k, v in det_no.items() if pd.notna(v) and v > 0]
            valores = [det_si[k] for k in det_si if pd.notna(det_si[k]) and det_si[k] > 0] + [det_no[k] for k in det_no if pd.notna(det_no[k]) and det_no[k] > 0]
            if etiquetas:
                bloques.append(self._bloque_grafico("Horas por categoría de la hoja", 'barras_h', etiquetas,
                    [{'nombre': 'Horas', 'valores': [round(v, 2) for v in valores]}], refs=[], unidad="h",
                    nota=f"Suma = {round(sum(valores), 2)} h (turno de 12 h)."))
        if tipo == 'AVANCE_VS_BROCAS':
            brocas = f['Detalle_Brocas'] if isinstance(f['Detalle_Brocas'], list) else []
            tricos = f['Detalle_Tricono'] if isinstance(f['Detalle_Tricono'], list) else []
            filas_b, total_b = [], 0.0
            for b in brocas:
                m = sum(self._distribuir_en_buckets(b['desde'], b['hasta']).values())
                total_b += m
                filas_b.append(["Broca", b['diametro'], self._n(b['desde']), self._n(b['hasta']), self._n(m)])
            for t_ in tricos:
                m = t_['total'] if pd.notna(t_['total']) else ((t_['hasta'] - t_['desde']) if pd.notna(t_['desde']) and pd.notna(t_['hasta']) else 0)
                total_b += m or 0
                filas_b.append(["Tricono", t_['diametro'], self._n(t_['desde']), self._n(t_['hasta']), self._n(m)])
            av = self._n(f['Avance Turno']) or 0.0
            try:
                dif = self._diferencias_avance_brocas()
                causa = dif[(dif['Archivo'] == f['Archivo']) & (dif['Hoja'] == f['Hoja'])]['Causa']
                causa = causa.iloc[0] if len(causa) else None
            except Exception:
                causa = None
            bloques.append(self._bloque_comparar("Avance del turno vs tabla BROCAS/TRICONO", [
                ("Metros", av, round(total_b, 2), TOLERANCIA_AVANCE_BROCAS_M)], col_a="Avance (G9)", col_b="Tabla de brocas", nota=causa))
            bloques.append(self._bloque_grafico("Avance vs brocas", 'barras', ["Metros del turno"],
                [{'nombre': "Avance G9", 'valores': [av]}, {'nombre': "Tabla de brocas", 'valores': [round(total_b, 2)]}], unidad="m"))
            if filas_b:
                bloques.append(self._bloque_tabla("Tabla BROCAS / TRICONO de la hoja", ["Tipo", "Diámetro", "Desde (m)", "Hasta (m)", "Metros"], filas_b))
        if tipo == 'HOJA_DUPLICADA':
            turno = self._orden_turno(f['Turno'])
            g = d[(d['Maquina'] == f['Maquina']) & (d['Fecha'] == f['Fecha']) & (d['_t'] == turno)]
            columnas, filas = self._tabla_hojas_simple(g)
            bloques.append(self._bloque_tabla("Hojas de la misma máquina, fecha y turno", ['Archivo'] + columnas,
                                              [[str(a)] + fila for a, fila in zip(g['Archivo'], filas)]))
            if len(g) == 2:
                a, b = g.iloc[0], g.iloc[1]
                bloques.append(self._bloque_comparar("Comparación entre las dos hojas", [
                    ("Avance (m)", self._n(a['Avance Turno']), self._n(b['Avance Turno'])),
                    ("Horas cargables", self._n(a['Horas Paradas'], 1), self._n(b['Horas Paradas'], 1)),
                    ("Horas no cargables", self._n(a['Horas Operativas'], 1), self._n(b['Horas Operativas'], 1)),
                    ("Sondaje", str(a['Sondaje']), str(b['Sondaje']))], col_a=str(a['Hoja']).strip() + " (1)", col_b=str(b['Hoja']).strip() + " (2)"))
        vecinas = self._tabla_vecinas(d, f)
        if vecinas:
            bloques.append(vecinas)
        return bloques

    def _comparacion_almacen(self, tipo, r, d, c):
        maq = r['Maquina']
        ini = pd.Timestamp(r['Fecha'])
        dias = int(r['Valor']) if tipo == 'DIAS_SIN_REPORTE' and pd.notna(r['Valor']) else 1
        fin = ini + pd.Timedelta(days=dias - 1)
        v0, v1 = ini - pd.Timedelta(days=3), fin + pd.Timedelta(days=3)
        g = d[(d['Maquina'] == maq) & (d['Fecha'] >= v0) & (d['Fecha'] <= v1)]
        rep = g.groupby('Fecha')['Avance Turno'].sum()
        nh = g.groupby('Fecha').size()
        val = c.get('validacion')
        almacen = None
        if val is not None and not val.empty:
            vv = val[(val['Maquina_Reportes'] == maq) & (val['Fecha'] >= v0) & (val['Fecha'] <= v1)]
            almacen = vv.set_index('Fecha')['Metros_Almacen']
        dias_rango = pd.date_range(v0, v1)
        filas, resaltar, rep_serie, alm_serie = [], [], [], []
        for k, dia in enumerate(dias_rango):
            mr = float(rep.get(dia, 0.0))
            ma = None if almacen is None else float(almacen.get(dia, 0.0))
            filas.append([self._f(dia), int(nh.get(dia, 0)), round(mr, 2), None if ma is None else round(ma, 2),
                          None if ma is None else round(ma - mr, 2)])
            if ini <= dia <= fin:
                resaltar.append(k)
            rep_serie.append(round(mr, 2))
            alm_serie.append(0.0 if ma is None else round(ma, 2))
        bloques = []
        tot_r = round(sum(rep_serie[k] for k in resaltar), 2)
        tot_a = None if almacen is None else round(sum(alm_serie[k] for k in resaltar), 2)
        bloques.append(self._bloque_comparar(f"{maq}: {self._f(ini)}" + (f" a {self._f(fin)}" if dias > 1 else ""), [
            ("Metros del período observado", tot_r, tot_a if tot_a is not None else "Sin Excel de Almacén cargado"),
            ("Hojas de reporte en el período", int(sum(filas[k][1] for k in resaltar)), dias * 2, 0)],
            col_a="Reportes de turno", col_b="Almacén / esperado"))
        series = [{'nombre': "Reportes", 'valores': rep_serie}]
        if almacen is not None:
            series.append({'nombre': "Almacén", 'valores': alm_serie})
        bloques.append(self._bloque_grafico(f"Metros por día — {maq}", 'barras', [self._f(x)[:5] for x in dias_rango], series, unidad="m",
                                            nota="Los días observados están resaltados en la tabla."))
        bloques.append(self._bloque_tabla("Detalle por día (±3 días)", ["Fecha", "Hojas", "Metros reportes", "Metros Almacén", "Diferencia"], filas, resaltar=resaltar))
        hojas_dia = g[(g['Fecha'] >= ini) & (g['Fecha'] <= fin)]
        if len(hojas_dia):
            columnas, fh = self._tabla_hojas_simple(hojas_dia.head(30))
            bloques.append(self._bloque_tabla("Hojas del período", columnas, fh))
        return bloques

    def _comparacion_corte(self, r, d, c):
        corte = pd.Timestamp(c['corte'])
        ult = d.groupby('Maquina')['Fecha'].max().sort_values()
        filas, resaltar = [], []
        for k, (maq, f_) in enumerate(ult.items()):
            retirada = re.sub(r"[^A-Z0-9]", "", str(maq).upper()) in MAQUINAS_RETIRADAS_SIN_CORTE
            filas.append([maq, self._f(f_), int((corte - f_).days), "Salió de perforación (no se compara con el corte)" if retirada else
                          ("Al día" if (corte - f_).days <= 3 else "Desfasada")])
            if maq == r['Maquina']:
                resaltar.append(k)
        bloques = [self._bloque_comparar("Último reporte vs fecha de corte", [
            ("Fecha (días desde el 01/01/2026)", int((pd.Timestamp(r['Fecha']) - pd.Timestamp('2026-01-01')).days), int((corte - pd.Timestamp('2026-01-01')).days), 0)],
            col_a=f"Último reporte {r['Maquina']}", col_b=f"Corte {self._f(corte)}",
            nota=f"{r['Detalle']}")]
        bloques.append(self._bloque_grafico("Días de desfase por máquina", 'barras_h', [x[0] for x in filas],
            [{'nombre': "Días de desfase", 'valores': [x[2] for x in filas]}], unidad="d"))
        bloques.append(self._bloque_tabla("Último reporte por máquina", ["Máquina", "Último reporte", "Días de desfase", "Situación"], filas, resaltar=resaltar))
        g = d[d['Maquina'] == r['Maquina']].tail(6)
        columnas, fh = self._tabla_hojas_simple(g)
        bloques.append(self._bloque_tabla(f"Últimas hojas de {r['Maquina']}", columnas, fh))
        return bloques

    def _comparacion_sondaje(self, tipo, r, d, c):
        sond = str(r['Sondaje'] or "").strip()
        bloques = []
        conc = c.get('conciliacion')
        ctrl = None
        if conc is not None and sond:
            det = conc[0]
            m = det[det['Sondaje'].astype(str).str.strip() == sond]
            ctrl = m.iloc[0] if len(m) else None
        g = d[d['Sondaje'].astype(str).str.strip() == sond] if sond else d.iloc[0:0]
        rep_total = round(float(g['Avance Turno'].fillna(0).sum()), 2) if len(g) else 0.0
        avance = g[g['Avance Turno'] > 0]
        if ctrl is not None:
            largo = self._n(ctrl['LENGTH_Programado'])
            ej = self._n(ctrl['PROF_EJECUTADA_Control'])
            filas = [("Metros perforados", rep_total, ej, 0.1),
                     ("Metros vs largo planeado (LENGTH)", rep_total, largo, 0.5)]
            bd = getattr(self, 'BD_Union_total', None)
            if bd is not None:
                b = bd[bd['Sondaje'].astype(str).str.strip() == sond]
                if len(b):
                    i_, f_ = pd.to_datetime(b.iloc[0].get('INICIO.1'), errors='coerce'), pd.to_datetime(b.iloc[0].get('FIN.1'), errors='coerce')
                    pa = avance['Fecha'].min() if len(avance) else pd.NaT
                    ua = avance['Fecha'].max() if len(avance) else pd.NaT
                    filas.append(("Inicio: primer avance (reportes) vs INICIO (Control)", self._f(pa), self._f(i_)))
                    filas.append(("Fin: último avance (reportes) vs FIN (Control)", self._f(ua), self._f(f_)))
            bloques.append(self._bloque_comparar(f"{sond} ({ctrl['Plataforma']}) — Reportes vs Control de Proceso", filas,
                           col_a="Reportes de turno", col_b="Control de Proceso", nota=f"Estado en Control: {ctrl['Estado']}. {ctrl['Comentario']}"))
            if len(g):
                acum = g.groupby('Fecha')['Avance Turno'].sum().fillna(0).cumsum()
                refs = [{'valor': largo, 'texto': f"LENGTH {largo} m"}] if largo else []
                if ej is not None:
                    refs.append({'valor': ej, 'texto': f"PROF. EJECUTADA {ej} m"})
                bloques.append(self._bloque_grafico(f"Metros acumulados de {sond} según reportes", 'lineas',
                    [self._f(x)[:5] for x in acum.index], [{'nombre': "Reportes (acumulado)", 'valores': [round(float(v), 2) for v in acum.values]}], refs=refs, unidad="m"))
        else:
            bloques.append(self._bloque_kv(sond or "Sondaje", [("Control de Proceso", "El sondaje no figura en el Control de Proceso cargado (o aún no se cargó)."),
                                                         ("Metros en reportes", rep_total), ("Hojas en reportes", int(len(g)))]))
        if len(g):
            pm = g.groupby('Maquina').agg(h=('Hoja', 'count'), m=('Avance Turno', 'sum'), pi=('Fecha', 'min'), pf=('Fecha', 'max'),
                                          pp=('Profundidad Programada', lambda s_: ", ".join(sorted({str(round(float(x), 1)) for x in s_.dropna()}))))
            bloques.append(self._bloque_tabla("Metros por máquina", ["Máquina", "Hojas", "Metros", "Primera hoja", "Última hoja", "Prof. programada en la hoja (m)"],
                [[k, int(v.h), self._n(v.m), self._f(v.pi), self._f(v.pf), v.pp] for k, v in pm.iterrows()]))
            largo = self._n(ctrl['LENGTH_Programado']) if ctrl is not None else None
            gg = g.sort_values(['Fecha', '_t']).tail(40)
            columnas, filas_h = self._tabla_hojas_simple(gg)
            res = [k for k, (_, x) in enumerate(gg.iterrows()) if largo and pd.notna(x['Profundidad Programada']) and abs(float(x['Profundidad Programada']) - largo) > 0.6]
            bloques.append(self._bloque_tabla("Hojas del sondaje (últimas 40)", columnas, filas_h, resaltar=res,
                nota="Resaltadas: la profundidad programada de la hoja no coincide con el LENGTH del Control (posible sondaje mal rotulado)." if res else None))
        return bloques

    # ---- panel visual / revisión de reportes -------------------------------------------------------------------------------
    # ------------------------------------------------------------------------------------------------------------------
    # Interfaz web: datos de los gráficos modernos (vista "Gráficos") y estilo de los gráficos del Word
    # ------------------------------------------------------------------------------------------------------------------
    def grafico_datos(self, nombre):
        """Series listas para dibujar en la página. Si falta algún archivo devuelve {'faltante': 'mensaje'}."""
        constructores = {'curva_s': self._graf_curva_s, 'avance': self._graf_avance, 'eficiencia': self._graf_eficiencia,
                         'planta': self._graf_planta, 'almacen': self._graf_almacen,
                         'desviacion': self._graf_desviacion, 'labores': self._graf_labores}
        if nombre not in constructores:
            return {'error': f"Gráfico desconocido: {nombre}"}
        if nombre not in ('desviacion', 'labores') and (not hasattr(self, 'df') or self.df is None or self.df.empty):
            return {'faltante': "Cargue la carpeta de reportes para ver este gráfico."}
        return constructores[nombre]()

    def _graf_curva_s(self):
        c = getattr(self, 'curva_s', None)
        if c is None or len(c) == 0:
            return {'faltante': "Cargue el Plan de Perforación (m) para ver la Curva S."}
        c = c.sort_values('Fecha').reset_index(drop=True)
        con_real = c.dropna(subset=['Real_Acumulado']) if 'Real_Acumulado' in c.columns else c.iloc[0:0]
        res = {'fechas': [self._f(x) for x in c['Fecha']], 'plan': [self._n(x, 1) for x in c['Plan_Acumulado']],
               'real': [self._n(x, 1) for x in c['Real_Acumulado']] if 'Real_Acumulado' in c.columns else [],
               'diario': [self._n(x, 1) for x in c['Avance_Real_Diario']] if 'Avance_Real_Diario' in c.columns else [],
               'meta_total': META_TOTAL_PROYECTO}
        if len(con_real):
            f = con_real.iloc[-1]
            real, plan = float(f['Real_Acumulado']), float(f['Plan_Acumulado']) if pd.notna(f['Plan_Acumulado']) else None
            res.update({'corte': self._f(f['Fecha']), 'real_corte': round(real, 1), 'plan_corte': None if plan is None else round(plan, 1),
                        'cumplimiento': None if not plan else round(real / plan * 100, 1),
                        'avance_pct': round(real / META_TOTAL_PROYECTO * 100, 1)})
        return res

    def _graf_avance(self):
        d = self.df.copy()
        d['Fecha'] = pd.to_datetime(d['Fecha']).dt.normalize()
        g = d.groupby(['Fecha', 'Maquina'])['Avance Turno'].sum().unstack(fill_value=0.0)
        g = g.reindex(pd.date_range(g.index.min(), g.index.max()), fill_value=0.0)
        meta = None
        try:
            df_clean, _ = self._build_df_clean()
            meta = df_clean.set_index(pd.to_datetime(df_clean['Fecha']).dt.normalize())['Meta_Diaria_Contrato'].reindex(g.index)
        except Exception:
            meta = None
        nombres_mes = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
        meses = []
        for f in g.index:
            p = self._mes_personalizado(f)
            meses.append(f"{nombres_mes[p.month - 1]} {str(p.year)[2:]}")
        return {'fechas': [self._f(x) for x in g.index], 'maquinas': [str(m) for m in g.columns],
                'valores': {str(m): [round(float(v), 1) for v in g[m].values] for m in g.columns},
                'meta': None if meta is None else [self._n(v, 1) for v in meta.values],
                'meses': meses, 'lista_meses': list(dict.fromkeys(meses))}

    def _graf_eficiencia(self):
        res = {}
        rp = self._build_resumen_paradas()
        semanas = rp.drop_duplicates('Semana_Label').sort_values('Fecha_Inicio')
        etq = list(semanas['Eje_X'])
        maquinas = sorted(rp['Maquina'].dropna().astype(str).unique())

        def pivot(tabla, col):
            salida = {}
            for m in maquinas:
                t = tabla[tabla['Maquina'] == m].set_index('Eje_X')[col]
                salida[m] = [self._n(t.get(e), 1) for e in etq]
            return salida
        res['semanas'] = etq
        res['maquinas'] = maquinas
        res['eficiencia'] = pivot(rp, 'Pct_Eficiencia')
        try:
            rd = self._build_resumen_disponibilidad()
            res['disponibilidad'] = pivot(rd, 'Pct_Disponibilidad')
        except Exception:
            res['disponibilidad'] = None
        d = self.df.copy()
        d['Fecha'] = pd.to_datetime(d['Fecha']).dt.normalize()

        def distribucion(sub):
            salida = []
            for m, g in sub.groupby('Maquina'):
                perf = float(g['Horas Perforacion Normal'].fillna(0).sum())
                cargables = float(g['Horas Paradas'].fillna(0).sum())
                muertas = max(0.0, float(g['Horas Operativas'].fillna(0).sum()) - perf)
                salida.append({'maquina': str(m), 'perforacion': round(perf, 1), 'cargables': round(cargables, 1), 'muertas': round(muertas, 1)})
            return salida
        fin = d['Fecha'].max()
        res['dist_30'] = distribucion(d[d['Fecha'] > fin - pd.Timedelta(days=30)])
        res['dist_total'] = distribucion(d)
        return res

    def _topografia_simplificada(self, max_puntos=45000):
        """Curvas de nivel de la carpeta Topo (DXF) simplificadas para la página: lista de polilíneas [[x, y], ...]."""
        ruta = getattr(self, 'ruta_topo', None)
        if not ruta or not os.path.isdir(ruta):
            return []
        cache = getattr(self, '_topo_cache', None)
        if cache and cache[0] == ruta:
            return cache[1]
        lineas = []
        for archivo in sorted(os.listdir(ruta)):
            if not archivo.lower().endswith('.dxf'):
                continue
            try:
                for g in _leer_geometrias_dxf(os.path.join(ruta, archivo)):
                    lineas.append(g['pts'])
            except Exception:
                traceback.print_exc()
        total = sum(len(p) for p in lineas)
        paso = max(1, int(np.ceil(total / max_puntos)))
        salida = []
        for p in lineas:
            q = p[::paso]
            if len(q) < 2 or (q[-1] != p[-1]).any():
                q = np.vstack([q, p[-1]])
            salida.append(np.round(q, 1).tolist())
        self._topo_cache = (ruta, salida)
        return salida

    def _graf_planta(self):
        if not hasattr(self, 'BD_Union_total'):
            return {'faltante': "Cargue el Control de Proceso para ver la Vista en Planta."}
        dfp = self._build_df_plot_plano()
        puntos = []
        for r in dfp.itertuples():
            largo = r.LENGTH if pd.notna(r.LENGTH) else None
            av = float(r.Avance_Actual) if pd.notna(r.Avance_Actual) else 0.0
            puntos.append({'plataforma': str(r.Plataforma), 'sondaje': "" if pd.isna(r.Sondaje) else str(r.Sondaje),
                           'maquina': "" if pd.isna(r.Maquina) else str(r.Maquina), 'estado': str(r.Estado),
                           'x': float(r.ESTE_PLOT), 'y': float(r.NORTE_PLOT), 'largo': self._n(largo, 1), 'avance': round(av, 1),
                           'faltante': self._n(r.Metro_Faltante, 1), 'pct': None if not largo else round(min(av / largo * 100, 100), 1),
                           'dias': self._n(r.Proyeccion_Dias, 1)})
        return {'puntos': puntos, 'topografia': self._topografia_simplificada(), 'tiene_topo': bool(getattr(self, 'ruta_topo', None))}

    def _graf_almacen(self):
        if not hasattr(self, 'almacen_data') or not self.almacen_data:
            return {'faltante': "Cargue el Archivo de Almacén (GeoCore) para ver el avance."}
        res = {'total': [{'etapa': r.Etapa, 'total': round(float(r.Total), 1), 'unidad': r.Unidad} for r in self._build_almacen_resumen_total().itertuples()]}
        for clave, freq in (('semanal', 'W-TUE'), ('mensual', 'M')):
            tabla = self._build_resumen_almacen(freq=freq)
            if tabla is None or tabla.empty:
                res[clave] = {'etiquetas': [], 'etapas': []}
                continue
            periodos = tabla.drop_duplicates('Periodo').sort_values('Periodo')
            etq = list(periodos['Eje_X'])
            etapas = []
            for nombre_etapa, _, _, unidad in ETAPAS_ALMACEN:
                t = tabla[tabla['Etapa'] == nombre_etapa].set_index('Eje_X')['Valor']
                if t.empty:
                    continue
                etapas.append({'nombre': nombre_etapa, 'unidad': unidad, 'valores': [round(float(t.get(e, 0.0)), 1) for e in etq]})
            res[clave] = {'etiquetas': etq[-26:] if clave == 'semanal' else etq, 'etapas': [{**e_, 'valores': e_['valores'][-26:] if clave == 'semanal' else e_['valores']} for e_ in etapas]}
        return res

    def _graf_desviacion(self):
        """Archivo de medición (CSV): trayectoria entrada/salida, inclinación suavizada con alertas, error 3D por profundidad
        y desvío en planta. Mismos cálculos que PlotDesv (ventana clásica)."""
        if not hasattr(self, 'df_csv') or self.df_csv is None or self.df_csv.empty:
            return {'faltante': "Cargue el Archivo de Medición (.csv de Control Standard Rep) para ver la desviación."}
        df = self.df_csv
        idx_max = df['Profundidad'].idxmax()
        entrada, salida = df.iloc[:idx_max + 1].copy(), df.iloc[idx_max:].copy()
        id_hoyo = str(df['ID del Hoyo'].iloc[0]) if 'ID del Hoyo' in df.columns else "N/A"

        def lista(serie, nd=3):
            return [None if pd.isna(v) else round(float(v), nd) for v in serie]

        def suave(sub):
            limpio = sub.drop_duplicates(subset=['Profundidad']).sort_values('Profundidad')
            x, y = limpio['Profundidad'].values, limpio['Inclinación'].values
            if len(x) < 4:
                return lista(x, 2), lista(y, 3)
            x_new = np.linspace(x.min(), x.max(), 300)
            return lista(x_new, 2), lista(make_interp_spline(x, y, k=3)(x_new), 3)
        alertas = entrada.reset_index(drop=True)
        alertas['d10'] = alertas['Inclinación'].diff().abs()
        alertas['d100'] = alertas['Inclinación'].diff(periods=10).abs()
        a10, a100 = alertas[alertas['d10'] > 1.0], alertas[alertas['d100'] > 1.0]
        xi, yi = suave(entrada)
        xo, yo = suave(salida)
        comp = getattr(self, 'df_comp', None)
        dist = {'x': [], 'y': []}
        if comp is not None and len(comp):
            c = comp.sort_values('Profundidad')
            dist = {'x': lista(c['Profundidad'], 2), 'y': lista(c['Dist'], 3)}
        tr = lambda d_: {'x': lista(d_['Este']), 'y': lista(d_['Norte']), 'z': lista(d_['Elevación'])}
        return {'id': id_hoyo, 'cierre': self._n(getattr(self, 'error_cierre', 0), 3), 'maximo': self._n(getattr(self, 'error_max', 0), 3),
                'prof_max': self._n(df['Profundidad'].max(), 1), 'puntos': int(len(df)),
                'tray': {'entrada': tr(entrada), 'salida': tr(salida)},
                'incl': {'entrada': {'x': xi, 'y': yi}, 'salida': {'x': xo, 'y': yo},
                         'a10': {'x': lista(a10['Profundidad'], 2), 'y': lista(a10['Inclinación'], 3)},
                         'a100': {'x': lista(a100['Profundidad'], 2), 'y': lista(a100['Inclinación'], 3)}},
                'dist': dist}

    # ---- Labores: cruces de cada sondaje con las labores (DXF) ----------------------------------------------------------
    def _labores_segmentos(self):
        """Segmentos (P1, P2) del DXF de labores como arreglos Nx3 (LINE y polilíneas 2D/3D). Se guarda en caché."""
        ruta = getattr(self, 'labdxf', None)
        if not ruta:
            return None
        cache = getattr(self, '_labores_cache', None)
        if cache and cache[0] == ruta:
            return cache[1], cache[2]
        doc = ezdxf.readfile(ruta)
        p1, p2 = [], []
        for e in doc.modelspace().query('LINE POLYLINE LWPOLYLINE'):
            t = e.dxftype()
            try:
                if t == 'LINE':
                    p1.append(tuple(e.dxf.start)[:3])
                    p2.append(tuple(e.dxf.end)[:3])
                elif t == 'LWPOLYLINE':
                    z = float(e.dxf.get('elevation', 0.0) or 0.0)
                    pts = [(q[0], q[1], z) for q in e.get_points('xy')]
                    cerrada = bool(e.closed)
                    for a, b in zip(pts[:-1], pts[1:]):
                        p1.append(a)
                        p2.append(b)
                    if cerrada and len(pts) > 2:
                        p1.append(pts[-1])
                        p2.append(pts[0])
                elif t == 'POLYLINE':
                    pts = [tuple(v.dxf.location)[:3] for v in e.vertices]
                    for a, b in zip(pts[:-1], pts[1:]):
                        p1.append(a)
                        p2.append(b)
            except Exception:
                continue
        P1, P2 = np.array(p1, dtype=float).reshape(-1, 3), np.array(p2, dtype=float).reshape(-1, 3)
        self._labores_cache = (ruta, P1, P2)
        return P1, P2

    @staticmethod
    def _cruces_sondaje(collar, largo, P1, P2, radio=30.0):
        """Cruces del sondaje vertical (collar hacia abajo `largo` m) con los segmentos de labor que quedan dentro del halo
        `radio`: mismo criterio que la ventana clásica (cualquiera de los extremos del segmento sirve), vectorizado."""
        A = np.asarray(collar, dtype=float)
        u = np.array([0.0, 0.0, -float(largo)])
        L = float(np.linalg.norm(u))
        if L == 0 or len(P1) == 0:
            return []
        uh = u / L

        def evaluar(P):
            v = P - A
            proj = v @ uh
            perp = np.linalg.norm(P - (A + np.outer(proj, uh)), axis=1)
            return (proj >= 0) & (proj <= L) & (perp <= radio), proj, perp
        ok1, pr1, pp1 = evaluar(P1)
        ok2, pr2, pp2 = evaluar(P2)
        cruces = []
        for k in np.nonzero(ok1 | ok2)[0]:
            if ok1[k]:
                p, pr, pp = P1[k], pr1[k], pp1[k]
            else:
                p, pr, pp = P2[k], pr2[k], pp2[k]
            cruces.append({'p': p, 'metraje': float(pr), 'dist': float(pp), 'tramo': (P1[k], P2[k])})
        return cruces

    def _filas_sondajes_labores(self):
        base = getattr(self, 'BD_Union_total', None)
        if base is None:
            base = getattr(self, 'BD_Union', None)
        if base is None:
            return None
        base = base.reset_index(drop=True)
        return base[base['Plataforma'].notna() & base['ESTE'].notna() & base['NORTE'].notna() & base['ELEV'].notna() & base['LENGTH'].notna()]

    def _graf_labores(self):
        if not getattr(self, 'labdxf', None):
            return {'faltante': "Cargue el Archivo de Labores (.dxf) para ver los cruces de cada sondaje."}
        filas = self._filas_sondajes_labores()
        if filas is None or filas.empty:
            return {'faltante': "Cargue el Control de Proceso para conocer la ubicación de los sondajes."}
        P1, P2 = self._labores_segmentos()
        lista = []
        for i, r in filas.iterrows():
            cruces = self._cruces_sondaje([r['ESTE'], r['NORTE'], r['ELEV']], r['LENGTH'], P1, P2)
            niveles = {round(c['p'][2] / 5.0) * 5 for c in cruces}
            estado = str(r['Estado']).strip() if 'Estado' in filas.columns and pd.notna(r.get('Estado')) else ""
            lista.append({'i': int(i), 'plataforma': str(r['Plataforma']), 'sondaje': "" if pd.isna(r.get('Sondaje')) else str(r['Sondaje']),
                          'estado': estado, 'largo': self._n(r['LENGTH'], 1), 'n_cruces': len(niveles)})
        return {'sondajes': lista, 'segmentos': int(len(P1)), 'halo': 30.0}

    def labor_detalle(self, i):
        """Cruces de un sondaje con las labores: sección vertical (distancia con signo vs elevación) y tramos para el 3D."""
        filas = self._filas_sondajes_labores()
        r = filas.loc[int(i)]
        collar = np.array([float(r['ESTE']), float(r['NORTE']), float(r['ELEV'])])
        largo = float(r['LENGTH'])
        fin = collar - np.array([0.0, 0.0, largo])
        P1, P2 = self._labores_segmentos()
        cruces = self._cruces_sondaje(collar, largo, P1, P2)
        por_nivel = {}
        for c in cruces:
            nivel = round(c['p'][2] / 5.0) * 5
            if nivel not in por_nivel or c['dist'] < por_nivel[nivel]['dist']:
                por_nivel[nivel] = c
        salida, tramos, vistos = [], [], set()
        for nivel in sorted(por_nivel, reverse=True):
            c = por_nivel[nivel]
            x = c['dist'] if c['p'][0] > collar[0] else -c['dist']
            salida.append({'nivel': float(nivel), 'metraje': round(c['metraje'], 1), 'dist': round(c['dist'], 1), 'x': round(x, 1), 'z': round(float(c['p'][2]), 1)})
        for c in cruces:
            clave = (c['tramo'][0].tobytes(), c['tramo'][1].tobytes())
            if clave not in vistos:
                vistos.add(clave)
                tramos.append([[round(float(v), 1) for v in c['tramo'][0]], [round(float(v), 1) for v in c['tramo'][1]]])
        return {'plataforma': str(r['Plataforma']), 'sondaje': "" if pd.isna(r.get('Sondaje')) else str(r['Sondaje']), 'largo': round(largo, 1),
                'collar': [round(float(v), 1) for v in collar], 'fin': [round(float(v), 1) for v in fin], 'cruces': salida, 'tramos': tramos[:400],
                'n_cruces_total': len(cruces), 'halo': 30.0}

    # ---- estilo de los gráficos del Word ------------------------------------------------------------------------------
    @staticmethod
    def _rc_moderno():
        return {
            'font.family': 'sans-serif', 'font.sans-serif': ['Segoe UI', 'Poppins', 'Inter', 'Helvetica Neue', 'DejaVu Sans'],
            'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#c9ced6', 'axes.linewidth': 0.8,
            'axes.grid': True, 'axes.axisbelow': True, 'grid.color': '#e8ebf0', 'grid.linewidth': 0.8, 'grid.linestyle': '-',
            'axes.labelcolor': '#2b3445', 'axes.titleweight': 'bold', 'axes.titlecolor': '#14213d', 'axes.titlepad': 12,
            'xtick.color': '#5d6b7e', 'ytick.color': '#5d6b7e', 'xtick.major.size': 0, 'ytick.major.size': 0,
            'figure.facecolor': 'white', 'axes.facecolor': '#fcfcfd', 'savefig.facecolor': 'white',
            'legend.frameon': False, 'lines.linewidth': 2.4, 'lines.solid_capstyle': 'round', 'patch.edgecolor': 'none',
            'patch.force_edgecolor': False,
            'axes.prop_cycle': cycler(color=['#14213d', '#2f6690', '#2a9d8f', '#e09f3e', '#8d99ae', '#6a4c93', '#b23a48']),
        }

    @staticmethod
    def _modernizar_figura(fig):
        """Post-proceso del estilo 'moderno' (se aplica justo antes de guardar cada gráfico del Word): paleta navy/coral
        (cada color original se reemplaza siempre por el mismo de la paleta), sin bordes superior/derecho, rejilla
        suave, leyenda sin marco, títulos a la izquierda y un área sutil bajo la curva principal. No toca mapas ni
        dispersiones (solo barras y líneas)."""
        if getattr(fig, '_dt_moderno', False):
            return
        fig._dt_moderno = True
        import matplotlib.colors as mcolors
        from matplotlib.patches import Rectangle
        paleta = ['#14213d', '#2f6690', '#2a9d8f', '#e09f3e', '#8d99ae', '#6a4c93', '#b23a48']
        mapa = {}

        def clave_color(color):
            try:
                r, g, b, a = mcolors.to_rgba(color)
            except Exception:
                return None
            return mcolors.to_hex((r, g, b)) if a > 0 and not (abs(r - g) < 0.06 and abs(g - b) < 0.06) else None

        def nuevo(color):
            try:
                r, g, b, a = mcolors.to_rgba(color)
            except Exception:
                return None
            if a == 0 or (abs(r - g) < 0.06 and abs(g - b) < 0.06):  # transparente, gris, negro o blanco: no se toca
                return None
            clave = mcolors.to_hex((r, g, b))
            if clave not in mapa:
                mapa[clave] = paleta[len(mapa) % len(paleta)]
            return mapa[clave]
        for ax in fig.axes:
            lineas = [l for l in ax.get_lines() if len(l.get_xdata()) > 1]
            barras = [pt for pt in ax.patches if isinstance(pt, Rectangle) and pt.get_width() > 0 and pt.get_height() != 0]
            for pt in barras:
                c = nuevo(pt.get_facecolor())
                if c:
                    pt.set_facecolor(c)
                pt.set_edgecolor('none')
            # puntos (scatter) que acompañan a una curva: mismo reemplazo de color que la línea
            if lineas:
                for col in ax.collections:
                    try:
                        caras = np.asarray(col.get_facecolor())
                        if len(caras) == 0 or not hasattr(col, 'get_sizes'):
                            continue
                        nuevas = np.array([mcolors.to_rgba(nuevo(tuple(f)) or tuple(f)) for f in caras])
                        nuevas[:, 3] = caras[:, 3]
                        col.set_facecolor(nuevas)
                    except Exception:
                        pass
            for l in lineas:
                c = nuevo(l.get_color())
                if c:
                    l.set_color(c)
                    l.set_markerfacecolor(c)
                l.set_markeredgecolor('white')
                l.set_markeredgewidth(0.8)
                if len(l.get_xdata()) > 40 and l.get_marker() not in (None, 'None', ''):
                    l.set_markersize(3)
                l.set_linewidth(max(l.get_linewidth(), 2.2))
            for nombre in ('top', 'right'):
                ax.spines[nombre].set_visible(False)
            for nombre in ('left', 'bottom'):
                ax.spines[nombre].set_color('#c9ced6')
            ax.tick_params(colors='#5d6b7e', length=0)
            ax.set_facecolor('#fcfcfd')
            if barras:
                ax.grid(True, axis='y', color='#e8ebf0', linewidth=0.8)
                ax.grid(False, axis='x')
            else:
                ax.grid(True, color='#e8ebf0', linewidth=0.8)
            ax.set_axisbelow(True)
            leyenda = ax.get_legend()
            if leyenda is not None:
                leyenda.get_frame().set_visible(False)
                for h in getattr(leyenda, 'legend_handles', []) or []:
                    try:
                        k = clave_color(h.get_color())
                        if k in mapa:
                            h.set_color(mapa[k])
                            if hasattr(h, 'set_markerfacecolor'):
                                h.set_markerfacecolor(mapa[k])
                    except Exception:
                        pass
            for t in ax.texts:  # etiquetas con el color de una serie
                try:
                    k = clave_color(t.get_color())
                    if k in mapa:
                        t.set_color(mapa[k])
                except Exception:
                    pass
            titulo = ax.get_title()
            if titulo:
                ax.set_title('', loc='center')
                ax.set_title(titulo, loc='left', fontsize=12.5, fontweight='bold', color='#14213d', pad=12)
            # área sutil bajo la línea "Real"
            candidatas = [l for l in lineas if 'real' in str(l.get_label()).lower()]
            for l in candidatas[:1]:
                x, y = np.asarray(l.get_xdata()), np.asarray(l.get_ydata(), dtype=float)
                if len(x) >= 10 and np.isfinite(y).any():
                    ax.fill_between(x, y, ax.get_ylim()[0], color=l.get_color(), alpha=0.10, linewidth=0)
        fig.set_facecolor('white')

    def GenerateWordReport(self):
        """Genera el Reporte Semanal (Word). self.estilo_word = 'clasico' (por defecto) o 'moderno': el estilo moderno
        aplica una paleta y un diseño más limpio a los gráficos que se insertan en el documento."""
        estilo = getattr(self, 'estilo_word', 'clasico')
        if estilo != 'moderno':
            return self._generar_word_report()
        from matplotlib.figure import Figure
        previo = plt.rcParams.copy()
        guardar_original = Figure.savefig

        def guardar_moderno(fig, *args, **kwargs):
            try:
                MyApp._modernizar_figura(fig)
            except Exception:
                traceback.print_exc()
            return guardar_original(fig, *args, **kwargs)
        try:
            plt.rcParams.update(self._rc_moderno())
            Figure.savefig = guardar_moderno
            return self._generar_word_report()
        finally:
            Figure.savefig = guardar_original
            plt.rcParams.update(previo)

    def panel_datos(self, dias=75):
        """Datos del panel: KPIs, metros por día por máquina y mapa Máquina x Día (hojas, metros y observaciones)."""
        if not hasattr(self, 'df') or self.df is None or self.df.empty:
            return {'vacio': True}
        df = self.df.copy()
        df['Fecha'] = pd.to_datetime(df['Fecha']).dt.normalize()
        fin = df['Fecha'].max()
        ini = max(df['Fecha'].min(), fin - pd.Timedelta(days=dias - 1))
        dias_idx = pd.date_range(ini, fin)
        maquinas = sorted(df['Maquina'].dropna().astype(str).unique())
        met = df.groupby(['Maquina', 'Fecha'])['Avance Turno'].sum()
        hojas = df.groupby(['Maquina', 'Fecha']).size()
        c = getattr(self, '_obs_cache', None)
        obs_mapa = {}
        if c:
            t = c['todas']
            for i, r in enumerate(t.itertuples(index=False)):
                if r.Nivel not in ('Hoja', 'Máquina') or not r.Maquina or r.Fecha is None or pd.isna(r.Fecha):
                    continue
                f0 = pd.Timestamp(r.Fecha)
                f1 = f0 + pd.Timedelta(days=int(r.Valor) - 1) if (r.Tipo == 'DIAS_SIN_REPORTE' and pd.notna(r.Valor)) else f0
                if r.Tipo == 'CORTE_DESIGUAL':
                    f0 = f1 = f0
                for dia in pd.date_range(f0, f1):
                    obs_mapa.setdefault((r.Maquina, dia), []).append((i, r.Prioridad, bool(r.Pagada)))
        valores, nhojas, nobs, prio = [], [], [], []
        orden = {'Alta': 0, 'Media': 1, 'Baja': 2}
        for m in maquinas:
            vm, hm, om, pm = [], [], [], []
            for dia in dias_idx:
                vm.append(self._n(met.get((m, dia))) if (m, dia) in met.index else None)
                hm.append(int(hojas.get((m, dia), 0)))
                lista = [o for o in obs_mapa.get((m, dia), []) if not o[2]]
                om.append(len(lista))
                pm.append(min((o[1] for o in lista), key=lambda p_: orden[p_]) if lista else "")
            valores.append(vm); nhojas.append(hm); nobs.append(om); prio.append(pm)
        diario = df[df['Fecha'] >= ini].groupby(['Fecha', 'Maquina'])['Avance Turno'].sum().unstack(fill_value=0).reindex(dias_idx, fill_value=0)
        tal = None
        try:
            tal = self._resumen_taladros()
        except Exception:
            tal = None
        meta = META_TOTAL_PROYECTO if 'META_TOTAL_PROYECTO' in globals() else None
        total = float(df['Avance Turno'].fillna(0).sum())
        # Analítica: metros por semana (miércoles a martes, como el Word) y por mes de pago (20 al 19)
        por_dia = df.groupby('Fecha')['Avance Turno'].sum().fillna(0)
        semanal = por_dia.resample('W-TUE').sum().tail(20)
        mensual = por_dia.groupby([self._mes_personalizado(f) for f in por_dia.index]).sum().tail(12)
        meses = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
        resumen_maq = []
        for m in maquinas:
            g = df[df['Maquina'] == m]
            ult = g['Fecha'].max()
            ultimos7 = g[g['Fecha'] > fin - pd.Timedelta(days=7)]['Avance Turno'].sum()
            resumen_maq.append({'nombre': m, 'metros_7d': round(float(ultimos7), 1), 'ultimo': self._f(ult),
                                'desfase': int((fin - ult).days),
                                'iniciales': (m[:2] if len(re.split(r"[\s\-]+", m)) == 1 else "".join(x[0] for x in re.split(r"[\s\-]+", m) if x)[:3]).upper()})
        resumen_maq.sort(key=lambda x: (-x['metros_7d'], x['nombre']))
        return {
            'analitica': {'semanal': {'etiquetas': [self._f(x)[:5] for x in semanal.index], 'valores': [round(float(v), 1) for v in semanal.values],
                                      'titulo': 'Metros por semana (cierre martes)'},
                          'mensual': {'etiquetas': [f"{meses[p.month - 1]} {str(p.year)[2:]}" for p in mensual.index],
                                      'valores': [round(float(v), 1) for v in mensual.values], 'titulo': 'Metros por mes de pago (20 al 19)'}},
            'maquinas_resumen': resumen_maq,
            'vacio': False, 'corte': self._f(fin), 'desde': self._f(ini),
            'kpis': {'metros': round(total, 1), 'meta': meta, 'pct_meta': None if not meta else round(total / meta * 100, 1),
                     'hojas': int(len(df)), 'maquinas': len(maquinas),
                     'taladros_perforados': None if tal is None else tal[0], 'taladros_planeados': None if tal is None else tal[1],
                     'taladros_estados': self._taladros_por_estado(),
                     'obs': self.obs_conteo()},
            'dias': [self._f(x) for x in dias_idx], 'maquinas': maquinas, 'metros': valores, 'hojas': nhojas, 'obs': nobs, 'prio': prio,
            'diario': {'etiquetas': [self._f(x)[:5] for x in dias_idx],
                       'series': [{'nombre': m, 'valores': [round(float(v), 1) for v in diario[m].values]} for m in diario.columns]},
            'tipos_obs': self._conteo_por_tipo()}

    def _taladros_por_estado(self):
        """Cantidad de sondajes por estado en el Control de Proceso (para el donut del inicio)."""
        if not hasattr(self, 'BD_Union_total'):
            return {}
        bd = self.BD_Union_total.dropna(subset=['Plataforma'])
        return {str(k): int(v) for k, v in bd['Estado'].astype(str).str.strip().value_counts().items()}

    def _conteo_por_tipo(self):
        c = getattr(self, '_obs_cache', None)
        if not c or c['todas'].empty:
            return []
        t = c['todas']
        v = t[~t['Pagada']]
        return [{'tipo': k, 'cantidad': int(n)} for k, n in v['Tipo'].value_counts().items()]

    def panel_dia(self, maquina, fecha):
        """Detalle de una celda del mapa: hojas de esa máquina y día y las observaciones que la tocan."""
        d = self._obs_df()
        if d is None:
            df = self.df.copy()
            df['Fecha'] = pd.to_datetime(df['Fecha']).dt.normalize()
            df['_t'] = df['Turno'].map(self._orden_turno)
            d = df
        dia = pd.to_datetime(fecha, format="%d/%m/%Y")
        g = d[(d['Maquina'] == maquina) & (d['Fecha'] == dia)].sort_values('_t')
        columnas, filas = self._tabla_hojas_simple(g)
        lista = []
        c = getattr(self, '_obs_cache', None)
        if c:
            for i, r in enumerate(c['todas'].itertuples(index=False)):
                if r.Maquina != maquina or r.Fecha is None or pd.isna(r.Fecha):
                    continue
                f0 = pd.Timestamp(r.Fecha)
                f1 = f0 + pd.Timedelta(days=int(r.Valor) - 1) if (r.Tipo == 'DIAS_SIN_REPORTE' and pd.notna(r.Valor)) else f0
                if f0 <= dia <= f1 and r.Nivel in ('Hoja', 'Máquina'):
                    lista.append({'id': i, 'prioridad': r.Prioridad, 'tipo': r.Tipo, 'detalle': r.Detalle, 'pagada': bool(r.Pagada)})
        return {'maquina': maquina, 'fecha': fecha, 'columnas': columnas, 'filas': filas, 'obs': lista,
                'metros': round(float(g['Avance Turno'].fillna(0).sum()), 2)}

    def _actualizar_revision_con_validacion_almacen(self):
        """(Re)escribe revision_<fecha>.xlsx con la hoja de metros por día/máquina y, si ya
        se cargó el Excel de Almacén (self.almacen_perforacion_equipo), dos hojas más con la
        validación cruzada contra 'Perforación por Equipo': el detalle largo y una matriz
        Fecha x Máquina con formato condicional (roja = fuera de tolerancia) para corregir
        rápido. Se llama tanto al terminar LoadReport como al terminar LoadAlmacen, para que
        el archivo quede actualizado sin importar en qué orden se cargaron ambos archivos."""
        if not hasattr(self, 'df_final'):
            return
        try:
            fecha_hoy = datetime.now().strftime("%Y-%m-%d")
            nombre_archivo = f"revision_{fecha_hoy}.xlsx"
            with pd.ExcelWriter(nombre_archivo, engine='openpyxl') as writer:
                self.df_final.to_excel(writer, sheet_name='Metros por Dia', index=False)
                self._escribir_conciliacion_sondajes(writer)
                if hasattr(self, 'almacen_perforacion_equipo'):
                    validacion = self._validar_metros_vs_almacen()
                    validacion.to_excel(writer, sheet_name='Validacion vs Almacen', index=False)

                    matriz = self._build_matriz_diferencias_almacen(validacion)
                    if not matriz.empty:
                        matriz_export = matriz.reset_index()
                        matriz_export.to_excel(writer, sheet_name='Validacion Matriz', index=False)
                        self._aplicar_formato_matriz_diferencias(
                            writer.sheets['Validacion Matriz'], matriz_export
                        )

                    n_diferencias = int((validacion['Estado'] == 'DIFERENCIA').sum())
                    print(f"'{nombre_archivo}' actualizado con la validación vs Almacén "
                          f"({n_diferencias} diferencia(s) encontradas).")
                    if n_diferencias and hasattr(self, 'Mensajes'):
                        texto_actual = self.Mensajes.text()
                        self.Mensajes.setText(
                            (texto_actual + "\n" if texto_actual else "") +
                            f"Validación vs Almacén: {n_diferencias} diferencia(s) en '{nombre_archivo}' "
                            f"(ver hoja 'Validacion Matriz')."
                        )
                self._escribir_obs_pagadas(writer)
        except Exception as e:
            traceback.print_exc()
            print(f"No se pudo actualizar '{nombre_archivo}' con la validación vs Almacén: {e}")

    def _escribir_conciliacion_sondajes(self, writer):
        """Agrega al revision_*.xlsx las hojas de observaciones de calidad de datos (siempre que haya reportes) y, cuando
        ya se cargó Control de Proceso, las de conciliación por sondaje (ver _construir_observaciones_datos y
        _construir_conciliacion_sondajes). Falla en silencio: no debe impedir escribir el resto del archivo."""
        try:
            from openpyxl.styles import Font, PatternFill, Alignment
            conciliacion = None
            try:
                conciliacion = self._construir_conciliacion_sondajes()
            except Exception:
                traceback.print_exc()
            hojas = []
            self.obs_pagadas = None
            try:
                resumen_obs, detalle_obs, self.obs_pagadas = self._construir_observaciones_datos(conciliacion)
                hojas += [('Observaciones', resumen_obs), ('Obs Detalle', detalle_obs)]
            except Exception:
                traceback.print_exc()
            if conciliacion is not None:
                detalle, sin_control, resumen = conciliacion
                hojas += [('Sondajes vs Control', detalle), ('Reportes sin Control', sin_control), ('Resumen Metros', resumen)]
            self._formatear_hojas_revision(writer, hojas)
        except Exception as e:
            traceback.print_exc()
            print(f"No se pudo escribir las observaciones/conciliación: {e}")

    def _escribir_obs_pagadas(self, writer):
        """Última hoja del revision_*.xlsx: observaciones con fecha hasta FECHA_CIERRE_PAGOS (ya pagadas). Solo registro:
        no se pueden cambiar. Se llama después de todas las demás hojas para que quede al final."""
        try:
            pagadas = getattr(self, 'obs_pagadas', None)
            if pagadas is None:
                return
            self._formatear_hojas_revision(writer, [(NOMBRE_HOJA_OBS_PAGADAS, pagadas)])
            hoja = writer.sheets[NOMBRE_HOJA_OBS_PAGADAS]
            if len(pagadas):
                hoja.auto_filter.ref = hoja.dimensions
        except Exception as e:
            traceback.print_exc()
            print(f"No se pudo escribir la hoja de observaciones pagadas: {e}")

    def _formatear_hojas_revision(self, writer, hojas):
        """Escribe cada (nombre, tabla) de `hojas` en el libro con el formato común del revision_*.xlsx."""
        from openpyxl.styles import Font, PatternFill, Alignment
        try:
            colores = {'Alta': 'FFC7CE', 'Media': 'FFEB9C', 'Baja': 'E7E6E6'}
            for nombre, tabla in hojas:
                tabla.to_excel(writer, sheet_name=nombre, index=False)
                hoja = writer.sheets[nombre]
                for celda in hoja[1]:
                    celda.font = Font(bold=True, color='FFFFFF')
                    celda.fill = PatternFill('solid', fgColor='1F4E78')
                    celda.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                hoja.freeze_panes = 'A2'
                titulos = [c.value for c in hoja[1]]
                anchos_largos = ('Comentario', 'Detalle', 'Que_Revisar', 'Que_Detecta', 'Como_Corregirlo')
                for columna in hoja.columns:
                    titulo = titulos[columna[0].column - 1]
                    ancho = 80 if titulo in anchos_largos else max(10, min(34, max(len(str(c.value)) if c.value is not None else 0 for c in columna) + 2))
                    hoja.column_dimensions[columna[0].column_letter].width = ancho
                    if titulo in anchos_largos:
                        for c in columna[1:]:
                            c.alignment = Alignment(wrap_text=True, vertical='top')
                    if titulo == 'Fecha':
                        for c in columna[1:]:
                            c.number_format = 'DD/MM/YYYY'
                if 'Validacion' in titulos:
                    col_val = titulos.index('Validacion')
                    for fila in hoja.iter_rows(min_row=2):
                        if fila[col_val].value == 'REVISAR':
                            for c in fila:
                                c.fill = PatternFill('solid', fgColor='FFC7CE')
                if 'Prioridad' in titulos:
                    col_p = titulos.index('Prioridad')
                    for fila in hoja.iter_rows(min_row=2):
                        if fila[col_p].value in colores:
                            fila[col_p].fill = PatternFill('solid', fgColor=colores[fila[col_p].value])
                if nombre == 'Obs Detalle':
                    hoja.auto_filter.ref = hoja.dimensions
        except Exception as e:
            traceback.print_exc()
            print(f"No se pudo dar formato a las hojas del revision: {e}")

    def LoadAlmacen(self):
            self.Mensajes.clear()
            file_path, _ = QFileDialog.getOpenFileName(
                self, "Seleccionar archivo de Almacén (GeoCore)", "", "Excel Files (*.xlsx; *.xlsm)"
            )
            if not file_path:
                return

            try:
                xls = pd.ExcelFile(file_path)
                almacen_data = {}
                etapas_faltantes = []
                for nombre, hoja, columna_valor, _ in ETAPAS_ALMACEN:
                    if hoja not in xls.sheet_names:
                        etapas_faltantes.append(nombre)
                        continue
                    df_etapa = pd.read_excel(xls, sheet_name=hoja)
                    if 'Fecha' not in df_etapa.columns or columna_valor not in df_etapa.columns:
                        etapas_faltantes.append(nombre)
                        continue
                    df_etapa['Fecha'] = pd.to_datetime(df_etapa['Fecha'], dayfirst=True, errors='coerce')
                    df_etapa = df_etapa.dropna(subset=['Fecha'])
                    almacen_data[nombre] = df_etapa

                if not almacen_data:
                    QMessageBox.warning(self, "Aviso",
                        "No se encontraron hojas reconocibles de avance de almacén en el archivo.")
                    return

                self.almacen_data = almacen_data

                mensaje = f"Se cargaron {len(almacen_data)} etapas de almacén."
                if etapas_faltantes:
                    mensaje += f"\nNo se encontraron o no coinciden las columnas de: {', '.join(etapas_faltantes)}."

                # Hoja "Perforación por Equipo": metros por día y máquina reportados de forma
                # independiente en Almacén (formato ancho Fecha+una columna por máquina, no
                # el formato largo de ETAPAS_ALMACEN), para cruzar contra revision_*.xlsx.
                if 'Perforación por Equipo' in xls.sheet_names:
                    df_perf = pd.read_excel(xls, sheet_name='Perforación por Equipo')
                    if 'Fecha' in df_perf.columns:
                        df_perf['Fecha'] = pd.to_datetime(df_perf['Fecha'], errors='coerce')
                        df_perf = df_perf.dropna(subset=['Fecha'])
                        cols_maquina = [c for c in df_perf.columns
                                        if c not in ('Fecha', 'TOTAL DIA', 'Total Dia', 'Total')]
                        self.almacen_perforacion_equipo = df_perf.melt(
                            id_vars='Fecha', value_vars=cols_maquina,
                            var_name='Maquina', value_name='Metros'
                        )
                        self.almacen_perforacion_equipo['Metros'] = pd.to_numeric(
                            self.almacen_perforacion_equipo['Metros'], errors='coerce'
                        ).fillna(0.0)
                        mensaje += "\nSe cargó 'Perforación por Equipo' para validar contra los reportes de turno."
                        self._actualizar_revision_con_validacion_almacen()
                    else:
                        mensaje += "\n'Perforación por Equipo' no tiene columna 'Fecha'; no se pudo usar para validar."

                QMessageBox.information(self, "Éxito", mensaje)
                self.Mensajes.setText("Archivo de Almacén cargado")
                self.PlotAlmacenBtn.setEnabled(True)

            except Exception as e:
                traceback.print_exc()
                QMessageBox.critical(self, "Error", f"Ocurrió un fallo al procesar el archivo de Almacén: {e}")
                self.Mensajes.setText("Ocurrio algun error al cargar el archivo de Almacén")

    def _build_resumen_almacen(self, freq='W-TUE'):
        """Agrega el avance de cada etapa de almacén (self.almacen_data) por semana (miércoles
        a martes, freq='W-TUE') o por mes calendario (freq='M'). Devuelve un DataFrame largo
        con columnas Periodo/Eje_X/Etapa/Unidad/Valor, listo para graficar con un subplot por
        etapa (mismo patrón que _build_resumen_paradas)."""
        filas = []
        for nombre, _, columna_valor, unidad in ETAPAS_ALMACEN:
            df_etapa = self.almacen_data.get(nombre)
            if df_etapa is None or df_etapa.empty:
                continue
            df_etapa = df_etapa.copy()
            df_etapa['Periodo'] = df_etapa['Fecha'].dt.to_period(freq)
            agg = df_etapa.groupby('Periodo')[columna_valor].sum().reset_index()
            agg = agg.rename(columns={columna_valor: 'Valor'})
            agg['Etapa'] = nombre
            agg['Unidad'] = unidad
            if freq == 'W-TUE':
                agg['Eje_X'] = (agg['Periodo'].dt.start_time.dt.strftime('%d%b') + '-' +
                                agg['Periodo'].dt.end_time.dt.strftime('%d%b'))
            else:
                agg['Eje_X'] = agg['Periodo'].dt.strftime('%b-%y')
            filas.append(agg[['Periodo', 'Eje_X', 'Etapa', 'Unidad', 'Valor']])

        if not filas:
            return pd.DataFrame(columns=['Periodo', 'Eje_X', 'Etapa', 'Unidad', 'Valor'])
        return pd.concat(filas, ignore_index=True)

    def _draw_barras_por_categoria(self, resumen, col_categoria, col_valor, freq, figsize,
                                    titulo_figura, titulo_prefijo='', ylabel_func=None,
                                    fmt_valor=lambda v: f'{v:,.0f}'):
        """Base común: un subplot de barras por categoría (etapa de almacén, transición entre
        etapas, etc.), compartiendo el mismo eje de periodo entre todas (ver _periodos_comunes),
        para que la misma columna sea siempre el mismo periodo calendario. Reutilizado por los
        gráficos de avance, WIP (trabajo en proceso) y tiempo de ciclo del módulo de Almacén,
        tanto en su versión interactiva como en la estática para el reporte Word."""
        categorias = list(dict.fromkeys(resumen[col_categoria]))
        num_cat = len(categorias)
        fig, axes = plt.subplots(num_cat, 1, figsize=figsize, sharex=(freq == 'W-TUE'))
        if num_cat == 1:
            axes = [axes]

        meses_recientes = 2 if freq == 'W-TUE' else None
        periodos_comunes = self._periodos_comunes(resumen, col_periodo='Periodo', meses_recientes=meses_recientes)
        colores_cat = self._color_map_por_categoria(categorias, saturacion=0.55, brillo=0.8)

        for ax, categoria in zip(axes, categorias):
            datos_c = periodos_comunes.merge(
                resumen[resumen[col_categoria] == categoria], on=['Periodo', 'Eje_X'], how='left'
            )
            ax.bar(datos_c['Eje_X'], datos_c[col_valor], color=colores_cat[categoria],
                   width=0.6, edgecolor='#555555', lw=0.3)

            for x, v in zip(datos_c['Eje_X'], datos_c[col_valor]):
                if pd.notna(v) and v != 0:
                    ax.text(x, v, fmt_valor(v), ha='center', va='bottom', fontsize=7)

            ax.set_title(f'{titulo_prefijo}{categoria}', fontweight='bold', loc='left', fontsize=10)
            if ylabel_func:
                ax.set_ylabel(ylabel_func(categoria), fontsize=9)
            ax.grid(axis='y', linestyle='--', alpha=0.4)
            if freq == 'W-TUE':
                ax.label_outer()
            else:
                plt.setp(ax.get_xticklabels(), rotation=40, ha='right', fontsize=7)

        if freq == 'W-TUE':
            plt.setp(axes[-1].get_xticklabels(), rotation=40, ha='right', fontsize=7)

        titulo_periodo = 'Semanal (miércoles a martes)' if freq == 'W-TUE' else 'Mensual'
        fig.suptitle(f'{titulo_figura} — Vista {titulo_periodo}', fontsize=14, fontweight='bold', y=1.02)
        fig.tight_layout()
        return fig

    def _draw_almacen_figure(self, resumen, freq, figsize):
        """Avance por etapa de almacén (metros u otra unidad). Ver _draw_barras_por_categoria."""
        unidad_por_etapa = resumen.drop_duplicates('Etapa').set_index('Etapa')['Unidad']
        return self._draw_barras_por_categoria(
            resumen, col_categoria='Etapa', col_valor='Valor', freq=freq, figsize=figsize,
            titulo_figura='Avance de Almacén', titulo_prefijo='Etapa: ',
            ylabel_func=lambda etapa: unidad_por_etapa.get(etapa, '')
        )

    def _build_almacen_wip(self, freq='W-TUE'):
        """Trabajo en proceso (WIP) entre cada par de etapas consecutivas de almacén: cuántos
        metros ya pasaron por la etapa anterior pero todavía no llegan a la siguiente. Se calcula
        con el ACUMULADO de cada etapa hasta cada periodo (no solo lo hecho en ese periodo), para
        que un periodo sin actividad en una etapa no la haga "perder" el WIP ya acumulado."""
        frames = []
        for nombre, _, columna_valor, _ in ETAPAS_ALMACEN:
            df_etapa = self.almacen_data.get(nombre)
            if df_etapa is None or df_etapa.empty:
                continue
            df_etapa = df_etapa.copy()
            df_etapa['Periodo'] = df_etapa['Fecha'].dt.to_period(freq)
            cum = df_etapa.groupby('Periodo')[columna_valor].sum().sort_index().cumsum()
            cum = cum.reset_index()
            cum.columns = ['Periodo', 'Cumulativo']
            cum['Etapa'] = nombre
            frames.append(cum)

        if not frames:
            return pd.DataFrame(columns=['Periodo', 'Eje_X', 'Transicion', 'WIP'])

        cum_todas = pd.concat(frames, ignore_index=True)
        pivot = cum_todas.pivot(index='Periodo', columns='Etapa', values='Cumulativo').sort_index()
        pivot = pivot.ffill().fillna(0)

        nombres_orden = [n for n, _, _, _ in ETAPAS_ALMACEN if n in pivot.columns]
        filas = []
        for actual, siguiente in zip(nombres_orden, nombres_orden[1:]):
            wip = (pivot[actual] - pivot[siguiente]).clip(lower=0)
            df_t = wip.reset_index()
            df_t.columns = ['Periodo', 'WIP']
            df_t['Transicion'] = f"{actual} → {siguiente}"
            filas.append(df_t)

        resultado = pd.concat(filas, ignore_index=True)
        if freq == 'W-TUE':
            resultado['Eje_X'] = (resultado['Periodo'].dt.start_time.dt.strftime('%d%b') + '-' +
                                  resultado['Periodo'].dt.end_time.dt.strftime('%d%b'))
        else:
            resultado['Eje_X'] = resultado['Periodo'].dt.strftime('%b-%y')
        return resultado

    def _draw_almacen_wip_figure(self, resumen_wip, freq, figsize):
        """WIP (backlog) por transición entre etapas de almacén. Ver _draw_barras_por_categoria."""
        return self._draw_barras_por_categoria(
            resumen_wip, col_categoria='Transicion', col_valor='WIP', freq=freq, figsize=figsize,
            titulo_figura='Trabajo en Proceso (WIP) por Transición', ylabel_func=lambda t: 'Metros'
        )

    def _build_almacen_ciclo(self, freq='W-TUE'):
        """Tiempo de ciclo (en días) entre cada par de etapas consecutivas: para cada sondaje
        (DDHID), la diferencia entre la última fecha reportada en la etapa siguiente y la
        última fecha reportada en la etapa anterior, promediada por periodo (agrupada según el
        periodo en que se completó la etapa siguiente). Un tiempo de ciclo creciente en una
        transición específica señala un cuello de botella formándose ahí."""
        ultimas_fechas = {}
        for nombre, _, _, _ in ETAPAS_ALMACEN:
            df_etapa = self.almacen_data.get(nombre)
            if df_etapa is None or df_etapa.empty or 'DDHID' not in df_etapa.columns:
                continue
            ultimas_fechas[nombre] = df_etapa.groupby('DDHID')['Fecha'].max()

        nombres_orden = [n for n, _, _, _ in ETAPAS_ALMACEN if n in ultimas_fechas]
        filas = []
        for anterior, siguiente in zip(nombres_orden, nombres_orden[1:]):
            comunes = ultimas_fechas[anterior].index.intersection(ultimas_fechas[siguiente].index)
            if len(comunes) == 0:
                continue
            dias = (ultimas_fechas[siguiente].loc[comunes] - ultimas_fechas[anterior].loc[comunes]).dt.days
            dias = dias[dias >= 0]
            if dias.empty:
                continue
            periodo = ultimas_fechas[siguiente].loc[dias.index].dt.to_period(freq)
            df_t = pd.DataFrame({'Periodo': periodo.values, 'Dias': dias.values})
            resumen_t = df_t.groupby('Periodo')['Dias'].agg(Dias_Promedio='mean', N_Sondajes='count').reset_index()
            resumen_t['Transicion'] = f"{anterior} → {siguiente}"
            filas.append(resumen_t)

        if not filas:
            return pd.DataFrame(columns=['Periodo', 'Eje_X', 'Transicion', 'Dias_Promedio', 'N_Sondajes'])

        resultado = pd.concat(filas, ignore_index=True)
        if freq == 'W-TUE':
            resultado['Eje_X'] = (resultado['Periodo'].dt.start_time.dt.strftime('%d%b') + '-' +
                                  resultado['Periodo'].dt.end_time.dt.strftime('%d%b'))
        else:
            resultado['Eje_X'] = resultado['Periodo'].dt.strftime('%b-%y')
        return resultado

    def _draw_almacen_ciclo_figure(self, resumen_ciclo, freq, figsize):
        """Días promedio entre etapas consecutivas de almacén. Ver _draw_barras_por_categoria."""
        return self._draw_barras_por_categoria(
            resumen_ciclo, col_categoria='Transicion', col_valor='Dias_Promedio', freq=freq, figsize=figsize,
            titulo_figura='Tiempo de Ciclo entre Etapas', ylabel_func=lambda t: 'Días promedio',
            fmt_valor=lambda v: f'{v:.1f}d'
        )

    def _build_almacen_cfd(self, freq='W-TUE'):
        """Acumulado por etapa y periodo para las 6 etapas de almacén juntas, para armar un
        Diagrama de Flujo Acumulativo (CFD): cada etapa es una línea ascendente, y el área
        sombreada entre dos líneas consecutivas es el WIP entre esas etapas en cada periodo."""
        filas = []
        for nombre, _, columna_valor, _ in ETAPAS_ALMACEN:
            df_etapa = self.almacen_data.get(nombre)
            if df_etapa is None or df_etapa.empty:
                continue
            df_etapa = df_etapa.copy()
            df_etapa['Periodo'] = df_etapa['Fecha'].dt.to_period(freq)
            cum = df_etapa.groupby('Periodo')[columna_valor].sum().sort_index().cumsum().reset_index()
            cum.columns = ['Periodo', 'Cumulativo']
            cum['Etapa'] = nombre
            filas.append(cum)

        if not filas:
            return pd.DataFrame(columns=['Periodo', 'Eje_X', 'Etapa', 'Cumulativo'])

        resultado = pd.concat(filas, ignore_index=True)
        if freq == 'W-TUE':
            resultado['Eje_X'] = (resultado['Periodo'].dt.start_time.dt.strftime('%d%b') + '-' +
                                  resultado['Periodo'].dt.end_time.dt.strftime('%d%b'))
        else:
            resultado['Eje_X'] = resultado['Periodo'].dt.strftime('%b-%y')
        return resultado

    def _draw_almacen_cfd_figure(self, resumen_cfd, freq, figsize, interactivo=False):
        """Dibuja el CFD con las 6 etapas juntas: una línea acumulada por etapa, con el área
        entre cada par de etapas consecutivas sombreada (= WIP visual). La leyenda va FUERA del
        área de trazado (a la derecha) porque con 6 líneas ya no cabe limpiamente adentro.
        Reutilizado por PlotAlmacen (interactivo, con `interactivo=True` para habilitar el hover
        con mplcursors) y _render_almacen_cfd_png (versión estática para el reporte Word)."""
        etapas = [nombre for nombre, _, _, _ in ETAPAS_ALMACEN]
        meses_recientes = 2 if freq == 'W-TUE' else None
        periodos_comunes = self._periodos_comunes(resumen_cfd, col_periodo='Periodo', meses_recientes=meses_recientes)

        pivot = periodos_comunes.merge(resumen_cfd, on=['Periodo', 'Eje_X'], how='left')
        pivot_wide = pivot.pivot_table(index=['Periodo', 'Eje_X'], columns='Etapa', values='Cumulativo')
        etapas_presentes = [e for e in etapas if e in pivot_wide.columns]
        pivot_wide = pivot_wide[etapas_presentes].ffill().fillna(0)
        pivot_wide = pivot_wide.reset_index().sort_values('Periodo')

        fig, ax = plt.subplots(figsize=figsize)
        plt.subplots_adjust(right=0.8)
        colores = self._color_map_por_categoria(etapas_presentes, saturacion=0.55, brillo=0.8)
        x = pivot_wide['Eje_X']

        lineas = []
        for i, etapa in enumerate(etapas_presentes):
            y = pivot_wide[etapa]
            linea, = ax.plot(x, y, color=colores[etapa], lw=2, marker='o', markersize=3, label=etapa, zorder=3)
            lineas.append(linea)
            if i > 0:
                y_prev = pivot_wide[etapas_presentes[i - 1]]
                ax.fill_between(x, y_prev, y, color=colores[etapa], alpha=0.25, zorder=1)

        ax.set_ylabel('Metros acumulados', fontweight='bold')
        ax.grid(axis='y', linestyle='--', alpha=0.4)
        plt.setp(ax.get_xticklabels(), rotation=40, ha='right', fontsize=8)
        ax.legend(loc='upper left', bbox_to_anchor=(1.01, 1), fontsize=8, frameon=False)
        titulo_periodo = 'Semanal (miércoles a martes)' if freq == 'W-TUE' else 'Mensual'
        ax.set_title(f'CFD — Avance de Almacén — Vista {titulo_periodo}', fontweight='bold', fontsize=13, pad=12)
        fig.tight_layout()

        if interactivo:
            cursor = mplcursors.cursor(lineas, hover=True)

            @cursor.connect("add")
            def _on_add(sel):
                idx = int(round(sel.index))
                idx = max(0, min(idx, len(pivot_wide) - 1))
                semana = pivot_wide['Eje_X'].iloc[idx]
                lineas_texto = [f"Semana: {semana}"]
                lineas_texto += [f"{etapa}: {pivot_wide[etapa].iloc[idx]:,.0f} m" for etapa in etapas_presentes]
                sel.annotation.set_text("\n".join(lineas_texto))
                sel.annotation.get_bbox_patch().set(fc="white", alpha=0.95, ec="gray")
            # Mantenemos una referencia para que el Garbage Collector no lo destruya mientras
            # la ventana interactiva sigue abierta.
            self._cfd_cursor = cursor

        return fig

    def _render_almacen_cfd_png(self, resumen_cfd, freq):
        fig = self._draw_almacen_cfd_figure(resumen_cfd, freq, figsize=(11, 5.5))
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    def _build_almacen_resumen_total(self):
        """Total acumulado a la fecha de cada etapa de almacén (sin desglose por periodo), para
        el resumen horizontal tipo flujograma que se muestra al inicio de la sección de Almacén
        en el reporte Word."""
        filas = []
        for nombre, _, columna_valor, unidad in ETAPAS_ALMACEN:
            df_etapa = self.almacen_data.get(nombre)
            total = df_etapa[columna_valor].sum() if df_etapa is not None and not df_etapa.empty else 0.0
            filas.append({'Etapa': nombre, 'Total': total, 'Unidad': unidad})
        return pd.DataFrame(filas)

    def _draw_almacen_resumen_figure(self, resumen_total):
        """Flujograma horizontal: una caja por etapa con su metraje total acumulado, y flechas
        entre etapas consecutivas anotadas con el WIP (la diferencia) cuando ambas comparten
        unidad — así de un vistazo se ve dónde se acumula más metraje sin procesar. Reutilizado
        por PlotAlmacen (interactivo) y _render_almacen_resumen_png (versión estática para el
        reporte Word)."""
        etapas = resumen_total['Etapa'].tolist()
        totales = resumen_total['Total'].tolist()
        unidades = resumen_total['Unidad'].tolist()
        n = len(etapas)

        fig, ax = plt.subplots(figsize=(13, 3.2))
        ax.set_xlim(0, n)
        ax.set_ylim(0, 1)
        ax.axis('off')

        colores = self._color_map_por_categoria(etapas, saturacion=0.5, brillo=0.85)
        ancho_caja = 0.72
        for i, (etapa, total, unidad) in enumerate(zip(etapas, totales, unidades)):
            cx = i + 0.5
            caja = patches.FancyBboxPatch((cx - ancho_caja / 2, 0.32), ancho_caja, 0.38,
                                           boxstyle="round,pad=0.02", facecolor=colores[etapa],
                                           edgecolor='#555555', linewidth=1, zorder=2)
            ax.add_patch(caja)
            ax.text(cx, 0.58, etapa, ha='center', va='center', fontsize=8.5, fontweight='bold', zorder=3)
            ax.text(cx, 0.42, f'{total:,.0f} {unidad}', ha='center', va='center', fontsize=9.5, zorder=3)

            if i < n - 1:
                x_ini = cx + ancho_caja / 2 + 0.02
                x_fin = i + 1 + 0.5 - ancho_caja / 2 - 0.02
                ax.annotate('', xy=(x_fin, 0.5), xytext=(x_ini, 0.5),
                            arrowprops=dict(arrowstyle='-|>', color='#555555', lw=1.5), zorder=1)
                if unidad == unidades[i + 1]:
                    wip = total - totales[i + 1]
                    color_wip = '#C62828' if wip > 0 else '#2E7D32'
                    ax.text((x_ini + x_fin) / 2, 0.78, f'WIP\n{wip:,.0f} m',
                            ha='center', va='center', fontsize=7.5, color=color_wip)

        ax.set_title('Resumen de Almacén — Metraje Acumulado por Etapa', fontweight='bold', fontsize=13, pad=10)
        fig.tight_layout()
        return fig

    def _render_almacen_resumen_png(self, resumen_total):
        fig = self._draw_almacen_resumen_figure(resumen_total)
        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    def PlotAlmacen(self):
            self.Mensajes.clear()
            try:
                # En pantalla solo mostramos el resumen y el CFD (interactivo, con hover). Los
                # gráficos de barras (avance, WIP, tiempo de ciclo) quedan solo en el reporte
                # Word para no abrir demasiadas ventanas en cascada.
                resumen_total = self._build_almacen_resumen_total()
                self._draw_almacen_resumen_figure(resumen_total)
                plt.show()

                cfd_semanal = self._build_almacen_cfd(freq='W-TUE')
                if not cfd_semanal.empty:
                    self._draw_almacen_cfd_figure(cfd_semanal, freq='W-TUE', figsize=(15, 7), interactivo=True)
                    plt.show()

                cfd_mensual = self._build_almacen_cfd(freq='M')
                if not cfd_mensual.empty:
                    self._draw_almacen_cfd_figure(cfd_mensual, freq='M', figsize=(15, 7), interactivo=True)
                    plt.show()

                self.Mensajes.setText("Resumen y CFD de Almacén Ploteados")

            except Exception as e:
                traceback.print_exc()
                QMessageBox.critical(self, "Error al Graficar", f"Error crítico: {str(e)}")
                self.Mensajes.setText("Ocurrio algun error")

    def _render_almacen_png(self, resumen, freq):
        num_etapas = resumen['Etapa'].nunique()
        fig = self._draw_almacen_figure(resumen, freq, figsize=self._figsize_estatico(num_etapas))

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    def _render_almacen_wip_png(self, resumen_wip, freq):
        num_trans = resumen_wip['Transicion'].nunique()
        fig = self._draw_almacen_wip_figure(resumen_wip, freq, figsize=self._figsize_estatico(num_trans))

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    def _render_almacen_ciclo_png(self, resumen_ciclo, freq):
        num_trans = resumen_ciclo['Transicion'].nunique()
        fig = self._draw_almacen_ciclo_figure(resumen_ciclo, freq, figsize=self._figsize_estatico(num_trans))

        buf = io.BytesIO()
        fig.savefig(buf, format='png', dpi=150, bbox_inches='tight')
        plt.close(fig)
        buf.seek(0)
        return buf

    # ==================================================================================
    # PLANIFICADOR DE PERFORACIÓN (botones CarpetaPlan / GenerarPlan)
    # ==================================================================================
    def _cargar_zonas_planificacion(self, carpeta, fecha_ref):
        """Lee la carpeta de planificación y clasifica sus DXF por nombre:
        - SEMxx_ddmm-ddmm: polígonos de minado de la semana xx; NO se perfora ahí entre esas fechas.
        - PERFO_ddmm-ddmm: zona de perforación de producción de la semana; NO se ingresa entre esas fechas.
        - Progress: material volado listo para minar; se puede perforar (y se prioriza si no está
          en ningún SEM, es decir, si no se mina en el mes).
        - Vias: tránsito de equipos pesados; se puede perforar pero solo UNA máquina a la vez por vía.
        Los nombres se buscan dentro del nombre de archivo (no tienen que empezar exactamente así)
        y el año de las fechas ddmm se infiere respecto a fecha_ref (fecha de corte)."""
        from matplotlib.path import Path as MplPath
        zonas = {'sem': [], 'perfo': [], 'progress': [], 'vias': [], 'avisos': [], 'archivos': []}
        archivos = sorted(Path(carpeta).glob("*.[dD][xX][fF]"))
        if not archivos:
            zonas['avisos'].append("La carpeta no contiene archivos .dxf.")
            return zonas

        def poligonos_de(geometrias):
            cerradas = [g['pts'] for g in geometrias if g['cerrada'] and len(g['pts']) >= 3]
            if not cerradas:  # si nadie cerró los contornos, se usan igual las polilíneas de >= 3 vértices
                cerradas = [g['pts'] for g in geometrias if len(g['pts']) >= 3]
            return [{'pts': p, 'path': MplPath(p)} for p in cerradas]

        for archivo in archivos:
            nombre = archivo.stem
            nombre_up = nombre.upper()
            m_sem = re.search(r"SEM\s*_?\s*(\d+)\D*?(\d{4})\s*-\s*(\d{4})", nombre_up)
            m_perfo = re.search(r"PERFO\D*?(\d{4})\s*-\s*(\d{4})", nombre_up)
            tipo = ('sem' if m_sem else 'perfo' if m_perfo else
                    'progress' if 'PROGRESS' in nombre_up else
                    'vias' if re.search(r"V[IÍ]AS?\b", _strip_accents(nombre_up)) or 'VIA' in nombre_up else None)
            if tipo is None:
                zonas['avisos'].append(f"{archivo.name}: no se reconoce el tipo (SEM / PERFO / Progress / Vias), se omite.")
                continue
            try:
                geometrias = _leer_geometrias_dxf(str(archivo))
            except Exception as e:
                zonas['avisos'].append(f"{archivo.name}: no se pudo leer el DXF ({e}).")
                continue
            if not geometrias:
                zonas['avisos'].append(f"{archivo.name}: no tiene polilíneas/líneas utilizables.")
                continue

            if tipo in ('sem', 'perfo'):
                grupos = m_sem.groups()[1:] if tipo == 'sem' else m_perfo.groups()
                try:
                    inicio = _fecha_ddmm(grupos[0], fecha_ref)
                    fin = _fecha_ddmm(grupos[1], fecha_ref)
                except ValueError as e:
                    zonas['avisos'].append(f"{archivo.name}: fechas inválidas en el nombre ({e}), se omite.")
                    continue
                if fin < inicio:  # cruza de año (ej. 2812-0301)
                    fin = fin.replace(year=fin.year + 1)
                poligonos = poligonos_de(geometrias)
                etiqueta = f"SEM{int(m_sem.group(1)):02d}" if tipo == 'sem' else "PERFO"
                zonas[tipo].append({
                    'nombre': etiqueta, 'archivo': archivo.name, 'inicio': inicio,
                    'fin_excl': fin + pd.Timedelta(days=1), 'fin': fin, 'poligonos': poligonos,
                })
                detalle = f"{len(poligonos)} polígonos, {inicio:%d/%m/%Y} a {fin:%d/%m/%Y}"
            elif tipo == 'progress':
                zonas['progress'].extend(poligonos_de(geometrias))
                detalle = f"{len(zonas['progress'])} polígonos"
            else:
                zonas['vias'].extend({'pts': g['pts'], 'bbox': (*g['pts'].min(axis=0), *g['pts'].max(axis=0))}
                                     for g in geometrias)
                detalle = f"{len(geometrias)} líneas/flechas de vía"
            zonas['archivos'].append({'Archivo': archivo.name, 'Tipo': tipo.upper(), 'Detalle': detalle})

        if zonas['vias']:
            self._agrupar_vias(zonas['vias'])
        else:
            zonas['avisos'].append("No se encontró Vias.dxf: el plan NO considera la restricción de "
                                   "una máquina por vía.")
        return zonas

    @staticmethod
    def _agrupar_vias(vias):
        """Asigna a cada línea/flecha de Vias.dxf el id de la vía a la que pertenece ('V1', 'V2', ...):
        las flechas cuyos vértices quedan a <= PLAN_UNION_FLECHAS_M se unen (union-find), así los
        dos bordes y todas las flechas de un mismo camino forman una sola vía."""
        from scipy.spatial import cKDTree
        vertices = np.vstack([v['pts'] for v in vias])
        dueno = np.concatenate([np.full(len(v['pts']), i) for i, v in enumerate(vias)])
        padre = list(range(len(vias)))

        def raiz(i):
            while padre[i] != i:
                padre[i] = padre[padre[i]]
                i = padre[i]
            return i

        for a, b in cKDTree(vertices).query_pairs(PLAN_UNION_FLECHAS_M):
            ra, rb = raiz(dueno[a]), raiz(dueno[b])
            if ra != rb:
                padre[ra] = rb
        ids = {}
        for i, via in enumerate(vias):
            via['id'] = ids.setdefault(raiz(i), f"V{len(ids) + 1}")

    def _restricciones_punto(self, x, y, zonas):
        """Restricciones espaciales de un punto: ventanas de fecha en que NO se puede ocupar
        (SEM / PERFO que lo contienen), vías que cierra (a <= PLAN_BUFFER_VIAS_M) y si cae en
        Progress / en algún SEM (para la prioridad de Progress no minado en el mes)."""
        bloqueos, etiquetas = [], []
        en_sem = False
        for tipo in ('sem', 'perfo'):
            for zona in zonas[tipo]:
                if any(p['path'].contains_point((x, y)) for p in zona['poligonos']):
                    motivo = f"{zona['nombre']} ({zona['inicio']:%d/%m}-{zona['fin']:%d/%m})"
                    bloqueos.append((zona['inicio'], zona['fin_excl'], motivo))
                    etiquetas.append(motivo)
                    en_sem = en_sem or tipo == 'sem'
        vias = []
        b = PLAN_BUFFER_VIAS_M
        for via in zonas['vias']:
            x0, y0, x1, y1 = via['bbox']
            if via['id'] in vias or not (x0 - b <= x <= x1 + b and y0 - b <= y <= y1 + b):
                continue
            if _distancia_punto_polilinea(x, y, via['pts']) <= b:
                vias.append(via['id'])
        vias = sorted(vias, key=lambda v: int(v[1:]))
        if vias:
            etiquetas.append("Vía " + ", ".join(vias))
        en_progress = any(p['path'].contains_point((x, y)) for p in zonas['progress'])
        if en_progress:
            etiquetas.append("Progress" + ("" if en_sem else " (no se mina en el mes)"))
        return {'bloqueos': bloqueos, 'vias': vias, 'en_progress': en_progress,
                'en_sem': en_sem, 'zona': "; ".join(etiquetas) if etiquetas else "Libre"}

    def _leer_ddh_planificacion(self):
        """Relee la hoja DDH del Control de Proceso con las columnas que necesita el planificador
        (A Identificador, B Plataforma, C DDHID, F-I coordenadas/LENGTH, V Status, W Maquina) y
        devuelve (pendientes, compromisos, sin_coordenadas, catalogo, avisos):
        - pendientes: una fila por PLATAFORMA (los gemelos cuentan una vez) con valor en B y sin
          DDHID (C) o sin Status (V) — más las de Status "Plataforma" (construida, esperando
          máquina) y las "Preinicio" que aún no tienen máquina. Una plataforma que en cualquiera
          de sus filas ya está Ejecutada / Perforando / Preinicio con máquina no es pendiente.
        - compromisos: lo que cada máquina tiene en curso (Perforando) o ya asignado (Preinicio);
          determina dónde está cada máquina y cuándo se libera."""
        avisos = []
        ruta = self.ruta_ctrl_proceso
        columnas = ['Identificador', 'Plataforma', 'DDHID', 'ESTE', 'NORTE', 'ELEV', 'LENGTH', 'Status', 'Maquina_DDH']
        try:
            ddh = pd.read_excel(ruta, sheet_name="DDH", header=1, usecols="A,B,C,F,G,H,I,V,W")
            ddh.columns = columnas
        except Exception:
            ddh = pd.read_excel(ruta, sheet_name="DDH", header=1, usecols="A,B,C,F,G,H,I,V")
            ddh.columns = columnas[:-1]
            ddh['Maquina_DDH'] = np.nan
            avisos.append("La hoja DDH no tiene columna W (Maquina): la máquina se toma de los reportes de turno.")

        for col in ('Identificador', 'Plataforma', 'DDHID', 'Status', 'Maquina_DDH'):
            ddh[col] = ddh[col].fillna("").astype(str).str.strip().replace({"nan": "", "NaN": ""})
        for col in ('ESTE', 'NORTE', 'ELEV', 'LENGTH'):
            ddh[col] = pd.to_numeric(ddh[col], errors='coerce')
        ddh = ddh[ddh['Plataforma'] != ""].copy()
        ddh['Status_norm'] = ddh['Status'].map(lambda s: _strip_accents(s).lower())
        ddh['Plat_key'] = ddh['Plataforma'].str.upper().str.replace(r"\s+", "", regex=True)

        # Máquina de respaldo: la que reporta ese sondaje en los reportes de turno (BD_Union_total)
        maquina_reportes = {}
        if hasattr(self, 'BD_Union_total') and {'Identificador', 'Maquina'} <= set(self.BD_Union_total.columns):
            fuente = self.BD_Union_total.dropna(subset=['Maquina'])
            maquina_reportes = dict(zip(fuente['Identificador'].astype(str).str.strip(), fuente['Maquina'].astype(str)))
        faltante_reportes = {}
        if hasattr(self, 'BD_Union_total') and {'Identificador', 'Metro_Faltante'} <= set(self.BD_Union_total.columns):
            fuente = self.BD_Union_total.dropna(subset=['Metro_Faltante'])
            faltante_reportes = dict(zip(fuente['Identificador'].astype(str).str.strip(), fuente['Metro_Faltante']))

        ddh['Maquina'] = ddh['Maquina_DDH']
        sin_maquina = ddh['Maquina'] == ""
        ddh.loc[sin_maquina, 'Maquina'] = ddh.loc[sin_maquina, 'Identificador'].map(maquina_reportes).fillna("")

        activos = ddh[ddh['Status_norm'].isin(("perforando", "preinicio"))]
        compromisos = activos[activos['Maquina'] != ""].copy()
        for _, r in activos[(activos['Maquina'] == "") & (activos['Status_norm'] == "perforando")].iterrows():
            avisos.append(f"Plataforma {r['Plataforma']} ({r['Identificador']}) está Perforando pero sin máquina "
                          f"(columna W vacía y sin reportes): no se usa como posición de ninguna máquina.")
        compromisos['Metro_Faltante'] = compromisos.apply(
            lambda r: faltante_reportes.get(r['Identificador'], r['LENGTH']) if r['Status_norm'] == "perforando" else r['LENGTH'],
            axis=1)

        ocupadas = set(ddh.loc[ddh['Status_norm'] == "ejecutado", 'Plat_key'])
        ocupadas |= set(ddh.loc[ddh['Status_norm'] == "perforando", 'Plat_key'])
        ocupadas |= set(compromisos['Plat_key'])
        descartada = ddh['Status_norm'].map(lambda s: any(s.startswith(p) for p in PLAN_STATUS_DESCARTADO))
        es_candidata = ((ddh['DDHID'] == "") | (ddh['Status'] == "")
                        | ddh['Status_norm'].isin(PLAN_STATUS_PENDIENTE_EXTRA + ("preinicio",)))
        candidatas = ddh[es_candidata & ~descartada & ~ddh['Plat_key'].isin(ocupadas)]

        filas = []
        for _, grupo in candidatas.groupby('Plat_key', sort=False):
            con_coord = grupo.dropna(subset=['ESTE', 'NORTE'])
            base = con_coord.iloc[0] if not con_coord.empty else grupo.iloc[0]
            filas.append({
                'Plataforma': base['Plataforma'],
                'Identificador': ", ".join(i for i in grupo['Identificador'].unique() if i),
                'Status': base['Status'] or "Programado",
                'ESTE': base['ESTE'], 'NORTE': base['NORTE'], 'ELEV': base['ELEV'],
                'LENGTH': grupo['LENGTH'].max(),
            })
        pendientes = pd.DataFrame(filas, columns=['Plataforma', 'Identificador', 'Status', 'ESTE', 'NORTE', 'ELEV', 'LENGTH'])
        sin_coordenadas = pendientes[pendientes[['ESTE', 'NORTE']].isna().any(axis=1)].copy()
        pendientes = pendientes.drop(sin_coordenadas.index).reset_index(drop=True)
        if not sin_coordenadas.empty:
            avisos.append(f"{len(sin_coordenadas)} plataformas pendientes sin coordenadas ESTE/NORTE no se planifican "
                          f"(ver hoja Sin_Coordenadas).")
        pendientes['LENGTH_estimado'] = pendientes['LENGTH'].isna() | (pendientes['LENGTH'] <= 0)
        if pendientes['LENGTH_estimado'].any():
            mediana = pendientes.loc[~pendientes['LENGTH_estimado'], 'LENGTH'].median()
            mediana = mediana if pd.notna(mediana) else 300.0
            pendientes.loc[pendientes['LENGTH_estimado'], 'LENGTH'] = mediana
            avisos.append(f"{int(pendientes['LENGTH_estimado'].sum())} plataformas sin LENGTH: se asumió {mediana:.0f} m (mediana).")

        abortados = ddh[ddh['Status_norm'].str.startswith("abortad")]
        if not abortados.empty:
            avisos.append("Sondajes abortados (sus metros ya cuentan en el avance; no se planifican): " + "; ".join(
                f"{r['Plataforma']} / {r['DDHID']}" for _, r in abortados.iterrows()))
        externos = getattr(self, 'sondajes_externos', None)
        if externos is not None and not externos.empty:
            avisos.append("Ejecutados sin reporte digital (según Control de Proceso, no se planifican): " + "; ".join(
                f"{r['Plataforma']} / {r['Sondaje']} ({r['Metros']:,.0f} m, {r['Maquina']})" for _, r in externos.iterrows()))

        # Catálogo de TODAS las plataformas (una fila por plataforma) con su situación, para
        # validar el plan manual: ahí el usuario puede escribir cualquier plataforma de la hoja.
        pendientes_keys = set(candidatas['Plat_key'])
        ejecutadas = set(ddh.loc[ddh['Status_norm'] == "ejecutado", 'Plat_key'])
        maquina_activa = compromisos.groupby('Plat_key')['Maquina'].first().to_dict()
        filas_cat = []
        for key, grupo in ddh.groupby('Plat_key', sort=False):
            con_coord = grupo.dropna(subset=['ESTE', 'NORTE'])
            base = con_coord.iloc[0] if not con_coord.empty else grupo.iloc[0]
            todos_abortados = bool(grupo['Status_norm'].map(lambda st: st.startswith("abortad")).all())
            situacion = ("Pendiente" if key in pendientes_keys else "Ejecutada" if key in ejecutadas else
                         f"En curso ({maquina_activa[key]})" if key in maquina_activa else
                         "En curso" if key in ocupadas else "Abortada" if todos_abortados else "Descartada")
            filas_cat.append({'Plat_key': key, 'Plataforma': base['Plataforma'],
                              'Identificador': ", ".join(i for i in grupo['Identificador'].unique() if i),
                              'Status': base['Status'] or "Programado", 'ESTE': base['ESTE'], 'NORTE': base['NORTE'],
                              'ELEV': base['ELEV'], 'LENGTH': grupo['LENGTH'].max(), 'Situacion': situacion})
        catalogo = pd.DataFrame(filas_cat).set_index('Plat_key')
        return pendientes, compromisos.reset_index(drop=True), sin_coordenadas, catalogo, avisos

    def _rendimiento_maquinas(self, dias=PLAN_DIAS_RENDIMIENTO):
        """Rendimiento de cada máquina en m/día = metros perforados en los últimos `dias` días
        hasta la fecha de corte (última fecha de los reportes) / días que reportó en esa ventana.
        Solo se usa si hay datos suficientes en la ventana (PLAN_MIN_DIAS_REPORTADOS días con
        reporte y PLAN_MIN_DIAS_CON_AVANCE con metros); si no, su promedio histórico cuando tiene
        historia suficiente (al menos `dias` días con metros) o, si es una máquina nueva, la
        mediana de las máquinas con dato propio. 'Confiable' marca las que tienen dato propio.
        Devuelve (DataFrame, fecha_corte)."""
        df = self.df[['Fecha', 'Maquina', 'Avance Turno']].copy()
        df['Fecha'] = pd.to_datetime(df['Fecha'], errors='coerce').dt.normalize()
        df['Avance Turno'] = pd.to_numeric(df['Avance Turno'], errors='coerce').fillna(0)
        df = df.dropna(subset=['Fecha'])
        df = df[df['Maquina'].isin(self._maquinas_validas(df))]
        corte = df['Fecha'].max()
        desde = corte - pd.Timedelta(days=dias - 1)
        filas = []
        for maquina, grupo in df.groupby('Maquina'):
            diario_ventana = grupo[grupo['Fecha'] >= desde].groupby('Fecha')['Avance Turno'].sum()
            metros, dias_rep, dias_avance = diario_ventana.sum(), len(diario_ventana), int((diario_ventana > 0).sum())
            diario_hist = grupo.groupby('Fecha')['Avance Turno'].sum()
            dias_avance_hist = int((diario_hist > 0).sum())
            rate, confiable = np.nan, True
            if dias_rep >= PLAN_MIN_DIAS_REPORTADOS and dias_avance >= PLAN_MIN_DIAS_CON_AVANCE:
                rate, fuente = metros / dias_rep, f"Últimos {dias} días"
            elif dias_avance_hist >= max(dias, PLAN_MIN_DIAS_CON_AVANCE) and diario_hist.sum() > 0:
                rate = diario_hist.mean()
                fuente = (f"Promedio histórico (ventana con pocos datos: {dias_rep} días reportados, "
                          f"{dias_avance} con avance)")
            else:
                confiable = False
                fuente = (f"Mediana de las demás máquinas (solo {dias_rep} días reportados y {dias_avance} con avance "
                          f"en la ventana; {dias_avance_hist} con avance en total)")
            filas.append({'Maquina': str(maquina), f'Metros_{dias}d': round(metros, 1), 'Dias_Reportados': dias_rep,
                          'Dias_Con_Avance': dias_avance, 'Rendimiento_m_dia': rate, 'Confiable': confiable, 'Fuente': fuente})
        rend = pd.DataFrame(filas)
        if not rend.empty:
            propios = rend.loc[rend['Confiable'], 'Rendimiento_m_dia']
            mediana = propios.median() if not propios.empty else np.nan
            mediana = float(mediana) if pd.notna(mediana) else float(OBJETIVO_DIARIO_M)
            rend.loc[~rend['Confiable'], 'Rendimiento_m_dia'] = mediana
            rend['Rendimiento_m_dia'] = rend['Rendimiento_m_dia'].round(1)
        return rend, corte

    @staticmethod
    def _registrar_ocupacion(ocupacion, vias, ini, fin, maquina, x, y):
        """Anota que `maquina` ocupa (x, y) entre ini y fin: en cada una de las vías que cierra y en la
        lista general (_CLAVE_ZONA) con que se controla la cantidad de máquinas por radio."""
        registro = (ini, fin, maquina, float(x), float(y))
        for via in vias:
            ocupacion.setdefault(via, []).append(registro)
        ocupacion.setdefault(_CLAVE_ZONA, []).append(registro)

    @staticmethod
    def _conflicto_densidad(ini, fin, x, y, maquina, ocupacion):
        """Revisa, durante [ini, fin), cuántas máquinas quedarían juntas si `maquina` trabajara en (x, y).
        Hay conflicto si en algún momento más de PLAN_MAX_MAQUINAS_RADIO máquinas (la nueva incluida)
        quedan dentro de PLAN_RADIO_MAQUINAS_M de la nueva o de alguna otra máquina que a su vez esté
        cerca de la nueva. Devuelve (fecha en que termina la primera máquina que obliga a esperar o None,
        nombres de las otras máquinas que comparten el radio con el punto durante el intervalo)."""
        activas = [o for o in ocupacion.get(_CLAVE_ZONA, []) if o[2] != maquina and o[0] < fin and o[1] > ini]
        if not activas:
            return None, []
        radio = PLAN_RADIO_MAQUINAS_M
        cortes = sorted({ini, fin} | {t for o in activas for t in (o[0], o[1]) if ini < t < fin})
        cercanas, espera = set(), None
        for a, b in zip(cortes[:-1], cortes[1:]):
            en = [o for o in activas if o[0] <= a and o[1] >= b]
            pos = [(x, y)] + [(o[3], o[4]) for o in en]
            cercanas.update(o[2] for o in en if np.hypot(o[3] - x, o[4] - y) <= radio)
            for cx, cy in pos:
                dentro = [k for k, (px, py) in enumerate(pos) if np.hypot(px - cx, py - cy) <= radio]
                if 0 in dentro and len(dentro) > PLAN_MAX_MAQUINAS_RADIO:
                    fin_espera = min(en[k - 1][1] for k in dentro if k > 0)
                    espera = fin_espera if espera is None else min(espera, fin_espera)
        return espera, sorted(cercanas)

    @staticmethod
    def _primer_inicio_factible(t, duracion, bloqueos, vias, ocupacion_vias, x, y, maquina=None):
        """Primera fecha >= t en que el punto (x, y) puede ocuparse `duracion` sin cruzarse con
        una ventana SEM/PERFO que lo contiene, con otra máquina sobre la misma vía a
        <= PLAN_TRAMO_VIA_M (mismo tramo cerrado) ni —si se indica `maquina`— con una concentración de
        más de PLAN_MAX_MAQUINAS_RADIO máquinas en PLAN_RADIO_MAQUINAS_M. Devuelve (fecha, motivo de la
        última espera o "")."""
        s, motivo = t, ""
        for _ in range(10000):
            conflicto = None
            for ini, fin, mot in bloqueos:
                if s < fin and s + duracion > ini:
                    conflicto = (fin, mot)
                    break
            if conflicto is None:
                for via in vias:
                    for ini, fin, maq, xo, yo in ocupacion_vias.get(via, []):
                        if s < fin and s + duracion > ini and np.hypot(x - xo, y - yo) <= PLAN_TRAMO_VIA_M:
                            conflicto = (fin, f"Vía {via} ocupada por {maq}")
                            break
                    if conflicto:
                        break
            if conflicto is None and maquina is not None:
                fin_espera, cercanas = MyApp._conflicto_densidad(s, s + duracion, x, y, maquina, ocupacion_vias)
                if fin_espera is not None:
                    conflicto = (fin_espera, f"Ya hay {PLAN_MAX_MAQUINAS_RADIO} máquinas a <= {PLAN_RADIO_MAQUINAS_M} m "
                                             f"({', '.join(cercanas)})")
            if conflicto is None:
                return s, motivo
            s, motivo = conflicto
        return s, motivo

    def _resolver_rendimientos(self, nombres, rendimiento, avisos):
        """m/día de cada nombre de máquina (columna W o plan manual), emparejado con los nombres
        de los reportes de turno (ej. "YN-1500" -> "JINSHI YN-1500"). Sin reportes -> mediana."""
        rend_por_maquina = dict(zip(rendimiento['Maquina'], rendimiento['Rendimiento_m_dia']))
        propios = rendimiento.loc[rendimiento['Confiable'], 'Rendimiento_m_dia'] if 'Confiable' in rendimiento else rendimiento['Rendimiento_m_dia']
        rate_defecto = float(propios.median()) if not propios.empty else float(OBJETIVO_DIARIO_M)
        nombres = sorted({str(n) for n in nombres if str(n).strip()})
        equivalencias = self._emparejar_nombres_maquina(nombres, list(rend_por_maquina))
        rates = {}
        for nombre in nombres:
            par = equivalencias.get(nombre)
            if par is None:
                avisos.append(f"Máquina '{nombre}' sin reportes de turno: se usa rendimiento mediano {rate_defecto:.1f} m/día.")
                rates[nombre] = rate_defecto
            else:
                rates[nombre] = float(rend_por_maquina[par])
        return rates

    def _estado_inicial_maquinas(self, compromisos, rates, zonas, corte):
        """Cada máquina termina lo que tiene en curso (Perforando) y lo ya asignado (Preinicio);
        ahí queda su posición y su fecha de liberación. Devuelve (maquinas, estado_compromisos,
        ocupacion_vias) — esta última con las vías que esos trabajos mantienen cerradas."""
        inicio_plan = corte + pd.Timedelta(days=1)
        ocupacion_vias, maquinas, filas_comp = {}, {}, []
        orden_estado = {"perforando": 0, "preinicio": 1}
        compromisos = compromisos.assign(_orden=compromisos['Status_norm'].map(orden_estado)).sort_values(['Maquina', '_orden'])
        for maquina, grupo in compromisos.groupby('Maquina', sort=False):
            rate = rates[maquina]
            t, pos, plataforma = inicio_plan, None, ""
            for _, r in grupo.iterrows():
                metros = r['Metro_Faltante'] if pd.notna(r['Metro_Faltante']) else 0.0
                dias_perf = int(np.ceil(metros / rate)) if metros > 0 else 0
                dias = dias_perf + PLAN_DIAS_DESMOVILIZACION + (PLAN_DIAS_INSTALACION if r['Status_norm'] == "preinicio" else 0)
                fin = t + pd.Timedelta(days=dias)
                if pd.notna(r['ESTE']) and pd.notna(r['NORTE']):
                    pos, plataforma = (float(r['ESTE']), float(r['NORTE'])), r['Plataforma']
                    self._registrar_ocupacion(ocupacion_vias, self._restricciones_punto(pos[0], pos[1], zonas)['vias'],
                                              t, fin, maquina, pos[0], pos[1])
                filas_comp.append({'Maquina': maquina, 'Plataforma': r['Plataforma'], 'Identificador': r['Identificador'],
                                   'Estado': r['Status'], 'ESTE': r['ESTE'], 'NORTE': r['NORTE'],
                                   'Metros_Faltantes': round(float(metros), 1), 'Rendimiento_m_dia': rate,
                                   'Dias_Restantes': dias, 'Desde': t.date(), 'Fecha_Liberacion': fin.date()})
                t = fin
            maquinas[maquina] = {'t_libre': t, 'pos': pos, 'plataforma': plataforma, 'rate': rate}
        return maquinas, pd.DataFrame(filas_comp), ocupacion_vias

    @staticmethod
    def _fila_plan(maquina, datos, p, rest, inicio, duracion, dias_perf, distancia, espera=0, motivo="", cercanas=()):
        """Una fila del plan (mismo formato para el plan automático y el manual)."""
        return {
            'Maquina': maquina, 'Plataforma': p['Plataforma'], 'Identificador': p['Identificador'],
            'Status_DDH': p['Status'], 'ESTE': p['ESTE'], 'NORTE': p['NORTE'], 'ELEV': p['ELEV'],
            'LENGTH_m': round(float(p['LENGTH']), 1), 'LENGTH_estimado': bool(p['LENGTH_estimado']),
            'Rendimiento_m_dia': round(datos['rate'], 1), 'Desde_Plataforma': datos['plataforma'],
            'Desde_ESTE': datos['pos'][0], 'Desde_NORTE': datos['pos'][1], 'Distancia_m': round(distancia, 1),
            'Dias_Instalacion': PLAN_DIAS_INSTALACION, 'Dias_Perforacion': round(dias_perf, 1),
            'Dias_Desmovilizacion': PLAN_DIAS_DESMOVILIZACION, 'Dias_Totales': duracion.days,
            'Fecha_Inicio': inicio, 'Fecha_Fin': inicio + duracion - pd.Timedelta(days=1),
            'Espera_dias': espera, 'Motivo_Espera': motivo if espera > 0 else "",
            'Zona': rest['zona'], 'Maquinas_Cercanas': ", ".join(cercanas), 'Conflicto': False, 'Motivo_Conflicto': "", 'Fecha_Sugerida': pd.NaT, 'Ajuste': "",
            'Origen': "Automático", 'Observacion': "",
        }

    def _completar_columnas_plan(self, plan):
        """Numera el plan por fecha de inicio y agrega Mes (de planificación, 26 -> 25, ver _mes_plan), Horizonte y la
        secuencia de cada máquina."""
        plan = plan.sort_values(['Fecha_Inicio', 'Maquina']).reset_index(drop=True)
        plan.insert(0, 'N', np.arange(1, len(plan) + 1))
        plan['Secuencia_Maquina'] = plan.groupby('Maquina').cumcount() + 1
        periodo = plan['Fecha_Inicio'].map(self._mes_plan)
        indice_mes = periodo.map(lambda p: p.ordinal) - periodo.min().ordinal
        plan.insert(1, 'Mes', periodo.map(lambda p: f"{MESES_ES[p.month - 1]} {p.year}"))
        plan.insert(2, 'Horizonte', np.select([indice_mes <= 0, indice_mes <= 2], ["Mes 1", "Meses 2-3"], "Posterior"))
        return plan

    def _asignar_voraz(self, pendientes, maquinas, ocupacion_vias, zonas):
        """Asignación voraz por eventos hasta perforar todos los `pendientes`, partiendo del
        estado de `maquinas` (posición y fecha en que se liberan) y de las vías ya ocupadas:
        la máquina que se libera primero (empate: la de mejor rendimiento) toma el punto libre
        más cercano a su posición (Progress no minado en el mes se ve PLAN_FACTOR_PROGRESS más
        cerca) que pueda ocupar sin esperar; si ninguno está libre ya, el que antes se libere.
        Modifica `maquinas` y `ocupacion_vias` y devuelve las filas del plan."""
        if not maquinas or pendientes.empty:
            return []
        centro = (pendientes['ESTE'].mean(), pendientes['NORTE'].mean())
        for datos in maquinas.values():
            if datos['pos'] is None:
                datos['pos'], datos['plataforma'] = centro, "(sin coordenadas)"
        restricciones = [self._restricciones_punto(r['ESTE'], r['NORTE'], zonas) for _, r in pendientes.iterrows()]
        libres = set(range(len(pendientes)))
        filas = []
        while libres:
            maquina = min(maquinas, key=lambda m: (maquinas[m]['t_libre'], -maquinas[m]['rate']))
            datos = maquinas[maquina]
            mejor = None
            for i in libres:
                p = pendientes.iloc[i]
                dias_perf = float(p['LENGTH']) / datos['rate']
                duracion = pd.Timedelta(days=PLAN_DIAS_INSTALACION + int(np.ceil(dias_perf)) + PLAN_DIAS_DESMOVILIZACION)
                rest = restricciones[i]
                inicio, motivo = self._primer_inicio_factible(datos['t_libre'], duracion, rest['bloqueos'],
                                                              rest['vias'], ocupacion_vias, p['ESTE'], p['NORTE'], maquina)
                distancia = float(np.hypot(p['ESTE'] - datos['pos'][0], p['NORTE'] - datos['pos'][1]))
                costo = distancia * (PLAN_FACTOR_PROGRESS if rest['en_progress'] and not rest['en_sem'] else 1.0)
                cercanas = self._conflicto_densidad(inicio, inicio + duracion, p['ESTE'], p['NORTE'], maquina, ocupacion_vias)[1]
                comparte = bool(cercanas) and PLAN_PREFERIR_UNA_MAQUINA
                # 1) sin esperar, 2) el que antes pueda entrar, 3) sin otra máquina cerca, 4) el más cercano
                clave = (inicio > datos['t_libre'], inicio if inicio > datos['t_libre'] else pd.Timestamp.min, comparte, costo)
                if mejor is None or clave < mejor[0]:
                    mejor = (clave, i, inicio, motivo, duracion, dias_perf, distancia, cercanas)
            _, i, inicio, motivo, duracion, dias_perf, distancia, cercanas = mejor
            p, rest = pendientes.iloc[i], restricciones[i]
            fin = inicio + duracion
            self._registrar_ocupacion(ocupacion_vias, rest['vias'], inicio, fin, maquina, p['ESTE'], p['NORTE'])
            filas.append(self._fila_plan(maquina, datos, p, rest, inicio, duracion, dias_perf, distancia,
                                         espera=(inicio - datos['t_libre']).days, motivo=motivo, cercanas=cercanas))
            datos.update({'t_libre': fin, 'pos': (float(p['ESTE']), float(p['NORTE'])), 'plataforma': p['Plataforma']})
            libres.discard(i)
        return filas

    def _planificar_perforacion(self, pendientes, compromisos, rendimiento, zonas, corte):
        """Plan automático: cada máquina termina lo que tiene en curso y luego se asignan todos
        los puntos pendientes con _asignar_voraz. Días por punto = instalación +
        ceil(LENGTH / rendimiento) + desmovilización. Devuelve (plan, estado_compromisos, avisos)."""
        avisos = []
        rates = self._resolver_rendimientos(compromisos['Maquina'], rendimiento, avisos)
        maquinas, estado_compromisos, ocupacion_vias = self._estado_inicial_maquinas(compromisos, rates, zonas, corte)
        if not maquinas:
            avisos.append("No hay máquinas en Perforando/Preinicio con nombre (columna W): no se puede planificar.")
            return pd.DataFrame(), estado_compromisos, avisos
        filas = self._asignar_voraz(pendientes, maquinas, ocupacion_vias, zonas)
        return self._completar_columnas_plan(pd.DataFrame(filas)), estado_compromisos, avisos

    # ---------------------------------------------------------------- plan manual
    def _exportar_plantilla_plan_manual(self, ruta, pendientes, catalogo, estado_compromisos, rates, plan_base=None):
        """Plantilla Excel para armar el plan a mano (por temas operativos). Hoja Plan_Manual:
        Maquina | Orden | Plataforma | Fecha_Inicio (opcional) | Rendimiento_m_dia (opcional) |
        Observacion. Viene prellenada con la propuesta automática si ya se generó (si no, con los
        puntos pendientes sin máquina). Hojas de referencia con listas desplegables."""
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.worksheet.datavalidation import DataValidation
        # Máquina / Orden quedan VACÍOS: solo se llenan los puntos que se quieren fijar; la propuesta
        # automática va en las columnas Ref_* (solo referencia, no se leen al cargar).
        columnas = ['Maquina', 'Orden', 'Plataforma', 'Fecha_Inicio', 'Rendimiento_m_dia', 'Observacion',
                    'Ref_Maquina_Auto', 'Ref_Orden_Auto', 'Ref_Fecha_Inicio_Auto', 'Ref_Fecha_Fin_Auto', 'Ref_Situacion']
        plantilla = pd.DataFrame({'Plataforma': pendientes['Plataforma'], 'Ref_Situacion': "Pendiente"})
        if plan_base is not None and not plan_base.empty:
            base = plan_base.set_index('Plataforma')
            plantilla['Ref_Maquina_Auto'] = plantilla['Plataforma'].map(base['Maquina'])
            plantilla['Ref_Orden_Auto'] = plantilla['Plataforma'].map(base['Secuencia_Maquina'])
            plantilla['Ref_Fecha_Inicio_Auto'] = plantilla['Plataforma'].map(base['Fecha_Inicio'].dt.date)
            plantilla['Ref_Fecha_Fin_Auto'] = plantilla['Plataforma'].map(base['Fecha_Fin'].dt.date)
            plantilla = plantilla.sort_values(['Ref_Maquina_Auto', 'Ref_Orden_Auto'], na_position='last')
        plantilla = plantilla.reindex(columns=columnas)

        maquinas = (estado_compromisos.groupby('Maquina')
                    .agg(Ubicacion_Actual=('Plataforma', 'last'), Disponible_Desde=('Fecha_Liberacion', 'last'))
                    .reset_index()) if not estado_compromisos.empty else pd.DataFrame(columns=['Maquina', 'Ubicacion_Actual', 'Disponible_Desde'])
        maquinas.insert(1, 'Rendimiento_m_dia', maquinas['Maquina'].map(rates).round(1))
        plataformas = catalogo.reset_index(drop=True)[['Plataforma', 'Identificador', 'Situacion', 'Status', 'ESTE', 'NORTE', 'LENGTH']]
        plataformas = plataformas.assign(_o=plataformas['Situacion'] != "Pendiente").sort_values(['_o', 'Plataforma']).drop(columns='_o')
        instrucciones = pd.DataFrame({'Instrucciones': [
            "1. Complete la hoja Plan_Manual: una fila por punto, con la Máquina y el Orden en que lo perforará.",
            "2. Fecha_Inicio es opcional: si se deja vacía, la máquina entra apenas termina el punto anterior.",
            "   Si se indica, la máquina espera hasta esa fecha (si aún está ocupada, se reprograma y se avisa).",
            "3. Rendimiento_m_dia es opcional: vacío = rendimiento de los últimos 15 días de la máquina.",
            f"4. Días por punto = {PLAN_DIAS_INSTALACION} instalación + LENGTH / rendimiento + {PLAN_DIAS_DESMOVILIZACION} desmovilización.",
            "5. Filas sin Máquina se ignoran. Las columnas Ref_* son solo de referencia (no se leen).",
            "6. Basta con indicar los próximos puntos de las máquinas que quiera fijar (ej. el siguiente de cada una):",
            "   al cargar con 'Cargar Plan Manual' esos puntos se respetan y el resto del plan se completa",
            "   automáticamente desde donde y cuando cada máquina los termina.",
            "7. Si un punto manual no se puede ingresar (cruce con SEM / PERFO en sus fechas, vía cerrada por otra",
            "   máquina, ya ejecutado, etc.) no se considera: se reprograma automáticamente y el motivo queda en la",
            "   hoja Manual_No_Considerado del Excel generado.",
            "Hojas de referencia: Maquinas (rendimiento y fecha en que se liberan) y Plataformas (situación de cada una).",
        ]})

        with pd.ExcelWriter(ruta, engine='openpyxl') as writer:
            plantilla.to_excel(writer, sheet_name='Plan_Manual', index=False)
            instrucciones.to_excel(writer, sheet_name='Instrucciones', index=False)
            maquinas.to_excel(writer, sheet_name='Maquinas', index=False)
            plataformas.to_excel(writer, sheet_name='Plataformas', index=False)
            wb = writer.book
            for hoja in wb.worksheets:
                for celda in hoja[1]:
                    celda.font = Font(bold=True, color='FFFFFF')
                    celda.fill = PatternFill('solid', fgColor='1F4E78')
                    celda.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                for columna in hoja.columns:
                    largo = max(len(str(c.value)) if c.value is not None else 0 for c in columna)
                    hoja.column_dimensions[columna[0].column_letter].width = min(max(12, largo + 2), 100)
                hoja.freeze_panes = 'A2'
            hoja = wb['Plan_Manual']
            ultima = max(hoja.max_row, 2) + 200
            ref = PatternFill('solid', fgColor='EDEDED')
            for fila in hoja.iter_rows(min_row=2, max_row=ultima):
                fila[3].number_format = 'DD/MM/YYYY'
                for k, celda in enumerate(fila[6:11], start=6):
                    celda.fill = ref
                    if k in (8, 9):  # Ref_Fecha_Inicio_Auto / Ref_Fecha_Fin_Auto
                        celda.number_format = 'DD/MM/YYYY'
            for rango, origen, n in (("A2:A%d" % ultima, 'Maquinas', len(maquinas)), ("C2:C%d" % ultima, 'Plataformas', len(plataformas))):
                if n:
                    validacion = DataValidation(type="list", formula1=f"={origen}!$A$2:$A${n + 1}", allow_blank=True,
                                                errorStyle='warning', showErrorMessage=True,
                                                error=f"No está en la hoja {origen}; se validará al cargar el plan.")
                    hoja.add_data_validation(validacion)
                    validacion.add(rango)

    def _leer_plan_manual(self, ruta):
        """Lee la hoja Plan_Manual (o la primera hoja) del Excel llenado por el usuario."""
        hojas = pd.ExcelFile(ruta).sheet_names
        df = pd.read_excel(ruta, sheet_name='Plan_Manual' if 'Plan_Manual' in hojas else hojas[0])
        claves = {'maquina': 'Maquina', 'orden': 'Orden', 'plataforma': 'Plataforma', 'fecha_inicio': 'Fecha_Inicio',
                  'fecha inicio': 'Fecha_Inicio', 'rendimiento_m_dia': 'Rendimiento_m_dia', 'rendimiento': 'Rendimiento_m_dia',
                  'observacion': 'Observacion'}
        df = df.rename(columns=lambda c: claves.get(_strip_accents(str(c)).strip().lower(), c))
        faltan = {'Maquina', 'Plataforma'} - set(df.columns)
        if faltan:
            raise ValueError(f"El plan manual no tiene las columnas: {', '.join(sorted(faltan))}")
        for col in ('Orden', 'Fecha_Inicio', 'Rendimiento_m_dia', 'Observacion'):
            if col not in df.columns:
                df[col] = np.nan
        df['Fila_Excel'] = df.index + 2
        for col in ('Maquina', 'Plataforma', 'Observacion'):
            df[col] = df[col].fillna("").astype(str).str.strip().replace({"nan": ""})
        df['Orden'] = pd.to_numeric(df['Orden'], errors='coerce')
        df['Fecha_Inicio'] = pd.to_datetime(df['Fecha_Inicio'], errors='coerce', dayfirst=True).dt.normalize()
        df['Rendimiento_m_dia'] = pd.to_numeric(df['Rendimiento_m_dia'], errors='coerce')
        return df[(df['Maquina'] != "") & (df['Plataforma'] != "")].reset_index(drop=True)

    @staticmethod
    def _clave_plataforma(nombre):
        return str(nombre).upper().replace(" ", "")

    def _aplicar_plan_manual(self, manual, catalogo, pendientes, compromisos, rendimiento, zonas, corte):
        """Plan manual + completado automático:
        1) Los puntos del plan manual se toman como los PRÓXIMOS movimientos de cada máquina
           (en su orden), con fechas según el rendimiento (o el indicado en la fila) y
           1 día de instalación + 1 de desmovilización. Se evalúan en orden cronológico.
        2) Un punto manual que no se puede ingresar (su ocupación se cruza con un SEM / PERFO
           que lo contiene en sus fechas, o con otra máquina en el mismo tramo de vía) o que no
           es válido (no existe, ya ejecutado, en curso, repetido, sin coordenadas) NO se
           considera: la máquina sigue con su siguiente punto y la plataforma vuelve a la cola.
        3) El resto de puntos pendientes se completa con el plan automático, partiendo de donde
           y cuando cada máquina termina sus puntos manuales.
        Devuelve (plan, estado_compromisos, no_considerados, avisos)."""
        avisos, no_considerados, filas = [], [], []
        rates = self._resolver_rendimientos(list(compromisos['Maquina']) + list(manual['Maquina']), rendimiento, avisos)
        maquinas, estado_compromisos, ocupacion_vias = self._estado_inicial_maquinas(compromisos, rates, zonas, corte)
        inicio_plan = corte + pd.Timedelta(days=1)
        mediana_len = catalogo['LENGTH'].median()
        mediana_len = float(mediana_len) if pd.notna(mediana_len) else 300.0
        un_dia = pd.Timedelta(days=1)

        def descartar(fila, motivo, key=None):
            no_considerados.append({'Fila_Excel': fila['Fila_Excel'], 'Maquina': fila['Maquina'], 'Orden': fila['Orden'],
                                    'Plataforma': fila['Plataforma'], 'Motivo': motivo, '_key': key})

        # 1) Validación de cada fila y cola de puntos manuales por máquina
        colas, usadas = {}, set()
        manual = manual.assign(_orden=manual['Orden'].fillna(np.inf)).sort_values(['Maquina', '_orden', 'Fila_Excel'])
        for _, fila in manual.iterrows():
            key = self._clave_plataforma(fila['Plataforma'])
            if key not in catalogo.index:
                descartar(fila, "La plataforma no existe en la hoja DDH")
                continue
            cat = catalogo.loc[key]
            if key in usadas:
                descartar(fila, "Plataforma repetida en el plan manual (se usó la primera fila)")
                continue
            if cat['Situacion'] == "Ejecutada":
                descartar(fila, "La plataforma ya está Ejecutada", key)
                continue
            if cat['Situacion'].startswith("En curso"):
                descartar(fila, f"La plataforma ya está {cat['Situacion']}", key)
                continue
            if cat['Situacion'] in ("Abortada", "Descartada"):
                descartar(fila, f"La plataforma está {cat['Situacion']}: no es un punto a perforar", key)
                continue
            if pd.isna(cat['ESTE']) or pd.isna(cat['NORTE']):
                descartar(fila, "La plataforma no tiene coordenadas ESTE/NORTE", key)
                continue
            usadas.add(key)
            colas.setdefault(fila['Maquina'], []).append((fila, key, cat))
            if fila['Maquina'] not in maquinas:
                maquinas[fila['Maquina']] = {'t_libre': inicio_plan, 'pos': None, 'plataforma': "(ingreso)",
                                             'rate': rates[fila['Maquina']]}
                avisos.append(f"Máquina '{fila['Maquina']}' no está Perforando/Preinicio en la hoja DDH: se asume "
                              f"disponible desde {inicio_plan:%d/%m/%Y}.")

        # 2) Simulación cronológica: siempre se evalúa el próximo punto manual que antes empezaría
        aceptadas = set()
        while any(colas.values()):
            candidatos = []
            for maquina, cola in colas.items():
                if cola:
                    fila = cola[0][0]
                    inicio = maquinas[maquina]['t_libre']
                    if pd.notna(fila['Fecha_Inicio']) and fila['Fecha_Inicio'] > inicio:
                        inicio = fila['Fecha_Inicio']
                    candidatos.append((inicio, maquina))
            inicio, maquina = min(candidatos)
            fila, key, cat = colas[maquina].pop(0)
            datos = maquinas[maquina]
            ajuste = ""
            if pd.notna(fila['Fecha_Inicio']) and fila['Fecha_Inicio'] < datos['t_libre']:
                ajuste = (f"Fecha pedida {fila['Fecha_Inicio']:%d/%m/%Y} no es posible: {maquina} sigue en "
                          f"{datos['plataforma']} hasta el {datos['t_libre'] - un_dia:%d/%m/%Y}; ingresa el {inicio:%d/%m/%Y}.")
            x, y = float(cat['ESTE']), float(cat['NORTE'])
            estimado = pd.isna(cat['LENGTH']) or cat['LENGTH'] <= 0
            p = {'Plataforma': cat['Plataforma'], 'Identificador': cat['Identificador'], 'Status': cat['Status'],
                 'ESTE': x, 'NORTE': y, 'ELEV': cat['ELEV'], 'LENGTH': mediana_len if estimado else float(cat['LENGTH']),
                 'LENGTH_estimado': estimado}
            rate = float(fila['Rendimiento_m_dia']) if pd.notna(fila['Rendimiento_m_dia']) and fila['Rendimiento_m_dia'] > 0 else datos['rate']
            dias_perf = p['LENGTH'] / rate
            duracion = pd.Timedelta(days=PLAN_DIAS_INSTALACION + int(np.ceil(dias_perf)) + PLAN_DIAS_DESMOVILIZACION)
            fin = inicio + duracion
            rest = self._restricciones_punto(x, y, zonas)
            motivos = [f"{mot} se cruza con la ocupación prevista {inicio:%d/%m}-{fin - un_dia:%d/%m}"
                       for b_ini, b_fin, mot in rest['bloqueos'] if inicio < b_fin and fin > b_ini]
            for via in rest['vias']:
                for o_ini, o_fin, o_maq, ox, oy in ocupacion_vias.get(via, []):
                    distancia_via = float(np.hypot(x - ox, y - oy))
                    if o_maq != maquina and inicio < o_fin and fin > o_ini and distancia_via <= PLAN_TRAMO_VIA_M:
                        motivos.append(f"vía {via} cerrada por {o_maq} ({o_ini:%d/%m}-{o_fin - un_dia:%d/%m}, a {distancia_via:.0f} m)")
            fin_densidad, cercanas = self._conflicto_densidad(inicio, fin, x, y, maquina, ocupacion_vias)
            if fin_densidad is not None:
                motivos.append(f"ya habría más de {PLAN_MAX_MAQUINAS_RADIO} máquinas a <= {PLAN_RADIO_MAQUINAS_M} m "
                               f"({', '.join(cercanas)}) entre el {inicio:%d/%m} y el {fin - un_dia:%d/%m}")
            if motivos:
                descartar(fila, "No se puede ingresar: " + "; ".join(motivos), key)
                continue
            if datos['pos'] is None:
                datos['pos'] = (x, y)
            fila_plan = self._fila_plan(maquina, dict(datos, rate=rate), p, rest, inicio, duracion, dias_perf,
                                        float(np.hypot(x - datos['pos'][0], y - datos['pos'][1])),
                                        espera=(inicio - datos['t_libre']).days,
                                        motivo="Fecha indicada en el plan manual" if inicio > datos['t_libre'] else "",
                                        cercanas=cercanas)
            fila_plan.update({'Origen': "Manual", 'Ajuste': ajuste, 'Observacion': fila['Observacion'], 'Orden_Manual': fila['Orden']})
            filas.append(fila_plan)
            self._registrar_ocupacion(ocupacion_vias, rest['vias'], inicio, fin, maquina, x, y)
            datos.update({'t_libre': fin, 'pos': (x, y), 'plataforma': cat['Plataforma']})
            aceptadas.add(key)

        # 3) Completar con el plan automático el resto de puntos pendientes
        restantes = pendientes[~pendientes['Plataforma'].map(self._clave_plataforma).isin(aceptadas)].reset_index(drop=True)
        if not maquinas and not restantes.empty:
            avisos.append("No hay máquinas para completar el plan automático.")
        filas += self._asignar_voraz(restantes, maquinas, ocupacion_vias, zonas)
        if not filas:
            return pd.DataFrame(), estado_compromisos, pd.DataFrame(no_considerados), avisos
        plan = self._completar_columnas_plan(pd.DataFrame(filas))

        # 4) Qué pasó con cada punto manual no considerado
        por_clave = {self._clave_plataforma(r['Plataforma']): r for _, r in plan.iterrows()}
        for nc in no_considerados:
            r = por_clave.get(nc['_key'])
            if r is not None and r['Origen'] != "Manual":
                nc['Resultado'] = (f"Reprogramado automáticamente: N° {r['N']}, {r['Maquina']}, "
                                   f"{r['Fecha_Inicio']:%d/%m/%Y} a {r['Fecha_Fin']:%d/%m/%Y}")
                plan.loc[plan['N'] == r['N'], 'Observacion'] = (
                    f"Reemplaza punto manual ({nc['Maquina']}, orden {nc['Orden']:g}): {nc['Motivo']}"
                    if pd.notna(nc['Orden']) else f"Reemplaza punto manual ({nc['Maquina']}): {nc['Motivo']}")
            elif r is not None:
                nc['Resultado'] = f"Queda en el plan manual de {r['Maquina']} (N° {r['N']})"
            else:
                nc['Resultado'] = "No se programa (no es un punto pendiente)"
        no_considerados = pd.DataFrame(no_considerados, columns=['Fila_Excel', 'Maquina', 'Orden', 'Plataforma', 'Motivo',
                                                                 'Resultado', '_key']).drop(columns='_key')
        return plan, estado_compromisos, no_considerados, avisos

    # ---------------------------------------------------------------- ploteo
    def _dibujar_plan_perforacion(self, ax, plan, compromisos, zonas, fontsize=7):
        """Dibuja el plan: topografía, zonas (Progress, cada SEM, PERFO, Vías), sondajes
        ejecutados, posición actual de cada máquina, puntos numerados y flechas con la secuencia
        de cada máquina. Devuelve una lista de (capa, mes, artista) para poder activar/desactivar
        capas y filtrar por mes en la vista interactiva (mes = None: no depende del mes)."""
        from matplotlib.patches import Patch
        from matplotlib.collections import LineCollection
        capas = []

        def registrar(capa, artistas, mes=None):
            capas.extend((capa, mes, a) for a in (artistas if isinstance(artistas, (list, tuple)) else [artistas]))

        registrar('Topografía', self._dibujar_topografia(ax))
        handles = []
        for poligono in zonas['progress']:
            registrar('Progress', ax.fill(poligono['pts'][:, 0], poligono['pts'][:, 1], facecolor='#D9B38C', alpha=0.25,
                                          edgecolor='#A0522D', lw=0.5, zorder=1.5))
        if zonas['progress']:
            handles.append(Patch(facecolor='#D9B38C', alpha=0.5, edgecolor='#A0522D', label='Progress (volado)'))
        colores_sem = plt.cm.tab10.colors
        for k, sem in enumerate(sorted(zonas['sem'], key=lambda z: z['inicio'])):
            color = colores_sem[k % len(colores_sem)]
            capa = f"{sem['nombre']} ({sem['inicio']:%d/%m}-{sem['fin']:%d/%m})"
            for poligono in sem['poligonos']:
                registrar(capa, ax.fill(poligono['pts'][:, 0], poligono['pts'][:, 1], facecolor=color, alpha=0.28,
                                        edgecolor=color, lw=0.7, zorder=1.6))
            handles.append(Patch(facecolor=color, alpha=0.4, edgecolor=color,
                                 label=f"{sem['nombre']} minado {sem['inicio']:%d/%m}-{sem['fin']:%d/%m}"))
        for perfo in sorted(zonas['perfo'], key=lambda z: z['inicio']):
            capa = f"PERFO ({perfo['inicio']:%d/%m}-{perfo['fin']:%d/%m})"
            for poligono in perfo['poligonos']:
                registrar(capa, ax.fill(poligono['pts'][:, 0], poligono['pts'][:, 1], facecolor='none', edgecolor='#C00000',
                                        hatch='///', lw=0.9, zorder=1.7))
            handles.append(Patch(facecolor='none', edgecolor='#C00000', hatch='///',
                                 label=f"PERFO {perfo['inicio']:%d/%m}-{perfo['fin']:%d/%m}"))
        if zonas['vias']:
            registrar('Vías', ax.add_collection(LineCollection([via['pts'] for via in zonas['vias']], colors='#1F5FBF',
                                                               lw=0.9, zorder=1.8)))
            handles.append(Line2D([], [], color='#1F5FBF', lw=1.5, label=f'Vías (1 máquina por tramo de {PLAN_TRAMO_VIA_M} m)'))

        if hasattr(self, 'BD_Union_total') and 'Estado' in self.BD_Union_total.columns:
            ejecutados = self.BD_Union_total[self.BD_Union_total['Estado'] == 'Ejecutado'].dropna(subset=['ESTE', 'NORTE'])
            registrar('Ejecutados', ax.scatter(ejecutados['ESTE'], ejecutados['NORTE'], s=10, c='#7FBF7F', zorder=2))
            handles.append(Line2D([], [], marker='o', ls='', color='#7FBF7F', label='Ejecutado'))

        nombres = sorted(set(plan['Maquina']) | set(compromisos['Maquina'] if not compromisos.empty else []))
        colores = self._color_map_por_categoria(nombres, saturacion=0.8, brillo=0.8)
        if not compromisos.empty:
            actuales = compromisos.dropna(subset=['ESTE', 'NORTE']).groupby('Maquina').last()
            for maquina, r in actuales.iterrows():
                registrar('Máquinas (posición actual)', [
                    ax.scatter(r['ESTE'], r['NORTE'], marker='s', s=110, color=colores[maquina], edgecolor='black', lw=1.2, zorder=6),
                    ax.text(r['ESTE'], r['NORTE'] - 22, f"{maquina}\n{r['Plataforma']} (libre {r['Fecha_Liberacion']:%d/%m})",
                            fontsize=fontsize, ha='center', va='top', fontweight='bold', zorder=7,
                            bbox=dict(boxstyle='round,pad=0.2', fc='white', ec=colores[maquina], alpha=0.85))])
            handles.append(Line2D([], [], marker='s', ls='', color='gray', mec='black', label='Posición actual máquina'))

        for maquina in nombres:
            handles.append(Line2D([], [], color=colores[maquina], lw=2, marker='o', label=maquina))
        hay_conflictos = 'Conflicto' in plan.columns and plan['Conflicto'].any()
        for _, r in plan.iterrows():
            color, mes = colores[r['Maquina']], r['Mes']
            conflicto = bool(r.get('Conflicto', False))
            registrar('Flechas', ax.annotate("", xy=(r['ESTE'], r['NORTE']), xytext=(r['Desde_ESTE'], r['Desde_NORTE']),
                                             arrowprops=dict(arrowstyle='-|>', color=color, lw=1.4, shrinkA=7, shrinkB=9,
                                                             mutation_scale=12), zorder=3), mes)
            registrar('Puntos', [ax.scatter(r['ESTE'], r['NORTE'], s=170, color=color, zorder=4,
                                            edgecolor='red' if conflicto else 'black', lw=2.6 if conflicto else 0.8),
                                 ax.text(r['ESTE'], r['NORTE'], str(r['N']), fontsize=fontsize, ha='center', va='center',
                                         color='white', fontweight='bold', zorder=5)], mes)
            # Etiqueta corta (las plataformas están a ~60 m): el color ya indica la máquina y las
            # fechas van en el Excel / en el hover de la vista interactiva.
            registrar('Etiquetas', ax.text(r['ESTE'] + 13, r['NORTE'] + 6,
                                           f"{r['Plataforma']} · {r['Dias_Totales']} d" + (" (M)" if r.get('Origen') == "Manual" else "")
                                           + (" ⚠" if conflicto else ""),
                                           fontsize=fontsize - 1, ha='left', va='bottom', zorder=5, clip_on=True,
                                           color='#C00000' if conflicto else '#222222',
                                           fontweight='bold' if conflicto else 'normal'), mes)
        if hay_conflictos:
            handles.append(Line2D([], [], marker='o', ls='', color='white', mec='red', mew=2.5, ms=9,
                                  label='No podrá ingresar (conflicto)'))

        xs = list(plan['ESTE']) + list(plan['Desde_ESTE'])
        ys = list(plan['NORTE']) + list(plan['Desde_NORTE'])
        if xs:
            margen = max(np.ptp(xs), np.ptp(ys)) * 0.08 + 80
            ax.set_xlim(min(xs) - margen, max(xs) + margen)
            ax.set_ylim(min(ys) - margen, max(ys) + margen)
        ax.set_aspect('equal', adjustable='box')
        ax.ticklabel_format(useOffset=False, style='plain')
        ax.set_xlabel('ESTE (m)')
        ax.set_ylabel('NORTE (m)')
        ax.grid(True, ls=':', alpha=0.4)
        ax.legend(handles=handles, loc='upper left', bbox_to_anchor=(1.01, 1), fontsize=8, frameon=False)
        return capas

    def _render_plan_png(self, plan, compromisos, zonas, ruta_png, titulo="Plan de Perforación"):
        fig, ax = plt.subplots(figsize=(18, 12))
        self._dibujar_plan_perforacion(ax, plan, compromisos, zonas, fontsize=7)
        ax.set_title(f"{titulo} — {plan['Fecha_Inicio'].min():%d/%m/%Y} a {plan['Fecha_Fin'].max():%d/%m/%Y}",
                     fontweight='bold', fontsize=14)
        fig.savefig(ruta_png, dpi=140, bbox_inches='tight')
        plt.close(fig)

    def _plot_plan_interactivo(self, plan, compromisos, zonas, titulo="Plan de Perforación"):
        """Vista interactiva: filtro por mes (RadioButtons) + capas activables (CheckButtons) +
        detalle de cada punto al pasar el mouse."""
        from matplotlib.widgets import RadioButtons
        fig, ax = plt.subplots(figsize=(17, 10))
        plt.subplots_adjust(left=0.19, right=0.80, top=0.94, bottom=0.06)
        capas = self._dibujar_plan_perforacion(ax, plan, compromisos, zonas, fontsize=7)
        nombres_capas = list(dict.fromkeys(capa for capa, _, _ in capas))
        meses = list(dict.fromkeys(mes for _, mes, _ in capas if mes))
        estado = {'mes': 'Todos', 'capas': {c: True for c in nombres_capas}}
        plantilla_titulo = titulo + " — {}"
        ax.set_title(plantilla_titulo.format("todos los meses"), fontweight='bold')

        opciones = ['Todos'] + meses
        alto_radio = 0.032 * len(opciones) + 0.02
        ax_radio = fig.add_axes([0.01, 0.93 - alto_radio, 0.14, alto_radio])
        ax_radio.set_title('Mes', fontsize=9, fontweight='bold')
        self.radio_plan_mes = RadioButtons(ax_radio, opciones, active=0)
        alto_check = min(0.03 * len(nombres_capas) + 0.02, 0.85 - alto_radio - 0.06)
        ax_check = fig.add_axes([0.01, 0.93 - alto_radio - 0.05 - alto_check, 0.14, alto_check])
        ax_check.set_title('Capas', fontsize=9, fontweight='bold')
        self.check_plan_capas = CheckButtons(ax_check, nombres_capas, [True] * len(nombres_capas))
        for etiqueta in self.check_plan_capas.labels:
            etiqueta.set_fontsize(8)
        for etiqueta in self.radio_plan_mes.labels:
            etiqueta.set_fontsize(8)

        def refrescar():
            for capa, mes, artista in capas:
                artista.set_visible(estado['capas'][capa] and (mes is None or estado['mes'] in ('Todos', mes)))
            ax.set_title(plantilla_titulo.format("todos los meses" if estado['mes'] == 'Todos' else estado['mes']),
                         fontweight='bold')
            fig.canvas.draw_idle()

        def al_elegir_mes(opcion):
            estado['mes'] = opcion
            refrescar()

        def al_marcar_capa(capa):
            estado['capas'][capa] = not estado['capas'][capa]
            refrescar()

        self.radio_plan_mes.on_clicked(al_elegir_mes)
        self.check_plan_capas.on_clicked(al_marcar_capa)
        try:
            cursor = mplcursors.cursor([a for capa, _, a in capas if capa == 'Puntos' and hasattr(a, 'get_offsets')], hover=True)
            puntos = {(round(r['ESTE'], 1), round(r['NORTE'], 1)): r for _, r in plan.iterrows()}

            def al_pasar(sel):
                x, y = sel.artist.get_offsets()[sel.index]
                r = puntos.get((round(x, 1), round(y, 1)))
                if r is None:
                    return
                texto = (f"N° {r['N']} — {r['Plataforma']} [{r.get('Origen', 'Automático')}]\nMáquina: {r['Maquina']} ({r['Rendimiento_m_dia']:.1f} m/día)\n"
                         f"LENGTH: {r['LENGTH_m']:.0f} m | {r['Dias_Totales']} d (1+{r['Dias_Perforacion']}+1)\n"
                         f"{r['Fecha_Inicio']:%d/%m/%Y} → {r['Fecha_Fin']:%d/%m/%Y}\nDesde: {r['Desde_Plataforma']} ({r['Distancia_m']:.0f} m)\n"
                         f"Zona: {r['Zona']}")
                if r.get('Maquinas_Cercanas'):
                    texto += f"\nMáquinas a <= {PLAN_RADIO_MAQUINAS_M} m: {r['Maquinas_Cercanas']}"
                if r['Espera_dias']:
                    texto += f"\nEspera {r['Espera_dias']} d: {r['Motivo_Espera']}"
                if r.get('Ajuste'):
                    texto += f"\n{r['Ajuste']}"
                if r.get('Observacion'):
                    texto += f"\n{r['Observacion']}"
                if r.get('Conflicto'):
                    texto += f"\n⚠ {r['Motivo_Conflicto']}"
                    if pd.notna(r.get('Fecha_Sugerida')):
                        texto += f"\nPrimera fecha factible: {r['Fecha_Sugerida']:%d/%m/%Y}"
                sel.annotation.set_text(texto)
            cursor.connect("add", al_pasar)
            self.cursor_plan = cursor
        except Exception as e:
            print(f"Hover del plan no disponible: {e}")
        plt.show()

    # ---------------------------------------------------------------- Excel + Gantt
    @staticmethod
    def _hex_color(rgb, aclarar=0.0):
        r, g, b = (int(round((c + (1 - c) * aclarar) * 255)) for c in rgb[:3])
        return f"{r:02X}{g:02X}{b:02X}"

    def _escribir_gantt(self, wb, plan, compromisos, zonas, posicion=0):
        """Hoja Gantt: fechas en columnas (fila de meses + día + día de la semana), una fila por
        máquina con sus puntos (I = instalación, D = desmovilización, en gris lo que ya tiene en
        curso, en rojo los puntos con conflicto) y, debajo, las ventanas de SEM / PERFO."""
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        ws = wb.create_sheet('Gantt', posicion)
        un_dia = pd.Timedelta(days=1)
        inicios = list(plan['Fecha_Inicio'])
        finales = list(plan['Fecha_Fin'])
        if not compromisos.empty:
            inicios += list(pd.to_datetime(compromisos['Desde']))
            finales += list(pd.to_datetime(compromisos['Fecha_Liberacion']) - un_dia)
        desde, hasta = min(inicios).normalize(), max(finales).normalize()
        dias = pd.date_range(desde, hasta)
        col0 = 4
        col_de = lambda f: col0 + (pd.Timestamp(f).normalize() - desde).days
        ultima_col = col0 + len(dias) - 1
        fino = Side(style='thin', color='BFBFBF')
        borde = Border(left=fino, right=fino, top=fino, bottom=fino)
        centrado = Alignment(horizontal='center', vertical='center', wrap_text=True)

        ws.cell(1, 1, f"Diagrama de Gantt — Plan de Perforación ({desde:%d/%m/%Y} a {hasta:%d/%m/%Y})").font = Font(bold=True, size=14)
        for c, texto in ((1, 'Máquina'), (2, 'm/día'), (3, 'Puntos')):
            ws.merge_cells(start_row=2, start_column=c, end_row=4, end_column=c)
            celda = ws.cell(2, c, texto)
            celda.font, celda.alignment = Font(bold=True, color='FFFFFF'), centrado
            celda.fill = PatternFill('solid', fgColor='1F4E78')
        cabecera = PatternFill('solid', fgColor='1F4E78')
        domingo = PatternFill('solid', fgColor='D9D9D9')
        # Encabezado de meses = meses de PLANIFICACIÓN (26 -> 25), los mismos con que se cuentan los puntos del plan
        periodos_dia = pd.Series([self._mes_plan(d) for d in dias], index=dias)
        grupos_mes = []
        for periodo, grupo in periodos_dia.groupby(periodos_dia, sort=False):
            c1, c2 = col_de(grupo.index[0]), col_de(grupo.index[-1])
            grupos_mes.append((periodo, c1, c2))
            if c2 > c1:
                ws.merge_cells(start_row=2, start_column=c1, end_row=2, end_column=c2)
            celda = ws.cell(2, c1, f"{MESES_ES[periodo.month - 1]} {periodo.year}  ({grupo.index[0]:%d/%m} - {grupo.index[-1]:%d/%m})")
            celda.font, celda.fill, celda.alignment = Font(bold=True, color='FFFFFF'), cabecera, centrado
        letras = "LMMJVSD"
        for dia in dias:
            c = col_de(dia)
            for fila, valor in ((3, dia.day), (4, letras[dia.dayofweek])):
                celda = ws.cell(fila, c, valor)
                celda.font, celda.alignment, celda.border = Font(size=8, bold=fila == 3), centrado, borde
                if dia.dayofweek == 6:
                    celda.fill = domingo
            ws.column_dimensions[get_column_letter(c)].width = 3.4

        nombres = sorted(set(plan['Maquina']) | set(compromisos['Maquina'] if not compromisos.empty else []))
        colores = self._color_map_por_categoria(nombres, saturacion=0.8, brillo=0.8)
        # Rayado rojo (no sólido) para que no se confunda con una máquina de color rojizo.
        conflicto_fill = PatternFill('lightUp', fgColor='FF0000', bgColor='FFE5E5')
        curso_fill = PatternFill('solid', fgColor='BFBFBF')
        espera_fill = PatternFill('solid', fgColor='FFF2CC')

        def barra(fila, f_ini, f_fin, texto, relleno, fuente=None):
            c1, c2 = col_de(f_ini), col_de(f_fin)
            for c in range(c1, c2 + 1):
                ws.cell(fila, c).fill = relleno
                ws.cell(fila, c).border = borde
            if c2 > c1:
                ws.merge_cells(start_row=fila, start_column=c1, end_row=fila, end_column=c2)
            celda = ws.cell(fila, c1, texto)
            celda.alignment = centrado
            celda.font = fuente or Font(size=8, bold=True)

        fila = 5
        for maquina in nombres:
            sub = plan[plan['Maquina'] == maquina]
            ws.cell(fila, 1, maquina).font = Font(bold=True)
            rate = sub['Rendimiento_m_dia'].iloc[0] if not sub.empty else compromisos.loc[compromisos['Maquina'] == maquina, 'Rendimiento_m_dia'].iloc[0]
            ws.cell(fila, 2, round(float(rate), 1))
            ws.cell(fila, 3, len(sub))
            for c in (1, 2, 3):
                ws.cell(fila, c).alignment, ws.cell(fila, c).border = centrado, borde
            fuerte = PatternFill('solid', fgColor=self._hex_color(colores[maquina], 0.25))
            suave = PatternFill('solid', fgColor=self._hex_color(colores[maquina], 0.7))
            if not compromisos.empty:
                for _, r in compromisos[compromisos['Maquina'] == maquina].iterrows():
                    f_ini, f_fin = pd.Timestamp(r['Desde']), pd.Timestamp(r['Fecha_Liberacion']) - un_dia
                    if f_fin >= f_ini:
                        barra(fila, f_ini, f_fin, f"{r['Plataforma']} ({r['Estado']})", curso_fill, Font(size=8, italic=True))
            for _, r in sub.iterrows():
                conflicto = bool(r.get('Conflicto', False))
                f_ini, f_fin = r['Fecha_Inicio'], r['Fecha_Fin']
                # Hueco entre que la máquina se libera y entra al punto: se rotula con su motivo
                # (fecha indicada en el plan manual, ventana SEM/PERFO o vía ocupada por otra máquina).
                espera = int(r.get('Espera_dias', 0) or 0)
                if espera > 0:
                    motivo = str(r.get('Motivo_Espera') or "").strip() or "sin detalle"
                    barra(fila, f_ini - pd.Timedelta(days=espera), f_ini - un_dia,
                          f"Espera {espera} d: {motivo}", espera_fill, Font(size=7, italic=True, color='7F6000'))
                n_inst, n_desm = int(r['Dias_Instalacion']), int(r['Dias_Desmovilizacion'])
                perf_ini, perf_fin = f_ini + pd.Timedelta(days=n_inst), f_fin - pd.Timedelta(days=n_desm)
                for k in range(n_inst):
                    barra(fila, f_ini + pd.Timedelta(days=k), f_ini + pd.Timedelta(days=k), "I", conflicto_fill if conflicto else suave, Font(size=7))
                for k in range(n_desm):
                    dia = f_fin - pd.Timedelta(days=k)
                    barra(fila, dia, dia, "D", conflicto_fill if conflicto else suave, Font(size=7))
                if perf_fin >= perf_ini:
                    manual = " (M)" if r.get('Origen') == "Manual" else ""
                    texto = f"{'⚠ ' if conflicto else ''}{r['N']}. {r['Plataforma']}{manual} ({r['LENGTH_m']:.0f} m)"
                    barra(fila, perf_ini, perf_fin, texto, conflicto_fill if conflicto else fuerte,
                          Font(size=8, bold=True, color='C00000' if conflicto else '000000'))
            ws.row_dimensions[fila].height = 34
            fila += 1

        # Puntos que EMPIEZAN en cada mes (así se cuentan en Plan_Completo / Resumen_Mensual): las barras que cruzan de un
        # mes a otro se cuentan solo en el mes en que inician.
        ws.cell(fila, 1, "Puntos que inician en el mes").font = Font(bold=True, size=9)
        iniciados = plan['Fecha_Inicio'].map(self._mes_plan)
        for periodo, c1, c2 in grupos_mes:
            n = int((iniciados == periodo).sum())
            for c in range(c1, c2 + 1):
                ws.cell(fila, c).fill = PatternFill('solid', fgColor='DDEBF7')
                ws.cell(fila, c).border = borde
            if c2 > c1:
                ws.merge_cells(start_row=fila, start_column=c1, end_row=fila, end_column=c2)
            celda = ws.cell(fila, c1, n)
            celda.font, celda.alignment = Font(bold=True), centrado
        fila += 1

        ventanas = sorted(zonas['sem'] + zonas['perfo'], key=lambda z: z['inicio'])
        if ventanas:
            fila += 1
            ws.cell(fila, 1, "Restricciones (contornos)").font = Font(bold=True)
            fila += 1
            for zona in ventanas:
                ws.cell(fila, 1, f"{zona['nombre']} {zona['inicio']:%d/%m}-{zona['fin']:%d/%m}").font = Font(size=9)
                f_ini, f_fin = max(zona['inicio'], desde), min(zona['fin'], hasta)
                if f_fin >= f_ini:
                    relleno = PatternFill('solid', fgColor='F4B183' if zona['nombre'].startswith('SEM') else 'FF9999')
                    barra(fila, f_ini, f_fin, "minado" if zona['nombre'].startswith('SEM') else "perforación", relleno, Font(size=7))
                fila += 1

        fila += 1
        for texto, relleno in (("Perforación (color de la máquina)", None), ("I / D = instalación / desmovilización", None),
                               ("(M) = punto del plan manual", None), ("Espera (máquina libre, aún no puede ingresar)", espera_fill),
                               ("En curso (Perforando / Preinicio actual)", curso_fill)):
            celda = ws.cell(fila, 1, texto)
            celda.font = Font(size=9)
            if relleno:
                celda.fill = relleno
            fila += 1
        ws.column_dimensions['A'].width = 22
        ws.column_dimensions['B'].width = 7
        ws.column_dimensions['C'].width = 7
        ws.freeze_panes = ws.cell(5, col0)
        ws.sheet_view.zoomScale = 85

    # ---------------------------------------------------------------- planos mensuales (topografía + puntos)
    def _leer_topografia_planos(self):
        """Líneas de la topografía importada (Carpeta Topografía) como lista de arrays XY. En los planos de
        programa TODA la topografía (curvas intermedias y maestras) se dibuja en gris. Se guarda en caché
        porque se dibuja en cada plano. Devuelve [] si no hay topografía."""
        ruta = getattr(self, 'ruta_topo', None)
        if not ruta or not os.path.isdir(ruta):
            return []
        archivos = sorted(f for f in os.listdir(ruta) if f.lower().endswith(".dxf"))
        firma = (ruta, tuple((f, os.path.getmtime(os.path.join(ruta, f))) for f in archivos))
        if getattr(self, '_cache_topo_planos', (None, None))[0] == firma:
            return self._cache_topo_planos[1]
        lineas = []
        for archivo in archivos:
            try:
                doc = ezdxf.readfile(os.path.join(ruta, archivo))
            except Exception as e:
                print(f"Error leyendo topografía {archivo}: {e}")
                continue
            for e in doc.modelspace():
                tipo = e.dxftype()
                if tipo == "LWPOLYLINE":
                    pts = [(p[0], p[1]) for p in e.get_points()]
                elif tipo == "POLYLINE":
                    pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                elif tipo == "LINE":
                    pts = [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
                else:
                    continue
                if len(pts) >= 2:
                    lineas.append(np.array(pts, dtype=float))
        self._cache_topo_planos = (firma, lineas)
        return lineas

    def _puntos_planos(self, plan, compromisos):
        """Puntos que se dibujan en los planos de programa: el plan (mes operativo de inicio) más lo que cada
        máquina tiene en curso (Perforando / Preinicio), que se muestra en el mes en que termina."""
        columnas = ['Plataforma', 'ESTE', 'NORTE', 'Maquina', 'Mes', 'Periodo', 'Desde_ESTE', 'Desde_NORTE', 'Desde_Plataforma']
        filas = [{'Plataforma': r.Plataforma, 'ESTE': r.ESTE, 'NORTE': r.NORTE, 'Maquina': r.Maquina, 'Mes': r.Mes,
                  'Periodo': self._mes_plan(r.Fecha_Inicio), 'Desde_ESTE': r.Desde_ESTE, 'Desde_NORTE': r.Desde_NORTE,
                  'Desde_Plataforma': r.Desde_Plataforma}
                 for r in plan.itertuples()]
        if compromisos is not None and not compromisos.empty:
            for r in compromisos.dropna(subset=['ESTE', 'NORTE']).itertuples():
                periodo = self._mes_plan(pd.Timestamp(r.Fecha_Liberacion))
                filas.append({'Plataforma': r.Plataforma, 'ESTE': r.ESTE, 'NORTE': r.NORTE, 'Maquina': r.Maquina,
                              'Mes': f"{MESES_ES[periodo.month - 1]} {periodo.year}", 'Periodo': periodo})
        return pd.DataFrame(filas, columns=columnas).sort_values('Periodo', kind='stable').reset_index(drop=True)

    def _dibujar_plano_programa(self, puntos, ejecutados, maquinas, mes=None):
        """Plano de programa sobre la topografía: ejecutados en negro (círculo), puntos planificados con el
        color del mes y la forma de su máquina. `mes` = None: plano general (todos los meses, sin etiquetas
        de plataforma); con un mes: solo ese mes y con el nombre de cada plataforma. Devuelve la figura."""
        from matplotlib.collections import LineCollection
        from matplotlib.patches import Patch
        from matplotlib.ticker import MultipleLocator, FuncFormatter
        marcador = {m: PLAN_MARCADORES_MAQUINA[i % len(PLAN_MARCADORES_MAQUINA)] for i, m in enumerate(maquinas)}
        usados = puntos if mes is None else puntos[puntos['Mes'] == mes]

        todos_x = list(puntos['ESTE']) + list(ejecutados['ESTE'])
        todos_y = list(puntos['NORTE']) + list(ejecutados['NORTE'])
        margen = 350
        x0, x1, y0, y1 = min(todos_x) - margen, max(todos_x) + margen, min(todos_y) - margen, max(todos_y) + margen
        ancho = 13.0
        alto = float(np.clip(ancho * (y1 - y0) / (x1 - x0), 7, 17))
        fig, ax = plt.subplots(figsize=(ancho, alto))

        topografia = self._leer_topografia_planos()
        if topografia:
            ax.add_collection(LineCollection(topografia, colors='#BDBDBD', linewidths=0.35, zorder=1))
        ax.scatter(ejecutados['ESTE'], ejecutados['NORTE'], s=26, c='black', marker='o', zorder=3)

        # Movimientos: flecha fina desde donde estaba la máquina hasta el punto (el origen puede ser del mes anterior)
        for _, r in usados.dropna(subset=['Desde_ESTE', 'Desde_NORTE']).iterrows():
            if np.hypot(r['ESTE'] - r['Desde_ESTE'], r['NORTE'] - r['Desde_NORTE']) < 1:
                continue
            ax.annotate("", xy=(r['ESTE'], r['NORTE']), xytext=(r['Desde_ESTE'], r['Desde_NORTE']), zorder=4,
                        arrowprops=dict(arrowstyle='-|>', color=PLAN_COLORES_MES[r['Periodo'].month], lw=0.7,
                                        shrinkA=5, shrinkB=7, mutation_scale=8, alpha=0.95))
        # Origen de una flecha que no es un punto dibujado en este plano (viene de otro mes): círculo hueco con su nombre
        hay_origen_externo = False
        for _, r in usados.dropna(subset=['Desde_ESTE', 'Desde_NORTE']).drop_duplicates(['Desde_ESTE', 'Desde_NORTE']).iterrows():
            if np.hypot(usados['ESTE'] - r['Desde_ESTE'], usados['NORTE'] - r['Desde_NORTE']).min() < 5:
                continue
            hay_origen_externo = True
            ax.scatter(r['Desde_ESTE'], r['Desde_NORTE'], s=45, facecolors='white', edgecolors='#666666', linewidths=0.9, zorder=4)
            if isinstance(r['Desde_Plataforma'], str) and not r['Desde_Plataforma'].startswith('('):
                ax.annotate(r['Desde_Plataforma'], (r['Desde_ESTE'], r['Desde_NORTE']), xytext=(7, -10), textcoords='offset points',
                            fontsize=7, style='italic', color='#555555', zorder=4)
        etiquetados = []  # (x, y) de los puntos ya etiquetados, para apilar las etiquetas de plataformas muy juntas
        for _, r in usados.sort_values(['ESTE', 'NORTE']).iterrows():
            color = PLAN_COLORES_MES[r['Periodo'].month]
            ax.scatter(r['ESTE'], r['NORTE'], s=85, c=color, marker=marcador[r['Maquina']], edgecolors='black',
                       linewidths=0.7, zorder=5)
            if mes is not None:
                vecinos = sum(1 for ex, ey in etiquetados if np.hypot(ex - r['ESTE'], ey - r['NORTE']) < 110)
                etiquetados.append((r['ESTE'], r['NORTE']))
                ax.annotate(r['Plataforma'], (r['ESTE'], r['NORTE']), xytext=(8, 6 + 11 * vecinos), textcoords='offset points',
                            fontsize=7.5, fontweight='bold', zorder=6,
                            bbox=dict(boxstyle='round,pad=0.12', fc='white', ec='none', alpha=0.75),
                            arrowprops=dict(arrowstyle='-', lw=0.5, color='#555555', shrinkA=0, shrinkB=4) if vecinos else None)

        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_aspect('equal', adjustable='box')
        ax.xaxis.set_major_locator(MultipleLocator(500))
        ax.yaxis.set_major_locator(MultipleLocator(500))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f} E"))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f} N"))
        ax.tick_params(labelsize=8)
        plt.setp(ax.get_yticklabels(), rotation=90, va='center')
        ax.grid(True, color='black', lw=0.5)

        meses_presentes = list(dict.fromkeys(zip(usados['Periodo'], usados['Mes'])))
        manejadores = [Line2D([], [], marker='o', ls='', color='black', ms=6, label='Ejecutado')]
        manejadores += [Patch(facecolor=PLAN_COLORES_MES[per.month], edgecolor='black', label=f"Programa {nombre}")
                        for per, nombre in meses_presentes]
        manejadores += [Line2D([], [], marker=marcador[m], ls='', color='lightgray', mec='black', ms=7, label=m)
                        for m in maquinas if (usados['Maquina'] == m).any()]
        manejadores.append(Line2D([], [], color='#444444', lw=0.8, marker='>', ms=4, label='Movimiento de máquina'))
        if hay_origen_externo:
            manejadores.append(Line2D([], [], marker='o', ls='', mfc='white', mec='#666666', ms=6, label='Origen (punto de otro mes)'))
        ax.legend(handles=manejadores, loc='upper left', bbox_to_anchor=(1.01, 1), fontsize=9, frameon=True,
                  title="Leyenda\n(color = mes, forma = máquina)")
        ax.set_title("Plano general de programa — ejecutados, planificados y movimientos" if mes is None
                     else f"Programa {mes} — {len(usados)} puntos", fontweight='bold')
        return fig

    def _generar_planos_mensuales(self, plan, compromisos, carpeta_png):
        """Genera el plano general y un plano por mes (PNG en `carpeta_png`). Devuelve (lista de
        (nombre de hoja, ruta del PNG), avisos)."""
        avisos = []
        if not hasattr(self, 'BD_Union_total'):
            return [], avisos
        ejecutados = self.BD_Union_total[self.BD_Union_total['Estado'] == 'Ejecutado'].dropna(subset=['ESTE', 'NORTE'])
        puntos = self._puntos_planos(plan, compromisos)
        if puntos.empty:
            return [], avisos
        if not self._leer_topografia_planos():
            avisos.append("Los planos mensuales se dibujaron sin curvas de nivel: cargue la 'Carpeta Topografía' "
                          "antes de generar el plan para incluirlas.")
        maquinas = sorted(puntos['Maquina'].unique())
        os.makedirs(carpeta_png, exist_ok=True)
        planos = []
        for mes in [None] + list(dict.fromkeys(puntos['Mes'])):
            fig = self._dibujar_plano_programa(puntos, ejecutados, maquinas, mes)
            nombre = "Plano General" if mes is None else f"Plano {mes}"
            archivo = os.path.join(carpeta_png, re.sub(r'[^\w\-]+', '_', _strip_accents(nombre)) + ".png")
            fig.savefig(archivo, dpi=130, bbox_inches='tight')
            plt.close(fig)
            planos.append((nombre[:31], archivo))
        return planos, avisos

    def _exportar_plan_excel(self, ruta, plan, compromisos, rendimiento, sin_coordenadas, zonas, avisos, ruta_png=None, extras=None,
                             planos=None):
        """Excel del plan: Gantt, ploteo, Plan_Completo, una hoja por mes, resúmenes por mes y por
        máquina, compromisos actuales, rendimiento de 15 días, zonas cargadas, observaciones y,
        si se pasan, hojas extra (ej. conflictos del plan manual)."""
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.worksheet.properties import PageSetupProperties
        columnas = ['N', 'Mes', 'Horizonte', 'Maquina', 'Origen', 'Secuencia_Maquina', 'Orden_Manual', 'Plataforma', 'Identificador',
                    'Status_DDH', 'ESTE', 'NORTE', 'ELEV', 'LENGTH_m', 'Rendimiento_m_dia', 'Desde_Plataforma', 'Distancia_m',
                    'Dias_Instalacion', 'Dias_Perforacion', 'Dias_Desmovilizacion', 'Dias_Totales',
                    'Fecha_Inicio', 'Fecha_Fin', 'Espera_dias', 'Motivo_Espera', 'Maquinas_Cercanas', 'Conflicto', 'Motivo_Conflicto',
                    'Fecha_Sugerida', 'Ajuste', 'Zona', 'Observacion', 'LENGTH_estimado']
        tabla = plan[[c for c in columnas if c in plan.columns]].copy()
        for col in ('Fecha_Inicio', 'Fecha_Fin', 'Fecha_Sugerida'):
            if col in tabla:
                tabla[col] = pd.to_datetime(tabla[col]).dt.date
        if 'Conflicto' in tabla:
            tabla['Conflicto'] = tabla['Conflicto'].map({True: "SI", False: ""})

        resumen_mes = (plan.groupby(['Mes', 'Horizonte'], sort=False)
                       .agg(Puntos=('N', 'count'), Metros=('LENGTH_m', 'sum'), Maquinas=('Maquina', 'nunique'),
                            Dias_Maquina=('Dias_Totales', 'sum'), Desde=('Fecha_Inicio', 'min'), Hasta=('Fecha_Fin', 'max'))
                       .reset_index())
        resumen_mes['Puntos_Acumulados'] = resumen_mes['Puntos'].cumsum()
        resumen_mes['Desde'] = resumen_mes['Desde'].dt.date
        resumen_mes['Hasta'] = resumen_mes['Hasta'].dt.date
        resumen_maquina = (plan.groupby('Maquina')
                           .agg(Puntos=('N', 'count'), Metros=('LENGTH_m', 'sum'), Rendimiento_m_dia=('Rendimiento_m_dia', 'first'),
                                Distancia_Total_m=('Distancia_m', 'sum'), Dias_Totales=('Dias_Totales', 'sum'),
                                Dias_Espera=('Espera_dias', 'sum'), Inicio=('Fecha_Inicio', 'min'), Termina=('Fecha_Fin', 'max'))
                           .reset_index())
        resumen_maquina['Inicio'] = resumen_maquina['Inicio'].dt.date
        resumen_maquina['Termina'] = resumen_maquina['Termina'].dt.date
        observaciones = pd.DataFrame({'Observacion': avisos + zonas['avisos'] + [
            f"Días por punto = {PLAN_DIAS_INSTALACION} instalación + ceil(LENGTH / rendimiento) + {PLAN_DIAS_DESMOVILIZACION} desmovilización.",
            f"Rendimiento = metros de los últimos {PLAN_DIAS_RENDIMIENTO} días / días reportados en esa ventana.",
            "Mes de planificación: del 26 del mes anterior al 25 (Noviembre = 26/10-25/11; Diciembre = 26/11-31/12; Enero = 01/01-25/01); "
            "cada punto cuenta en el mes en que EMPIEZA su perforación (las columnas del Gantt se agrupan igual).",
            "SEM / PERFO bloquean el punto solo entre sus fechas; fuera de ellas solo aplica la restricción de vías.",
            f"Puntos a <= {PLAN_BUFFER_VIAS_M} m de una vía la cierran: no puede haber otra máquina en la misma vía "
            f"a <= {PLAN_TRAMO_VIA_M} m al mismo tiempo.",
            f"Progress no minado en el mes se prioriza en el plan automático (distancia x {PLAN_FACTOR_PROGRESS}).",
            f"Nunca más de {PLAN_MAX_MAQUINAS_RADIO} máquinas a la vez dentro de {PLAN_RADIO_MAQUINAS_M} m; mientras haya "
            f"otra opción, el plan evita poner una segunda máquina en la misma zona (columna Maquinas_Cercanas).",
        ]})

        with pd.ExcelWriter(ruta, engine='openpyxl') as writer:
            tabla.to_excel(writer, sheet_name='Plan_Completo', index=False)
            for mes in plan['Mes'].unique():
                tabla[tabla['Mes'] == mes].to_excel(writer, sheet_name=mes[:31], index=False)
            for nombre, df_extra in (extras or {}).items():
                if df_extra is not None and not df_extra.empty:
                    df_extra.to_excel(writer, sheet_name=nombre[:31], index=False)
            resumen_mes.to_excel(writer, sheet_name='Resumen_Mensual', index=False)
            resumen_maquina.to_excel(writer, sheet_name='Resumen_Maquina', index=False)
            compromisos.to_excel(writer, sheet_name='Compromisos_Actuales', index=False)
            rendimiento.to_excel(writer, sheet_name=f'Rendimiento_{PLAN_DIAS_RENDIMIENTO}d', index=False)
            pd.DataFrame(zonas['archivos'], columns=['Archivo', 'Tipo', 'Detalle']).to_excel(writer, sheet_name='Zonas_Cargadas', index=False)
            if not sin_coordenadas.empty:
                sin_coordenadas.to_excel(writer, sheet_name='Sin_Coordenadas', index=False)
            observaciones.to_excel(writer, sheet_name='Observaciones', index=False)

            encabezado = PatternFill('solid', fgColor='1F4E78')
            rojo = PatternFill('solid', fgColor='FFC7CE')
            for hoja in writer.book.worksheets:
                for celda in hoja[1]:
                    celda.font = Font(bold=True, color='FFFFFF')
                    celda.fill = encabezado
                    celda.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
                titulos = [c.value for c in hoja[1]]
                col_conflicto = titulos.index('Conflicto') if 'Conflicto' in titulos else None
                for fila in hoja.iter_rows(min_row=2):
                    for celda in fila:
                        if isinstance(celda.value, (datetime, pd.Timestamp)) or type(celda.value).__name__ == 'date':
                            celda.number_format = 'DD/MM/YYYY'
                    if col_conflicto is not None and fila[col_conflicto].value == "SI":
                        for celda in fila:
                            celda.fill = rojo
                for columna in hoja.columns:
                    largo = max(len(str(c.value)) if c.value is not None else 0 for c in columna)
                    largo = min(largo, 12) if columna[1:] and hoja.cell(2, columna[0].column).number_format == 'DD/MM/YYYY' else largo
                    hoja.column_dimensions[columna[0].column_letter].width = min(max(10, largo + 2), 60)
                hoja.freeze_panes = 'A2'
            if ruta_png and os.path.exists(ruta_png):
                try:
                    from openpyxl.drawing.image import Image as XLImage
                    hoja_img = writer.book.create_sheet('Ploteo', 0)
                    imagen = XLImage(ruta_png)
                    escala = 1400 / imagen.width
                    imagen.width, imagen.height = imagen.width * escala, imagen.height * escala
                    hoja_img.add_image(imagen, 'A1')
                except Exception as e:
                    print(f"No se pudo insertar el ploteo en el Excel: {e}")
            for k, (nombre_hoja, archivo) in enumerate(planos or []):
                try:
                    from openpyxl.drawing.image import Image as XLImage
                    hoja_plano = writer.book.create_sheet(nombre_hoja, min(1 + k, len(writer.book.worksheets)))
                    imagen = XLImage(archivo)
                    escala = 1300 / imagen.width
                    imagen.width, imagen.height = imagen.width * escala, imagen.height * escala
                    hoja_plano.add_image(imagen, 'A1')
                    hoja_plano.page_setup.orientation = 'landscape'
                    hoja_plano.page_setup.fitToWidth = 1
                    hoja_plano.page_setup.fitToHeight = 1
                    hoja_plano.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
                except Exception as e:
                    print(f"No se pudo insertar {nombre_hoja} en el Excel: {e}")
            self._escribir_gantt(writer.book, plan, compromisos, zonas, posicion=0)
            writer.book.active = 0

    # ---------------------------------------------------------------- botones
    def LoadCarpetaPlan(self):
        """Botón CarpetaPlan: selecciona y lee la carpeta con SEM*/PERFO*/Progress/Vias (DXF)."""
        self.Mensajes.clear()
        carpeta = QFileDialog.getExistingDirectory(self, "Seleccionar carpeta de planificación (SEM / PERFO / Progress / Vias)")
        if not carpeta:
            return
        try:
            # El año de las fechas ddmm de los nombres se infiere respecto a la fecha de corte.
            fecha_ref = pd.to_datetime(self.df['Fecha'], errors='coerce').max() if hasattr(self, 'df') else pd.Timestamp.today()
            fecha_ref = fecha_ref.normalize() if pd.notna(fecha_ref) else pd.Timestamp.today().normalize()
            zonas = self._cargar_zonas_planificacion(carpeta, fecha_ref)
            if not zonas['archivos']:
                QMessageBox.warning(self, "Carpeta de planificación", "\n".join(zonas['avisos']) or "No se reconoció ningún DXF.")
                return
            self.ruta_plan, self.zonas_plan, self.zonas_plan_fecha_ref = carpeta, zonas, fecha_ref
            texto = "\n".join(f"{a['Tipo']}: {a['Archivo']} — {a['Detalle']}" for a in zonas['archivos'])
            if zonas['avisos']:
                texto += "\n\nObservaciones:\n- " + "\n- ".join(zonas['avisos'])
            QMessageBox.information(self, "Carpeta de planificación", texto)
            self.Mensajes.setText(f"Carpeta de planificación cargada ({len(zonas['archivos'])} DXF)")
            self.GenerarPlan.setEnabled(hasattr(self, 'ruta_ctrl_proceso'))
            self.CargarPlanManual.setEnabled(hasattr(self, 'ruta_ctrl_proceso'))
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Error", f"No se pudo leer la carpeta de planificación:\n{type(e).__name__}: {e}")
            self.Mensajes.setText("Ocurrio algun error al leer la carpeta de planificacion")

    def _preparar_datos_plan(self, requiere_zonas=True):
        """Comprueba lo necesario y lee rendimiento, zonas y hoja DDH. Devuelve un dict o None."""
        if not hasattr(self, 'df') or not hasattr(self, 'ruta_ctrl_proceso'):
            QMessageBox.warning(self, "Aviso", "Cargue primero los Reportes y el Control de Proceso.")
            return None
        if requiere_zonas and not hasattr(self, 'zonas_plan'):
            QMessageBox.warning(self, "Aviso", "Seleccione primero la carpeta de planificación (SEM / PERFO / Progress / Vias).")
            return None
        rendimiento, corte = self._rendimiento_maquinas()
        if hasattr(self, 'zonas_plan'):
            if abs((corte - self.zonas_plan_fecha_ref).days) > 60:  # se cargó la carpeta antes que los reportes
                self.zonas_plan = self._cargar_zonas_planificacion(self.ruta_plan, corte)
                self.zonas_plan_fecha_ref = corte
            zonas = self.zonas_plan
        else:
            zonas = {'sem': [], 'perfo': [], 'progress': [], 'vias': [], 'avisos': [], 'archivos': []}
        pendientes, compromisos, sin_coordenadas, catalogo, avisos = self._leer_ddh_planificacion()
        return {'rendimiento': rendimiento, 'corte': corte, 'zonas': zonas, 'pendientes': pendientes,
                'compromisos': compromisos, 'sin_coordenadas': sin_coordenadas, 'catalogo': catalogo, 'avisos': avisos,
                'carpeta': getattr(self, 'ruta_plan', os.path.dirname(self.ruta_ctrl_proceso))}

    def _entregar_plan(self, plan, estado_compromisos, datos, avisos, prefijo, titulo, extras=None, mensaje_extra="",
                       advertir=False):
        """Guarda Excel (+ PNG), muestra el resumen y abre el ploteo interactivo."""
        nombre = f"{prefijo}_{plan['Fecha_Inicio'].min():%Y-%m-%d}.xlsx"
        ruta, _ = QFileDialog.getSaveFileName(self, f"Guardar {titulo}", os.path.join(datos['carpeta'], nombre),
                                              "Excel Files (*.xlsx)")
        if ruta:
            ruta_png = os.path.splitext(ruta)[0] + ".png"
            self._render_plan_png(plan, estado_compromisos, datos['zonas'], ruta_png, titulo)
            try:
                planos, avisos_planos = self._generar_planos_mensuales(plan, estado_compromisos, os.path.splitext(ruta)[0] + "_planos")
            except Exception as e:
                traceback.print_exc()
                planos, avisos_planos = [], [f"No se pudieron generar los planos mensuales: {type(e).__name__}: {e}"]
            avisos = avisos + avisos_planos
            self._exportar_plan_excel(ruta, plan, estado_compromisos, datos['rendimiento'], datos['sin_coordenadas'],
                                      datos['zonas'], avisos, ruta_png, extras, planos)
        resumen = plan.groupby('Mes', sort=False)['N'].count()
        texto = (f"{titulo}: {len(plan)} puntos, {plan['Maquina'].nunique()} máquinas, "
                 f"{plan['Fecha_Inicio'].min():%d/%m/%Y} a {plan['Fecha_Fin'].max():%d/%m/%Y}\n"
                 + " | ".join(f"{m}: {n}" for m, n in resumen.items()))
        self.Mensajes.setText(texto)
        mensaje = texto + (f"\n\nExportado a:\n{ruta}" if ruta else "") + (f"\n\n{mensaje_extra}" if mensaje_extra else "")
        conflictos = plan[plan['Conflicto']] if 'Conflicto' in plan else plan.iloc[0:0]
        if not conflictos.empty:
            mensaje += f"\n\n⚠ {len(conflictos)} PUNTOS NO PODRÁN INGRESAR EN LA FECHA PLANIFICADA:"
            for _, r in conflictos.head(10).iterrows():
                sugerida = f" → primera fecha factible {r['Fecha_Sugerida']:%d/%m/%Y}" if pd.notna(r['Fecha_Sugerida']) else ""
                mensaje += (f"\n- N° {r['N']} {r['Plataforma']} ({r['Maquina']}, {r['Fecha_Inicio']:%d/%m}-{r['Fecha_Fin']:%d/%m}): "
                            f"{r['Motivo_Conflicto'].replace('No podrá ingresar: ', '')}{sugerida}")
            if len(conflictos) > 10:
                mensaje += f"\n... y {len(conflictos) - 10} más (ver hoja Conflictos del Excel)."
        todos_avisos = avisos + datos['zonas']['avisos']
        if todos_avisos:
            mensaje += "\n\nObservaciones:\n- " + "\n- ".join(todos_avisos[:12])
        if conflictos.empty and not advertir:
            QMessageBox.information(self, titulo, mensaje)
        else:
            QMessageBox.warning(self, titulo, mensaje)
        self._plot_plan_interactivo(plan, estado_compromisos, datos['zonas'], titulo)

    def PlanificarPerforacion(self):
        """Botón GenerarPlan: arma el plan hasta perforar todos los puntos pendientes de la hoja
        DDH con las zonas de la carpeta de planificación, lo exporta a Excel (+ PNG + Gantt) y
        muestra el ploteo interactivo (filtrable por mes y por capas)."""
        self.Mensajes.clear()
        try:
            datos = self._preparar_datos_plan()
            if datos is None:
                return
            if datos['pendientes'].empty:
                QMessageBox.information(self, "Plan de Perforación", "No hay plataformas pendientes en la hoja DDH.")
                return
            plan, estado_compromisos, avisos_plan = self._planificar_perforacion(
                datos['pendientes'], datos['compromisos'], datos['rendimiento'], datos['zonas'], datos['corte'])
            avisos = datos['avisos'] + avisos_plan
            if plan.empty:
                QMessageBox.warning(self, "Plan de Perforación", "\n".join(avisos) or "No se pudo armar el plan.")
                return
            self.plan_perforacion = plan
            self.PlantillaPlan.setEnabled(True)
            self._entregar_plan(plan, estado_compromisos, datos, avisos, "Plan_Perforacion", "Plan de Perforación")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Error en el plan de perforación", f"{type(e).__name__}: {e}")
            self.Mensajes.setText("Ocurrio algun error al generar el plan de perforacion")

    def ExportarPlantillaPlan(self):
        """Botón PlantillaPlan: genera el Excel modelo para armar el plan a mano (prellenado con
        la propuesta automática si ya se generó)."""
        self.Mensajes.clear()
        try:
            datos = self._preparar_datos_plan(requiere_zonas=False)
            if datos is None:
                return
            avisos = list(datos['avisos'])
            rates = self._resolver_rendimientos(datos['compromisos']['Maquina'], datos['rendimiento'], avisos)
            _, estado_compromisos, _ = self._estado_inicial_maquinas(datos['compromisos'], rates, datos['zonas'], datos['corte'])
            nombre = f"Plantilla_Plan_Manual_{datos['corte'] + pd.Timedelta(days=1):%Y-%m-%d}.xlsx"
            ruta, _ = QFileDialog.getSaveFileName(self, "Guardar plantilla de plan manual",
                                                  os.path.join(datos['carpeta'], nombre), "Excel Files (*.xlsx)")
            if not ruta:
                return
            plan_base = getattr(self, 'plan_perforacion', None)
            self._exportar_plantilla_plan_manual(ruta, datos['pendientes'], datos['catalogo'], estado_compromisos, rates, plan_base)
            origen = ("Las columnas Ref_* muestran la propuesta automática como referencia." if plan_base is not None
                      else "Genere antes el plan automático si quiere ver su propuesta en las columnas Ref_*.")
            QMessageBox.information(self, "Plantilla de plan manual",
                                    f"Plantilla guardada en:\n{ruta}\n\n{origen}\n"
                                    "Complete Máquina y Orden SOLO en los puntos que quiere fijar (Fecha_Inicio y "
                                    "Rendimiento son opcionales) y cárguela con 'Cargar Plan Manual': el resto del plan "
                                    "se completa automáticamente.")
            self.Mensajes.setText("Plantilla de plan manual exportada")
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Error", f"No se pudo generar la plantilla:\n{type(e).__name__}: {e}")
            self.Mensajes.setText("Ocurrio algun error al generar la plantilla")

    def CargarPlanManualExcel(self):
        """Botón CargarPlanManual: toma los puntos del plan manual como los próximos movimientos de
        cada máquina, descarta (y explica) los que no se pueden ingresar, completa el resto de
        puntos pendientes con el plan automático y exporta Excel + Gantt + ploteo."""
        self.Mensajes.clear()
        try:
            datos = self._preparar_datos_plan()
            if datos is None:
                return
            ruta, _ = QFileDialog.getOpenFileName(self, "Seleccionar plan manual", datos['carpeta'], "Excel Files (*.xlsx *.xlsm)")
            if not ruta:
                return
            manual = self._leer_plan_manual(ruta)
            if manual.empty:
                QMessageBox.warning(self, "Plan manual", "La hoja Plan_Manual no tiene filas con Máquina y Plataforma.")
                return
            plan, estado_compromisos, no_considerados, avisos_plan = self._aplicar_plan_manual(
                manual, datos['catalogo'], datos['pendientes'], datos['compromisos'], datos['rendimiento'],
                datos['zonas'], datos['corte'])
            avisos = datos['avisos'] + avisos_plan
            if plan.empty:
                QMessageBox.warning(self, "Plan manual", "\n".join(avisos) or "No se pudo programar ningún punto.")
                return
            for _, r in plan[plan['Ajuste'] != ""].iterrows():
                avisos.append(f"{r['Plataforma']}: {r['Ajuste']}")
            n_manual = int((plan['Origen'] == "Manual").sum())
            extra = (f"Puntos manuales considerados: {n_manual} | completados automáticamente: {len(plan) - n_manual}")
            if not no_considerados.empty:
                extra += f"\n\n⚠ {len(no_considerados)} PUNTOS MANUALES NO CONSIDERADOS:"
                for _, r in no_considerados.head(10).iterrows():
                    extra += f"\n- {r['Plataforma']} ({r['Maquina']}): {r['Motivo']} → {r['Resultado']}"
                if len(no_considerados) > 10:
                    extra += f"\n... y {len(no_considerados) - 10} más (ver hoja Manual_No_Considerado)."
            self.plan_manual = plan
            self._entregar_plan(plan, estado_compromisos, datos, avisos, "Plan_Manual_Completado",
                                "Plan Manual + Automático", {'Manual_No_Considerado': no_considerados},
                                mensaje_extra=extra, advertir=not no_considerados.empty)
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "Error en el plan manual", f"{type(e).__name__}: {e}")
            self.Mensajes.setText("Ocurrio algun error al cargar el plan manual")

    def toggle_text(self):
        if self.aboutlabel.isHidden():
            self.aboutlabel.setText("Desarrollado por: Felix Recines Trinidad")
            self.aboutlabel.show()
        else:
            self.aboutlabel.clear()
            self.aboutlabel.hide()


class Api:
    """Objeto expuesto a la página (window.pywebview.api). Los atributos que empiezan con '_' no se exponen."""

    def __init__(self, app):
        self._app = app

    # ---- botones -------------------------------------------------------------------------------------------------
    def estado(self):
        return {"botones": {n: w._habilitado for n, w in self._app._widgets.items()},
                "mensaje": self._app.Mensajes.text(), "about": not self._app.aboutlabel.isHidden(),
                "version": VERSION_APP, "licencia": FECHA_LICENCIA.strftime("%d/%m/%Y")}

    def ejecutar(self, nombre, opciones=None):
        metodo = ACCIONES_BOTONES.get(nombre)
        if isinstance(opciones, dict) and nombre == "WordReport":
            self._app.estilo_word = "moderno" if opciones.get("estilo") == "moderno" else "clasico"
        if metodo is None:
            return {"ok": False, "error": f"Acción desconocida: {nombre}"}
        if not _Puente.bloqueo.acquire(blocking=False):
            return {"ok": False, "ocupado": True}
        try:
            _Puente.llamar("ocupado", nombre, True)
            getattr(self._app, metodo)()
            return {"ok": True}
        except SystemExit:
            raise
        except Exception:
            manejar_excepcion_global(*sys.exc_info())
            return {"ok": False, "error": traceback.format_exc(limit=1)}
        finally:
            try:
                _Puente.bloqueo.release()
            except RuntimeError:
                pass
            _Puente.llamar("ocupado", nombre, False)
            self._avisar_observaciones()

    def _avisar_observaciones(self):
        try:
            _Puente.llamar("obsActualizadas", self._app.obs_conteo())
        except Exception:
            traceback.print_exc()

    def acerca_de(self):
        self._app.toggle_text()
        return not self._app.aboutlabel.isHidden()

    def responder(self, id_mensaje, valor):
        _Puente.responder(id_mensaje, valor)

    # ---- observaciones ---------------------------------------------------------------------------------------------
    def obs_listar(self):
        return self._app.obs_listar()

    def obs_comparacion(self, id_obs):
        try:
            return self._app.obs_comparacion(int(id_obs))
        except Exception as e:
            traceback.print_exc()
            return {"error": f"{type(e).__name__}: {e}"}

    def grafico(self, nombre):
        try:
            return self._app.grafico_datos(nombre)
        except Exception as e:
            traceback.print_exc()
            return {"error": f"{type(e).__name__}: {e}"}

    def labor_detalle(self, i):
        try:
            return self._app.labor_detalle(int(i))
        except Exception as e:
            traceback.print_exc()
            return {"error": f"{type(e).__name__}: {e}"}

    def panel_datos(self, dias=75):
        try:
            return self._app.panel_datos(int(dias))
        except Exception as e:
            traceback.print_exc()
            return {"vacio": True, "error": f"{type(e).__name__}: {e}"}

    def panel_dia(self, maquina, fecha):
        try:
            return self._app.panel_dia(maquina, fecha)
        except Exception as e:
            traceback.print_exc()
            return {"error": f"{type(e).__name__}: {e}"}

    def salir(self):
        """Cierra todas las ventanas (principal y de gráficos)."""
        for v in list(webview.windows):
            try:
                v.destroy()
            except Exception:
                pass

    def abrir_revision(self):
        ruta = os.path.abspath(f"revision_{datetime.now():%Y-%m-%d}.xlsx")
        if not os.path.exists(ruta):
            return {"ok": False, "error": "Todavía no se generó el archivo de revisión de hoy (cargue los reportes)."}
        try:
            if sys.platform.startswith("win"):
                os.startfile(ruta)  # noqa
            elif sys.platform == "darwin":
                import subprocess
                subprocess.Popen(["open", ruta])
            else:
                import subprocess
                subprocess.Popen(["xdg-open", ruta])
            return {"ok": True, "ruta": ruta}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---- gráficos --------------------------------------------------------------------------------------------------
    def guardar_figura(self, numero, formato="png"):
        try:
            fig = plt.figure(int(numero))
            ruta, _ = QFileDialog.getSaveFileName(None, "Guardar gráfico", f"grafico.{formato}", f"Imagen ({'*.' + formato})")
            if ruta:
                fig.savefig(ruta, dpi=150, bbox_inches="tight")
            return bool(ruta)
        except Exception:
            traceback.print_exc()
            return False


TITULO_VENTANA = "DRILLTRACKING - Seguimiento MREDP 2026"


def _ruta_icono():
    return _ruta_interfaz().parent / "ico.ico"


def _aplicar_icono_windows():
    """En Windows pywebview no pone el ícono en la ventana: se asigna aquí el de interfaz_web/ico.ico (barra de
    título y barra de tareas). Si algo falla se ignora: solo cambia el aspecto."""
    if not sys.platform.startswith("win") or not _ruta_icono().exists():
        return
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.FindWindowW.restype = wintypes.HWND
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        hwnd = user32.FindWindowW(None, TITULO_VENTANA)
        if not hwnd:
            return
        for tamano, tipo in ((32, 1), (16, 0)):  # ICON_BIG = 1, ICON_SMALL = 0
            icono = user32.LoadImageW(None, str(_ruta_icono()), 1, tamano, tamano, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
            if icono:
                user32.SendMessageW(hwnd, 0x80, tipo, icono)  # WM_SETICON
    except Exception:
        traceback.print_exc()


def _iniciar(app, ventana):
    """Se ejecuta en un hilo cuando la ventana ya está abierta: verifica la licencia y deja la página al día."""
    _aplicar_icono_windows()
    if not app.verificar_licencia():
        ventana.destroy()
        return
    _Puente.llamar("estadoInicial", Api(app).estado())


def _diagnostico():
    """`DrillTracking.exe --diagnostico`: comprueba que el paquete trae todo (interfaz, estáticos de WebAgg, librerías) y
    escribe el resultado en diagnostico.txt (el .exe no tiene consola). Útil para validar un ejecutable recién generado."""
    lineas = [f"DRILLTRACKING {VERSION_APP} | Python {sys.version.split()[0]} | {sys.platform}"]
    ok_total = True

    def anotar(nombre, bien, detalle=""):
        nonlocal ok_total
        ok_total &= bool(bien)
        lineas.append(f"[{'OK' if bien else 'FALLA'}] {nombre} {detalle}")
    ruta = _ruta_interfaz()
    for archivo in ("index.html", "estilo.css", "app.js", "charts.js", "logo.png", "ico.ico"):
        anotar(f"interfaz_web/{archivo}", (ruta.parent / archivo).exists(), str(ruta.parent / archivo))
    try:
        import matplotlib.backends.backend_webagg_core as core
        estatico = Path(core.FigureManagerWebAgg.get_static_file_path())
        anotar("WebAgg: js/mpl.js", (estatico / "js" / "mpl.js").exists(), str(estatico))
        anotar("WebAgg: single_figure.html", (estatico / "single_figure.html").exists())
        import tornado.websocket  # noqa
        anotar("tornado", True)
    except Exception as e:
        anotar("WebAgg / tornado", False, repr(e))
    for modulo in ("webview", "scipy.interpolate", "ezdxf", "mplcursors", "docx", "openpyxl", "pandas"):
        try:
            __import__(modulo)
            anotar(f"import {modulo}", True)
        except Exception as e:
            anotar(f"import {modulo}", False, repr(e))
    try:
        import docx
        docx.Document()
        anotar("python-docx: plantilla por defecto", True)
    except Exception as e:
        anotar("python-docx: plantilla por defecto", False, repr(e))
    try:
        plt.switch_backend("webagg")
        figura = plt.figure()
        figura.savefig(io.BytesIO(), format="png")
        plt.close(figura)
        anotar("matplotlib WebAgg: figura y guardado PNG", True)
    except Exception as e:
        anotar("matplotlib WebAgg: figura y guardado PNG", False, repr(e))
    lineas.append("RESULTADO: " + ("TODO OK" if ok_total else "HAY FALLAS"))
    texto = "\n".join(lineas)
    try:
        Path("diagnostico.txt").write_text(texto, encoding="utf-8")
    except Exception:
        pass
    print(texto)
    return ok_total


def main():
    if sys.stdout is None:  # .exe sin consola: print()/traceback no deben fallar
        sys.stdout = sys.stderr = open(os.devnull, "w")
    if "--diagnostico" in sys.argv:
        sys.exit(0 if _diagnostico() else 1)
    if webview is None:
        sys.exit("Falta instalar pywebview (interfaz de la aplicación).\n  pip install pywebview")
    sys.excepthook = manejar_excepcion_global
    threading.excepthook = lambda a: manejar_excepcion_global(a.exc_type, a.exc_value, a.exc_traceback)
    plt.switch_backend("webagg")      # los gráficos de matplotlib se muestran en ventanas pywebview (ver _Figuras)
    plt.show = _mostrar_figuras_web
    app = MyApp()
    ruta = _ruta_interfaz()
    if not ruta.exists():
        sys.exit(f"No se encontró la interfaz: {ruta}")
    if sys.platform.startswith("win"):
        try:  # identidad propia en la barra de tareas (si no, Windows agrupa la ventana con "python")
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MREDP.DrillTracking")
        except Exception:
            pass
    ventana = webview.create_window(TITULO_VENTANA, url=ruta.as_uri(), js_api=Api(app),
                                    width=1240, height=860, min_size=(960, 640))
    _Puente.ventana = ventana
    ventana.events.closed += _Puente.cancelar_todo
    import inspect
    extras = {"icon": str(_ruta_icono())} if "icon" in inspect.signature(webview.start).parameters and _ruta_icono().exists() else {}
    webview.start(_iniciar, (app, ventana), debug=("--debug" in sys.argv), **extras)


def _ruta_interfaz():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / "interfaz_web" / "index.html"


if __name__ == "__main__":
    main()

