# -*- coding: utf-8 -*-
"""
Sesion del modulo Operacion mina (blastholes): importacion, procesamiento, tablas,
graficos, control externo, ratio de insercion, informe Word y parametros de estandares.
Es la logica que antes vivia dentro de la ventana Qt; no depende de ninguna interfaz.

@author: frecines
"""
import functools
import os
import shutil
from datetime import datetime

import pandas as pd

import estilo_graficos as eg
import mina_configuracion
import mina_consultas
import mina_parametros as mp
import explicaciones
import nuevos_graficos as ng
from qaqc_estandares import es_referencial as es_referencial_std
import qaqc_calc as calc
import qaqc_config as cfg
import qaqc_db
import qaqc_estandares as estandares
import qaqc_proyecto as qp
import web_util as wu
from web_util import base_info

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
         "Setiembre", "Octubre", "Noviembre", "Diciembre"]
TITULOS = {"blanco": "Blancos", "precedente": "Muestras precedentes vs blanco",
           "duplicado": "Duplicados", "qq": "Q-Q Plot", "rd": "RD-Plot", "estandar": "Estándar",
           "historico": "Histórico por mes - Blancos y Estándares", "rma": "RMA - Laboratorio externo",
           "qq_rma": "Q-Q Plot laboratorio externo vs interno", "rd_rma": "RD-Plot laboratorio externo vs interno",
           "cuss": "CuSS Certimin vs SGS",
           "ba_rma": "Bland-Altman - Laboratorio externo", "sesgo_std": "Sesgo de los estándares",
           "cusum": "★ CUSUM del estándar", "lj": "★ Levey-Jennings (z)", "err_lab": "★ Error por reporte de laboratorio",
           "err_rel": "★ Error relativo vs ley", "matriz": "★ Matrices de precisión y contaminación", "resumen": "★ Resumen del periodo"}


def _plots():
    import qaqc_plots
    return qaqc_plots


def _leer(lector, ruta, hoja):
    try:
        return lector(ruta)
    except ValueError as e:
        if "not found" in str(e) or "Worksheet" in str(e):
            raise ValueError(f"El excel seleccionado debe tener la hoja '{hoja}'.") from e
        raise


