# -*- coding: utf-8 -*-
"""
Sesion del modulo Perforacion diamantina: lo que cada pantalla necesita del motor
(entradas, parametros, datos, bitacora, resultados, graficos, densidad, Round Robin,
exportacion). Devuelve estructuras JSON; no depende de ninguna interfaz.

@author: frecines
"""
import functools
import os
from datetime import datetime

import pandas as pd

import dd_calc as dc
import dd_configuracion
import dd_consultas
import dd_estado
import dd_export as dx
import dd_informe
import dd_leyendas
import dd_leyes as dl
import dd_params as dp
import qaqc_plots as qp
import dd_plots
import dd_labsec as dls
import dd_labsec_plots as dlp
import dd_roundrobin as rrm
import explicaciones
import nuevos_graficos as ng
import estilo_graficos as eg
import web_util as wu

ENTRADAS = {   # tipo -> (titulo, ayuda, extensiones, varios, paso, obligatorio)
    "Batch": ("Batch de muestreo", "Primero importa el batch: la tabla del muestreo que indica qué es cada muestra (muestras "
              "normales, duplicados, estándares y blancos) y a qué sondaje pertenece. Si hay varios se usa el más reciente. "
              "Acepta Excel o CSV.", "tabla", False, 1, True),
    "Leyes": ("Leyes del laboratorio", "Luego importa los resultados del laboratorio, una entrega por archivo. Puedes elegir "
              "varios archivos a la vez o una carpeta completa. Acepta CSV, TXT, Excel (XLSX, XLS); el separador se detecta "
              "solo o se indica en Parámetros. Las entregas de reanálisis, los resúmenes y los subjobs se guardan pero no se usan.",
              "tabla", True, 2, True),
    "DensMatriz": ("Densidad: matriz de muestras", "Es la base de la densidad: el Excel con una fila por muestra de densidad, con su sondaje "
                   "(HOLE_NUMBER), código de muestra (SAMPLE_NUMBER), tramo (depth_from, depth_to), litología (rock_type_code) y alteración "
                   "(alteracion_ensy). Si hay una versión nueva, agrégala: se usa la más reciente.", "excel", False, 3, False),
    "DensResultados": ("Densidad: resultados del laboratorio", "Los CSV del laboratorio con el peso específico (SpG), una entrega por "
                       "archivo: elige varios a la vez. Se unen a la matriz por el código de muestra; los REP y STD del laboratorio no se usan.",
                       "tabla", True, 4, False),
    "Densidad": ("Densidad (formato anterior)", "Opcional y solo si no tiene la matriz: el Excel maestro antiguo con las densidades medidas "
                 "(hoja DENS). Si carga la matriz de muestras, ese flujo reemplaza a este.", "excel", False, 5, False),
    "RoundRobin": ("Round Robin", "Opcional: el Excel con los resultados interlaboratorio de los estándares (consenso por "
                   "estándar y elemento).", "excel", False, 6, False),
    "LabSec_Batch": ("Batch del laboratorio secundario", "Opcional (control del laboratorio secundario): el Excel BATCH_LAB_SEC que une el "
                     "código de muestra del laboratorio primario (MUESTRA LAB2) con el del laboratorio secundario (COD_LAB_SEC) e indica "
                     "qué es cada muestra (ASSAY, duplicado, estándar, blanco).", "excel", False, 7, False),
    "LabSec_Resultados": ("Resultados del laboratorio secundario", "Opcional: los Excel que entrega el laboratorio secundario "
                          "(XLSX o XLS; si llegan en los dos formatos se usa uno solo). Traen los códigos de servicio, los analitos y las leyes.",
                          "excel", True, 8, False),
    "LabSec_Informe": ("Informe de ensayo del laboratorio secundario (PDF)", "Opcional: el informe firmado del laboratorio secundario. "
                       "De su última tabla se leen el método de ensayo y los códigos de servicio; si alguno no está en la lista validada "
                       "(Parámetros → Laboratorio secundario) se muestra una advertencia.", "pdf", True, 9, False),
}
ETIQUETA_COLUMNA = {"BATCH": "N° de batch", "HOLE": "Sondaje", "FROM": "Desde (m)", "TO": "Hasta (m)",
                    "COD_MINA": "Código de mina", "QC": "Tipo de muestra (QC)", "COD_LAB": "Código de laboratorio"}
NOMBRES_T = {"T1_Batches": "1. Batches", "T2_RatioInsercion": "2. Ratio de inserción",
             "T3_Precision": "3. Precisión", "T4_Exactitud": "4. Exactitud",
             "T5_Contaminacion": "5. Contaminación", "T6_LD_LPD": "6. LD y LPD"}
ENCABEZADOS = {"T3_Precision": ["Control", "Elemento", "N", "Fallas", "TE (%)", "Clase"],
               "T4_Exactitud": ["Elemento", "Estándar", "BV", "Media", "N", "MFC", "Sesgo (%)", "CV (%)", "Clase"],
               "T5_Contaminacion": ["Control", "Elemento", "N", "Fallos", "TE (%)", "Clase"]}
CATEGORIAS = ["Duplicados", "Blancos", "Estándares", "LPD"]
TIPOS_CATEGORIA = {"Duplicados": dp.TIPOS_DUP, "Blancos": dp.TIPOS_BLANCO, "Estándares": dp.TIPOS_STD, "LPD": [],
                   # graficos adicionales: solo se ven en la aplicacion, no van al informe
                   "★ Resumen del periodo": [], "★ Sesgo de estándares": [], "★ Matriz de precisión": [],
                   "★ Matriz de contaminación": [], "★ Error por batch": dp.TIPOS_DUP,
                   "★ CUSUM del estándar": dp.TIPOS_STD, "★ Levey-Jennings (z)": dp.TIPOS_STD,
                   "★ Q-Q de duplicados": dp.TIPOS_DUP, "★ RD-Plot de duplicados": dp.TIPOS_DUP,
                   "★ Precedente vs blanco": dp.TIPOS_BLANCO, "★ Histórico de estándares": []}
NOTA_RESULTADOS = ("Original = datos crudos tal como vienen del batch y del laboratorio. Con cambios = aplicando la "
                   "bitácora. Precisión: 0-5 % Excelente, 5-10 % Aceptable, 10-20 % Marginal, > 20 % Pobre. "
                   "Exactitud: sesgo 0-5 % Aceptable, 5-10 % Cuestionable, > 10 % Inaceptable (media, sesgo y CV sin "
                   "los puntos fuera de ±3SD = MFC). Blancos: TE ≤ 5 % Aceptable.")


def _separador(valor):
    """'auto' | un caracter. La tabulacion llega como '\\t' real o escrita 'tab'."""
    v = str(valor if valor is not None else "auto")
    if v == "\t" or v.strip().lower() in ("tab", "\\t", "tabulacion"):
        return "\t"
    return "auto" if v.strip().lower() in ("", "auto") else v.strip() if len(v.strip()) == 1 else v


def _num(texto, nombre):
    try:
        return float(str(texto).strip().replace(",", "."))
    except ValueError:
        raise dp.ErrorParametros(f"'{texto}' no es un número válido en {nombre}.") from None


