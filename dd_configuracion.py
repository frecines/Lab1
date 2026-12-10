# -*- coding: utf-8 -*-
"""
Libro de configuracion de Perforacion diamantina: un solo Excel con parametros, estandares y
leyendas. Se descarga con los valores vigentes (o de ejemplo), se edita y se importa de una
vez; asi se usan menos archivos para llevar la configuracion de un proyecto a otro.

Hojas: Parametros (Seccion | Clave | Valor | Nota), Estandares (valor certificado y 2SD de cada
estandar y elemento) y Leyendas (alteracion y litologia). Al importar basta con que exista
alguna: lo que no venga en el libro no se modifica.

@author: Felix Recines Trinidad
"""
import copy

import pandas as pd

import dd_leyendas as dl
import dd_params as dp

HOJA_P, HOJA_E, HOJA_L, HOJA_LEEME = "Parametros", "Estandares", "Leyendas", "LEEME"
GENERALES = [("FACTOR_MIN", "Factor de '<x': se reemplaza por FACTOR_MIN × LD"),
             ("FACTOR_MAX", "Factor de '>x': se reemplaza por FACTOR_MAX × máximo"),
             ("batch_desde", "Primer batch del alcance"), ("batch_hasta", "Último batch del alcance"),
             ("control_externo", "Control externo (dato manual del informe)"),
             ("METODO", "Método de análisis (fila de códigos del CSV)"), ("METODO_SOBRELIMITE", "Método de sobrelímite"),
             ("SEPARADOR", "Separador de los archivos de texto: auto, coma, punto y coma, tabulación…")]
LEEME = [
    "Libro de configuración — Perforación diamantina",
    "",
    "Hoja Parametros: una fila por valor (Seccion, Clave, Valor). Edite solo la columna Valor.",
    "  LD / MAX / LPD: por elemento. FC_BLANCO: factor del límite de cada blanco. DUP_ERROR y DUP_F: error % y factor F de cada duplicado.",
    "  GENERAL: factores, alcance de batches, métodos y separador. DENSIDAD: proyecto y fecha de corte (AAAA-MM-DD).",
    "  COLUMNAS_BATCH: nombre de cada columna en el archivo del batch. TIPOS: texto de la columna QC para cada tipo de muestra.",
    "  LAB_SEC: códigos de servicio validados del laboratorio secundario (Clave = código, Valor = Analito;nivel;método).",
    "Elementos adicionales: agregue una fila ELEMENTO (Clave = símbolo, Valor = unidad), sus filas LD / MAX / LPD y sus filas en Estandares (BV).",
    "  Los datos del laboratorio deben traer la columna «Símbolo|método» (por ejemplo Au|FA350). Opcional: ELEMENTO_DIVISOR, ELEMENTO_METODO y ELEMENTO_METODO_SOBRE.",
    "Hoja Estandares: mejor valor (BV) y 2SD del certificado de cada estándar y elemento (unidades de la hoja Parametros; el 2SD en ppm, Ag en g/t).",
    "Hoja Leyendas: Tipo (Alteración o Litología), Código, Descripción y Abreviatura. Si importa esta hoja reemplaza las leyendas del proyecto.",
    "",
    "Puede borrar las hojas que no quiera cambiar: lo que no venga en el libro se deja como está.",
    "Antes de aplicar, la aplicación muestra la lista de cambios y valida todos los valores.",
]


class ErrorConfiguracion(ValueError):
    pass


