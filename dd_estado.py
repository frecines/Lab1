# -*- coding: utf-8 -*-
"""
Estado de un proyecto de perforacion diamantina: carga todo desde la carpeta del
proyecto (batch, leyes, bitacora, parametros, densidad, Round Robin) y calcula.
Sin dependencias de Qt, para poder probarlo y usarlo desde scripts.

@author: frecines
"""
import os


import dd_calc as dc
import dd_densidad as dd
import dd_leyes as dl
import dd_params as dp
import dd_roundrobin as rrm

EXTENSIONES_EXCEL = (".xlsx", ".xlsm", ".xls")
EXTENSIONES_BATCH = dl.EXT_TABLA        # el batch puede venir en Excel o en texto
PREFIJO_AVISO_CALCULO = "\u2009"      # marca invisible: avisos que se regeneran al recalcular
COLUMNAS_USADAS = ["HOLE_NUMBER", "SAMPLE_NUMBER", "depth_from", "depth_to", "LITO", "ALTER",
                   "LabjobNo", "FIN_LAB", "SpG"]


def _excel_reciente(proyecto, tipo, extensiones=EXTENSIONES_EXCEL):
    lista = [f for f in proyecto.archivos(tipo) if f.lower().endswith(extensiones)]
    return max(lista, key=os.path.getmtime) if lista else None


class Estado:
    def __init__(self, proyecto):
        self.proyecto = proyecto
        self.p = dp.normalizar({})
        self.bit = dc.bitacora_vacia()
        self.res = None                 # dd_calc.Resultado (None si falta batch o leyes)
        self.rr = None                  # DataFrame de Round Robin
        self.densidad = None            # dict con muestras de densidad y leyendas
        self.manual = {}                # Round Robin y estado de certificado tecleados
        self.avisos = []                # mensajes para el usuario
        self.batch = self.leyes = None  # tablas leidas (para recalcular sin releer archivos)
        self.archivos_leyes = []        # resumen por archivo de leyes
        self.faltantes = []             # entradas que faltan para calcular

    # ----------------------------------------------------------------- carga
    def cargar(self):
        """Lee todo de la carpeta del proyecto y recalcula. No lanza por faltantes:
        deja `faltantes` y `avisos` para que la interfaz lo muestre."""
        pr = self.proyecto
        self.avisos, self.faltantes = [], []
        self.res = self.rr = self.densidad = self.batch = self.leyes = None
        try:
            self.p = dp.leer(pr.ruta_parametros())
        except (dp.ErrorParametros, ValueError, OSError) as e:
            self.p = dp.normalizar({})
            self.avisos.append(f"Parametros del proyecto invalidos ({e}); se usan los valores del informe. "
                               "Corrijalos en la pagina Parametros.")
        self.manual = pr.leer_json("manual.json", {})
        self.bit = dc.leer_bitacora(pr.ruta_bitacora) if os.path.exists(pr.ruta_bitacora) \
            else dc.bitacora_vacia()

        archivos = dl.listar_leyes(pr.entradas("Leyes"))
        self.archivos_leyes = dl.resumen_archivos(
            [f for f in pr.archivos("Leyes") if dl.es_tabla(f)], self.p.get("SEPARADOR", "auto"))
        batch_ruta = _excel_reciente(pr, "Batch", EXTENSIONES_BATCH)
        if len([f for f in pr.archivos("Batch") if f.lower().endswith(EXTENSIONES_BATCH)]) > 1:
            self.avisos.append(f"Hay varios batch en el proyecto; se usa el mas reciente: "
                               f"{os.path.basename(batch_ruta)}.")
        if not batch_ruta:
            self.faltantes.append("Batch")
        if not archivos:
            self.faltantes.append("Leyes")
        if batch_ruta and archivos:
            self.leyes = dl.cargar_leyes(archivos, self.p, self.avisos)
            self.batch = dl.leer_batch(batch_ruta, self.p)
            self.recalcular()
        rr_ruta = _excel_reciente(pr, "RoundRobin")
        if rr_ruta:
            try:
                self.rr = rrm.leer(rr_ruta)
            except ValueError as e:
                self.avisos.append(str(e))
        self._cargar_densidad()
        return self

    def recalcular(self):
        """Recalcula con la bitacora y los parametros actuales (sin releer los archivos)."""
        if self.batch is None or self.leyes is None:
            return
        self.res = dc.Resultado(self.batch, self.leyes, self.bit, self.p)
        self.avisos = [a for a in self.avisos if not a.startswith(PREFIJO_AVISO_CALCULO)]
        self.avisos += [PREFIJO_AVISO_CALCULO + a for a in self.res.avisos]
        if self.res.problemas_bitacora:
            self.avisos.append(PREFIJO_AVISO_CALCULO + f"La bitacora tiene "
                               f"{len(self.res.problemas_bitacora)} problemas (ver pagina Ajustes).")

    def _cargar_densidad(self):
        pr, base, legendas = self.proyecto, None, {}
        for f in pr.archivos("Densidad"):
            if not f.lower().endswith(EXTENSIONES_EXCEL):
                continue
            try:
                hojas = dd.hojas(f)
            except Exception as e:  # noqa: BLE001 - archivo danado
                self.avisos.append(f"{os.path.basename(f)}: no se pudo abrir ({e}).")
                continue
            if "DENS" in hojas:
                base = f if base is None or os.path.getmtime(f) > os.path.getmtime(base) else base
            if "alteraciones" in hojas:
                legendas["alter"] = (f, "alteraciones", 1)
            if "Litologico" in hojas:
                legendas["lito"] = (f, "Litologico", 0)
        if base is None:
            return
        d = self.p["DENS"]
        usadas, todas, excluidas = dd.leer_densidad(base, d["proyecto"], d["corte"])
        nombres = {}
        for clave, (ruta, hoja, n) in legendas.items():
            try:
                ley = dd.leer_leyenda(ruta, hoja, n)
                nombres[clave] = ley
            except (ValueError, KeyError) as e:
                self.avisos.append(f"Leyenda de {clave}: {e}")
        self.densidad = {"usadas": usadas, "base": todas, "excluidas": excluidas,
                         "leyendas": nombres, "archivo": os.path.basename(base)}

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

    def guardar_manual(self):
        self.proyecto.guardar_json("manual.json", self.manual)

    def resumen_entradas(self):
        """Lista de (tipo, descripcion, cantidad, ok) para el panel del proyecto."""
        pr = self.proyecto
        filas = []
        for tipo, desc in (("Batch", "Batch de muestreo"), ("Leyes", "Leyes del laboratorio"),
                           ("Densidad", "Densidad y leyendas"), ("RoundRobin", "Round Robin")):
            n = len(pr.archivos(tipo))
            obligatorio = tipo in ("Batch", "Leyes")
            filas.append((tipo, desc, n, n > 0 or not obligatorio))
        return filas
