# -*- coding: utf-8 -*-
"""
Proyectos de QAQC: una carpeta por proyecto donde se carga toda la informacion.

    <Carpeta de proyectos>/<Nombre del proyecto>/
        LEEME.txt              que contiene cada carpeta
        proyecto.json          nombre, modulo (mina / diamantina), fechas
        01_Entradas/<NN_tipo>/ copias de los archivos cargados (el original no se toca)
        02_Parametros/         parametros y datos manuales
        03_Bitacora/           ajustes de la bitacora (perforacion diamantina)
        04_Resultados/         Excel, PNG e informes generados
        actividad.log          registro de lo que se hizo y cuando

Todo lo que el proyecto necesita esta dentro de la carpeta (sin rutas absolutas): se puede
copiar a otra PC y abrir tal cual. La aplicacion importa siempre desde la carpeta del
proyecto: al abrirlo se leen los archivos que ya contiene, y los archivos que se agregan se
COPIAN alli.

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
LEEME = "LEEME.txt"

C_ENTRADAS, C_PARAMETROS, C_BITACORA, C_RESULTADOS = "01_Entradas", "02_Parametros", "03_Bitacora", "04_Resultados"
C_BASE = "05_Base_de_datos"
CARPETAS_FIJAS = (C_PARAMETROS, C_BITACORA, C_RESULTADOS, C_BASE)
# nombres anteriores de las carpetas (se renombran al abrir un proyecto antiguo)
_ANTIGUOS = {"Entradas": C_ENTRADAS, "Parametros": C_PARAMETROS, "Bitacora": C_BITACORA, "Resultados": C_RESULTADOS}

MODOS = {
    "mina": {"titulo": "Operación mina", "subtitulo": "Muestras de blastholes",
             "entradas": {"BD_Leyes": "BD de Leyes (Excel)",
                          "Reporte_QAQC": "Reporte de muestras QAQC (Excel)",
                          "Control_Externo": "Control externo (Excel del laboratorio externo)"},
             "subcarpetas": {"BD_Leyes": "01_BD_Leyes", "Reporte_QAQC": "02_Reporte_QAQC",
                             "Control_Externo": "03_Control_Externo"}},
    "diamantina": {"titulo": "Perforación diamantina", "subtitulo": "Campañas de sondajes",
                   "entradas": {"Batch": "Batch de muestreo (Excel)",
                                "Leyes": "Leyes del laboratorio (CSV / Excel)",
                                "Densidad": "Densidad y leyendas (Excel)",
                                "RoundRobin": "Round Robin (Excel)",
                                "DensMatriz": "Matriz de muestras de densidad (Excel)",
                                "DensResultados": "Resultados de densidad del laboratorio (CSV)",
                                "LabSec_Batch": "Batch del laboratorio secundario (Excel)",
                                "LabSec_Resultados": "Resultados del laboratorio secundario (Excel)",
                                "LabSec_Informe": "Informe de ensayo del laboratorio secundario (PDF)"},
                   "subcarpetas": {"Batch": "01_Batch", "Leyes": "02_Leyes_laboratorio",
                                   "Densidad": "03_Densidad_y_leyendas", "RoundRobin": "04_Round_Robin",
                                   "DensMatriz": "08_Dens_Matriz", "DensResultados": "09_Dens_Resultados",
                                   "LabSec_Batch": "05_LabSec_Batch", "LabSec_Resultados": "06_LabSec_Resultados",
                                   "LabSec_Informe": "07_LabSec_Informe"}},
}
_ANTIGUOS_ENTRADAS = {"Batch": "01_Batch", "Leyes": "02_Leyes_laboratorio", "Densidad": "03_Densidad_y_leyendas",
                      "RoundRobin": "04_Round_Robin", "DensMatriz": "08_Dens_Matriz", "DensResultados": "09_Dens_Resultados",
                      "LabSec_Batch": "05_LabSec_Batch", "LabSec_Resultados": "06_LabSec_Resultados",
                      "LabSec_Informe": "07_LabSec_Informe", "BD_Leyes": "01_BD_Leyes", "Reporte_QAQC": "02_Reporte_QAQC",
                      "Control_Externo": "03_Control_Externo"}
TEXTO_LEEME = {
    "mina": """PROYECTO QAQC - OPERACION MINA (blastholes)
Proyecto: {nombre}
Creado: {creado}

Esta carpeta contiene TODO el proyecto. Para trabajar en otra PC, copie la carpeta completa
y, en la aplicacion Modulo QAQC, elija el modulo "Operacion mina" y la carpeta que la contiene.