def _filas_parametros(p):
    filas = []
    extras = p.get("ELEMENTOS", [])
    for x in extras:
        n = x["nombre"]
        filas += [("ELEMENTO", n, x["unidad"], "Elemento adicional: unidad (% o g/t). Para quitarlo, borre sus filas en todas las hojas"),
                  ("ELEMENTO_DIVISOR", n, x["divisor"], "Round Robin: divisor ppm → unidad (10000 para %, 1 para g/t)"),
                  ("ELEMENTO_METODO", n, x["metodo"], "Método de análisis propio (vacío = el general)"),
                  ("ELEMENTO_METODO_SOBRE", n, x["metodo_sobre"], "Método de sobrelímite propio (vacío = el general)")]
    for clave, nombre in (("LD", "Límite de detección"), ("MAX", "Máximo de detección"), ("LPD", "Límite práctico de detección")):
        for e in dp.elementos(p):
            filas.append((clave, e, p[clave][e], f"{nombre} de {e} ({dp.unidad_de(p, e)})"))
    for t in dp.TIPOS_BLANCO:
        filas.append(("FC_BLANCO", t, p["FC_BLANCO"][t], "Límite seguro = factor × LPD"))
    for t in dp.TIPOS_DUP:
        filas.append(("DUP_ERROR", t, p["DUP"][t][0], "Error relativo e (%) de la hipérbola"))
        filas.append(("DUP_F", t, p["DUP"][t][1], "Factor F (intercepto = F × LPD)"))
    for k, nota in GENERALES:
        filas.append(("GENERAL", k, p[k], nota))
    filas.append(("DENSIDAD", "proyecto", p["DENS"]["proyecto"], "Proyecto de la base de densidad"))
    filas.append(("DENSIDAD", "corte", p["DENS"]["corte"], "Fecha de corte AAAA-MM-DD"))
    for k, v in p["COLUMNAS_BATCH"].items():
        filas.append(("COLUMNAS_BATCH", k, v, "Nombre de la columna en el archivo del batch"))
    for k, v in p["TIPOS"].items():
        filas.append(("TIPOS", k, v, "Texto de la columna QC"))
    for c, v in p.get("LAB_SEC", {}).get("codigos", {}).items():
        filas.append(("LAB_SEC", c, f"{v['analito']};{v['nivel']};{v.get('metodo', '')}",
                      "Laboratorio secundario: Analito;nivel (traza, mena o control);método de ensayo"))
    return filas


def exportar(ruta, p, leyendas=None):
    """Escribe el libro con los valores vigentes. leyendas: {'alter': df, 'lito': df} (None = las internas)."""
    leyendas = leyendas or dl.predeterminadas()
    with pd.ExcelWriter(ruta, engine="xlsxwriter") as w:
        wb = w.book
        negrita = wb.add_format({"bold": True, "bg_color": "#E5E7EB", "border": 1})
        celda = wb.add_format({"bg_color": "#FFF9C4", "border": 1})
        # LEEME
        pd.DataFrame({"": LEEME}).to_excel(w, sheet_name=HOJA_LEEME, index=False, header=False)
        w.sheets[HOJA_LEEME].set_column(0, 0, 150)
        # Parametros
        df = pd.DataFrame(_filas_parametros(p), columns=["Seccion", "Clave", "Valor", "Nota"])
        df.to_excel(w, sheet_name=HOJA_P, index=False)
        ws = w.sheets[HOJA_P]
        ws.set_column(0, 0, 18); ws.set_column(1, 1, 30); ws.set_column(2, 2, 26, celda); ws.set_column(3, 3, 60)
        for j, c in enumerate(df.columns):
            ws.write(0, j, c, negrita)
        # Estandares
        filas = [(t, dp.NOMBRE_STD[t], e, p["BV"][t][e], p["BV2SD"][t].get(e, "")) for t in dp.TIPOS_STD for e in dp.elementos(p)]
        de = pd.DataFrame(filas, columns=["Estandar", "Nombre", "Elemento", "BV", "2SD_certificado"])
        de.to_excel(w, sheet_name=HOJA_E, index=False)
        ws = w.sheets[HOJA_E]
        ws.set_column(0, 1, 16); ws.set_column(2, 2, 10); ws.set_column(3, 4, 18, celda)
        for j, c in enumerate(de.columns):
            ws.write(0, j, c, negrita)
        # Leyendas
        filas = [(dl.TITULOS[k], int(r.codigo), r.descripcion, r.abrev) for k in ("alter", "lito") for r in leyendas[k].itertuples()]
        dg = pd.DataFrame(filas, columns=["Tipo", "Codigo", "Descripcion", "Abreviatura"])
        dg.to_excel(w, sheet_name=HOJA_L, index=False)
        ws = w.sheets[HOJA_L]
        ws.set_column(0, 0, 14); ws.set_column(1, 1, 10); ws.set_column(2, 2, 52, celda); ws.set_column(3, 3, 14, celda)
        for j, c in enumerate(dg.columns):
            ws.write(0, j, c, negrita)
    return ruta


# ------------------------------------------------------------------ importacion
def _norm(t):
    return dl.sin_acentos(t).strip().replace(" ", "_")


def _hoja(libro, nombre):
    for h in libro.sheet_names:
        if _norm(h) == _norm(nombre):
            return libro.parse(h, dtype=object)
    return None


def _cols(df, esperadas):
    mapa = {_norm(c): c for c in df.columns}
    falta = [e for e in esperadas if _norm(e) not in mapa]
    if falta:
        raise ErrorConfiguracion(f"Falta la columna {', '.join(falta)} (encabezados: {', '.join(map(str, df.columns))}).")
    return df.rename(columns={mapa[_norm(e)]: e for e in esperadas})[list(esperadas)]


