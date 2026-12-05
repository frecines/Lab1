# -*- coding: utf-8 -*-
"""
Libro de configuracion de Operacion mina: un solo Excel con los parametros (limites de deteccion,
factores, pendientes, umbrales y elementos adicionales) y los estandares. Se descarga con los
valores vigentes, se edita y se importa de una vez. Si trae solo una hoja, lo demas no cambia.

@author: Felix Recines Trinidad
"""
import copy

import pandas as pd

import mina_parametros as mp
import qaqc_config as cfg
import qaqc_estandares as estandares

HOJA_P, HOJA_E, HOJA_LEEME = "Parametros", "Estandares", "LEEME"
LD_SECCION = {"LD_BLANCO_FINO": "LD_BF", "LD_BLANCO_GRUESO": "LD_BG", "LD_LABORATORIO": "LD_LAB", "LD_DUPLICADO": "LD_DUP"}
LD_NOTA = {"LD_BLANCO_FINO": "Límite del blanco fino", "LD_BLANCO_GRUESO": "Límite del blanco grueso",
           "LD_LABORATORIO": "Límite de detección del laboratorio (Tabla 6 del informe)", "LD_DUPLICADO": "Límite práctico del duplicado (hipérbola)"}
LEEME = [
    "Libro de configuración — Operación mina",
    "",
    "Hoja Parametros: una fila por valor (Seccion, Clave, Valor). Edite solo la columna Valor.",
    "  LD_BLANCO_FINO / LD_BLANCO_GRUESO / LD_LABORATORIO / LD_DUPLICADO: por elemento (clave del elemento, por ejemplo CU).",
    "  FACTOR_BLANCO (BF, BG), FACTOR_DUPLICADO y PENDIENTE (DC, RG, DP), UMBRAL (porcentajes de fallos y ventana del RD-Plot).",
    "  Elementos adicionales: agregue una fila ELEMENTO (Clave = nombre, Valor = columna de la BD de leyes) y, si quiere,",
    "  ELEMENTO_ETIQUETA (texto corto) y ELEMENTO_ANALITO (texto del informe, por ejemplo «Au g/t»), más sus filas de LD en las cuatro secciones.",
    "  La BD de leyes (hoja General) debe tener la columna del elemento. Los adicionales se evalúan en blancos y duplicados.",
    "Hoja Estandares: mismo formato que el Excel de estándares. Cambiar estándares exige la contraseña de estándares al aplicar.",
    "",
    "Puede borrar la hoja que no quiera cambiar. Antes de aplicar se muestra la lista de cambios y se valida todo.",
]


class ErrorConfiguracion(ValueError):
    pass


def _filas(p):
    filas = []
    for x in p["ELEMENTOS"]:
        filas += [("ELEMENTO", x["clave"], x["columna"], "Elemento adicional: columna de la BD de leyes. Para quitarlo, borre sus filas en todas las hojas"),
                  ("ELEMENTO_ETIQUETA", x["clave"], x["etiqueta"], "Texto corto del elemento"),
                  ("ELEMENTO_ANALITO", x["clave"], x["analito"], "Texto del informe (por ejemplo Au g/t)")]
    for seccion, clave in LD_SECCION.items():
        for e in mp.elementos(p):
            filas.append((seccion, e, p[clave][e], LD_NOTA[seccion]))
    for k, v in p["FACTOR_BLANCO"].items():
        filas.append(("FACTOR_BLANCO", k, v, "Máximo aceptado = factor × LD del blanco"))
    for k, v in p["FACTOR_DUP"].items():
        filas.append(("FACTOR_DUPLICADO", k, v, "Intercepto b = factor × LD del duplicado"))
    for k, v in p["PENDIENTE"].items():
        filas.append(("PENDIENTE", k, v, "Pendiente m de la hipérbola"))
    filas += [("UMBRAL", "FALLOS_BLANCO", p["UMBRAL_FALLOS_BLANCO"], "% de fallos desde el cual el blanco es INACEPTABLE"),
              ("UMBRAL", "FALLOS_DUPLICADO", p["UMBRAL_FALLOS_DUPLICADO"], "% de fallos del duplicado"),
              ("UMBRAL", "VENTANA_RD", p["VENTANA_RD"], "Ventana de la media móvil del RD-Plot (pares)")]
    return filas


def exportar(ruta, p, std):
    with pd.ExcelWriter(ruta, engine="xlsxwriter") as w:
        wb = w.book
        negrita = wb.add_format({"bold": True, "bg_color": "#E5E7EB", "border": 1})
        celda = wb.add_format({"bg_color": "#FFF9C4", "border": 1})
        pd.DataFrame({"": LEEME}).to_excel(w, sheet_name=HOJA_LEEME, index=False, header=False)
        w.sheets[HOJA_LEEME].set_column(0, 0, 150)
        df = pd.DataFrame(_filas(p), columns=["Seccion", "Clave", "Valor", "Nota"])
        df.to_excel(w, sheet_name=HOJA_P, index=False)
        ws = w.sheets[HOJA_P]
        ws.set_column(0, 0, 22); ws.set_column(1, 1, 18); ws.set_column(2, 2, 18, celda); ws.set_column(3, 3, 70)
        for j, c in enumerate(df.columns):
            ws.write(0, j, c, negrita)
        estandares.escribir_hoja(wb, std, HOJA_E)
    return ruta


