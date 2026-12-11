# -*- coding: utf-8 -*-
"""
Estado de un proyecto de perforacion diamantina: carga todo desde la carpeta del
proyecto (batch, leyes, bitacora, parametros, densidad, Round Robin) y calcula.
Sin dependencias de Qt, para poder probarlo y usarlo desde scripts.

@author: frecines
"""
import json
import os

import pandas as pd

import dd_calc as dc
import dd_densidad as dd
import dd_leyendas
import dd_labsec as dls
import dd_leyes as dl
import dd_params as dp
import dd_roundrobin as rrm
import qaqc_db
import qaqc_proyecto

EXTENSIONES_EXCEL = (".xlsx", ".xlsm", ".xls")
EXTENSIONES_BATCH = dl.EXT_TABLA        # el batch puede venir en Excel o en texto
PREFIJO_AVISO_CALCULO = "\u2009"      # marca invisible: avisos que se regeneran al recalcular
COLUMNAS_USADAS = ["HOLE_NUMBER", "SAMPLE_NUMBER", "depth_from", "depth_to", "LITO", "ALTER",
                   "LabjobNo", "FIN_LAB", "SpG", "WGHT"]


def _excel_reciente(proyecto, tipo, extensiones=EXTENSIONES_EXCEL):
    lista = [f for f in proyecto.archivos(tipo) if f.lower().endswith(extensiones)]
    return max(lista, key=os.path.getmtime) if lista else None