def _num(v, donde):
    try:
        return float(str(v).strip().replace(",", "."))
    except ValueError:
        raise ErrorConfiguracion(f"{donde}: «{v}» no es un número.") from None


def _txt(v):
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()


def leer(ruta, p_actual):
    """Lee el libro. Devuelve {'p': parametros validados (el actual + lo que trae el libro), 'leyendas': dict|None, 'hojas': [...]}."""
    try:
        libro = pd.ExcelFile(ruta)
    except Exception as e:  # noqa: BLE001
        raise ErrorConfiguracion(f"No se pudo abrir el libro de configuración: {e}") from None
    p = copy.deepcopy(p_actual)
    p["DUP"] = {k: list(v) for k, v in p["DUP"].items()}
    hojas, leyendas = [], None
    dfp = _hoja(libro, HOJA_P)
    if dfp is not None:
        dfp = _cols(dfp, ["Seccion", "Clave", "Valor"])
        # 1.º los elementos adicionales: la hoja manda (los que no estén listados se quitan)
        extras = {}
        for r in dfp.itertuples(index=False):
            s = _norm(r.Seccion)
            if s.startswith("elemento") and _txt(r.Clave):
                x = extras.setdefault(_txt(r.Clave), {"nombre": _txt(r.Clave), "unidad": "", "divisor": None, "metodo": "", "metodo_sobre": ""})
                campo = {"elemento": "unidad", "elemento_divisor": "divisor", "elemento_metodo": "metodo", "elemento_metodo_sobre": "metodo_sobre"}.get(s)
                if campo is None:
                    raise ErrorConfiguracion(f"Parametros: la sección «{r.Seccion}» no existe.")
                v = _txt(r.Valor)
                x[campo] = (_num(v, f"Parametros / {r.Seccion} / {r.Clave}") if campo == "divisor" else v) if v != "" else x[campo]
        p["ELEMENTOS"] = list(extras.values())
        elems = dp.elementos(dp.normalizar({"ELEMENTOS": p["ELEMENTOS"]}))
        ls = [r for r in dfp.itertuples(index=False) if _norm(r.Seccion) == "lab_sec" and _txt(r.Clave)]
        if ls:                                          # la hoja manda: los codigos que no figuren se quitan
            cods = {}
            for r in ls:
                q = [x.strip() for x in _txt(r.Valor).split(";")]
                if len(q) < 2 or not q[0] or q[1].lower() not in ("traza", "mena", "control"):
                    raise ErrorConfiguracion(f"Parametros / LAB_SEC / {_txt(r.Clave)}: use «Analito;nivel;método» (nivel: traza, mena o control).")
                cods[_txt(r.Clave).upper()] = {"analito": q[0], "nivel": q[1].lower(), "metodo": q[2] if len(q) > 2 else ""}
            p["LAB_SEC"] = {"nombre": p.get("LAB_SEC", {}).get("nombre", "Laboratorio secundario"), "codigos": cods}
        for r in dfp.itertuples(index=False):
            sec, clave, valor = _norm(r.Seccion), _txt(r.Clave), r.Valor
            if not sec or not clave or _txt(valor) == "" or sec == "lab_sec":
                continue
            donde = f"Parametros / {r.Seccion} / {clave}"
            if sec.startswith("elemento"):
                continue
            if sec in ("ld", "max", "lpd"):
                e = _elem(clave, donde, elems)
                p[sec.upper()][e] = _num(valor, donde)
            elif sec == "fc_blanco":
                p["FC_BLANCO"][_tipo(clave, dp.TIPOS_BLANCO, donde)] = _num(valor, donde)
            elif sec in ("dup_error", "dup_f"):
                p["DUP"][_tipo(clave, dp.TIPOS_DUP, donde)][0 if sec == "dup_error" else 1] = _num(valor, donde)
            elif sec == "general":
                k = next((g for g, _ in GENERALES if _norm(g) == _norm(clave)), None)
                if k is None:
                    raise ErrorConfiguracion(f"{donde}: parámetro desconocido.")
                p[k] = _txt(valor) if k in ("METODO", "METODO_SOBRELIMITE", "SEPARADOR") else _num(valor, donde)
            elif sec == "densidad":
                if _norm(clave) not in ("proyecto", "corte"):
                    raise ErrorConfiguracion(f"{donde}: parámetro desconocido.")
                p["DENS"][_norm(clave)] = _txt(valor)[:10] if _norm(clave) == "corte" else _txt(valor)
            elif sec in ("columnas_batch", "tipos"):
                destino = p["COLUMNAS_BATCH" if sec == "columnas_batch" else "TIPOS"]
                k = next((x for x in destino if _norm(x) == _norm(clave)), None)
                if k is None:
                    raise ErrorConfiguracion(f"{donde}: clave desconocida.")
                destino[k] = _txt(valor)
            else:
                raise ErrorConfiguracion(f"Parametros: la sección «{r.Seccion}» no existe.")
        hojas.append(HOJA_P)
    dfe = _hoja(libro, HOJA_E)
    if dfe is not None:
        dfe = _cols(dfe, ["Estandar", "Elemento", "BV"])
        extra = _hoja(libro, HOJA_E)
        elems = dp.elementos(p)
        col2sd = next((c for c in extra.columns if _norm(c) in ("2sd_certificado", "2sd")), None)
        for i, r in enumerate(dfe.itertuples(index=False)):
            if _txt(r.Estandar) == "" and _txt(r.Elemento) == "":
                continue
            donde = f"Estandares / {r.Estandar} / {r.Elemento}"
            t, e = _tipo(r.Estandar, dp.TIPOS_STD, donde), _elem(r.Elemento, donde, elems)
            if _txt(r.BV) != "":
                p["BV"][t][e] = _num(r.BV, donde)
            if col2sd is not None and _txt(extra[col2sd].iloc[i]) != "":
                p["BV2SD"][t][e] = _num(extra[col2sd].iloc[i], donde + " (2SD)")
        hojas.append(HOJA_E)
    dfl = _hoja(libro, HOJA_L)
    if dfl is not None:
        dfl = _cols(dfl, ["Tipo", "Codigo", "Descripcion", "Abreviatura"])
        datos = {"alter": [], "lito": []}
        for r in dfl.itertuples(index=False):
            if _txt(r.Tipo) == "" and _txt(r.Codigo) == "":
                continue
            t = _norm(r.Tipo)
            clave = "alter" if t.startswith("alter") else "lito" if t.startswith("lito") else None
            if clave is None:
                raise ErrorConfiguracion(f"Leyendas: el tipo «{r.Tipo}» debe ser Alteración o Litología.")
            datos[clave].append([_txt(r.Codigo), _txt(r.Descripcion), _txt(r.Abreviatura)])
        try:
            leyendas = dl.validar(datos)
        except dl.ErrorLeyendas as e:
            raise ErrorConfiguracion(str(e)) from None
        hojas.append(HOJA_L)
    if not hojas:
        raise ErrorConfiguracion("El libro no tiene hojas Parametros, Estandares ni Leyendas.")
    try:
        p = dp.validar(dp.normalizar(p))
    except dp.ErrorParametros as e:
        raise ErrorConfiguracion(str(e)) from None
    return {"p": p, "leyendas": leyendas, "hojas": hojas}