def _norm(t):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn").strip().replace(" ", "_")


def _txt(v):
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def _num(v, donde):
    try:
        return float(str(v).strip().replace(",", "."))
    except ValueError:
        raise ErrorConfiguracion(f"{donde}: «{v}» no es un número.") from None


def leer(ruta, p_actual, std_actual):
    """Devuelve {'p': parametros validados, 'estandares': dict|None, 'hojas': [...]}."""
    try:
        libro = pd.ExcelFile(ruta)
    except Exception as e:  # noqa: BLE001
        raise ErrorConfiguracion(f"No se pudo abrir el libro de configuración: {e}") from None
    hojas = {_norm(h): h for h in libro.sheet_names}
    p, std, leidas = copy.deepcopy(p_actual), None, []
    if _norm(HOJA_P) in hojas:
        df = libro.parse(hojas[_norm(HOJA_P)], dtype=object)
        cab = {_norm(c): c for c in df.columns}
        if not {"seccion", "clave", "valor"} <= set(cab):
            raise ErrorConfiguracion("La hoja Parametros debe tener las columnas Seccion, Clave y Valor.")
        filas = [(_norm(r[cab["seccion"]]), _txt(r[cab["clave"]]), r[cab["valor"]], r[cab["seccion"]]) for _, r in df.iterrows()]
        extras = {}
        for sec, clave, valor, orig in filas:
            if sec.startswith("elemento") and clave:
                x = extras.setdefault(clave.upper(), {"clave": clave.upper(), "columna": "", "etiqueta": "", "analito": ""})
                campo = {"elemento": "columna", "elemento_etiqueta": "etiqueta", "elemento_analito": "analito"}.get(sec)
                if campo is None:
                    raise ErrorConfiguracion(f"Parametros: la sección «{orig}» no existe.")
                if _txt(valor):
                    x[campo] = _txt(valor)
        p["ELEMENTOS"] = list(extras.values())
        elems = mp.elementos(mp.normalizar({"ELEMENTOS": p["ELEMENTOS"]}))
        for sec, clave, valor, orig in filas:
            if not sec or not clave or _txt(valor) == "" or sec.startswith("elemento"):
                continue
            donde = f"Parametros / {orig} / {clave}"
            if sec in LD_SECCION_N:
                e = next((x for x in elems if _norm(x) == _norm(clave)), None)
                if e is None:
                    raise ErrorConfiguracion(f"{donde}: el elemento «{clave}» no está entre {', '.join(elems)}. "
                                             "Para agregarlo, defínalo con una fila ELEMENTO.")
                p[LD_SECCION_N[sec]][e] = _num(valor, donde)
            elif sec in ("factor_blanco", "factor_duplicado", "pendiente"):
                destino = p[{"factor_blanco": "FACTOR_BLANCO", "factor_duplicado": "FACTOR_DUP", "pendiente": "PENDIENTE"}[sec]]
                k = next((x for x in destino if _norm(x) == _norm(clave)), None)
                if k is None:
                    raise ErrorConfiguracion(f"{donde}: clave desconocida ({', '.join(destino)}).")
                destino[k] = _num(valor, donde)
            elif sec == "umbral":
                k = {"fallos_blanco": "UMBRAL_FALLOS_BLANCO", "fallos_duplicado": "UMBRAL_FALLOS_DUPLICADO", "ventana_rd": "VENTANA_RD"}.get(_norm(clave))
                if k is None:
                    raise ErrorConfiguracion(f"{donde}: umbral desconocido.")
                p[k] = _num(valor, donde)
            else:
                raise ErrorConfiguracion(f"Parametros: la sección «{orig}» no existe.")
        leidas.append(HOJA_P)
    if _norm(HOJA_E) in hojas:
        try:
            nuevos = estandares.leer_excel(ruta, std_actual, hoja=hojas[_norm(HOJA_E)])
        except ValueError as e:
            raise ErrorConfiguracion(f"Estandares: {e}") from None
        std = dict(std_actual)
        std.update(nuevos)
        leidas.append(HOJA_E)
    if not leidas:
        raise ErrorConfiguracion("El libro no tiene hojas Parametros ni Estandares.")
    try:
        p = mp.validar(mp.normalizar(p))
        if std is not None:
            estandares.validar(std)
    except (mp.ErrorParametros, ValueError) as e:
        raise ErrorConfiguracion(str(e)) from None
    return {"p": p, "estandares": std, "hojas": leidas}


LD_SECCION_N = {_norm(k): v for k, v in LD_SECCION.items()}
