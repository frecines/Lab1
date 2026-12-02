# -*- coding: utf-8 -*-
"""
Proyectos de QAQC: una carpeta por proyecto donde se carga toda la informacion.

    <Carpeta de proyectos>/
        <Nombre del proyecto>/
            proyecto.json          nombre, modulo (mina / diamantina), fechas
            Entradas/<tipo>/       copias de los archivos cargados (el original no se toca)
            Parametros/            parametros.json y datos manuales
            Bitacora/              ajustes_bitacora.csv (perforacion diamantina)
            Resultados/            Excel, PNG y informes generados
            actividad.log          registro de lo que se hizo y cuando

La aplicacion importa siempre desde la carpeta del proyecto: al abrirlo se leen los
archivos que ya contiene, y los archivos que se agregan se COPIAN alli.

@author: frecines
"""
import getpass
import json
import os
import re
import shutil
from datetime import datetime

NOMBRE_ARCHIVO = "proyecto.json"
ACTIVIDAD = "actividad.log"

MODOS = {
    "mina": {"titulo": "Operación mina", "subtitulo": "Muestras de blastholes",
             "entradas": {"BD_Leyes": "BD de Leyes (Excel)",
                          "Reporte_QAQC": "Reporte de muestras QAQC (Excel)",
                          "Control_Externo": "Control externo (Excel del laboratorio externo)"}},
    "diamantina": {"titulo": "Perforación diamantina", "subtitulo": "Campañas de sondajes",
                   "entradas": {"Batch": "Batch de muestreo (Excel)",
                                "Leyes": "Leyes del laboratorio (CSV)",
                                "Densidad": "Densidad y leyendas (Excel)",
                                "RoundRobin": "Round Robin (Excel)"}},
}
CARPETAS_FIJAS = ("Parametros", "Bitacora", "Resultados")
_INVALIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class ErrorProyecto(Exception):
    pass


def nombre_valido(nombre):
    """Nombre de carpeta seguro para Windows; None si queda vacio."""
    limpio = _INVALIDOS.sub("_", (nombre or "").strip()).strip(" .")
    return limpio[:80] or None


def limpiar_nombre_archivo(nombre):
    base, ext = os.path.splitext(nombre)
    base = base.replace("#U00a0", "").replace(" ", " ")
    return _INVALIDOS.sub("_", base).strip(" .") + ext


