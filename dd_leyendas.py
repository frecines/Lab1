# -*- coding: utf-8 -*-
"""
Leyendas de alteracion y litologia (codigo -> descripcion y abreviatura) para la densidad.

Vienen incluidas en la aplicacion (valores internos). Cada proyecto puede editarlas: se guardan en
02_Parametros/leyendas.json. Se pueden agregar codigos nuevos a mano o importar un Excel/CSV
(hay una plantilla descargable).

@author: frecines
"""
import io
import json
import os
import unicodedata

import pandas as pd

import dd_leyes as dl

ARCHIVO = "leyendas.json"
COLUMNAS = ["codigo", "descripcion", "abrev"]
PREDETERMINADAS = {
    "alter": [(0, "Cobertura", "Cob"), (1, "Roca fresca sin alteración", "fres"), (2, "Biotita y/o Feldepato potásico (Potasica)", "bio"),
              (3, "Cloritica (Propilitica)", "chl"), (4, "Sericitica (Filica)", "ser"), (5, "Argílica", "arg"),
              (6, "Silicificación", "sil"), (9, "Skarn de Tremolita-Actinolita, Clorita", "trm"),
              (10, "Skarn de Serpentina-Magnetita", "srp"), (11, "Skarn de Diopsido-Granate", "gar"),
              (12, "Hornfels Verde - Diopsido en Hornfels", "hrn"), (15, "Sedimentos Calcareos - Marmol", "mar"),
              (16, "Anhidrita / Yeso", "anh"), (17, "Shale (Lutitas)", "shl"), (18, "Skarn de Magnetita", "magsk"),
              (19, "Sandstone (Areniscas)", "ss")],
    "lito": [(0, "Cobertura", "Cob"), (1, "Diorita/Andesita Porfirita", "dio"), (2, "Granodiorita", "gran"),
             (3, "Pórfido Feldespático", "feld"), (4, "Pórfido Cuarcífero", "qtz"), (5, "Pórfido Dacítico", "dac"),
             (6, "Pórfido Yantac", "Yant"), (7, "Endoskarn", "end"), (10, "Hornfels", "horn"), (11, "Skarn", "skn"),
             (12, "Skarn de Magnetita", "magsk"), (13, "Basalto montero", "bslt"), (14, "Sedimentos Calcareos", "sed"),
             (15, "Shale (Lutitas)", "shl"), (16, "Volcánicos Catalina", "vol"), (17, "Anhidrita / Yeso", "anh"),
             (18, "Sandstone (Areniscas)", "ss"), (19, "Brecha en Igneos", "bxi"), (20, "Brecha en sedimentarios", "bxse")],
}
TITULOS = {"alter": "Alteración", "lito": "Litología"}


class ErrorLeyendas(ValueError):
    pass


def _df(filas):
    return pd.DataFrame([tuple(f) for f in filas], columns=COLUMNAS)


def predeterminadas():
    return {k: _df(v) for k, v in PREDETERMINADAS.items()}


def validar(datos):
    """datos: {'alter': filas, 'lito': filas} con filas [codigo, descripcion, abrev]. Devuelve DataFrames limpios."""
    salida = {}
    for clave in ("alter", "lito"):
        filas, vistos = [], set()
        for f in datos.get(clave, []):
            cod, desc, ab = (list(f) + ["", "", ""])[:3]
            if str(cod).strip() == "" and not str(desc).strip():
                continue
            try:
                cod = int(float(str(cod).strip().replace(",", ".")))
            except ValueError:
                raise ErrorLeyendas(f"{TITULOS[clave]}: el código '{cod}' no es un número entero.") from None
            if cod in vistos:
                raise ErrorLeyendas(f"{TITULOS[clave]}: el código {cod} está repetido.")
            if not str(desc).strip():
                raise ErrorLeyendas(f"{TITULOS[clave]}: el código {cod} no tiene descripción.")
            vistos.add(cod)
            filas.append((cod, str(desc).strip(), str(ab).strip()))
        salida[clave] = _df(sorted(filas))
    return salida