class Estado:
    def __init__(self, proyecto):
        self.proyecto = proyecto
        self.db = qaqc_db.BaseDatos(proyecto.ruta_db)
        self.db.poner_meta(nombre=proyecto.nombre, modo=proyecto.modo, creado=proyecto.meta.get("creado", ""))
        self.p = dp.normalizar({})
        self.bit = dc.bitacora_vacia()
        self.res = None                 # dd_calc.Resultado (None si falta batch o leyes)
        self.rr = None                  # DataFrame de Round Robin
        self.densidad = None            # dict con muestras de densidad y leyendas
        self.manual = {}                # Round Robin y estado de certificado tecleados
        self.avisos = []                # mensajes para el usuario
        self.problemas_entrada = {}     # tipo -> {archivo: motivo} de los archivos que no se pudieron leer
        self.seleccion = {"modo": "alcance"}   # que muestras entran al QAQC: alcance de Parametros, todo, batches o codigos
        self.batch = self.leyes = None  # tablas leidas (para recalcular sin releer archivos)
        self.archivos_leyes = []        # resumen por archivo de leyes
        self.faltantes = []             # entradas que faltan para calcular

    # ----------------------------------------------------------------- base de datos
    def _config_archivos(self):
        pr = self.proyecto
        return {"parametros": pr.ruta_parametros(), "manual": pr.ruta_parametros("manual.json"),
                "leyendas": pr.ruta_parametros(dd_leyendas.ARCHIVO), "bitacora": pr.ruta_bitacora}

    def restaurar_config(self):
        """Si falta un archivo de configuracion pero la base tiene su copia (proyecto abierto solo con el .db), se recrea."""
        for clave, ruta in self._config_archivos().items():
            if not os.path.exists(ruta):
                texto = self.db.leer_config(clave)
                if texto is not None:
                    os.makedirs(os.path.dirname(ruta), exist_ok=True)
                    with open(ruta, "w", encoding="utf-8-sig" if clave == "bitacora" else "utf-8", newline="") as f:
                        f.write(texto)
                    self.proyecto.registrar("Configuracion restaurada", f"{clave} desde la base de datos")

    def espejar_config(self):
        """Copia a la base la configuracion vigente (parametros, manual, leyendas, bitacora)."""
        for clave, ruta in self._config_archivos().items():
            if os.path.exists(ruta):
                with open(ruta, encoding="utf-8-sig", newline="") as f:
                    texto = f.read()
                if texto != self.db.leer_config(clave):
                    self.db.guardar_config(clave, texto)

    def sincronizar(self):
        """Lleva a la base lo nuevo o modificado de 01_Entradas (los archivos ya importados no se vuelven a leer)."""
        pr, db, sep = self.proyecto, self.db, self.p.get("SEPARADOR", "auto")
        por_fecha = lambda lista: sorted(lista, key=os.path.getmtime, reverse=True)      # noqa: E731
        # batch: vale el archivo mas reciente
        for f in por_fecha([f for f in pr.archivos("Batch") if f.lower().endswith(EXTENSIONES_BATCH)])[:1]:
            nombre, h = os.path.basename(f), qaqc_db.hash_archivo(f)
            if not db.activo_igual("Batch", nombre, h):
                try:
                    db.importar_tabla("Batch", nombre, dl.leer_tabla(f, sep), h, os.path.getsize(f))
                except (ValueError, OSError) as e:
                    self.avisos.append(f"Batch {nombre}: {e}")
        # leyes del laboratorio: todas
        for f in pr.archivos("Leyes"):
            if not dl.es_tabla(f):
                continue
            nombre, h = dl.limpiar_nombre(os.path.basename(f)), qaqc_db.hash_archivo(f)
            if db.activo_igual("Leyes", nombre, h):
                continue
            clase = dl.clasificar_archivo(os.path.basename(f))
            try:
                _, meta, df = dl.leer_entrega(f, sep)
                db.importar_lab(nombre, h, os.path.getsize(f), meta, df, clase)
            except Exception as e:  # noqa: BLE001 - un archivo que no es del laboratorio no detiene la carga
                db.importar_lab(nombre, h, os.path.getsize(f), {}, pd.DataFrame({"COD_LAB": []}), "error")
                with db._escritura() as con:
                    con.execute("UPDATE archivos SET meta=? WHERE tipo='Leyes' AND nombre=? AND activo=1", (json.dumps({"error": str(e)}), nombre))
        # densidad: el Excel mas reciente que tenga la hoja DENS (los demas Excel se anotan como ignorados)
        for f in por_fecha([f for f in pr.archivos("Densidad") if f.lower().endswith(EXTENSIONES_EXCEL)]):
            nombre, h = os.path.basename(f), qaqc_db.hash_archivo(f)
            if db.conocido("Densidad", nombre, h):
                break
            try:
                hojas = dd.hojas(f)
                if "DENS" not in hojas:
                    db.registrar_ignorado("Densidad", nombre, h, os.path.getsize(f), "sin hoja DENS")
                    continue
                extras = {"resultados": dd._leer_excel(f, "RESULTADOS DENS")} if "RESULTADOS DENS" in hojas else None
                db.importar_tabla("Densidad", nombre, dd._leer_excel(f, "DENS"), h, os.path.getsize(f), extras=extras)
                break
            except Exception as e:  # noqa: BLE001
                self.avisos.append(f"{nombre}: no se pudo abrir ({e}).")
        # Round Robin: el mas reciente
        for f in por_fecha([f for f in pr.archivos("RoundRobin") if f.lower().endswith(EXTENSIONES_EXCEL)])[:1]:
            nombre, h = os.path.basename(f), qaqc_db.hash_archivo(f)
            if not db.activo_igual("RoundRobin", nombre, h):
                try:
                    db.importar_tabla("RoundRobin", nombre, rrm.leer(f), h, os.path.getsize(f))
                except ValueError as e:
                    self.avisos.append(str(e))

        self._sincronizar_labsec(por_fecha)
        self._sincronizar_densidad(por_fecha)

    def _sincronizar_densidad(self, por_fecha):
        """Matriz de muestras de densidad (la mas reciente) y entregas de resultados del laboratorio (todas)."""
        pr, db = self.proyecto, self.db
        for f in por_fecha([f for f in pr.archivos("DensMatriz") if f.lower().endswith(EXTENSIONES_EXCEL)])[:1]:
            nombre, h = os.path.basename(f), qaqc_db.hash_archivo(f)
            if not db.activo_igual("DensMatriz", nombre, h):
                try:
                    db.importar_tabla("DensMatriz", nombre, dd.leer_matriz(f), h, os.path.getsize(f))
                except Exception as e:  # noqa: BLE001
                    self.avisos.append(f"Matriz de densidad {nombre}: {e}")
                    self.problemas_entrada.setdefault("DensMatriz", {})[nombre] = str(e)
        for f in pr.archivos("DensResultados"):
            if not f.lower().endswith((".csv", ".txt")):
                continue
            nombre, h = os.path.basename(f), qaqc_db.hash_archivo(f)
            if db.activo_igual("DensResultados", nombre, h):
                continue
            try:
                meta, df = dd.leer_pelim(f)
                db.importar_lab(nombre, h, os.path.getsize(f), meta, df, "leyes", tipo="DensResultados")
            except Exception as e:  # noqa: BLE001
                self.avisos.append(f"Densidad del laboratorio {nombre}: {e}")
                self.problemas_entrada.setdefault("DensResultados", {})[nombre] = str(e)

    def _sincronizar_labsec(self, por_fecha):
        pr, db = self.proyecto, self.db
        self.problemas_entrada = {}

        def fallo(tipo, nombre, e):
            self.problemas_entrada.setdefault(tipo, {})[nombre] = str(e)
        for f in por_fecha([f for f in pr.archivos("LabSec_Batch") if f.lower().endswith(EXTENSIONES_EXCEL)])[:1]:
            nombre, h = os.path.basename(f), qaqc_db.hash_archivo(f)
            if not db.activo_igual("LabSec_Batch", nombre, h):
                try:
                    db.importar_tabla("LabSec_Batch", nombre, dls.leer_batch(f), h, os.path.getsize(f))
                except (ValueError, OSError) as e:
                    self.avisos.append(f"Batch del laboratorio secundario {nombre}: {e}")
                    fallo("LabSec_Batch", nombre, e)
        for f in pr.archivos("LabSec_Resultados"):
            if not f.lower().endswith(EXTENSIONES_EXCEL):
                continue
            nombre, h = os.path.basename(f), qaqc_db.hash_archivo(f)
            if db.activo_igual("LabSec_Resultados", nombre, h):
                continue
            try:
                meta, ancho = dls.leer_resultados(f)
                db.importar_lab(nombre, h, os.path.getsize(f), meta, ancho, "leyes", tipo="LabSec_Resultados")
            except Exception as e:  # noqa: BLE001
                self.avisos.append(f"Laboratorio secundario {nombre}: {e}")
                fallo("LabSec_Resultados", nombre, e)
        for f in pr.archivos("LabSec_Informe"):
            if not f.lower().endswith(".pdf"):
                continue
            nombre, h = os.path.basename(f), qaqc_db.hash_archivo(f)
            if db.activo_igual("LabSec_Informe", nombre, h):
                continue
            try:
                db.importar_documento("LabSec_Informe", nombre, h, os.path.getsize(f), dls.leer_pdf(f))
            except Exception as e:  # noqa: BLE001
                self.avisos.append(f"Informe de ensayo {nombre}: {e}")
                fallo("LabSec_Informe", nombre, e)

    def _cargar_labsec(self):
        """Datos del laboratorio secundario (None si no se cargo nada) con sus advertencias."""
        db = self.db
        batch_df, entregas, docs = db.leer_tabla("LabSec_Batch"), db.leer_lab("LabSec_Resultados"), db.leer_documentos("LabSec_Informe")
        if batch_df is None and not entregas and not docs:
            return None
        informes = [m for _, m in docs]
        avisos = []
        if batch_df is None:
            avisos.append("Falta el batch del laboratorio secundario (BATCH_LAB_SEC): sin él no se pueden formar los pares.")
        if not entregas:
            avisos.append("Faltan los resultados (Excel) del laboratorio secundario.")
        codigos = {}
        for _, meta, _a in entregas:
            codigos.update(meta.get("codigos", {}))
        avisos += dls.validar_codigos(self.p, codigos, informes)
        return {"batch": dls.normalizar_batch(batch_df) if batch_df is not None else None,
                "sec": dls.valores_secundario(entregas, self.p) if entregas else None,
                "informes": informes, "avisos": avisos,
                "entregas": [n for n, _, _ in entregas]}

    def quitar_archivo(self, tipo, nombre):
        """Quita un archivo del proyecto: lo mueve a _quitados y lo retira de la base."""
        try:
            self.proyecto.quitar(tipo, nombre)
        except qaqc_proyecto.ErrorProyecto:
            pass                                    # ya no estaba en la carpeta (proyecto abierto solo con el .db)
        self.db.desactivar(tipo, dl.limpiar_nombre(nombre) if tipo == "Leyes" else nombre)

    def nombres_archivos(self, tipo):
        """Archivos vigentes de un tipo segun la base."""
        a = self.db.archivos(tipo)
        return list(a[~a.clase.isin(["evento", "ignorado"])]["nombre"])

    # ----------------------------------------------------------------- carga
    def cargar(self):
        """Lee todo del proyecto (la base de datos es la fuente) y recalcula. No lanza por faltantes:
        deja `faltantes` y `avisos` para que la interfaz lo muestre."""
        pr = self.proyecto
        self.avisos, self.faltantes = [], []
        self.res = self.rr = self.densidad = self.batch = self.leyes = self.labsec = None
        self.restaurar_config()
        try:
            self.p = dp.leer(pr.ruta_parametros())
        except (dp.ErrorParametros, ValueError, OSError) as e:
            self.p = dp.normalizar({})
            self.avisos.append(f"Parametros del proyecto invalidos ({e}); se usan los valores del informe. "
                               "Corrijalos en la pagina Parametros.")
        dp.activar(self.p)                       # elementos del proyecto (base + adicionales)
        self.manual = pr.leer_json("manual.json", {})
        self.bit = dc.leer_bitacora(pr.ruta_bitacora) if os.path.exists(pr.ruta_bitacora) \
            else dc.bitacora_vacia()
        self.sincronizar()
        self.espejar_config()

        self.archivos_leyes = dl.resumen_desde_base(self.db.archivos("Leyes")[lambda a: a.clase != "evento"])
        batch_df = self.db.leer_tabla("Batch")
        entregas = self.db.leer_lab()
        if len(self.db.nombres("Batch")) > 1:
            self.avisos.append("Hay varios batch registrados; se usa el mas reciente.")
        if batch_df is None:
            self.faltantes.append("Batch")
        if not entregas:
            self.faltantes.append("Leyes")
        if batch_df is not None and entregas:
            self.leyes = dl.cargar_leyes(entregas, self.p, self.avisos)
            self.batch = dl.leer_batch(batch_df, self.p)
            self.recalcular()
        try:
            self.labsec = self._cargar_labsec()
        except Exception as e:  # noqa: BLE001
            self.labsec = None
            self.avisos.append(f"Laboratorio secundario: {e}")
        rr_df = self.db.leer_tabla("RoundRobin")
        if rr_df is not None:
            try:
                self.rr = rrm.leer(rr_df)
            except ValueError as e:
                self.avisos.append(str(e))
        self._cargar_densidad()
        return self

    def batch_seleccionado(self):
        """(batch, parametros) restringidos a la seleccion activa. `alcance` usa batch_desde / batch_hasta de Parametros."""
        sel, b, p = self.seleccion, self.batch, self.p
        modo = sel.get("modo", "alcance")
        if modo == "alcance" or b is None or not len(b):
            return b, p
        if modo == "todo":
            lotes = b.BATCH
        elif modo == "batch":
            b = b[b.BATCH.isin({int(x) for x in sel.get("batches", [])})]
            lotes = b.BATCH
        else:                                                         # codigo: rango de codigos de laboratorio
            cod = pd.to_numeric(b.COD_LAB, errors="coerce")
            desde = pd.to_numeric(sel.get("desde"), errors="coerce")
            hasta = pd.to_numeric(sel.get("hasta"), errors="coerce")
            mascara = pd.Series(True, index=b.index)
            if pd.notna(desde):
                mascara &= cod >= desde
            if pd.notna(hasta):
                mascara &= cod <= hasta
            b = b[mascara]
            lotes = b.BATCH
        if not len(b):
            raise ValueError("La selección no contiene muestras.")
        return b, dict(p, batch_desde=int(lotes.min()), batch_hasta=int(lotes.max()))

    @staticmethod
    def _rangos(lotes):
        """[19, 20, 21, 25] -> '19–21, 25'."""
        v, partes = sorted({int(x) for x in lotes}), []
        i = 0
        while i < len(v):
            j = i
            while j + 1 < len(v) and v[j + 1] == v[j] + 1:
                j += 1
            partes.append(str(v[i]) if i == j else f"{v[i]}–{v[j]}")
            i = j + 1
        return ", ".join(partes)

    def texto_seleccion(self):
        s = self.seleccion
        return {"alcance": "Alcance de Parámetros", "todo": "Todos los batches",
                "batch": "Batches " + self._rangos(s.get("batches", [])),
                "codigo": f"Códigos {s.get('desde') or '…'} a {s.get('hasta') or '…'}"}[s.get("modo", "alcance")]

    def recalcular(self):
        """Recalcula con la bitacora y los parametros actuales (sin releer los archivos)."""
        if self.batch is None or self.leyes is None:
            return
        batch, p = self.batch_seleccionado()
        self.res = dc.Resultado(batch, self.leyes, self.bit, p)
        self.avisos = [a for a in self.avisos if not a.startswith(PREFIJO_AVISO_CALCULO)]
        self.avisos += [PREFIJO_AVISO_CALCULO + a for a in self.res.avisos]
        if self.res.problemas_bitacora:
            self.avisos.append(PREFIJO_AVISO_CALCULO + f"La bitacora tiene "
                               f"{len(self.res.problemas_bitacora)} problemas (ver pagina Ajustes).")

    def _cargar_densidad(self):
        matriz_df = self.db.leer_tabla("DensMatriz")
        if matriz_df is not None:                       # flujo principal: matriz de tramos + resultados del laboratorio
            try:
                matriz = dd.leer_matriz(matriz_df)
                entregas = self.db.leer_lab("DensResultados")
                usadas, sin_res, sin_mat = dd.unir_matriz(matriz, entregas)
            except ValueError as e:
                self.avisos.append(str(e))
                return
            if not entregas:
                self.avisos.append("Densidad: falta importar los resultados del laboratorio (CSV tipo PELIM...) en Entradas.")
            elif len(sin_res):
                self.avisos.append(f"Densidad: {len(sin_res)} muestras de la matriz aún no tienen resultado del laboratorio.")
            if len(sin_mat):
                self.avisos.append(f"Densidad: {len(sin_mat)} muestras del laboratorio no están en la matriz y no se usan.")
            info = self.db.info_archivo("DensMatriz") or {}
            self.densidad = {"usadas": usadas, "base": matriz, "excluidas": sin_res, "sin_matriz": sin_mat, "matriz": matriz,
                             "origen": "matriz", "n_entregas": len(entregas),
                             "leyendas": dd_leyendas.leer(self.proyecto), "archivo": info.get("nombre", "")}
            return
        dens = self.db.leer_tabla("Densidad")
        if dens is None:
            return
        dp_ = self.p["DENS"]
        try:
            usadas, todas, excluidas = dd.leer_densidad((dens, self.db.leer_tabla("Densidad", "resultados")), dp_["proyecto"], dp_["corte"])
        except ValueError as e:
            self.avisos.append(str(e))
            return
        info = self.db.info_archivo("Densidad") or {}
        self.densidad = {"usadas": usadas, "base": todas, "excluidas": excluidas,
                         "leyendas": dd_leyendas.leer(self.proyecto), "archivo": info.get("nombre", "")}

    def recargar_leyendas(self):
        """Vuelve a leer las leyendas del proyecto (tras editarlas) sin releer la densidad."""
        if self.densidad:
            self.densidad["leyendas"] = dd_leyendas.leer(self.proyecto)

    # --------------------------------------------------------------- densidad
    def dens_para(self, grupo_col="alter", iteracion=2):
        """Datos de densidad listos para graficar/exportar, o None."""
        if not self.densidad:
            return None
        usadas = self.densidad["usadas"]
        df = usadas if grupo_col == "alter" else usadas[usadas["lito"].notna()].assign(
            lito=lambda x: x["lito"].astype(int))
        if df.empty:
            return None
        ley = self.densidad["leyendas"].get(grupo_col)
        nombres = dict(zip(ley.codigo, ley.abrev if grupo_col == "lito" else ley.descripcion)) if ley is not None else {}
        tabla = dd.densidad_iterativa(df, grupo_col).sort_values("grupo")
        resumen = dd.resumen_por_iteracion(df, grupo_col, iteracion=iteracion)
        resumen.insert(1, "Descripción", resumen.grupo.map(nombres).fillna(""))
        tabla.insert(1, "Descripción", tabla.grupo.map(nombres).fillna(""))
        return {"df": df, "grupo_col": grupo_col, "nombres": nombres, "iteracion": iteracion,
                "tabla_informe": tabla, "resumen": resumen,
                "leyenda": ley, "usadas": df[[c for c in COLUMNAS_USADAS if c in df]]}

    # ---------------------------------------------------------------- guardado
    def guardar_parametros(self, p):
        """Guarda parametros validados en el proyecto. Devuelve los cambios."""
        antes = self.p
        nuevo = dp.guardar(self.proyecto.ruta_parametros(), p)
        cambios = dp.diferencias(antes, nuevo)
        if cambios:
            self.proyecto.registrar("Parametros guardados", "; ".join(
                f"{k}: {a} -> {b}" for k, a, b in cambios[:12]) + (" ..." if len(cambios) > 12 else ""))
        self.p = nuevo
        dp.activar(nuevo)
        self.espejar_config()
        return cambios

    def guardar_bitacora(self, bit):
        bit = bit.fillna("").astype(str)
        bit = bit[bit.cod_lab.str.strip() != ""]
        os.makedirs(os.path.dirname(self.proyecto.ruta_bitacora), exist_ok=True)
        temporal = self.proyecto.ruta_bitacora + ".tmp"
        bit.to_csv(temporal, index=False, encoding="utf-8-sig")
        os.replace(temporal, self.proyecto.ruta_bitacora)
        self.proyecto.registrar("Bitacora guardada", f"{len(bit)} ajustes")
        self.bit = bit.reset_index(drop=True)
        self.espejar_config()

    def guardar_manual(self):
        self.proyecto.guardar_json("manual.json", self.manual)
        self.espejar_config()

    def resumen_entradas(self):
        """Lista de (tipo, descripcion, cantidad, ok) para el panel del proyecto."""
        pr = self.proyecto
        filas = []
        for tipo, desc in (("Batch", "Batch de muestreo"), ("Leyes", "Leyes del laboratorio"),
                           ("DensMatriz", "Densidad: matriz de muestras"), ("DensResultados", "Densidad: resultados del laboratorio"),
                           ("Densidad", "Densidad (formato anterior)"), ("RoundRobin", "Round Robin"),
                           ("LabSec_Batch", "Lab. secundario: batch"), ("LabSec_Resultados", "Lab. secundario: resultados"),
                           ("LabSec_Informe", "Lab. secundario: informe PDF")):
            n = len(self.nombres_archivos(tipo))
            obligatorio = tipo in ("Batch", "Leyes")
            filas.append((tipo, desc, n, n > 0 or not obligatorio))
        return filas