class Proyecto:
    def __init__(self, ruta):
        self.ruta = os.path.abspath(ruta)
        archivo = os.path.join(self.ruta, NOMBRE_ARCHIVO)
        if not os.path.isfile(archivo):
            raise ErrorProyecto(f"'{ruta}' no es un proyecto QAQC (falta {NOMBRE_ARCHIVO}).")
        with open(archivo, encoding="utf-8") as f:
            self.meta = json.load(f)
        self.modo = self.meta.get("modo")
        if self.modo not in MODOS:
            raise ErrorProyecto(f"Modulo desconocido en el proyecto: {self.modo!r}.")
        self.nombre = self.meta.get("nombre") or os.path.basename(self.ruta)

    # --------------------------------------------------------------- crear / listar
    @classmethod
    def crear(cls, raiz, nombre, modo):
        carpeta = nombre_valido(nombre)
        if not carpeta:
            raise ErrorProyecto("Escriba un nombre de proyecto.")
        if modo not in MODOS:
            raise ErrorProyecto(f"Modulo desconocido: {modo!r}.")
        ruta = os.path.join(raiz, carpeta)
        if os.path.exists(ruta):
            raise ErrorProyecto(f"Ya existe una carpeta '{carpeta}' en {raiz}.")
        os.makedirs(ruta)
        meta = {"nombre": nombre.strip(), "modo": modo, "version": 1,
                "creado": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "creado_por": _usuario()}
        for sub in list(CARPETAS_FIJAS) + [f"Entradas/{k}" for k in MODOS[modo]["entradas"]]:
            os.makedirs(os.path.join(ruta, *sub.split("/")), exist_ok=True)
        with open(os.path.join(ruta, NOMBRE_ARCHIVO), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        proyecto = cls(ruta)
        proyecto.registrar("Proyecto creado", f"{MODOS[modo]['titulo']}: {nombre.strip()}")
        return proyecto

    @classmethod
    def listar(cls, raiz, modo=None):
        """Proyectos de una carpeta (opcionalmente solo de un modulo), recientes primero."""
        encontrados = []
        if raiz and os.path.isdir(raiz):
            for n in sorted(os.listdir(raiz)):
                ruta = os.path.join(raiz, n)
                if os.path.isfile(os.path.join(ruta, NOMBRE_ARCHIVO)):
                    try:
                        p = cls(ruta)
                    except (ErrorProyecto, OSError, ValueError):
                        continue
                    if modo is None or p.modo == modo:
                        encontrados.append(p)
        return sorted(encontrados, key=lambda p: p.ultima_modificacion(), reverse=True)

    # ------------------------------------------------------------------- carpetas
    def carpeta(self, *partes):
        """Ruta dentro del proyecto (la crea si no existe)."""
        ruta = os.path.join(self.ruta, *partes)
        os.makedirs(ruta, exist_ok=True)
        return ruta

    def entradas(self, tipo):
        if tipo not in MODOS[self.modo]["entradas"]:
            raise ErrorProyecto(f"El modulo {self.modo} no tiene entradas de tipo '{tipo}'.")
        return self.carpeta("Entradas", tipo)

    @property
    def resultados(self):
        return self.carpeta("Resultados")

    def archivos(self, tipo):
        """Archivos cargados de un tipo, ordenados por nombre (sin temporales de Excel)."""
        carpeta = self.entradas(tipo)
        nombres = [n for n in os.listdir(carpeta)
                   if os.path.isfile(os.path.join(carpeta, n)) and not n.startswith("~$")]
        return [os.path.join(carpeta, n) for n in sorted(nombres, key=str.lower)]

    def archivo_reciente(self, tipo):
        lista = self.archivos(tipo)
        return max(lista, key=os.path.getmtime) if lista else None

    def ultima_modificacion(self):
        try:
            return max(os.path.getmtime(os.path.join(self.ruta, n))
                       for n in (NOMBRE_ARCHIVO, ACTIVIDAD) if os.path.exists(os.path.join(self.ruta, n)))
        except ValueError:
            return 0.0

    # ----------------------------------------------------------------- importacion
    def importar(self, tipo, origen, reemplazar=True):
        """Copia un archivo a Entradas/<tipo>. Devuelve (ruta_en_proyecto, accion).

        accion: 'copiado', 'reemplazado' o 'sin cambios' (ya estaba en el proyecto).
        El archivo original no se modifica. Los nombres se limpian ('#U00a0', espacios).
        """
        if not os.path.isfile(origen):
            raise ErrorProyecto(f"No existe el archivo: {origen}")
        carpeta = self.entradas(tipo)
        destino = os.path.join(carpeta, limpiar_nombre_archivo(os.path.basename(origen)))
        if os.path.abspath(origen) == os.path.abspath(destino):
            return destino, "sin cambios"
        existia = os.path.exists(destino)
        if existia:
            if os.path.getsize(destino) == os.path.getsize(origen) and \
                    int(os.path.getmtime(destino)) == int(os.path.getmtime(origen)):
                return destino, "sin cambios"
            if not reemplazar:
                raise ErrorProyecto(f"Ya existe {os.path.basename(destino)} en el proyecto.")
        shutil.copy2(origen, destino)
        accion = "reemplazado" if existia else "copiado"
        self.registrar(f"Archivo {accion}", f"{tipo}: {os.path.basename(destino)}")
        return destino, accion

    def importar_varios(self, tipo, origenes):
        """Importa varios archivos; devuelve {accion: cantidad} y la lista de errores."""
        cuenta, errores = {}, []
        for o in origenes:
            try:
                _, accion = self.importar(tipo, o)
                cuenta[accion] = cuenta.get(accion, 0) + 1
            except (ErrorProyecto, OSError) as e:
                errores.append(f"{os.path.basename(o)}: {e}")
        return cuenta, errores

    def quitar(self, tipo, nombre):
        """Quita un archivo del proyecto (lo mueve a Entradas/<tipo>/_quitados)."""
        carpeta = self.entradas(tipo)
        origen = os.path.join(carpeta, nombre)
        if os.path.dirname(os.path.abspath(origen)) != os.path.abspath(carpeta):
            raise ErrorProyecto("Nombre de archivo invalido.")
        papelera = os.path.join(carpeta, "_quitados")
        os.makedirs(papelera, exist_ok=True)
        shutil.move(origen, os.path.join(papelera, f"{datetime.now():%Y%m%d_%H%M%S}_{nombre}"))
        self.registrar("Archivo quitado", f"{tipo}: {nombre}")

    # ----------------------------------------------------------- datos del proyecto
    def ruta_parametros(self, nombre="parametros.json"):
        return os.path.join(self.carpeta("Parametros"), nombre)

    def leer_json(self, nombre, defecto=None):
        ruta = self.ruta_parametros(nombre)
        if not os.path.exists(ruta):
            return defecto if defecto is not None else {}
        try:
            with open(ruta, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return defecto if defecto is not None else {}

    def guardar_json(self, nombre, datos):
        ruta = self.ruta_parametros(nombre)
        temporal = ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as f:
            json.dump(datos, f, ensure_ascii=False, indent=2)
        os.replace(temporal, ruta)

    @property
    def ruta_bitacora(self):
        return os.path.join(self.carpeta("Bitacora"), "ajustes_bitacora.csv")

    # ------------------------------------------------------------------- actividad
    def registrar(self, accion, detalle=""):
        linea = f"{datetime.now():%Y-%m-%d %H:%M:%S} | {_usuario()} | {accion} | {detalle}\n"
        try:
            with open(os.path.join(self.ruta, ACTIVIDAD), "a", encoding="utf-8") as f:
                f.write(linea)
        except OSError:
            pass

    def leer_actividad(self, ultimas=200):
        ruta = os.path.join(self.ruta, ACTIVIDAD)
        if not os.path.exists(ruta):
            return []
        with open(ruta, encoding="utf-8", errors="replace") as f:
            return [l.rstrip("\n") for l in f.readlines()[-ultimas:]]

    def resumen_entradas(self):
        """{tipo: cantidad de archivos} para mostrar en el panel del proyecto."""
        return {t: len(self.archivos(t)) for t in MODOS[self.modo]["entradas"]}


def _usuario():
    try:
        return getpass.getuser()
    except Exception:  # noqa: BLE001
        return "usuario"