class Diamantina:
    PUBLICOS = ("estado", "recargar", "entradas", "agregar", "agregar_carpeta_leyes", "quitar",
                "parametros", "parametros_defecto", "parametros_importar", "parametros_cambios",
                "parametros_guardar", "datos", "ajuste_rapido", "quitar_ajustes", "bitacora",
                "bitacora_guardar", "bitacora_importar", "bitacora_exportar", "resultados", "set_manual",
                "set_control_externo", "grafico", "densidad", "rr", "rr_aplicar", "exportar",
                "abrir_ruta_proyecto", "abrir_entradas", "lpd_datos", "lpd_guardar", "informe_datos", "informe", "conteo_entradas", "informe_batches", "densidad_actualizar", "leyendas", "leyendas_guardar", "leyendas_importar",
                "leyendas_plantilla", "leyendas_restablecer", "info_base", "config_exportar", "config_vista", "config_aplicar",
                "consultas", "consulta", "consulta_exportar", "elementos",
                "sql_ejecutar", "sql_esquema", "sql_exportar", "densidad_detalle", "densidad_grafico_grupo", "densidad_exportar", "exportar_base_unida", "exportar_densidad_unida", "exportar_resumen_qaqc", "resumen_qaqc", "labsec_estado", "labsec_grafico", "labsec_exportar", "labsec_codigos_pdf", "labsec_agregar_codigos", "seleccion_estado", "seleccion_aplicar")

    def __init__(self, proyecto, ajustes=None):
        self.estado_ = dd_estado.Estado(proyecto)
        self.proyecto = proyecto
        self.ajustes = ajustes
        self._catalogos = {}
        self.recargar()

    @property
    def e(self):
        return self.estado_

    # ------------------------------------------------------------------ proyecto
    def recargar(self):
        self._catalogos = {}
        self.e.cargar()
        self.proyecto.registrar("Proyecto cargado", f"{len(self.e.res.m_original)} muestras"
                                if self.e.res is not None else "sin datos suficientes")
        return self.estado()

    def estado(self):
        pr, e = self.proyecto, self.e
        filas = [(d, n, "✓ Cargado" if n else ("Falta (obligatorio)" if not ok else "Opcional"))
                 for _, d, n, ok in e.resumen_entradas()]
        return wu.limpiar({
            "nombre": pr.nombre, "creado": pr.meta.get("creado", ""), "ruta": pr.ruta,
            "resumen": wu.a_tabla(pd.DataFrame(filas, columns=["Entrada", "Archivos", "Estado"]), semaforo=False),
            "avisos": [a.strip("  ") for a in e.avisos], "actividad": pr.leer_actividad(150),
            "con_datos": e.res is not None, "faltantes": e.faltantes,
            "muestras": 0 if e.res is None else len(e.res.m_original),
            "con_densidad": bool(e.densidad), "con_rr": e.rr is not None})

    def abrir_ruta_proyecto(self):
        wu.abrir_ruta(self.proyecto.ruta)

    def abrir_entradas(self, tipo):
        wu.abrir_ruta(self.proyecto.entradas(tipo))

    # ------------------------------------------------------------------ entradas
    def entradas(self):
        pr = self.proyecto
        out = {tipo: {"titulo": t, "ayuda": a, "ext": ext, "varios": v, "paso": paso, "obligatorio": obl,
                      "archivos": self.e.nombres_archivos(tipo),
                      "problemas": [f"{n}: {m}" for n, m in self.e.problemas_entrada.get(tipo, {}).items()]}
               for tipo, (t, a, ext, v, paso, obl) in ENTRADAS.items()}
        df = self.e.archivos_leyes
        return wu.limpiar({"tipos": out, "leyes": wu.a_tabla(df, semaforo=False) if df is not None and len(df) else None})

    def conteo_entradas(self):
        """{tipo: cantidad de archivos}: lo usa la guia de inicio para marcar los pasos hechos."""
        return {t: len(self.e.nombres_archivos(t)) for t in ENTRADAS}

    def agregar(self, tipo, rutas):
        cuenta, errores = self.proyecto.importar_varios(tipo, list(rutas))
        resumen = ", ".join(f"{n} {a}" for a, n in cuenta.items()) or "nada nuevo"
        if cuenta.get("copiado") or cuenta.get("reemplazado"):
            self.recargar()
        return {"mensaje": f"{ENTRADAS[tipo][0]}: {resumen}.", "errores": errores}

    def agregar_carpeta_leyes(self, carpeta):
        rutas = [os.path.join(carpeta, n) for n in sorted(os.listdir(carpeta)) if dl.es_tabla(n)]
        if not rutas:
            raise ValueError("La carpeta no tiene archivos CSV, TXT o Excel.")
        return self.agregar("Leyes", rutas)

    def quitar(self, tipo, nombre):
        self.e.quitar_archivo(tipo, nombre)
        self.recargar()

    def info_base(self):
        return wu.limpiar(wu.base_info(self.e.db))

    # ---------------------------------------------------------------- parametros
    def _meta_parametros(self, p=None):
        return {"elem": dp.elementos(p or self.e.p), "base": dp.ELEM_BASE, "dup": [[t, dp.CORTO[t]] for t in dp.TIPOS_DUP],
                "std": [[t, f"{dp.CORTO[t]} ({dp.NOMBRE_STD[t]})"] for t in dp.TIPOS_STD],
                "blanco": [[t, dp.CORTO[t]] for t in dp.TIPOS_BLANCO],
                "columnas": [[k, v] for k, v in ETIQUETA_COLUMNA.items()],
                "tipos": [[t, dp.CORTO.get(t, "Muestra de roca (ASSAY)")] for t in dp.PREDETERMINADOS["TIPOS"]]}

    def parametros(self):
        return wu.limpiar({"p": self.e.p, "meta": self._meta_parametros()})

    def parametros_defecto(self):
        d = dp.normalizar({})
        return wu.limpiar({"p": d, "meta": self._meta_parametros(d)})

    def parametros_importar(self, ruta):
        d = dp.leer(ruta)
        return wu.limpiar({"p": d, "meta": self._meta_parametros(d)})

    def elementos(self):
        """Elementos del proyecto (los base y los adicionales) con su unidad."""
        return [{"nombre": e, "unidad": dp.UNIDAD.get(e, "%"), "base": e in dp.ELEM_BASE} for e in dp.ELEM]

    # ------------------------------------------------- libro de configuracion (Excel)
    def config_exportar(self, ruta):
        """Libro con parametros, estandares y leyendas vigentes (sirve de plantilla para editar e importar)."""
        dd_configuracion.exportar(ruta, self.e.p, dd_leyendas.leer(self.proyecto))
        return {"ruta": ruta}

    def config_vista(self, ruta):
        """Que cambiaria al importar el libro (sin aplicar nada todavia)."""
        c = dd_configuracion.leer(ruta, self.e.p)
        cambios = [[k, str(a), str(b)] for k, a, b in dp.diferencias(self.e.p, c["p"])]
        if c["leyendas"] is not None:
            cambios += [[k, str(a), str(b)] for k, a, b in
                        dd_configuracion.diferencias_leyendas(dd_leyendas.leer(self.proyecto), c["leyendas"])]
        return wu.limpiar({"hojas": c["hojas"], "cambios": cambios})

    def config_aplicar(self, ruta):
        c = dd_configuracion.leer(ruta, self.e.p)
        n = len(self.e.guardar_parametros(c["p"]))
        if c["leyendas"] is not None:
            dd_leyendas.guardar(self.proyecto, dd_leyendas.a_listas(c["leyendas"]))
            self.e.espejar_config()
            self.e.recargar_leyendas()
        self.proyecto.registrar("Configuración importada", f"libro {os.path.basename(ruta)}: hojas {', '.join(c['hojas'])}")
        if n:
            self.recargar()
        return {"hojas": c["hojas"], "cambios": n}

    # ------------------------------------------------------- consultas hechas
    def consultas(self):
        return [{"clave": k, "titulo": v[0], "descripcion": v[1], "elemento": v[2]} for k, v in dd_consultas.CONSULTAS.items()]

    def _consulta_df(self, clave, elemento, batches, con_cambios):
        est = self.e
        if est.res is None:
            raise ValueError("Cargue el batch y las leyes primero.")
        if batches is not None:
            est, _ = self._estado_para_batches(batches)
        return dd_consultas.ejecutar(clave, est.res.datos(bool(con_cambios)), est.p, elemento)

    def consulta(self, clave, elemento="Todos", batches=None, con_cambios=True):
        df = self._consulta_df(clave, elemento, batches, con_cambios)
        return wu.limpiar({"titulo": dd_consultas.CONSULTAS[clave][0], "filas": len(df),
                           "tabla": wu.a_tabla(df, 3, semaforo=False, max_filas=500)})

    def consulta_exportar(self, clave, ruta, elemento="Todos", batches=None, con_cambios=True):
        df = self._consulta_df(clave, elemento, batches, con_cambios)
        df.to_excel(ruta, index=False, sheet_name=dd_consultas.CONSULTAS[clave][0][:31])
        self.proyecto.registrar("Consulta exportada", f"{dd_consultas.CONSULTAS[clave][0]} ({len(df)} filas)")
        return {"ruta": ruta, "filas": len(df)}

    def _formulario(self, f):
        """El formulario de la web (todo texto) -> dict de parametros validado."""
        p = {"LD": {}, "MAX": {}, "LPD": {}, "BV": {}, "DUP": {}, "FC_BLANCO": {}}
        extras = []
        for x in f.get("ELEMENTOS", []):
            try:
                div = str(x.get("divisor", "")).strip().replace(",", ".")
                extras.append({"nombre": x.get("nombre", ""), "unidad": x.get("unidad", ""), "divisor": float(div) if div else None,
                               "metodo": x.get("metodo", ""), "metodo_sobre": x.get("metodo_sobre", "")})
            except ValueError:
                raise ValueError(f"El divisor de {x.get('nombre', '')} para Round Robin debe ser un número.") from None
        p["ELEMENTOS"] = extras
        elems = dp.elementos(dp.normalizar({"ELEMENTOS": extras}))
        for k in ("LD", "MAX", "LPD"):
            for e in elems:
                p[k][e] = _num(f[k].get(e, ""), f"{k} de {e}")
        for t in dp.TIPOS_DUP:
            p["DUP"][t] = [_num(f["DUP"][t][0], f"error de {dp.CORTO[t]}"),
                           _num(f["DUP"][t][1], f"factor F de {dp.CORTO[t]}")]
        for t in dp.TIPOS_STD:
            p["BV"][t] = {e: _num(f["BV"][t].get(e, ""), f"BV {dp.CORTO[t]} {e}") for e in elems}
        p["FC_BLANCO"] = {t: _num(f["FC_BLANCO"][t], f"factor {dp.CORTO[t]}") for t in dp.TIPOS_BLANCO}
        if "BV2SD" in f:
            p["BV2SD"] = {t: {e: _num(f["BV2SD"][t][e], f"2SD del certificado {dp.CORTO[t]} {e}") for e in dp.ELEM_BASE}
                          for t in dp.TIPOS_STD}
        if "LAB_SEC" in f:
            p["LAB_SEC"] = self._lab_sec_formulario(f["LAB_SEC"])
        elif self.e.p.get("LAB_SEC"):
            p["LAB_SEC"] = self.e.p["LAB_SEC"]
        p.update(FACTOR_MIN=_num(f["FACTOR_MIN"], "factor '<x'"), FACTOR_MAX=_num(f["FACTOR_MAX"], "factor '>x'"),
                 batch_desde=int(_num(f["batch_desde"], "batch desde")),
                 batch_hasta=int(_num(f["batch_hasta"], "batch hasta")),
                 control_externo=int(_num(f["control_externo"], "control externo")),
                 METODO=str(f["METODO"]).strip(), METODO_SOBRELIMITE=str(f["METODO_SOBRELIMITE"]).strip(),
                 SEPARADOR=_separador(f.get("SEPARADOR", "auto")),
                 DENS={"proyecto": str(f["DENS"]["proyecto"]).strip(), "corte": str(f["DENS"]["corte"]).strip()},
                 COLUMNAS_BATCH={k: str(v).strip() for k, v in f["COLUMNAS_BATCH"].items()},
                 TIPOS={k: str(v).strip() for k, v in f["TIPOS"].items()})
        return dp.validar(dp.normalizar(p))

    @staticmethod
    def _lab_sec_formulario(f):
        """Texto 'CODIGO;Analito;nivel;Metodo' por linea -> {nombre, codigos}."""
        codigos = {}
        for n, linea in enumerate(str(f.get("texto", "")).splitlines(), 1):
            if not linea.strip():
                continue
            partes = [x.strip() for x in linea.replace("\t", ";").split(";")]
            if len(partes) < 3 or not partes[0] or not partes[1]:
                raise ValueError(f"Laboratorio secundario, línea {n}: use «CÓDIGO;Analito;nivel;Método» (nivel: traza, mena o control).")
            nivel = partes[2].lower()
            if nivel not in ("traza", "mena", "control"):
                raise ValueError(f"Laboratorio secundario, línea {n}: el nivel debe ser traza, mena o control.")
            codigos[partes[0].upper()] = {"analito": partes[1], "nivel": nivel, "metodo": partes[3] if len(partes) > 3 else ""}
        return {"nombre": str(f.get("nombre", "")).strip() or "Laboratorio secundario", "codigos": codigos}

    def parametros_cambios(self, formulario):
        nuevo = self._formulario(formulario)
        return [[k, str(a), str(b)] for k, a, b in dp.diferencias(self.e.p, nuevo)]

    def parametros_guardar(self, formulario):
        nuevo = self._formulario(formulario)
        cambios = self.e.guardar_parametros(nuevo)
        if cambios:
            self.recargar()
        return {"cambios": len(cambios)}

    # --------------------------------------------------------------------- datos
    def datos(self, batch="Todos", tipo="Todos", buscar="", solo_ajustes=False):
        res = self.e.res
        if res is None:
            return {"vacio": True, "batches": [], "tipos": []}
        m = res.m_ajustada
        opciones = {"batches": [str(v) for v in sorted(m.BATCH.unique())], "tipos": sorted(map(str, m.TIPO.unique()))}
        if batch != "Todos":
            m = m[m.BATCH == int(batch)]
        if tipo != "Todos":
            m = m[m.TIPO == tipo]
        texto = (buscar or "").strip().lower()
        if texto:
            m = m[m.COD_LAB.str.contains(texto, regex=False)
                  | m.HOLE_NUMBER.astype(str).str.lower().str.contains(texto, regex=False)]
        if solo_ajustes:
            m = m[(m.ACCION != "") | (m.TIPO != m.COD_LAB.map(res.m_original.set_index("COD_LAB").TIPO))]
        cols = ["BATCH", "HOLE_NUMBER", "DEPTH_FROM", "DEPTH_TO", "COD_LAB", "TIPO", "PARENT", "ACCION",
                "LAB_JOB"] + dp.ELEM
        tope = 3000
        t = wu.a_tabla(m[cols], 4, semaforo=False, max_filas=tope)
        t["omitidas"] = [i for i in range(min(len(m), tope)) if m.ACCION.iloc[i] == "Omitir"]
        return wu.limpiar(dict(t, **opciones, vacio=False, tope=tope))

    def _aplicar_bitacora(self, bit, descripcion):
        self.e.guardar_bitacora(bit)
        self.proyecto.registrar("Ajuste", descripcion)
        self.e.recalcular()
        self._catalogos = {}

    def ajuste_rapido(self, cod, accion, nuevo="", parent="", obs=""):
        if self.e.res is None:
            raise ValueError("Cargue el batch y las leyes primero.")
        if not str(obs).strip():
            raise ValueError("La bitácora necesita una justificación (observaciones).")
        nuevo, parent = str(nuevo).strip(), str(parent).strip()
        if accion == "Intercambiar":
            if not nuevo:
                raise ValueError("Indique el código con el que se intercambia.")
            if nuevo not in set(self.e.res.m_original.COD_LAB):
                raise ValueError(f"{nuevo} no está en el batch evaluado.")
        filas = [(cod, accion, nuevo, parent, str(obs).strip())]
        if accion == "Intercambiar":
            filas.append((nuevo, accion, cod, "", ""))
        bit = pd.concat([self.e.bit, pd.DataFrame(filas, columns=dc.COLUMNAS_BITACORA)], ignore_index=True)
        self._aplicar_bitacora(bit, f"{accion} {cod}")
        return self.estado()

    def quitar_ajustes(self, cod):
        bit = self.e.bit
        resto = bit[(bit.cod_lab != cod) & (bit.nuevo_codigo != cod)]
        if len(resto) != len(bit):
            self._aplicar_bitacora(resto.reset_index(drop=True), f"Quitar ajustes de {cod}")

    def bitacora(self):
        problemas = self.e.res.problemas_bitacora if self.e.res else []
        return {"filas": self.e.bit.fillna("").astype(str).values.tolist(), "acciones": list(dc.ACCIONES),
                "tipos": list(self.e.p["TIPOS"]), "problemas": list(problemas)[:8]}

    def bitacora_guardar(self, filas, forzar=False):
        bit = pd.DataFrame([tuple(str(c).strip() for c in f) for f in filas], columns=dc.COLUMNAS_BITACORA)
        bit = bit[bit.cod_lab != ""].reset_index(drop=True)
        advertencias = []
        if self.e.res is not None:
            advertencias += dc.validar_bitacora(self.e.res.m_original, bit, self.e.p)[:8]
        sin_obs = bit[(bit.observaciones == "") & (bit.accion != "Intercambiar")]
        if len(sin_obs):
            advertencias.append(f"{len(sin_obs)} ajustes no tienen observaciones (conviene justificar cada ajuste).")
        if advertencias and not forzar:
            return {"guardado": False, "advertencias": advertencias}
        self._aplicar_bitacora(bit, f"Bitácora guardada ({len(bit)} ajustes)")
        return {"guardado": True, "advertencias": []}

    def bitacora_importar(self, ruta):
        bit = dc.leer_bitacora(ruta)
        return {"filas": bit.fillna("").astype(str).values.tolist()}

    def bitacora_exportar(self, ruta, filas):
        pd.DataFrame([tuple(f) for f in filas], columns=dc.COLUMNAS_BITACORA).to_csv(
            ruta, index=False, encoding="utf-8-sig")
        return {"ruta": ruta}

    # ----------------------------------------------------------------- resultados
    def resultados(self, con_cambios=True):
        res = self.e.res
        if res is None:
            return {"vacio": True, "nota": "Cargue el batch y las leyes (página Entradas) para ver los resultados."}
        tablas = res.tablas(bool(con_cambios))
        out = {}
        for clave, nombre in NOMBRES_T.items():
            df = tablas[clave].copy()
            if clave in ENCABEZADOS:
                df.columns = ENCABEZADOS[clave] + list(df.columns[len(ENCABEZADOS[clave]):])
            out[clave] = dict(wu.a_tabla(df, 4 if clave in ("T4_Exactitud", "T6_LD_LPD") else 2), titulo=nombre)
        manual = []
        if con_cambios:
            t4 = tablas["T4_Exactitud"]
            manual = [{"clave": f"{s}|{e}", "rr": self.e.manual.get("rr", {}).get(f"{s}|{e}", ""),
                       "certificado": self.e.manual.get("certificado", {}).get(f"{s}|{e}", "")}
                      for s, e in zip(t4["std"], t4.elem)]
        return wu.limpiar({"vacio": False, "nota": NOTA_RESULTADOS, "tablas": out, "orden": list(NOMBRES_T),
                           "manual": manual, "control_externo": self.e.p["control_externo"]})

    def set_manual(self, campo, clave, valor):
        self.e.manual.setdefault(campo, {})[clave] = valor
        self.e.guardar_manual()

    def set_control_externo(self, n):
        n = int(n)
        if n != self.e.p["control_externo"]:
            self.e.guardar_parametros(dict(self.e.p, control_externo=n))
            self.e.recalcular()
            self._catalogos = {}

    # ------------------------------------------------------------------- graficos
    def _catalogo(self, con):
        clave = (id(self.e.res), con)
        if clave not in self._catalogos:
            self._catalogos = {k: v for k, v in self._catalogos.items() if k[0] == id(self.e.res)}
            self._catalogos[clave] = dx.catalogo(self.e.res, con)
        return self._catalogos[clave]

    def _batch_de(self):
        """(texto -> batch del proyecto | None, 'Batch'): reconoce el codigo de laboratorio dentro del texto de cada punto."""
        import re
        b = self.e.batch
        if b is None:
            return None
        if getattr(self, "_mapa_batch_id", None) != id(b):
            self._mapa_batch = dict(zip(b.COD_LAB.astype(str), pd.to_numeric(b.BATCH, errors="coerce")))
            self._mapa_batch_id = id(b)
        mapa = self._mapa_batch

        def buscar(texto):
            for tok in re.findall(r"\d{5,10}", str(texto)):
                v = mapa.get(tok)
                if v is not None and v == v:
                    return int(v)
            return None
        return buscar, "Batch"

    def _web(self, g, vista=None):
        return wu.figura_web(lambda fig: g.dibujar(fig=fig), g.tamano, vista=vista, batch_de=self._batch_de())

    def grafico(self, categoria, tipo_idx, elemento, con_cambios=True, vista=None):
        if self.e.res is None:
            return {"vacio": True}
        tipos = TIPOS_CATEGORIA[categoria]
        tipo = tipos[int(tipo_idx)] if tipos else None
        if categoria.startswith("★"):
            return self._nuevo(categoria, tipo, elemento, bool(con_cambios), vista)
        for g in self._catalogo(bool(con_cambios)):
            if g.categoria == categoria and g.tipo == tipo and g.elemento == elemento:
                nota = ("Apoyo para el LPD: error relativo por par de pulpa contra su promedio, con el LD y el "
                        "LPD configurados. El LPD del informe es un parámetro (ver Parámetros).") \
                    if categoria == "LPD" else ""
                return dict(self._web(g, vista), nombre=g.nombre, nota=nota, vacio=False, explicacion=explicaciones.texto(categoria))
        return {"vacio": True}

    @staticmethod
    def _destinos_matriz(filas, categoria, tipos):
        """Celda (fila, elemento) -> grafico al que lleva el clic."""
        dest = {}
        for fila in filas:
            idx = next((i for i, t in enumerate(tipos) if t.startswith(fila) or fila.startswith(t) or fila in t), None)
            if idx is not None:
                for e in dp.ELEM:
                    dest[(fila, e)] = {"cat": categoria, "tipo": idx, "elem": e}
        return dest

    def _nuevo(self, categoria, tipo, elemento, con, vista=None):
        """Graficos adicionales (solo para ver en la aplicacion)."""
        res, p = self.e.res, self.e.p
        t = res.tablas(con)
        t3, t4, t5 = t["T3_Precision"].copy(), t["T4_Exactitud"].copy(), t["T5_Contaminacion"].copy()
        t3.columns = ng.ENC3 + list(t3.columns[6:])
        t4.columns = ng.ENC4 + list(t4.columns[9:])
        t5.columns = ng.ENC3 + list(t5.columns[6:])
        pie = f"Perforación diamantina · {len(t['T1_Batches'])} batches · " + ("con cambios" if con else "datos originales")
        m = res.datos(con)
        sin_par = lambda s: s.split(" (")[0]            # noqa: E731
        if categoria == "★ Resumen del periodo":
            def peor(d, col, clase):
                return d.reindex(d[col].abs().sort_values(ascending=False).index).iloc[0] if len(d) else None
            a, b, c = peor(t3, "TE", "clase"), peor(t4, "sesgo", "clase"), peor(t5, "TE", "clase")
            t2 = t["T2_RatioInsercion"]
            tarj = []
            if a is not None:
                tarj.append(("PRECISIÓN", a["clase"], f"Peor caso: {a.elem} {sin_par(a.control)} · TE {a.TE:.1f} %", eg.color_clase(a["clase"])))
            if b is not None:
                tarj.append(("EXACTITUD", b["clase"], f"Peor caso: {b.elem} {b['std']} · sesgo {b.sesgo:+.1f} %", eg.color_clase(b["clase"])))
            if c is not None:
                tarj.append(("CONTAMINACIÓN", c["clase"], f"Peor caso: {c.elem} {sin_par(c.control)} · TE {c.TE:.1f} %", eg.color_clase(c["clase"])))
            tarj.append(("RATIO DE INSERCIÓN", f"{t2.iloc[-1, 2]:.1f} %", f"{int(t2.iloc[-1, 1])} controles en {len(res.m_original):,} muestras", eg.AZUL))
            dibujar = lambda fig: ng.panel(fig, tarj, "Resumen del periodo", "Estado de cada evaluación de un vistazo", pie)   # noqa: E731
            tam = (10, 3.4)
        elif categoria == "★ Sesgo de estándares":
            dibujar = lambda fig: ng.sesgo_barras(fig, t4, pie=pie)       # noqa: E731
            tam = (10, 5.4)
        elif categoria == "★ Matriz de precisión":
            d3 = t3.assign(control=t3.control.map(sin_par))
            filas = list(dict.fromkeys(d3.control))
            dest = self._destinos_matriz(filas, "Duplicados", dp.TIPOS_DUP)
            dibujar = lambda fig: ng.matriz(fig, d3, filas, dp.ELEM, "TE", "Precisión: tasa de error por elemento",      # noqa: E731
                                             "Verde ≤ 10 % · ámbar 10–20 % · rojo > 20 %. Haga clic en una celda para ver su gráfico.", pie, destinos=dest)
            tam = (8.2, 1.9 + 0.55 * len(filas))
        elif categoria == "★ Matriz de contaminación":
            d5 = t5.assign(control=t5.control.map(sin_par))
            filas = list(dict.fromkeys(d5.control))
            dest = self._destinos_matriz(filas, "Blancos", dp.TIPOS_BLANCO)
            dibujar = lambda fig: ng.matriz(fig, d5, filas, dp.ELEM, "TE", "Contaminación: tasa de error por elemento",    # noqa: E731
                                             "Verde ≤ 5 %. Haga clic en una celda para ver su gráfico.", pie, destinos=dest)
            tam = (8.2, 1.9 + 0.55 * len(filas))
        elif categoria in ("★ Q-Q de duplicados", "★ RD-Plot de duplicados"):
            d = dc.pares_duplicados(m, tipo, elemento, p)
            if categoria.startswith("★ Q-Q"):
                dibujar = lambda fig: qp.grafico_qq(fig, d.orig, d.dup, f"{dp.CORTO[tipo]} — {elemento}: Q-Q", f"Original ({dp.UNIDAD[elemento]})",   # noqa: E731
                                                    f"Duplicado ({dp.UNIDAD[elemento]})", "Original", "Duplicado")
            else:
                suma = (d.orig + d.dup).replace(0, float("nan"))
                dr = d.assign(prom=suma / 2, rd=200 * (d.orig - d.dup) / suma)
                dibujar = lambda fig: qp.grafico_rd(fig, dr, "prom", "rd", f"{dp.CORTO[tipo]} — {elemento}: RD", elemento, id_col="COD_LAB")   # noqa: E731
            tam = (8, 8)
        elif categoria == "★ Precedente vs blanco":
            b = dc.detalle_blancos(m, tipo, elemento, p)
            u = m.drop_duplicates("COD_LAB").set_index("COD_LAB")
            prev, pa, tipo_de = u[elemento].astype(float), u.PARENT, u.TIPO

            def anterior(cod):
                """Muestra que precede al blanco. El orden de envío es muestra, blanco fino (pulverizado y análisis) y blanco grueso
                (chancado): si lo anterior es otro blanco se retrocede una posición más (el grueso salta al fino hasta la muestra previa)."""
                p_ = pa.get(cod)
                for _ in range(5):
                    if p_ is None or p_ not in tipo_de.index or tipo_de.get(p_) not in dp.TIPOS_BLANCO:
                        break
                    p_ = pa.get(p_)
                return p_
            ant = b.COD_LAB.map(anterior)
            b = b.assign(COD_PREC=ant, prec=ant.map(prev))
            dibujar = lambda fig: ng.precedente_blanco(fig, b, f"{dp.CORTO[tipo]} — {elemento}: muestra precedente vs blanco", dp.UNIDAD[elemento], pie=pie)   # noqa: E731
            tam = (8, 6.5)
        elif categoria == "★ Histórico de estándares":
            filas = []
            for t_ in dp.TIPOS_STD:
                ds = dc.detalle_estandar(m, t_, elemento, p)
                if len(ds):
                    bv = float(p["BV"][t_][elemento])
                    filas += [{"BATCH": bt, "tipo": dp.CORTO[t_], "pct": g.valor.mean() / bv * 100} for bt, g in ds.groupby("BATCH")]
            dh = pd.DataFrame(filas, columns=["BATCH", "tipo", "pct"])
            dibujar = lambda fig: ng.historico_estandares(fig, dh, f"{elemento}: estándares por batch", pie=pie)   # noqa: E731
            tam = (11, 5.5)
        elif categoria == "★ Error por batch":
            d = dc.pares_duplicados(m, tipo, elemento, p)
            dibujar = lambda fig: ng.error_por_batch(fig, d, f"{dp.CORTO[tipo]} — {elemento}: tasa de error por batch", pie=pie)   # noqa: E731
            tam = (10, 5)
        else:
            d = dc.detalle_estandar(m, tipo, elemento, p)
            f = ng.cusum if categoria.startswith("★ CUSUM") else ng.levey_jennings
            nombre = "deriva (CUSUM)" if f is ng.cusum else "escala z"
            dibujar = lambda fig: f(fig, d, f"{dp.CORTO[tipo]} ({dp.NOMBRE_STD[tipo]}) — {elemento}: {nombre}", pie=pie)   # noqa: E731
            tam = (10, 5)
        return dict(wu.figura_web(dibujar, tam, vista=vista, batch_de=self._batch_de()), nombre=categoria, nota="Gráfico adicional: solo se ve en la aplicación; no se incluye en el informe.", vacio=False,
                    explicacion=explicaciones.texto(categoria))

    # ----------------------------------------------------------------------- LPD
    def lpd_datos(self, elemento="Cu", tipo=dp.T_DP, filtro="ninguno", desde="", hasta=""):
        """Puntos (ley original, error relativo) de los duplicados para buscar el LPD a mano."""
        res = self.e.res
        if res is None:
            return {"vacio": True}
        tipos = dp.TIPOS_DUP if tipo == "Todos" else [tipo]
        partes = []
        for t in tipos:
            d = dc.pares_duplicados(res.m_ajustada, t, elemento, self.e.p)
            if len(d):
                partes.append(d.assign(TIPO=dp.CORTO[t]))
        vacia = pd.DataFrame(columns=["COD_LAB", "PARENT", "BATCH", "HOLE_NUMBER", "orig", "dup", "TIPO"])
        d = pd.concat(partes, ignore_index=True) if partes else vacia
        d["cod"] = pd.to_numeric(d.COD_LAB, errors="coerce")
        rango = {"cod": [None if d.cod.isna().all() else int(d.cod.min()), None if d.cod.isna().all() else int(d.cod.max())],
                 "batch": [None if d.empty else int(d.BATCH.min()), None if d.empty else int(d.BATCH.max())]}
        col = {"cod": "cod", "batch": "BATCH"}.get(filtro)
        if col:
            if str(desde).strip():
                d = d[d[col] >= float(desde)]
            if str(hasta).strip():
                d = d[d[col] <= float(hasta)]
        prom = (d.orig + d.dup) / 2
        er = (d.orig - d.dup).abs() / prom.where(prom > 0) * 100
        d = d.assign(prom=prom, er=er).dropna(subset=["er"]).sort_values("orig")
        puntos = [{"ddh": str(r.HOLE_NUMBER), "orig_cod": r.PARENT, "dup_cod": r.COD_LAB, "tipo": r.TIPO,
                   "ley_o": float(r.orig), "ley_d": float(r.dup), "ley": float(r.prom), "er": float(r.er)}
                  for r in d.itertuples()]
        return wu.limpiar({"vacio": False, "elemento": elemento, "puntos": puntos, "n": len(puntos),
                           "ld": self.e.p["LD"][elemento], "lpd": self.e.p["LPD"][elemento],
                           "unidad": dp.UNIDAD[elemento], "rango": rango})

    def lpd_guardar(self, elemento, valor):
        """Guarda el LPD elegido en los parametros del proyecto y recalcula."""
        try:
            v = float(str(valor).replace(",", "."))
        except ValueError:
            raise ValueError(f"'{valor}' no es un número válido para el LPD.") from None
        p = dict(self.e.p)
        p["LPD"] = dict(p["LPD"], **{elemento: v})
        self.e.guardar_parametros(p)
        self.e.recalcular()
        self._catalogos = {}
        return {"lpd": v, "mensaje": f"LPD de {elemento} = {v} guardado; resultados recalculados."}

    def densidad_actualizar(self, ruta):
        """Reemplaza el Excel maestro de densidad por una version nueva y recalcula."""
        import dd_densidad as dd
        if "DENS" not in dd.hojas(ruta):
            raise ValueError("El Excel no tiene la hoja DENS (hoja de las densidades medidas).")
        antes = len(self.e.densidad["usadas"]) if self.e.densidad else 0
        pr = self.proyecto
        viejos = []
        for f in pr.archivos("Densidad"):
            try:
                if "DENS" in dd.hojas(f):
                    viejos.append(f)
            except Exception:  # noqa: BLE001 - archivo no legible: no se toca
                continue
        destino, accion = pr.importar("Densidad", ruta)
        for f in viejos:
            if os.path.abspath(f) != os.path.abspath(destino) and os.path.exists(f):
                pr.quitar("Densidad", os.path.basename(f))
        self.recargar()
        despues = len(self.e.densidad["usadas"]) if self.e.densidad else 0
        return {"antes": antes, "despues": despues, "archivo": os.path.basename(destino), "accion": accion,
                "mensaje": f"Densidad actualizada ({os.path.basename(destino)}): {antes} → {despues} muestras usadas."}

    # ------------------------------------------------------------------- leyendas
    def leyendas(self):
        """Leyendas vigentes (alteracion y litologia) y los codigos de la densidad que no tienen descripcion."""
        actual = dd_leyendas.leer(self.proyecto)
        sin = {"alter": [], "lito": []}
        if self.e.densidad:
            u = self.e.densidad["usadas"]
            for clave, col in (("alter", "alter"), ("lito", "lito")):
                if col in u:
                    cods = pd.to_numeric(u[col], errors="coerce").dropna().astype(int).unique()
                    sin[clave] = sorted(int(c) for c in cods if c not in set(actual[clave].codigo))
        return wu.limpiar({"leyendas": dd_leyendas.a_listas(actual), "propias": dd_leyendas.propias(self.proyecto),
                           "sin_leyenda": sin, "titulos": dd_leyendas.TITULOS})

    def leyendas_guardar(self, datos):
        dd_leyendas.guardar(self.proyecto, datos)
        self.e.espejar_config()
        self.e.recargar_leyendas()
        return self.leyendas()

    def leyendas_restablecer(self):
        dd_leyendas.restablecer(self.proyecto)
        self.e.db.borrar_config("leyendas")
        self.e.recargar_leyendas()
        return self.leyendas()

    def leyendas_importar(self, ruta, actuales):
        """Lee un Excel/CSV de leyendas y lo combina con lo que hay en pantalla (sin guardar todavia)."""
        nuevo = dd_leyendas.importar(ruta)
        return wu.limpiar({"leyendas": dd_leyendas.combinar(actuales, nuevo),
                           "leidos": {k: len(v) for k, v in nuevo.items()}})

    def leyendas_plantilla(self, ruta):
        dd_leyendas.plantilla(ruta)
        return {"ruta": ruta}

    def densidad(self, grupo="Alteración", iteracion=2):
        est = self.e
        if not est.densidad:
            return {"vacio": True, "info": "Importe la matriz de muestras de densidad y los resultados del laboratorio (CSV) en Entradas para ver este módulo."}
        d = est.dens_para("alter" if grupo == "Alteración" else "lito", int(iteracion))
        dd = est.densidad
        if dd.get("origen") == "matriz":
            info = (f"{dd['archivo']}: {len(dd['matriz'])} muestras en la matriz; {len(dd['usadas'])} con resultado del laboratorio "
                    f"({dd['n_entregas']} entregas); {len(dd['excluidas'])} sin resultado aún.")
        else:
            info = (f"{dd['archivo']}: {len(dd['usadas'])} muestras de «{est.p['DENS']['proyecto']}» con SpG, finalizadas "
                    f"hasta {est.p['DENS']['corte']}; {len(dd['excluidas'])} posteriores al corte quedan fuera.")
        if d is None:
            return {"vacio": True, "info": info}
        fig = wu.figura_web(functools.partial(dd_plots.grafico_densidad, df=d["df"], grupo_col=d["grupo_col"],
                                              nombres=d["nombres"], iteracion=d["iteracion"]), (11, 5.5))
        return wu.limpiar(dict(fig, vacio=False, info=info, tabla=wu.a_tabla(d["resumen"], 4, semaforo=False)))

    # ---------------------------------------------------- densidad: detalle por iteracion, graficos y exportaciones
    def _dens(self, grupo):
        est = self.e
        if not est.densidad:
            raise ValueError("Importe la matriz de muestras de densidad y los resultados del laboratorio primero.")
        col = "alter" if grupo in ("Alteración", "alter") else "lito"
        d = est.dens_para(col, 2)
        if d is None:
            raise ValueError("No hay muestras de densidad con resultado para ese agrupamiento.")
        return col, d

    def densidad_detalle(self, grupo="Alteración"):
        """Tabla de muestras excluidas (iteracion 1 y 2) y lista de grupos para los graficos por alteracion."""
        import dd_densidad as dens
        col, d = self._dens(grupo)
        det = dens.estado_iteraciones(d["df"], col)
        exc = det[det.Estado != "Válido"].sort_values([col, "Estado", "SAMPLE_NUMBER"])
        nombres = d["nombres"]
        tabla = pd.DataFrame({"Código": exc[col].values, "Descripción": exc[col].map(nombres).fillna("").values, "Sondaje": exc.HOLE_NUMBER.values,
                              "Muestra": exc.SAMPLE_NUMBER.values, "SG": exc.sg.values, "Estado": exc.Estado.values})
        grupos = [[int(g), nombres.get(g, "")] for g in sorted(d["df"][col].unique())]
        return wu.limpiar({"excluidas": wu.a_tabla(tabla, 3, semaforo=False) if len(tabla) else None, "n_excluidas": len(tabla),
                           "grupos": grupos, "resumen": {it: wu.a_tabla(dens.resumen_por_iteracion(d["df"], col, iteracion=it).assign(
                               Descripción=lambda x: x.grupo.map(nombres).fillna("")), 4, semaforo=False) for it in (0, 1, 2)}})

    def densidad_grafico_grupo(self, grupo, codigo, iteracion=2, vista=None):
        col, d = self._dens(grupo)
        nombre = d["nombres"].get(int(codigo), str(codigo))
        f = functools.partial(dd_plots.grafico_densidad_grupo, df=d["df"], grupo_col=col, grupo=int(codigo), nombre=nombre, iteracion=int(iteracion))
        return dict(wu.figura_web(f, (11, 5.2), vista=vista, batch_de=None), nombre=nombre, vacio=False)

    def densidad_exportar(self, ruta, grupo="Alteración"):
        """Excel con el formato de Densidad_D1_SG_alter.xlsx (Resumen Estadístico + Datos Detalle)."""
        import dd_densidad as dens
        col, d = self._dens(grupo)
        dens.exportar_excel_referencia(ruta, d["df"], col, nombres=d["nombres"], nombre_grupo="Alteración" if col == "alter" else "Litología")
        self.proyecto.registrar("Exportacion", f"Densidad {ruta}")
        return {"ruta": ruta, "muestras": len(d["df"])}

    # ---------------------------------------------------- consultas: base de datos unida y resumen QAQC
    def _filtrar_batches(self, df, batches):
        if batches is None or "BATCH" not in df:
            return df
        return df[pd.to_numeric(df.BATCH, errors="coerce").isin({int(x) for x in batches})]

    def _estado_total_o_batches(self, batches):
        """Resultado de TODO el proyecto (sin el alcance de Parametros) o solo de los batches elegidos."""
        est = self.e
        if est.batch is None or est.leyes is None:
            raise ValueError("Cargue el batch y las leyes primero.")
        if batches:
            est2, sel = self._estado_para_batches(batches)
            return est2.res, sel
        lotes = pd.to_numeric(est.batch.BATCH, errors="coerce").dropna()
        p2 = dict(est.p, batch_desde=int(lotes.min()), batch_hasta=int(lotes.max()))
        return dc.Resultado(est.batch, est.leyes, est.bit, p2), None

    def exportar_base_unida(self, ruta, batches=None, version="Con cambios"):
        """Base de datos unida (batch + tipo de control + leyes del laboratorio) de todo el proyecto o de los batches elegidos."""
        res, _ = self._estado_total_o_batches(batches)
        tabla = dx.tabla_maestra(res.datos(version != "Original"))
        tabla.to_excel(ruta, index=False)
        self.proyecto.registrar("Exportacion", f"Base unida ({len(tabla)} filas): {ruta}")
        return {"ruta": ruta, "filas": len(tabla)}

    def exportar_densidad_unida(self, ruta, batches=None):
        """Densidad unida: matriz + resultado del laboratorio + estado en cada iteracion (opcional: solo los sondajes de los batches elegidos)."""
        import dd_densidad as dens
        est = self.e
        if not est.densidad:
            raise ValueError("No hay datos de densidad cargados.")
        col, d = self._dens("Alteración")
        det = dens.estado_iteraciones(d["df"], "alter")
        if batches is not None and est.batch is not None:
            b = est.batch[pd.to_numeric(est.batch.BATCH, errors="coerce").isin({int(x) for x in batches})]
            det = det[det.HOLE_NUMBER.isin(set(b.HOLE_NUMBER.astype(str)))]
        det = det.assign(Alteración_nombre=det["alter"].map(d["nombres"]).fillna(""))
        cols = [c for c in ("HOLE_NUMBER", "SAMPLE_NUMBER", "depth_from", "depth_to", "peso_campo", "lito", "alter", "Alteración_nombre", "WGHT", "SpG", "LabjobNo",
                            "FIN_LAB", "SG_iter1", "SG_iter2", "Estado") if c in det]
        det[cols].to_excel(ruta, index=False)
        self.proyecto.registrar("Exportacion", f"Densidad unida ({len(det)} filas): {ruta}")
        return {"ruta": ruta, "filas": len(det)}

    def resumen_qaqc(self, version="Con cambios", batches=None):
        """Vista previa del Resumen QAQC (las mismas secciones del Excel); cada fila de precision, exactitud y contaminacion lleva su grafico."""
        res, sel = self._estado_total_o_batches(batches) if batches else (self.e.res, None)
        if res is None:
            raise ValueError("Cargue el batch y las leyes primero.")
        con = version != "Original"
        lotes = sorted(int(x) for x in pd.to_numeric(res.m_original.BATCH, errors="coerce").dropna().unique())
        return wu.limpiar({"titulo": "Resumen QAQC — " + ("Data con cambios (bitácora aplicada)" if con else "Data Original (sin cambios)"),
                           "alcance": f"{len(lotes)} batches ({dd_informe.rango_texto(pd.Series(lotes))}) · {self.e.texto_seleccion()}" if not sel else f"Batches {dd_informe.rango_texto(pd.Series(sel))}",
                           "bloques": dx.bloques_resumen_qaqc(res, con, dict(self.e.manual))})

    def exportar_resumen_qaqc(self, ruta, version="Con cambios", batches=None):
        """Resumen QAQC en una hoja (ratio de insercion, precision, exactitud, contaminacion, LD/LPD), como Resumen_QAQC_original.xlsx."""
        res, sel = self._estado_total_o_batches(batches) if batches else (self.e.res, None)       # la misma base que la vista previa
        if res is None:
            raise ValueError("Cargue el batch y las leyes primero.")
        extra = f" · batches {dd_informe.rango_texto(pd.Series(sel))}" if sel else f" · {self.e.texto_seleccion()}"
        dx.exportar_resumen_qaqc(ruta, res, version != "Original", dict(self.e.manual), extra)
        self.proyecto.registrar("Exportacion", f"Resumen QAQC: {ruta}")
        return {"ruta": ruta}

    def rr(self, estandar=None, elemento="Cu"):
        rr = self.e.rr
        if rr is None:
            return {"vacio": True}
        estandares = list(rr.ESTANDAR.unique())
        estandar = estandar if estandar in estandares else estandares[0]
        resumen = rrm.resumen_por_lab(rr)
        lab = resumen.rename(columns={"Lab Code": "Lab", "fuera_2SD": "Fuera ±2SD", "fuera_3SD": "Fuera ±3SD"})
        t_lab = wu.a_tabla(lab[["ESTANDAR", "Elemento", "Lab", "n", "media", "sd", "ref", "Fuera ±2SD", "Fuera ±3SD"]],
                           4, semaforo=False)
        t_sug = None
        if self.e.res is not None:
            t_sug = wu.a_tabla(rrm.sugerir_consistencia(resumen, self.e.res.tablas(True)["T4_Exactitud"]), 4)
        div = rrm.DIVISOR[elemento]
        fig = wu.figura_web(functools.partial(dd_plots.grafico_round_robin, d=rr, estandar=estandar, e=elemento,
                                              divisor=div, unidad="%" if div > 1 else "g/t"), (9, 5))
        return wu.limpiar(dict(fig, vacio=False, estandares=estandares, estandar=estandar,
                               sugerencia=t_sug, laboratorios=t_lab))

    def rr_aplicar(self):
        if self.e.rr is None or self.e.res is None:
            raise ValueError("Faltan el Round Robin o los resultados.")
        sug = rrm.sugerir_consistencia(rrm.resumen_por_lab(self.e.rr), self.e.res.tablas(True)["T4_Exactitud"])
        for r in sug.itertuples(index=False):
            self.e.manual.setdefault("rr", {})[f"{r[0]}|{r[1]}"] = r.Sugerencia
        self.e.guardar_manual()
        self.proyecto.registrar("Round Robin", "sugerencias aplicadas a la tabla de exactitud")
        return {"mensaje": "Sugerencias aplicadas en Resultados → 4. Exactitud (puede cambiarlas allí)."}

    # -------------------------------------------------------------- informe Word
    def informe_datos(self):
        """Valores iniciales del formulario del informe (los recordados + lo que se calcula)."""
        est = self.e
        if est.res is None:
            raise ValueError("Cargue el batch y las leyes primero.")
        g = self.ajustes.get if self.ajustes else (lambda k, d=None: d)
        t1 = est.res.tablas(True)["T1_Batches"]
        hoy = datetime.now()
        return {"para": g("dd_informe_para", ""), "de": g("dd_informe_de", ""), "fecha": hoy.strftime("%d/%m/%Y"),
                "asunto": g("dd_informe_asunto", "Reporte de Control de Calidad"),
                "laboratorio": g("dd_informe_lab", "Bureau Veritas (Inspectorate)"),
                "mes": dd_informe.MESES[hoy.month - 1].capitalize(), "anio": str(hoy.year),
                "fecha_inicio_envios": "", "fecha_cierre": hoy.strftime("%d/%m/%Y"), "muestras_enviadas": "",
                "batches_enviados": "", "muestras_con_controles_lab": "", "batches_recibidos": str(len(t1)),
                "muestras_recibidas": str(len(est.res.m_original)), "informe_ordinal": "", "batches_previos": "",
                "fecha_previa": "", "obs_precision": "", "obs_exactitud": "", "obs_contaminacion": "",
                "metodo_densidad": "parafina", "recomendaciones": g("dd_informe_recom", ""),
                "graficos": True, "anexo": True,
                "resumen": f"{len(t1)} batches ({int(t1.BATCH.min())} al {int(t1.BATCH.max())}), {len(est.res.m_original)} muestras evaluadas"}

    # ------------------------------------------------------- consultas SQL libres
    def sql_ejecutar(self, texto):
        cols, filas, truncado = self.e.db.consulta_sql(texto)
        return wu.limpiar({"columnas": cols, "filas": filas, "truncado": truncado, "n": len(filas)})

    def sql_esquema(self):
        return {t: [list(c) for c in cs] for t, cs in self.e.db.esquema().items()}

    def sql_exportar(self, texto, ruta):
        cols, filas, _ = self.e.db.consulta_sql(texto)
        pd.DataFrame(filas, columns=cols).to_excel(ruta, index=False)
        return {"ruta": ruta, "filas": len(filas)}

    # ------------------------------------------------------- seleccion de muestras
    def seleccion_estado(self):
        est = self.e
        base = {"seleccion": dict(est.seleccion), "texto": est.texto_seleccion()}
        if est.batch is None:
            return dict(base, batches=[])
        b = est.batch.assign(con=est.batch.COD_LAB.isin(set(est.leyes.COD_LAB)) if est.leyes is not None else False)
        g = b.groupby("BATCH").agg(muestras=("COD_LAB", "size"), con_resultados=("con", "sum"),
                                   desde=("COD_LAB", "min"), hasta=("COD_LAB", "max")).reset_index()
        usados = set(est.res.m_original.BATCH.unique()) if est.res is not None else set()
        return wu.limpiar(dict(base, batches=[{"batch": int(r.BATCH), "muestras": int(r.muestras), "con_resultados": int(r.con_resultados),
                                               "desde": str(r.desde), "hasta": str(r.hasta), "en_alcance": int(r.BATCH) in usados}
                                              for r in g.itertuples()]))

    def seleccion_aplicar(self, modo, batches=None, desde="", hasta=""):
        """Define que muestras entran al QAQC: alcance, todo, batches (lista) o codigos (desde / hasta)."""
        if modo not in ("alcance", "todo", "batch", "codigo"):
            raise ValueError("Modo de selección desconocido.")
        anterior = dict(self.e.seleccion)
        self.e.seleccion = {"modo": modo, "batches": [int(x) for x in (batches or [])], "desde": str(desde or "").strip(), "hasta": str(hasta or "").strip()}
        if modo == "batch" and not self.e.seleccion["batches"]:
            self.e.seleccion = anterior
            raise ValueError("Marque al menos un batch.")
        if modo == "codigo" and not (self.e.seleccion["desde"] or self.e.seleccion["hasta"]):
            self.e.seleccion = anterior
            raise ValueError("Escriba el código inicial y/o el final.")
        try:
            self._catalogos = {}
            self.e.recalcular()
        except ValueError:
            self.e.seleccion = anterior
            self.e.recalcular()
            raise
        self.proyecto.registrar("Selección de muestras", self.e.texto_seleccion())
        return self.seleccion_estado()

    # ------------------------------------------------------- laboratorio secundario
    def _batches_activos(self, batches):
        """Sin batches explicitos, la seleccion activa manda (si no es el alcance de Parametros)."""
        if batches is None and self.e.res is not None:         # por defecto, los batches que se están analizando
            return {int(x) for x in self.e.res.m_original.BATCH.unique()}
        return batches

    def _labsec_pares(self, batches=None):
        batches = self._batches_activos(batches)
        ls = self.e.labsec
        if ls is None or ls["batch"] is None or ls["sec"] is None or self.e.leyes is None:
            return {}
        return dls.construir_pares(ls["batch"], ls["sec"], self.e.leyes, self.e.p, batches, self.e.batch)

    def _labsec_sondajes(self, batches=None):
        return dls.sondajes_est(self.e, self._batches_activos(batches))

    def labsec_estado(self, batches=None):
        ls = self.e.labsec
        if ls is None:
            return {"presente": False}
        pares = self._labsec_pares(batches)
        r = dls.resumen(pares)
        s = self._labsec_sondajes(batches)
        fuera = ""
        if not pares and ls["batch"] is not None and ls["sec"] is not None and self.e.batch is not None:
            todos = dls.construir_pares(ls["batch"], ls["sec"], self.e.leyes, self.e.p, None, self.e.batch)
            if todos:
                cods = set(next(iter(todos.values())).COD_LAB.astype(str))
                lotes = sorted({int(x) for x in self.e.batch[self.e.batch.COD_LAB.astype(str).isin(cods)].BATCH})
                fuera = ("Hay muestras re-ensayadas, pero en batches que no están en el análisis actual: " + self.e._rangos(lotes) +
                         ". Use el botón «Selección» para incluirlos.")
        return wu.limpiar({
            "presente": True, "fuera": fuera, "codigos_nuevos": self._codigos_nuevos(), "avisos": ls["avisos"], "entregas": ls["entregas"],
            "informes": [f"{i.get('informe', '')} · {i.get('laboratorio', '')} · {i.get('fecha', '')}" for i in ls["informes"]],
            "resumen": wu.a_tabla(r, semaforo=False) if len(r) else None,
            "sondajes": wu.a_tabla(s, decimales=1, semaforo=False) if len(s) else None,
            "elementos": list(pares), "tipos": [t for t, _, _ in dlp.TIPOS]})

    def _codigos_nuevos(self):
        ls = self.e.labsec
        if ls is None:
            return []
        cods = {}
        for _, meta, _a in self.e.db.leer_lab("LabSec_Resultados"):
            cods.update(meta.get("codigos", {}))
        return dls.codigos_nuevos(self.e.p, cods, ls["informes"])

    def labsec_codigos_pdf(self, ruta=None):
        """Codigos de servicio de un informe PDF (o, sin ruta, los nuevos que ya trajeron los archivos del proyecto)."""
        if ruta:
            inf = dls.leer_pdf(ruta)
            conf = self.e.p["LAB_SEC"]["codigos"]
            return [{"codigo": c["codigo"], "analito": c["analito"], "metodo": c["metodo"], "nivel": dls.sugerir_nivel(c["analito"], c.get("descripcion", ""))}
                    for c in inf["codigos"] if c["codigo"] not in conf]
        return self._codigos_nuevos()

    def labsec_agregar_codigos(self, codigos):
        """Agrega a la lista validada los codigos dados (los que ya existen se dejan igual) y recalcula."""
        p = dict(self.e.p)
        ls = {"nombre": p["LAB_SEC"]["nombre"], "codigos": dict(p["LAB_SEC"]["codigos"])}
        n = 0
        for c in codigos:
            cod = str(c.get("codigo", "")).strip().upper()
            if cod and cod not in ls["codigos"]:
                ls["codigos"][cod] = {"analito": str(c.get("analito", "")).strip(), "nivel": c.get("nivel", "traza"), "metodo": str(c.get("metodo", "")).strip()}
                n += 1
        p["LAB_SEC"] = ls
        self.e.guardar_parametros(dp.validar(dp.normalizar(p)))
        self.recargar()
        return {"agregados": n}

    def labsec_grafico(self, tipo_idx, elemento, batches=None, vista=None):
        pares = self._labsec_pares(batches)
        if not pares:
            return {"vacio": True}
        tipo = dlp.TIPOS[int(tipo_idx)][0]
        for g in dlp.catalogo(pares, self.e.p):
            if g.tipo == tipo and g.elemento == elemento:
                nota = "" if dlp.TIPOS[int(tipo_idx)][2] else "Gráfico informativo: no se exporta en el informe Word."
                return dict(self._web(g, vista), nombre=g.nombre, nota=nota, vacio=False, explicacion=explicaciones.texto(tipo))
        return {"vacio": True}

    def labsec_exportar(self, ruta, batches=None):
        pares = self._labsec_pares(batches)
        if not pares:
            raise ValueError("No hay pares del laboratorio secundario para exportar.")
        ls = self.e.labsec
        hojas = {"Resumen": dls.resumen(pares), "Por sondaje": self._labsec_sondajes(batches)}
        for e, d in pares.items():
            hojas[f"Pares {e}"] = d.rename(columns={"x_pri": "Lab. primario", "y_sec": "Lab. secundario", "min": "Min", "max": "Max",
                                                   "lim": "Limite hiperbolico", "error": "Fuera del limite", "prom": "Promedio", "rd": "RD (%)"})
        conf = self.e.p["LAB_SEC"]["codigos"]
        hojas["Codigos validados"] = pd.DataFrame([{"Codigo": c, **v} for c, v in conf.items()])
        hojas["Avisos"] = pd.DataFrame({"Aviso": ls["avisos"] or ["Sin avisos"]})
        dx.exportar_excel(hojas, ruta)
        return ruta

    def informe_batches(self):
        """Batches disponibles para el informe, con sus muestras y cuales estan dentro del alcance de Parametros."""
        est = self.e
        if est.batch is None or est.leyes is None:
            raise ValueError("Cargue el batch y las leyes primero.")
        b = est.batch.assign(con=est.batch.COD_LAB.isin(set(est.leyes.COD_LAB)))
        g = b.groupby("BATCH").agg(muestras=("COD_LAB", "size"), con_resultados=("con", "sum"),
                                   sondaje=("HOLE_NUMBER", lambda s: s.astype(str).mode().iloc[0] if len(s) else "")).reset_index()
        p = est.p
        usados = set(est.res.m_original.BATCH.unique()) if est.res is not None else set()
        return wu.limpiar({"batches": [{"batch": int(r.BATCH), "muestras": int(r.muestras), "con_resultados": int(r.con_resultados),
                                        "sondaje": r.sondaje, "en_alcance": int(r.BATCH) in usados}
                                       for r in g.itertuples()],
                           "alcance": [p["batch_desde"], p["batch_hasta"]]})

    def _estado_para_batches(self, seleccion):
        """Copia del estado con los resultados calculados solo para los batches elegidos (no cambia los parametros guardados)."""
        import copy
        est = self.e
        sel = sorted({int(x) for x in seleccion})
        if not sel:
            raise ValueError("Seleccione al menos un batch para el informe.")
        if sel == sorted(int(x) for x in est.res.m_original.BATCH.unique()):
            return est, sel
        p2 = dict(est.p, batch_desde=min(sel), batch_hasta=max(sel))
        est2 = copy.copy(est)
        est2.p = p2
        est2.res = dc.Resultado(est.batch[est.batch.BATCH.isin(sel)], est.leyes, est.bit, p2)
        if not len(est2.res.m_original):
            raise ValueError("Los batches elegidos no tienen muestras con resultados.")
        return est2, sorted(int(x) for x in est2.res.m_original.BATCH.unique())

    def informe(self, datos):
        est = self.e
        if est.res is None:
            raise ValueError("Cargue el batch y las leyes primero.")
        datos = dict(datos)
        sel = datos.get("batches")
        if sel:
            est, sel = self._estado_para_batches(sel)
            datos["_batches"] = sel
        if self.ajustes:
            for k_ajuste, k in (("dd_informe_para", "para"), ("dd_informe_de", "de"), ("dd_informe_asunto", "asunto"),
                                ("dd_informe_lab", "laboratorio"), ("dd_informe_recom", "recomendaciones")):
                self.ajustes.set(k_ajuste, datos.get(k, ""))
        etiqueta = "_" + dd_informe.etiqueta_batches(sel) if sel else ""
        nombre = f"Informe_QAQC_Diamantina_{datos.get('mes', '')}{datos.get('anio', '')}{etiqueta}.docx".replace(" ", "_")
        ruta = os.path.join(self.proyecto.resultados, nombre)
        with eg.con_clasico(datos.get("grafico_clasico")):
            dd_informe.generar(ruta, est, datos, bool(datos.get("graficos", True)), bool(datos.get("anexo", True)))
        self.proyecto.registrar("Informe Word", ruta)
        return {"ruta": ruta}

    # ------------------------------------------------------------------ exportar
    def exportar(self, excel=True, categorias=(), version="Con cambios", batches=None):
        est = self.e
        if est.res is None:
            raise ValueError("Cargue el batch y las leyes primero.")
        sel = None
        if batches is not None:                 # la misma seleccion de batches que el informe Word
            est, sel = self._estado_para_batches(batches)
        resultados = self.proyecto.resultados
        todas = [(True, "ConCambios"), (False, "Original")]
        versiones = {"Con cambios": todas[:1], "Original (sin cambios)": todas[1:]}.get(version, todas)
        res, rr = est.res, est.rr
        dens = est.dens_para("alter", 2) if "Densidad" in categorias else None
        sello = pd.Timestamp.now().strftime("%Y%m%d_%H%M") + ("_" + dd_informe.etiqueta_batches(sel) if sel else "")
        hecho = []
        if excel:
            hojas = dx.hojas_excel(res, est.dens_para("alter", 2), rr, dict(est.manual))
            hecho.append(dx.exportar_excel(hojas, os.path.join(resultados, f"Resultados_QAQC_{sello}.xlsx")))
        for con, sufijo in versiones:
            graficos = [g for g in dx.catalogo(res, con, rr, dens) if g.categoria in categorias]
            if dlp.CATEGORIA in categorias:           # hiperbola, RMA y graficos informativos del laboratorio secundario
                graficos += dlp.catalogo(self._labsec_pares(sel), est.p)
            hecho += dx.exportar_pngs(graficos, os.path.join(resultados, "Graficos", sufijo + ("_" + dd_informe.etiqueta_batches(sel) if sel else "")), 200)
        self.proyecto.registrar("Exportacion", f"{len(hecho)} archivos en Resultados")
        return {"archivos": [os.path.relpath(a, self.proyecto.ruta) for a in hecho],
                "carpeta": resultados}