CONTENIDO
  proyecto.json       Datos del proyecto (nombre, modulo, fecha). No editar.
  actividad.log       Registro de lo que se hizo, quien y cuando (auditoria).
  01_Entradas/        Archivos cargados (copias; los originales no se tocan).
      01_BD_Leyes/        BD de leyes (Excel, hoja "General"). Se usa el archivo mas reciente.
      02_Reporte_QAQC/    Reporte de muestras QAQC (Excel, hoja "LEYES SGS"). Se usa el mas reciente.
      03_Control_Externo/ Reporte del laboratorio externo (Excel).
  02_Parametros/      estandares.json (estandares y contrasena) e historial_estandares.csv
                      (cada cambio de estandares con fecha y usuario).
  03_Bitacora/        (sin uso en mina)
  04_Resultados/      Reporte_QAQC.xlsx, informe Word, Graficos/ (PNG). Se pueden borrar y regenerar.
  05_Base_de_datos/   qaqc.db (SQLite): datos importados, historial de importaciones y copia de la configuracion.
                      Es lo mas importante del proyecto: con solo este archivo se puede abrir en otra PC
                      (Abrir base de datos). No abrir ni copiar mientras otra persona esta importando.
""",
    "diamantina": """PROYECTO QAQC - PERFORACION DIAMANTINA
Proyecto: {nombre}
Creado: {creado}

Esta carpeta contiene TODO el proyecto. Para trabajar en otra PC, copie la carpeta completa
y, en la aplicacion Modulo QAQC, elija el modulo "Perforacion diamantina" y la carpeta que la contiene.

CONTENIDO
  proyecto.json       Datos del proyecto (nombre, modulo, fecha). No editar.
  actividad.log       Registro de lo que se hizo, quien y cuando (auditoria).
  01_Entradas/        Archivos cargados (copias; los originales no se tocan).
      01_Batch/                 Batch de muestreo (Excel). Se usa el archivo mas reciente.
      02_Leyes_laboratorio/     Resultados del laboratorio (CSV, TXT, XLSX o XLS; una entrega por archivo).
                                Los .a/.b/.c continuan el mismo batch; .r (reanalisis), CMACSV y Subjob
                                se guardan pero no se usan.
      03_Densidad_y_leyendas/   Excel de densidad (hoja DENS) y leyendas de alteracion y litologia.
      04_Round_Robin/           Excel de Round Robin (consenso por estandar y elemento).
      05_LabSec_Batch/          Batch del laboratorio secundario (BATCH_LAB_SEC, Excel).
      06_LabSec_Resultados/     Excel de resultados del laboratorio secundario (XLSX / XLS).
      07_LabSec_Informe/        Informe de ensayo del laboratorio secundario (PDF).
      08_Dens_Matriz/           Matriz de muestras de densidad (sondaje, tramo, litologia y alteracion): es la base de la densidad.
      09_Dens_Resultados/       Resultados de densidad del laboratorio (CSV tipo PELIM..., una entrega por archivo).
  02_Parametros/      parametros.json (LD, LPD, factores, estandares BV, alcance, separador de CSV),
                      manual.json (Round Robin y estado de certificado marcados a mano).
  03_Bitacora/        ajustes_bitacora.csv: omitir / intercambiar / cambiar control, con su justificacion.
                      El dato crudo nunca se modifica: los ajustes se aplican sobre una copia.
  04_Resultados/      Excel de resultados, Graficos/ (PNG), informe Word. Se pueden borrar y regenerar.
  05_Base_de_datos/   qaqc.db (SQLite): batch, leyes del laboratorio, densidad y Round Robin importados, historial de
                      importaciones (quien, cuando, de que archivo) y copia de la configuracion. Con solo este archivo
                      se puede abrir el proyecto en otra PC (boton «Abrir base de datos»). Varias personas pueden
                      usarlo a la vez desde una carpeta compartida por red.