class Mina:
    PUBLICOS = ("estado", "cargar_archivo", "quitar_archivo", "procesar", "tablas", "graficos",
                "guardar_graficos", "exportar_reporte", "procesar_externo", "externo",
                "exportar_externo", "ratio", "informe_datos", "informe", "std_leer", "std_clave",
                "std_importar", "std_guardar", "std_exportar", "std_historial", "abrir_resultados", "info_base",
                "parametros", "parametros_guardar", "parametros_defecto", "elementos", "config_exportar", "config_vista", "config_aplicar",
                "consultas", "consulta", "consulta_exportar", "sql_ejecutar", "sql_esquema", "sql_exportar", "grafico_vista")

    def __init__(self, proyecto, ajustes):
        self.proyecto, self.ajustes = proyecto, ajustes
        self.db = qaqc_db.BaseDatos(proyecto.ruta_db)
        self.db.poner_meta(nombre=proyecto.nombre, modo=proyecto.modo, creado=proyecto.meta.get("creado", ""))
        self._restaurar_estandares()
        self.avisos = []
        self._restaurar_parametros()
        self.mp = self._parametros_del_proyecto()
        self.param = self._estandares_del_proyecto()
        self.bd_ini = self.bd_sec = self.bd_cert = self.bd_rma = None
        self.res = self.reporte_rma = None
        self.archivos = {"BD_Leyes": "", "Reporte_QAQC": "", "Control_Externo": ""}
        self.rango = ["", ""]
        self.filtros = {"mallas": [], "reportes": []}
        self.cargar_del_proyecto()

    # ------------------------------------------------------------- proyecto
    def _estandares_del_proyecto(self):
        """Los estandares viven dentro del proyecto (para poder llevarlo a otra PC). Si el
        proyecto aun no tiene los suyos y hay un estandares.json global (version anterior,
        junto al .exe), se copia una sola vez como punto de partida."""
        carpeta = self.proyecto.carpeta(qp.C_PARAMETROS)
        destino = os.path.join(carpeta, estandares.ARCHIVO)
        if not os.path.exists(destino):
            global_ = estandares.Parametros()
            if os.path.exists(global_.ruta):
                shutil.copy2(global_.ruta, destino)
                self.proyecto.registrar("Estandares", "copiados desde " + global_.ruta)
        param = estandares.Parametros(carpeta)
        self._espejar_estandares(param)
        return param

    def _restaurar_estandares(self):
        """Proyecto abierto solo con el .db: se recrean los estandares desde la copia guardada en la base."""
        destino = os.path.join(self.proyecto.carpeta(qp.C_PARAMETROS), estandares.ARCHIVO)
        if not os.path.exists(destino):
            texto = self.db.leer_config("estandares")
            if texto is not None:
                with open(destino, "w", encoding="utf-8", newline="") as f:
                    f.write(texto)
                self.proyecto.registrar("Configuracion restaurada", "estandares desde la base de datos")

    # ---------------------------------------------------- parametros del proyecto
    def _restaurar_parametros(self):
        destino = self.proyecto.ruta_parametros(mp.ARCHIVO)
        texto = self.db.leer_config("mina_parametros")
        if not os.path.exists(destino) and texto is not None:
            with open(destino, "w", encoding="utf-8", newline="") as f:
                f.write(texto)
            self.proyecto.registrar("Configuracion restaurada", "parametros de mina desde la base de datos")

    def _parametros_del_proyecto(self):
        try:
            p = mp.leer(self.proyecto)
        except mp.ErrorParametros as e:
            p = mp.normalizar({})
            self.avisos.append(f"Parámetros de mina inválidos ({e}); se usan los de fábrica. Corríjalos en Parámetros.")
        mp.activar(p)
        return p

    def _guardar_parametros(self, p):
        self.mp = mp.guardar(self.proyecto, p)
        mp.activar(self.mp)
        ruta = self.proyecto.ruta_parametros(mp.ARCHIVO)
        with open(ruta, encoding="utf-8") as f:
            self.db.guardar_config("mina_parametros", f.read())
        self.res = None                                   # los elementos o limites cambiaron: hay que reprocesar
        self.bd_rma = self.reporte_rma = None

    def parametros(self):
        return wu.limpiar({"p": self.mp, "fabrica": mp.elementos(self.mp)[:len(mp.ELEMENTOS_FABRICA)],
                           "elementos": mp.elementos(self.mp), "etiquetas": {e: cfg.ETIQUETA[e] for e in cfg.ELEMENTOS},
                           "blancos": {k: v["nombre"] for k, v in cfg.BLANCOS.items()},
                           "duplicados": {k: v["nombre"] for k, v in cfg.DUPLICADOS.items()}})

    def parametros_defecto(self):
        d = mp.normalizar({})
        return wu.limpiar({"p": d, "fabrica": mp.ELEMENTOS_FABRICA, "elementos": mp.elementos(d),
                           "etiquetas": dict(mp._F["ETIQUETA"]), "blancos": {k: v["nombre"] for k, v in cfg.BLANCOS.items()},
                           "duplicados": {k: v["nombre"] for k, v in cfg.DUPLICADOS.items()}})

    def parametros_guardar(self, formulario):
        nuevo = mp.validar(mp.normalizar(formulario))
        cambios = mp.diferencias(self.mp, nuevo)
        if cambios:
            self._guardar_parametros(nuevo)
            self._registrar("Parámetros guardados: " + "; ".join(f"{k}: {a} -> {b}" for k, a, b in cambios[:10]))
        return {"cambios": len(cambios), "estado": self.estado()}

    def elementos(self):
        return [{"clave": e, "etiqueta": cfg.ETIQUETA[e], "analito": cfg.ANALITO[e], "base": e in mp.ELEMENTOS_FABRICA} for e in cfg.ELEMENTOS]

    # ---------------------------------------------------- libro de configuracion
    def config_exportar(self, ruta):
        mina_configuracion.exportar(ruta, self.mp, self.param.estandares)
        return {"ruta": ruta}

    def config_vista(self, ruta):
        c = mina_configuracion.leer(ruta, self.mp, self.param.estandares)
        cambios = [[k, str(a), str(b)] for k, a, b in mp.diferencias(self.mp, c["p"])]
        std_cambia = False
        if c["estandares"] is not None:
            dif = estandares.diferencias(self.param.estandares, c["estandares"])
            std_cambia = bool(dif)
            cambios += [["estándar " + str(x[0]), str(x[1]), str(x[2])] for x in dif]
        return wu.limpiar({"hojas": c["hojas"], "cambios": cambios, "requiere_clave": std_cambia})

    def config_aplicar(self, ruta, clave=""):
        c = mina_configuracion.leer(ruta, self.mp, self.param.estandares)
        std_cambia = c["estandares"] is not None and bool(estandares.diferencias(self.param.estandares, c["estandares"]))
        if std_cambia and not self.param.clave_correcta(str(clave)):
            raise ValueError("Contraseña de estándares incorrecta: el libro cambia estándares.")
        n = len(mp.diferencias(self.mp, c["p"]))
        if n:
            self._guardar_parametros(c["p"])
        if std_cambia:
            self.param.guardar(c["estandares"], None)
            self._espejar_estandares()
            self.res = None
        self._registrar(f"Configuración importada ({', '.join(c['hojas'])}): {n} cambios de parámetros" + (", estándares actualizados" if std_cambia else ""))
        return {"hojas": c["hojas"], "cambios": n, "estandares": std_cambia, "estado": self.estado()}

    # ---------------------------------------------------- consultas hechas
    def consultas(self):
        return [{"clave": k, "titulo": v[0], "descripcion": v[1], "elemento": v[2]} for k, v in mina_consultas.CONSULTAS.items()]

    def _consulta_df(self, clave, elemento):
        if self.res is None:
            raise ValueError("Primero procese los datos en Importación.")
        return mina_consultas.ejecutar(clave, self.res, self.res.bd_total, elemento)

    def consulta(self, clave, elemento="Todos"):
        df = self._consulta_df(clave, elemento)
        return wu.limpiar({"titulo": mina_consultas.CONSULTAS[clave][0], "filas": len(df),
                           "tabla": wu.a_tabla(df, 3, semaforo=False, max_filas=500)})

    def consulta_exportar(self, clave, ruta, elemento="Todos"):
        df = self._consulta_df(clave, elemento)
        df.to_excel(ruta, index=False, sheet_name=mina_consultas.CONSULTAS[clave][0][:31])
        self._registrar(f"Consulta exportada: {mina_consultas.CONSULTAS[clave][0]} ({len(df)} filas)")
        return {"ruta": ruta, "filas": len(df)}

    def _espejar_estandares(self, param=None):
        param = param or self.param
        for clave, ruta in (("estandares", param.ruta), ("historial_estandares", param.ruta_historial)):
            if os.path.exists(ruta):
                with open(ruta, encoding="utf-8-sig", newline="") as f:
                    texto = f.read()
                if texto != self.db.leer_config(clave):
                    self.db.guardar_config(clave, texto)

    def _registrar(self, texto):
        self.proyecto.registrar("Mina", texto)

    # ----------------------------------------------- base de datos: carpeta -> base -> memoria
    LECTORES = {"BD_Leyes": ("leer_bd_leyes", "General"), "Reporte_QAQC": ("leer_reporte_qaqc", "LEYES SGS"),
                "Control_Externo": ("leer_reporte_externo", None)}

    def _importar_a_base(self, tipo, ruta):
        """Lee el Excel y lo guarda en la base (reemplaza la version anterior de ese tipo)."""
        lector, hoja = self.LECTORES[tipo]
        df = _leer(getattr(calc, lector), ruta, hoja) if hoja else getattr(calc, lector)(ruta)
        if tipo == "BD_Leyes":
            ids = pd.to_numeric(df.get("SAMPLE_ID"), errors="coerce").dropna()
            if ids.empty:
                raise ValueError("La hoja 'General' no tiene la columna SAMPLE_ID con valores numericos.")
        self.db.importar_tabla(tipo, os.path.basename(ruta), df, qaqc_db.hash_archivo(ruta), os.path.getsize(ruta))

    def sincronizar(self):
        """Lleva a la base el archivo mas reciente de cada tipo si es nuevo o cambio (no relee los ya importados)."""
        for tipo in self.LECTORES:
            ruta = self.proyecto.archivo_reciente(tipo)
            if ruta and not self.db.activo_igual(tipo, os.path.basename(ruta), qaqc_db.hash_archivo(ruta)):
                try:
                    self._importar_a_base(tipo, ruta)
                except Exception as e:  # noqa: BLE001 - un archivo malo no impide abrir el proyecto
                    self.avisos.append(f"{os.path.basename(ruta)}: {e}")

    def _cargar_de_base(self):
        """Pone en memoria lo que hay en la base (las tablas de la ultima importacion de cada tipo)."""
        self.bd_ini = self.db.leer_tabla("BD_Leyes")
        self.bd_sec = self.db.leer_tabla("Reporte_QAQC")
        self.bd_cert = self.db.leer_tabla("Control_Externo")
        self.bd_rma = self.reporte_rma = None
        for tipo in self.archivos:
            info = self.db.info_archivo(tipo)
            self.archivos[tipo] = info["nombre"] if info else ""
        if self.bd_ini is not None:
            ids = pd.to_numeric(self.bd_ini["SAMPLE_ID"], errors="coerce").dropna()
            self.rango = [str(int(ids.min())), str(int(ids.max()))]
        self._actualizar_filtros()

    def cargar_del_proyecto(self):
        """Importa a la base lo nuevo de 01_Entradas y carga todo desde la base."""
        self.sincronizar()
        self._cargar_de_base()

    def cargar_archivo(self, tipo, ruta):
        """Copia el archivo al proyecto, lo guarda en la base y lo carga."""
        copia, accion = self.proyecto.importar(tipo, ruta)
        self._importar_a_base(tipo, copia)
        self._cargar_de_base()
        self._registrar(f"Archivo {accion} e importado a la base: {os.path.basename(copia)}")
        return self.estado()

    def quitar_archivo(self, tipo):
        ruta = self.proyecto.archivo_reciente(tipo)
        if ruta:
            self.proyecto.quitar(tipo, os.path.basename(ruta))
        self.db.desactivar(tipo, self.archivos.get(tipo) or (os.path.basename(ruta) if ruta else ""))
        self.res = None
        self._cargar_de_base()
        return self.estado()

    def _actualizar_filtros(self):
        if self.bd_ini is None or self.bd_sec is None:
            self.filtros = {"mallas": [], "reportes": []}
            return
        ids = pd.to_numeric(self.bd_ini["SAMPLE_ID"], errors="coerce")
        sec = self.bd_sec[pd.to_numeric(self.bd_sec["SAMPLE_ID"], errors="coerce").isin(ids)]
        self.filtros = {"mallas": list(calc.opciones_filtro(sec, "Malla")),
                        "reportes": list(calc.opciones_filtro(sec, "Scheme"))}

    # ----------------------------------------------------------------- estado
    def estado(self):
        conteo = {}
        estandares_lista = []
        if self.res is not None:
            conteo = {str(k): int(v) for k, v in self.res.conteo_controles().items()}
            estandares_lista = [{"clave": c, "texto": f"{conf['codigo']} - {conf['titulo']} ({c})"}
                                for c, conf in self.res.conf_std.items()]
        return wu.limpiar({
            "proyecto": self.proyecto.nombre, "archivos": self.archivos, "rango": self.rango,
            "filtros": self.filtros, "procesado": self.res is not None,
            "externo_cargado": self.bd_cert is not None, "externo_procesado": self.bd_rma is not None,
            "muestras": 0 if self.res is None else len(self.res.bd_total), "conteo": conteo,
            "estandares": estandares_lista, "avisos": self.avisos,
            "actividad": self.proyecto.leer_actividad(60), "ruta_resultados": self.proyecto.resultados,
            "listo": self.bd_ini is not None and self.bd_sec is not None})

    # ------------------------------------------------------------- procesamiento
    def procesar(self, vmin, vmax, malla=None, reporte=None):
        if self.bd_ini is None or self.bd_sec is None:
            raise ValueError("Cargue la BD de Leyes y el Reporte de Muestras QAQC.")
        try:
            vmin, vmax = int(vmin), int(vmax)
        except (TypeError, ValueError):
            raise ValueError("Ingrese el SAMPLE_ID minimo y maximo.") from None
        if vmax <= vmin:
            raise ValueError("Verifique que el valor maximo sea mayor al minimo.")
        malla = malla if malla and not malla.startswith("(") else None
        reporte = reporte if reporte and not reporte.startswith("(") else None
        bd_total, avisos = calc.unir_bases(self.bd_ini, self.bd_sec, vmin, vmax, malla, reporte)
        self.res = calc.ResultadosQAQC(bd_total, dict(self.param.estandares))
        self.rango = [str(vmin), str(vmax)]
        self.bd_rma = self.reporte_rma = None            # la union cambio: reprocesar el externo
        self.avisos = list(avisos)
        conteo = self.res.conteo_controles()
        sin = [c for c in conteo.index if c not in calc.controles_conocidos(self.param.estandares)]
        if sin:
            self.avisos.append("Controles sin parametros (no se evaluan): " + ", ".join(map(str, sin)))
        filtros = [f"rango {vmin} - {vmax}"] + ([f"malla {malla}"] if malla else []) + \
                  ([f"reporte {reporte}"] if reporte else [])
        self._registrar(f"Procesado ({', '.join(filtros)}): {len(bd_total)} muestras")
        return self.estado()

    def tablas(self):
        if self.res is None:
            return {}
        r = self.res.reportes
        colores = estandares.colores(self.param.estandares)
        t = wu.a_tabla
        return {"Blanco Fino": t(r["Blanco Fino"], 4, gris_primera=True),
                "Blanco Grueso": t(r["Blanco Grueso"], 4, gris_primera=True),
                "Duplicado": t(r["Duplicado"], 4, gris_primera=True),
                "Estandares": t(r["Estandares"], 4, colores=colores, col_color=0),
                "Estandares por Analito": t(r["Estandares por Analito"], 4, colores=colores, col_color=1),
                "Errores estandares": t(calc.errores_estandares(self.res), 4, colores=colores, col_color=0),
                "ErrorBlancoFino": t(r["ErrorBlancoFino"], 4), "ErrorBlancoGrueso": t(r["ErrorBlancoGrueso"], 4),
                "ErrorDuplicadoCampo": t(r["ErrorDuplicadoCampo"], 4),
                "ErrorRechazoGrueso": t(r["ErrorRechazoGrueso"], 4),
                "ErrorDuplicadoPulpa": t(r["ErrorDuplicadoPulpa"], 4)}

    # ----------------------------------------------------------------- graficos
    def _lista_blanco(self, clave, meses=False, prefijo=""):
        plots = _plots()
        conf, df = cfg.BLANCOS[clave], self.res.blancos[clave]
        sufijo = " Hist" if meses else ""
        return [(f"{prefijo}{cfg.ETIQUETA[e]}", f"{conf['nombre']} {e}{sufijo}", (10, 6),
                 functools.partial(plots.grafico_blanco, df=df, elemento=e, titulo=f"{conf['nombre']} {e}",
                                   tasa_error=calc.tasa(df, f"{e}_ERR"), meses=meses))
                for e in cfg.ELEMENTOS]

    def _lista_precedente(self, clave):
        plots = _plots()
        nombre, df = cfg.BLANCOS[clave]["nombre"], self.res.blancos[clave]
        graficos = []
        for e in cfg.ELEMENTOS:
            titulo = f"Muestra Precedente vs {nombre} {cfg.ETIQUETA[e]}"
            graficos.append((cfg.ETIQUETA[e], titulo, (10, 6),
                             functools.partial(plots.grafico_precedente, df=df, elemento=e, titulo=titulo)))
        return graficos

    def _lista_duplicado(self, clave):
        plots = _plots()
        conf, df = cfg.DUPLICADOS[clave], self.res.duplicados[clave]
        return [(cfg.ETIQUETA[e], f"{conf['titulo']} {e}", (8, 8),
                 functools.partial(plots.grafico_duplicado, df=df, elemento=e, conf=conf,
                                   tasa_error=calc.tasa(df, f"{e}_ERR")))
                for e in cfg.ELEMENTOS]

    def _lista_qq_duplicado(self, clave):
        plots = _plots()
        df = self.res.duplicados[clave]
        graficos = []
        for e in cfg.ELEMENTOS:
            et = cfg.ETIQUETA[e]
            graficos.append((et, f"Q-Q Plot {e} {clave}", (8, 8), functools.partial(
                plots.grafico_qq, x=df[f"{e}_O"], y=df[f"{e}_D"], titulo=f"Q-Q Plot {clave} {e}",
                xlabel="Original", ylabel="Duplicado", nombre_x=f"{et} Orig", nombre_y=f"{et} Dup")))
        return graficos

    def _lista_rd_duplicado(self, clave):
        plots = _plots()
        df = self.res.duplicados[clave]
        graficos = []
        for e in cfg.ELEMENTOS:
            et = cfg.ETIQUETA[e]
            titulo = f"{clave} {et} RD-Plot"
            graficos.append((et, titulo, (10, 8), functools.partial(
                plots.grafico_rd, df=df, col_prom=f"{e}_PROM", col_rd=f"{e}_RD",
                titulo=titulo, etiqueta=et, id_col="SAMPLE_ORIG")))
        return graficos

    def _lista_estandar(self, clave, meses=False, prefijo=""):
        plots = _plots()
        conf, df = self.res.conf_std[clave], self.res.estandares[clave]
        sufijo = " Hist" if meses else ""
        return [(f"{prefijo}{cfg.ETIQUETA[e]}", f"{conf['titulo']} {cfg.ETIQUETA[e]}{sufijo}", (10, 6),
                 functools.partial(plots.grafico_estandar, df=df, elemento=e, conf=conf, meses=meses))
                for e in ["CU", "AG", "AS", "MO", "ZN"]]

    def _lista_historico(self, incluir_blancos=True):
        graficos = []
        if incluir_blancos:
            for clave in cfg.BLANCOS:
                graficos += self._lista_blanco(clave, meses=True, prefijo=f"{clave} ")
        for clave, conf in self.res.conf_std.items():
            graficos += self._lista_estandar(clave, meses=True, prefijo=f"{conf['codigo']} ")
        return graficos

    def _pares_externos(self):
        for col_sgs, (_, etiqueta, unidad) in cfg.EXTERNO.items():
            yield etiqueta, unidad, calc.pares_externo(self.bd_rma, col_sgs)

    def _lista_rma(self):
        plots = _plots()
        graficos = []
        for et, unidad, p in self._pares_externos():
            dibujar = functools.partial(plots.grafico_rma, pares=p, etiqueta=et, unidad=unidad,
                                        sesgo=calc.sesgo_rma(p["X"], p["Y"]))
            graficos.append((et, f"{et.upper()} RMA PLOT", (9, 8), dibujar))
        return graficos

    def _lista_qq_rma(self):
        plots = _plots()
        graficos = []
        for et, _, p in self._pares_externos():
            dibujar = functools.partial(
                plots.grafico_qq, x=p["X"], y=p["Y"], titulo=f"{et.upper()}% QQ-Plot",
                xlabel="SGS Toromocho", ylabel="Certimin", nombre_x=f"{et} SGS",
                nombre_y=f"{et} Cert", etiqueta=f"{et.upper()} Q-Q Plot")
            graficos.append((et, f"Q-Q Plot {et.upper()} RMA", (8, 8), dibujar))
        return graficos

    def _lista_rd_rma(self):
        plots = _plots()
        graficos = []
        for et, _, p in self._pares_externos():
            titulo = f"RMA {et} RD-Plot"
            dibujar = functools.partial(plots.grafico_rd, df=p, col_prom="PROM", col_rd="RD",
                                        titulo=titulo, etiqueta=et)
            graficos.append((et, titulo, (10, 8), dibujar))
        return graficos

    def _lista_ba_rma(self):
        """Bland-Altman del control externo (grafico adicional, solo en la aplicacion)."""
        graficos = []
        for et, unidad, p in self._pares_externos():
            graficos.append((et, f"Bland-Altman {et}", (10, 5.2), functools.partial(
                ng.bland_altman, x=p["X"], y=p["Y"], titulo=f"Control externo — {et}: concordancia", unidad=unidad, ids=p["SAMPLE_ID"].values,
                pie=f"{cfg.LAB_INTERNO} vs {cfg.LAB_EXTERNO}")))
        return graficos

    def _lista_sesgo_std(self):
        """Sesgo de todos los estandares con valor certificado (grafico adicional)."""
        filas = []
        for clave, conf in self.res.conf_std.items():
            df = self.res.estandares[clave]
            for e in ["CU", "AG", "AS", "MO", "ZN"]:
                bv = conf["BV"].get(e)
                if bv is None or es_referencial_std(conf, e) or df[e].count() == 0:
                    continue
                s = calc.sesgo_estandar(df, conf, e)
                filas.append({"elem": cfg.ETIQUETA[e], "std": conf["codigo"], "sesgo": s, "clase": calc.clasificar_sesgo(s).capitalize()})
        return [("Sesgo", "Sesgo de los estándares", (10, 3 + 0.35 * max(len(filas), 1)), functools.partial(
            ng.sesgo_barras, t4=pd.DataFrame(filas, columns=["elem", "std", "sesgo", "clase"]), pie="Operación mina"))]

    # ---- graficos informativos (solo en la aplicacion; los mismos que tiene diamantina)
    def _lista_serie_std(self, clave, funcion, prefijo):
        conf, df = self.res.conf_std[clave], self.res.estandares[clave]
        graficos = []
        for e in ["CU", "AG", "AS", "MO", "ZN"]:
            if e not in df or df[e].count() < 3:
                continue
            d = ng.serie_estandar(df[e], ids=df["SAMPLE_ID"])
            nombre = "deriva (CUSUM)" if funcion is ng.cusum else "escala z"
            graficos.append((cfg.ETIQUETA[e], f"{prefijo} {conf['codigo']} {e}", (10, 5), functools.partial(
                funcion, d=d, titulo=f"{conf['codigo']} — {cfg.ETIQUETA[e]}: {nombre}", pie="Operación mina")))
        return graficos

    def _lista_err_lab(self, clave):
        df = self.res.duplicados[clave]
        return [(cfg.ETIQUETA[e], f"Error por reporte {clave} {e}", (10, 5), functools.partial(
            ng.error_por_batch, d=pd.DataFrame({"BATCH": df["LAB_REPORT"], "error": df[f"{e}_ERR"]}).dropna(),
            titulo=f"{cfg.DUPLICADOS[clave]['nombre']} — {cfg.ETIQUETA[e]}: tasa de error por reporte", pie="Operación mina",
            etiqueta="Reporte de laboratorio")) for e in cfg.ELEMENTOS if f"{e}_ERR" in df]

    def _lista_err_rel(self, clave):
        df = self.res.duplicados[clave]
        return [(cfg.ETIQUETA[e], f"Error relativo {clave} {e}", (8, 6.5), functools.partial(
            ng.error_relativo, d=pd.DataFrame({"COD_LAB": df["SAMPLE_ID"], "promedio": df[f"{e}_PROM"], "ER": df[f"{e}_RD"].abs()}),
            titulo=f"{cfg.DUPLICADOS[clave]['nombre']} — {cfg.ETIQUETA[e]}: error relativo vs ley", unidad="%", pie="Operación mina"))
            for e in cfg.ELEMENTOS if f"{e}_RD" in df]

    @staticmethod
    def _clase_te(te, umbral):
        return "Aceptable" if te <= umbral else "Marginal" if te <= 2 * umbral else "Pobre"

    def _tabla_te(self):
        """Tasas de error por control y elemento: duplicados (precision, umbral 10 %) y blancos (contaminacion, 5 %)."""
        filas = []
        for tipo, fuente, umbral in (("p", self.res.duplicados, 10), ("c", self.res.blancos, 5)):
            for clave, df in fuente.items():
                for e in cfg.ELEMENTOS:
                    if f"{e}_ERR" not in df:
                        continue
                    te = calc.tasa(df, f"{e}_ERR")
                    if pd.notna(te):
                        filas.append({"tipo": tipo, "control": clave, "elem": cfg.ETIQUETA[e], "TE": te, "clase": self._clase_te(te, umbral)})
        return pd.DataFrame(filas, columns=["tipo", "control", "elem", "TE", "clase"])

    def _lista_matriz(self):
        t = self._tabla_te()
        columnas = [cfg.ETIQUETA[e] for e in cfg.ELEMENTOS]
        graficos = []
        for tipo, titulo, sub_ in (("p", "Precisión: tasa de error por elemento", "Verde ≤ 10 % · ámbar 10–20 % · rojo > 20 %"),
                                   ("c", "Contaminación: tasa de error por elemento", "Verde ≤ 5 %")):
            d = t[t.tipo == tipo]
            filas = list(dict.fromkeys(d.control))
            graficos.append((titulo.split(":")[0], f"Matriz {titulo.split(':')[0]}", (8.2, 1.9 + 0.55 * max(len(filas), 1)),
                             functools.partial(ng.matriz, t=d, filas=filas, columnas=columnas, valor="TE", titulo=titulo, subtitulo=sub_, pie="Operación mina")))
        return graficos

    def _lista_resumen(self):
        t = self._tabla_te()
        tarj = []
        for etq, tipo in (("PRECISIÓN", "p"), ("CONTAMINACIÓN", "c")):
            d = t[t.tipo == tipo]
            if len(d):
                w = d.sort_values("TE", ascending=False).iloc[0]
                tarj.append((etq, w["clase"], f"Peor caso: {w.elem} {w.control} · TE {w.TE:.1f} %", eg.color_clase(w["clase"])))
        filas = self._lista_sesgo_std()[0][3].keywords["t4"]
        if len(filas):
            w = filas.reindex(filas.sesgo.abs().sort_values(ascending=False).index).iloc[0]
            tarj.append(("EXACTITUD", w["clase"], f"Peor caso: {w.elem} {w['std']} · sesgo {w.sesgo:+.1f} %", eg.color_clase(w["clase"])))
        tarj.append(("MUESTRAS", f"{len(self.res.bd_total):,}", "Muestras del rango procesado", eg.AZUL))
        return [("Resumen", "Resumen del periodo", (10, 3.4), functools.partial(
            ng.panel, tarjetas=tarj, titulo="Resumen del periodo", subtitulo="Estado de cada evaluación de un vistazo", pie="Operación mina"))]

    def _lista_cuss(self):
        plots = _plots()
        return [("CuCi vs CuSS", "LinePlot CUSS CUCI", (12, 8),
                 functools.partial(plots.grafico_cuss, bd_rma=self.bd_rma, incluir_cuci=True)),
                ("CuSS Cert vs SGS", "LinePlot CUSS SGS vs CERT", (12, 8),
                 functools.partial(plots.grafico_cuss, bd_rma=self.bd_rma, incluir_cuci=False))]

    def _avisos_referenciales(self, claves):
        ref = [f"{self.res.conf_std[c]['codigo']} {cfg.ETIQUETA[e]} (CV {cv:.2f}%, {cat})"
               for c in claves for e, cv, cat in estandares.elementos_referenciales(self.res.conf_std[c])]
        return [f"Valores referenciales (CV del BV > {cfg.UMBRAL_CV_ESTANDAR}%): " + ", ".join(ref)] if ref else []

    def _lista(self, grupo, clave):
        if grupo in ("sesgo_std", "matriz", "resumen"):
            if self.res is None:
                raise ValueError("Primero procese los datos en Importación.")
            return {"sesgo_std": self._lista_sesgo_std, "matriz": self._lista_matriz, "resumen": self._lista_resumen}[grupo]()
        if grupo in ("cusum", "lj", "err_lab", "err_rel"):
            if self.res is None:
                raise ValueError("Primero procese los datos en Importación.")
            if not clave:
                raise ValueError("Elija un estándar o un duplicado.")
            if grupo == "err_lab":
                return self._lista_err_lab(clave)
            if grupo == "err_rel":
                return self._lista_err_rel(clave)
            return self._lista_serie_std(clave, ng.cusum if grupo == "cusum" else ng.levey_jennings, TITULOS[grupo])
        if grupo in ("rma", "qq_rma", "rd_rma", "cuss", "ba_rma"):
            if self.bd_rma is None:
                raise ValueError("Procese primero el control externo.")
            return getattr(self, "_lista_" + grupo)()
        if self.res is None:
            raise ValueError("Primero procese los datos en Importación.")
        if grupo == "blanco":
            return self._lista_blanco(clave)
        if grupo == "precedente":
            return self._lista_precedente(clave)
        if grupo == "duplicado":
            return self._lista_duplicado(clave)
        if grupo == "qq":
            return self._lista_qq_duplicado(clave)
        if grupo == "rd":
            return self._lista_rd_duplicado(clave)
        if grupo == "estandar":
            if not clave:
                raise ValueError("No hay estandares con muestras en el rango procesado.")
            return self._lista_estandar(clave)
        if grupo == "historico":
            return self._lista_historico()
        raise ValueError(f"Grafico desconocido: {grupo}")

    # ------------------------------------------------------- consultas SQL libres
    def sql_ejecutar(self, texto):
        cols, filas, truncado = self.db.consulta_sql(texto)
        return wu.limpiar({"columnas": cols, "filas": filas, "truncado": truncado, "n": len(filas)})

    def sql_esquema(self):
        return {t: [list(c) for c in cs] for t, cs in self.db.esquema().items()}

    def sql_exportar(self, texto, ruta):
        cols, filas, _ = self.db.consulta_sql(texto)
        pd.DataFrame(filas, columns=cols).to_excel(ruta, index=False)
        return {"ruta": ruta, "filas": len(filas)}

    def _batch_de(self):
        """(texto -> reporte de laboratorio | None, 'Reporte'): el «batch» de mina es el reporte (LAB_REPORT) de cada muestra."""
        import re
        bd = getattr(self.res, "bd_total", None)
        if bd is None or "LAB_REPORT" not in bd:
            return None
        if getattr(self, "_mapa_rep_id", None) != id(bd):
            idx = bd.drop_duplicates("SAMPLE_ID")
            self._mapa_rep = dict(zip(idx["SAMPLE_ID"].astype(str), idx["LAB_REPORT"].astype(str)))
            self._mapa_rep_id = id(bd)
        mapa = self._mapa_rep

        def buscar(texto):
            for tok in re.findall(r"\d{3,9}", str(texto)):
                v = mapa.get(tok)
                if v is not None and v != "nan":
                    return v
            return None
        return buscar, "Reporte"

    def grafico_vista(self, grupo, clave, indice, vista):
        """Un solo grafico de un boton (pestana `indice`) con zoom, limites de ejes o color por batch."""
        _, archivo, tam, dib = self._lista(grupo, clave)[int(indice)]
        return dict(archivo=archivo, **wu.figura_web(dib, tam, vista=vista, batch_de=self._batch_de()))

    def graficos(self, grupo, clave=None, vista=None):
        """Todos los graficos de un boton (una pestana por elemento), listos para mostrar."""
        lista = self._lista(grupo, clave)
        avisos = []
        if grupo == "estandar":
            avisos = self._avisos_referenciales([clave])
        elif grupo == "historico":
            avisos = self._avisos_referenciales(list(self.res.conf_std))
        titulo = TITULOS.get(grupo, grupo)
        if clave and grupo in ("blanco", "precedente", "duplicado", "qq", "rd", "err_lab", "err_rel"):
            base = cfg.BLANCOS if grupo in ("blanco", "precedente") else cfg.DUPLICADOS
            titulo = f"{titulo} - {base[clave]['nombre']}"
        elif grupo == "estandar":
            titulo = self.res.conf_std[clave]["titulo"]
        elif grupo in ("cusum", "lj"):
            titulo = f"{titulo} - {self.res.conf_std[clave]['titulo']}"
        return {"titulo": titulo, "avisos": avisos, "explicacion": explicaciones.texto(grupo) or explicaciones.texto(
                {"duplicado": "Duplicados", "qq": "★ Q-Q de duplicados", "rd": "★ RD-Plot de duplicados", "blanco": "Blancos", "precedente": "★ Precedente vs blanco",
                 "estandar": "Estándares", "historico": "★ Histórico de estándares", "rma": "Regresión RMA", "qq_rma": "★ Q-Q", "rd_rma": "★ RD-Plot",
                 "ba_rma": "★ Bland-Altman"}.get(grupo, "")),
                "graficos": [dict(nombre=pestana, archivo=archivo, **wu.figura_web(dib, tam, vista=vista, batch_de=self._batch_de()))
                             for pestana, archivo, tam, dib in lista]}

    def guardar_graficos(self, grupo, clave=None):
        lista = self._lista(grupo, clave)
        carpeta = self.proyecto.carpeta(qp.C_RESULTADOS, "Graficos")
        rutas = [wu.guardar_png(dib, tam, os.path.join(carpeta, f"{archivo}.png"))
                 for _, archivo, tam, dib in lista]
        self._registrar(f"{len(rutas)} graficos guardados en {carpeta}")
        return {"carpeta": carpeta, "cantidad": len(rutas)}

    # ------------------------------------------------------------------ reportes
    def exportar_reporte(self):
        if self.res is None:
            raise ValueError("Primero procese los datos.")
        ruta = os.path.join(self.proyecto.resultados, "Reporte_QAQC.xlsx")
        calc.exportar_excel(self.res.reportes, ruta)
        self._registrar(f"Reporte exportado: {ruta}")
        return {"ruta": ruta}

    def procesar_externo(self):
        if self.res is None:
            raise ValueError("Primero procese los datos en Importación.")
        if self.bd_cert is None:
            raise ValueError("Cargue el reporte del laboratorio externo.")
        vmin, vmax = int(self.rango[0]), int(self.rango[1])
        self.bd_rma = calc.procesar_externo(self.bd_cert, self.res.bd_total, vmin, vmax)
        self.reporte_rma = calc.reporte_externo(self.bd_rma)
        self._registrar(f"Control externo procesado: {len(self.bd_rma)} muestras")
        return self.estado()

    def externo(self):
        if self.reporte_rma is None:
            return None
        return wu.a_tabla(self.reporte_rma, 4, gris_primera=True)

    def exportar_externo(self):
        if self.reporte_rma is None:
            raise ValueError("Procese primero el control externo.")
        ruta = os.path.join(self.proyecto.resultados, "Reporte_QAQC_Ext.xlsx")
        calc.exportar_excel({"RMA SGS-CERT": self.reporte_rma}, ruta)
        self._registrar(f"Reporte de control externo exportado: {ruta}")
        return {"ruta": ruta}

    def ratio(self, anio, mes):
        if self.res is None:
            raise ValueError("Primero procese los datos en Importación.")
        if not str(anio).strip() or not str(mes).strip():
            raise ValueError("Ingrese el Año y el Mes.")
        n_externo = int(self.bd_rma["CU"].count()) if self.bd_rma is not None else 0
        df = calc.ratio_insercion(self.res.bd_total, n_externo, str(anio).strip(), str(mes).strip())
        t = wu.a_tabla(df, 2, semaforo=False)
        t["negrita_filas"] = [i for i in range(len(df)) if i < 2 or i == len(df) - 1]
        t["aviso"] = "" if self.bd_rma is not None else \
            "Ratio de inserción sin control externo (no se procesó la pestaña Control externo)."
        return t

    # ------------------------------------------------------------------- informe
    def informe_datos(self):
        import qaqc_informe
        if self.res is None:
            raise ValueError("Primero procese los datos.")
        desde, hasta = qaqc_informe.fechas_periodo(self.res.bd_total)
        fin = datetime.strptime(hasta, "%d.%m.%Y")
        g = self.ajustes.get
        return {"para": g("informe_para", ""), "de": g("informe_de", "Equipo Geología Mina"),
                "fecha": datetime.now().strftime("%d/%m/%Y"), "mes": MESES[fin.month - 1],
                "anio": str(fin.year), "periodo_desde": desde, "periodo_hasta": hasta,
                "anexo": bool(g("informe_anexo", True)), "acumulado": bool(g("informe_acumulado", True)),
                "externo": self.bd_rma is not None}

    def informe(self, datos):
        import qaqc_informe
        if self.res is None:
            raise ValueError("Primero procese los datos.")
        datos = {k: (v.strip() if isinstance(v, str) else v) for k, v in dict(datos).items()}
        for clave, nombre in (("informe_para", "para"), ("informe_de", "de"),
                              ("informe_anexo", "anexo"), ("informe_acumulado", "acumulado")):
            self.ajustes.set(clave, datos.get(nombre))
        n_externo = int(self.bd_rma["CU"].count()) if self.bd_rma is not None else 0
        datos.update(res=self.res, reporte_rma=self.reporte_rma if self.bd_rma is not None else None,
                     ratio=calc.ratio_insercion(self.res.bd_total, n_externo, datos["anio"], datos["mes"].upper()),
                     colores=estandares.colores(self.param.estandares))
        anexo = []
        if datos.get("anexo"):
            anexo = [("Duplicado de Campo", self._lista_duplicado("DC")),
                     ("Duplicado Grueso o de Rechazo", self._lista_duplicado("RG")),
                     ("Duplicado de Pulpa", self._lista_duplicado("DP")),
                     ("Blanco Grueso", self._lista_precedente("BG") + self._lista_blanco("BG")),
                     ("Blanco Fino", self._lista_precedente("BF") + self._lista_blanco("BF")),
                     ("Materiales de Referencia (Estándares)",
                      [g for c in self.res.conf_std for g in self._lista_estandar(c)])]
            if self.bd_rma is not None:
                anexo += [("Control Externo", self._lista_rma() + self._lista_qq_rma() + self._lista_rd_rma()),
                          ("Cu soluble en ácido sulfúrico (CuSS), Cu soluble en ácido cítrico (CuCi)",
                           self._lista_cuss())]
        acumulado = self._lista_historico(incluir_blancos=False) if datos.get("acumulado") else []
        nombre = f"Informe_de_Control_de_Calidad_{datos['mes']}{datos['anio']}.docx".replace(" ", "_")
        ruta = os.path.join(self.proyecto.resultados, nombre)
        with eg.con_clasico(datos.get("grafico_clasico")):
            qaqc_informe.generar(ruta, datos, anexo, acumulado)
        self._registrar(f"Informe generado: {ruta}")
        return {"ruta": ruta, "avisos": self._avisos_referenciales(list(self.res.conf_std))}

    def info_base(self):
        return base_info(self.db)

    def abrir_resultados(self):
        wu.abrir_ruta(self.proyecto.resultados)

    # ------------------------------------------------------------------ estandares
    def std_leer(self):
        p = self.param
        return wu.limpiar({
            "ruta": p.ruta, "actualizado": p.actualizado, "aviso": p.aviso,
            "elementos": [{"clave": e, "analito": cfg.ANALITO[e]} for e in cfg.ELEMENTOS_STD],
            "estandares": {c: {"codigo": v["codigo"], "titulo": v["titulo"],
                               **{k: v.get(k, {}) for k in ("BV", "CV", "MH", "DE")}}
                           for c, v in p.estandares.items()}})

    def std_clave(self, clave):
        return self.param.clave_correcta(str(clave))

    def _normalizar_std(self, trabajo):
        out = {}
        for c, v in trabajo.items():
            out[c] = dict(codigo=str(v.get("codigo") or c).strip(), titulo=str(v.get("titulo") or f"Estandar {c}").strip(),
                          **{k: {e: float(x) for e, x in (v.get(k) or {}).items() if x not in (None, "")}
                             for k in ("BV", "CV", "MH", "DE")})
        return out

    def std_importar(self, ruta, trabajo):
        actuales = self._normalizar_std(trabajo)
        nuevos = estandares.leer_excel(ruta, actuales)
        resultado = dict(actuales)
        resultado.update(nuevos)
        cambios = estandares.diferencias(actuales, resultado)
        return wu.limpiar({"nuevos": {c: {"codigo": v["codigo"], "titulo": v["titulo"],
                                          **{k: v.get(k, {}) for k in ("BV", "CV", "MH", "DE")}}
                                      for c, v in resultado.items()},
                           "cambios": [list(c) for c in cambios], "leidos": list(nuevos)})

    def std_guardar(self, trabajo, clave, clave_nueva=None):
        """Guarda los estandares (exige la contrasena vigente) y recalcula si hay resultados."""
        if not self.param.clave_correcta(str(clave)):
            raise ValueError("Contraseña incorrecta.")
        trabajo = self._normalizar_std(trabajo)
        estandares.validar(trabajo)
        nueva = None
        if clave_nueva:
            if len(clave_nueva) < 4:
                raise ValueError("La contraseña nueva debe tener al menos 4 caracteres.")
            nueva = estandares.hash_clave(clave_nueva)
        cambios = self.param.guardar(trabajo, nueva)
        self._espejar_estandares()
        self._registrar(f"Estandares guardados ({len(cambios)} cambios)")
        return {"cambios": len(cambios), "actualizado": self.param.actualizado}

    def std_exportar(self, ruta, trabajo=None):
        estandares.exportar_excel(self._normalizar_std(trabajo) if trabajo else self.param.estandares, ruta)
        return {"ruta": ruta}

    def std_historial(self):
        if not os.path.exists(self.param.ruta_historial):
            raise ValueError("Todavía no hay cambios registrados.")
        wu.abrir_ruta(self.param.ruta_historial)