def _elem(valor, donde, elems):
    e = next((x for x in elems if _norm(x) == _norm(valor)), None)
    if e is None:
        raise ErrorConfiguracion(f"{donde}: el elemento «{valor}» no está entre {', '.join(elems)}. "
                                 "Para agregarlo, defínalo con una fila ELEMENTO en la hoja Parametros.")
    return e


def _tipo(valor, tipos, donde):
    t = next((x for x in tipos if _norm(x) == _norm(valor)), None)
    if t is None:
        t = next((x for x in tipos if _norm(dp.CORTO.get(x, "")) == _norm(valor) or _norm(dp.NOMBRE_STD.get(x, "")) == _norm(valor)), None)
    if t is None:
        raise ErrorConfiguracion(f"{donde}: «{valor}» no es uno de {', '.join(tipos)}.")
    return t


def diferencias_leyendas(actual, nuevo):
    """[(descripcion, antes, despues)] de las leyendas (por tipo y codigo)."""
    out = []
    for k in ("alter", "lito"):
        a = {int(r.codigo): (r.descripcion, r.abrev) for r in actual[k].itertuples()}
        b = {int(r.codigo): (r.descripcion, r.abrev) for r in nuevo[k].itertuples()}
        for cod in sorted(set(a) | set(b)):
            if a.get(cod) != b.get(cod):
                out.append((f"leyenda {dl.TITULOS[k]} {cod}", a.get(cod, "—"), b.get(cod, "(se elimina)") if cod not in b else b[cod]))
    return out