""",
}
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
        self._asegurar_estructura()

    def _asegurar_estructura(self):
        """Renombra carpetas de versiones antiguas, crea las que falten y escribe el LEEME."""
        try:
            for viejo, nuevo in _ANTIGUOS.items():
                a, b = os.path.join(self.ruta, viejo), os.path.join(self.ruta, nuevo)
                if os.path.isdir(a) and not os.path.exists(b):
                    os.rename(a, b)
            entradas = os.path.join(self.ruta, C_ENTRADAS)
            for tipo, nuevo in MODOS[self.modo]["subcarpetas"].items():
                a, b = os.path.join(entradas, tipo), os.path.join(entradas, nuevo)
                if os.path.isdir(a) and not os.path.exists(b):
                    os.rename(a, b)
                os.makedirs(b, exist_ok=True)
            for c in CARPETAS_FIJAS:
                os.makedirs(os.path.join(self.ruta, c), exist_ok=True)
            leeme = os.path.join(self.ruta, LEEME)
            if not os.path.exists(leeme):
                with open(leeme, "w", encoding="utf-8-sig", newline="\r\n") as f:
                    f.write(TEXTO_LEEME[self.modo].format(nombre=self.nombre, creado=self.meta.get("creado", "")))
        except OSError:
            pass            # carpeta de solo lectura: se puede consultar igual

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
        meta = {"nombre": nombre.strip(), "modo": modo, "version": 2,
                "creado": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "creado_por": _usuario()}
        with open(os.path.join(ruta, NOMBRE_ARCHIVO), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        proyecto = cls(ruta)
        proyecto.registrar("Proyecto creado", f"{MODOS[modo]['titulo']}: {nombre.strip()}")
        return proyecto

    @classmethod
    def desde_base(cls, ruta_db):
        """Abre (o reconstruye) un proyecto a partir de su archivo .db. La carpeta del proyecto es la que contiene el
        archivo (o la superior si esta en 05_Base_de_datos); si falta proyecto.json se recrea con los datos de la base."""
        import qaqc_db
        ruta_db = os.path.abspath(ruta_db)
        with open(ruta_db, "rb") as f:
            if f.read(16) != b"SQLite format 3\x00":
                raise ErrorProyecto("El archivo seleccionado no es una base de datos SQLite de QAQC.")
        carpeta = os.path.dirname(ruta_db)
        raiz = os.path.dirname(carpeta) if os.path.basename(carpeta) == C_BASE else carpeta
        if os.path.isfile(os.path.join(raiz, NOMBRE_ARCHIVO)):
            proyecto = cls(raiz)
            canonica = proyecto.ruta_db
            if os.path.abspath(canonica) != ruta_db and not os.path.exists(canonica):
                shutil.copy2(ruta_db, canonica)
            return proyecto
        db = qaqc_db.BaseDatos(ruta_db)
        modo = db.meta("modo")
        if modo not in MODOS:
            raise ErrorProyecto("La base de datos no indica a que modulo pertenece (mina o diamantina).")
        os.makedirs(os.path.join(raiz, C_BASE), exist_ok=True)
        destino = os.path.join(raiz, C_BASE, "qaqc.db")
        if os.path.abspath(destino) != ruta_db:
            if os.path.exists(destino):
                raise ErrorProyecto(f"Ya hay una base de datos en {os.path.join(raiz, C_BASE)}.")
            shutil.copy2(ruta_db, destino)
        meta = {"nombre": db.meta("nombre") or os.path.basename(raiz), "modo": modo, "version": 2,
                "creado": db.meta("creado") or datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "creado_por": _usuario(),
                "reconstruido_desde_base": True}
        with open(os.path.join(raiz, NOMBRE_ARCHIVO), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        proyecto = cls(raiz)
        proyecto.registrar("Proyecto reconstruido", "desde la base de datos " + ruta_db)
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

    @staticmethod
    def mover_a_papelera(ruta):
        """Quita un proyecto de la lista moviendo su carpeta a `_Papelera` (en la misma carpeta de proyectos): no se borra nada."""
        ruta = os.path.abspath(ruta)
        if not os.path.isfile(os.path.join(ruta, NOMBRE_ARCHIVO)):
            raise ErrorProyecto("La carpeta no es un proyecto QAQC.")
        raiz = os.path.dirname(ruta)
        papelera = os.path.join(raiz, "_Papelera")
        os.makedirs(papelera, exist_ok=True)
        destino = os.path.join(papelera, f"{os.path.basename(ruta)}_{datetime.now():%Y%m%d_%H%M%S}")
        shutil.move(ruta, destino)
        return destino

    # ------------------------------------------------------------------- carpetas
    def carpeta(self, *partes):
        """Ruta dentro del proyecto (la crea si no existe)."""
        ruta = os.path.join(self.ruta, *partes)
        os.makedirs(ruta, exist_ok=True)
        return ruta

    def entradas(self, tipo):
        if tipo not in MODOS[self.modo]["entradas"]:
            raise ErrorProyecto(f"El modulo {self.modo} no tiene entradas de tipo '{tipo}'.")
        return self.carpeta(C_ENTRADAS, MODOS[self.modo]["subcarpetas"][tipo])

    @property
    def ruta_db(self):
        """Base de datos SQLite del proyecto (datos importados, historial y copia de la configuracion)."""
        return os.path.join(self.carpeta(C_BASE), "qaqc.db")

    @property
    def resultados(self):
        return self.carpeta(C_RESULTADOS)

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
        """Quita un archivo del proyecto (lo mueve a la subcarpeta _quitados)."""
        carpeta = self.entradas(tipo)
        origen = os.path.join(carpeta, nombre)
        if os.path.dirname(os.path.abspath(origen)) != os.path.abspath(carpeta):
            raise ErrorProyecto("Nombre de archivo invalido.")
        if not os.path.exists(origen):
            raise ErrorProyecto(f"{nombre} ya no esta en la carpeta del proyecto.")
        papelera = os.path.join(carpeta, "_quitados")
        os.makedirs(papelera, exist_ok=True)
        shutil.move(origen, os.path.join(papelera, f"{datetime.now():%Y%m%d_%H%M%S}_{nombre}"))
        self.registrar("Archivo quitado", f"{tipo}: {nombre}")

    # ----------------------------------------------------------- datos del proyecto
    def ruta_parametros(self, nombre="parametros.json"):
        return os.path.join(self.carpeta(C_PARAMETROS), nombre)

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
        return os.path.join(self.carpeta(C_BITACORA), "ajustes_bitacora.csv")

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