def leer(proyecto):
    """Leyendas vigentes del proyecto: las guardadas o, si no hay, las internas."""
    ruta = proyecto.ruta_parametros(ARCHIVO)
    if os.path.exists(ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                return validar(json.load(f))
        except (OSError, ValueError):
            pass
    return predeterminadas()


def propias(proyecto):
    return os.path.exists(proyecto.ruta_parametros(ARCHIVO))


def guardar(proyecto, datos):
    validado = validar(datos)
    proyecto.guardar_json(ARCHIVO, {k: v.values.tolist() for k, v in validado.items()})
    proyecto.registrar("Leyendas", f"guardadas: {len(validado['alter'])} alteraciones, {len(validado['lito'])} litologías")
    return validado


def restablecer(proyecto):
    ruta = proyecto.ruta_parametros(ARCHIVO)
    if os.path.exists(ruta):
        os.remove(ruta)
        proyecto.registrar("Leyendas", "restablecidas a los valores internos")


def a_listas(dfs):
    return {k: v.values.tolist() for k, v in dfs.items()}


def sin_acentos(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")


# ------------------------------------------------------------ plantilla e importacion
def plantilla(ruta):
    """Excel de ejemplo para importar leyendas: una hoja por tipo con Codigo, Descripcion y Abreviatura."""
    with pd.ExcelWriter(ruta, engine="xlsxwriter") as w:
        for clave, hoja in (("alter", "Alteracion"), ("lito", "Litologia")):
            df = predeterminadas()[clave].head(3).rename(columns={"codigo": "Codigo", "descripcion": "Descripcion", "abrev": "Abreviatura"})
            df.to_excel(w, sheet_name=hoja, index=False)
            ws = w.sheets[hoja]
            ws.set_column(0, 0, 10)
            ws.set_column(1, 1, 48)
            ws.set_column(2, 2, 14)
            ws.write(5, 0, "Reemplace los ejemplos por sus códigos: un código por fila (número entero), su descripción y una abreviatura corta.")
    return ruta


def _columnas(df):
    """Renombra Codigo / Descripcion / Abreviatura (con o sin tilde, mayusculas) a las columnas internas."""
    mapa = {}
    for c in df.columns:
        n = sin_acentos(c).strip()
        if n.startswith("cod"):
            mapa[c] = "codigo"
        elif n.startswith("desc"):
            mapa[c] = "descripcion"
        elif n.startswith("abrev") or n.startswith("sigla"):
            mapa[c] = "abrev"
    return df.rename(columns=mapa)


def importar(ruta):
    """Lee leyendas de un Excel (hojas con 'alter' y 'lito' en el nombre, o el formato antiguo de las tablas
    'Código') o de un CSV con columnas Tipo (alteracion/litologia), Codigo, Descripcion, Abreviatura."""
    if ruta.lower().endswith(dl.EXT_EXCEL):
        hojas = pd.read_excel(ruta, sheet_name=None, engine=dl._motor())
        salida = {}
        for nombre, df in hojas.items():
            n = sin_acentos(nombre)
            clave = "alter" if "alter" in n else "lito" if "lito" in n else None
            if clave is None:
                continue
            d = _columnas(df)
            if {"codigo", "descripcion"} <= set(d.columns):
                d = d.dropna(subset=["codigo"])
                d = d[pd.to_numeric(d["codigo"], errors="coerce").notna()]
                if "abrev" not in d:
                    d = d.assign(abrev="")
                salida[clave] = d[COLUMNAS].fillna("").values.tolist()
            else:                                       # formato antiguo: tabla que empieza en la celda 'Código'
                import dd_densidad as dd
                n_tabla = 1 if clave == "alter" and "alteraciones" in nombre.lower() else 0
                salida[clave] = dd.leer_leyenda(ruta, nombre, n_tabla)[COLUMNAS].values.tolist()
        if not salida:
            raise ErrorLeyendas("No se encontraron hojas de leyendas: use hojas llamadas «Alteracion» y «Litologia» (hay una plantilla).")
        return salida
    texto = dl._decodificar(ruta)
    d = _columnas(pd.read_csv(io.StringIO(texto), sep=dl.detectar_separador(texto), dtype=str))
    tipo = next((c for c in d.columns if sin_acentos(c).startswith("tipo")), None)
    if tipo is None or not {"codigo", "descripcion"} <= set(d.columns):
        raise ErrorLeyendas("El CSV debe tener las columnas Tipo, Codigo, Descripcion y Abreviatura.")
    if "abrev" not in d:
        d["abrev"] = ""
    salida = {"alter": [], "lito": []}
    for _, r in d.iterrows():
        t = sin_acentos(r[tipo])
        clave = "alter" if t.startswith("alter") else "lito" if t.startswith("lito") else None
        if clave:
            salida[clave].append([r["codigo"], r["descripcion"], "" if pd.isna(r["abrev"]) else r["abrev"]])
    return salida


def combinar(actual, nuevo):
    """Agrega los codigos nuevos y actualiza los que ya existen. Ambos {'alter': filas, 'lito': filas}."""
    salida = {}
    for clave in ("alter", "lito"):
        d = {}
        for fuente in (actual, nuevo):
            for f in fuente.get(clave, []):
                try:
                    cod = int(float(str(f[0]).strip().replace(",", ".")))
                except ValueError:
                    continue
                d[cod] = [cod, str(f[1]).strip(), "" if f[2] is None else str(f[2]).strip()]
        salida[clave] = [d[k] for k in sorted(d)]
    return salida
