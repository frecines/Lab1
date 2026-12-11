# -*- coding: utf-8 -*-
"""
Informe Word (REPORTE QA/QC) de perforacion diamantina.

Se genera a partir de plantillas/informe_diamantina.docx (el modelo del informe de
setiembre 2026 sin imagenes): se conservan sus estilos, encabezado, pie, tablas y
formato, y se clonan sus parrafos y tablas como prototipos para escribir el contenido
del proyecto (tablas 1 a 7, textos con las cifras calculadas, graficos y anexo).

Los textos de interpretacion que no se pueden deducir de los datos (causas, comentarios
del geologo, recomendaciones) se piden en el formulario del informe y se insertan tal cual.

@author: frecines
"""
import copy
import functools
import io
import os
import sys
from datetime import datetime

import docx
import pandas as pd
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm
from docx.text.paragraph import Paragraph

import dd_export as dx
import dd_labsec as dls
import dd_labsec_plots as dlp
import dd_params as dp
import dd_plots

PLANTILLA = "informe_diamantina.docx"
PEND = "[completar]"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "setiembre",
         "octubre", "noviembre", "diciembre"]
ETIQ = {"Cu": "Cu %", "Ag": "Ag g/ton", "Mo": "Mo %", "As": "As %", "Zn": "Zn %"}
RELLENO_CLASE = {"Excelente": "C6EFCE", "Aceptable": "C6EFCE", "Marginal": "FFEB9C", "Cuestionable": "FFEB9C",
                 "Pobre": "FFC7CE", "Inaceptable": "FFC7CE"}
RELLENO_STD = {"CHNB-16": "FFFF00", "CHNM-17": "FFC000", "CHNA-18": "92D050"}
ORDEN_CLASE = ["Excelente", "Aceptable", "Marginal", "Pobre", "Cuestionable", "Inaceptable"]
CAT_TIPO = {**{t: "precision" for t in dp.TIPOS_DUP}, **{t: "exactitud" for t in dp.TIPOS_STD},
            **{t: "contaminacion" for t in dp.TIPOS_BLANCO}}
NIVEL = {dp.T_SB: "bajo", dp.T_SM: "medio", dp.T_SA: "alto"}

# posicion de cada prototipo en el cuerpo de la plantilla
IDX = dict(titulo=0, vacio=1, memo=2, h1=4, texto=5, cap=8, t1=9, t2=13, subtit=16, t3=23, t4=31, t5=46,
           sec=49, subsec=51, t_err=56, t_fac=62, t6=68, subsub=70, capg=79, fig=80, t7=137,
           anexo=309, anexo_sub=310)


def ruta_plantilla():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "plantillas", PLANTILLA)


# ----------------------------------------------------------------------- texto
def rango_texto(batches):
    """[19, 20, 21, 23] -> '19 al 21 y 23' (agrupa los consecutivos; numeros con dos cifras)."""
    b = sorted({int(x) for x in batches})
    grupos, ini = [], None
    for i, x in enumerate(b):
        if ini is None:
            ini = prev = x
        elif x == prev + 1:
            prev = x
        else:
            grupos.append((ini, prev))
            ini = prev = x
    if ini is not None:
        grupos.append((ini, prev))
    partes = [f"{a:02d}" if a == z else f"{a:02d} al {z:02d}" for a, z in grupos]
    return lista(partes)


def etiqueta_batches(batches):
    """Texto corto para el nombre del archivo: 'B19-44' o 'B19-26_28-30'."""
    b = sorted({int(x) for x in batches})
    trozos, ini, prev = [], None, None
    for x in b + [None]:
        if ini is None:
            ini = prev = x
        elif x is not None and x == prev + 1:
            prev = x
        else:
            trozos.append(f"{ini}" if ini == prev else f"{ini}-{prev}")
            ini = prev = x
    return "B" + "_".join(trozos)


def f3(x):
    return "-" if pd.isna(x) else f"{x:.3f}"


def lista(items):
    items = [str(i) for i in items]
    return items[0] if len(items) == 1 else (", ".join(items[:-1]) + " y " + items[-1] if items else "")


def num(n):
    return f"{int(round(n)):,}"


def fecha_larga(texto):
    """'2026-10-02' o '02/10/2026' -> '02 de octubre de 2026'; otro texto queda igual."""
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            f = datetime.strptime(str(texto).strip(), fmt)
            return f"{f.day:02d} de {MESES[f.month - 1]} de {f.year}"
        except ValueError:
            pass
    return str(texto).strip() or PEND


def v(datos, clave):
    return str(datos.get(clave, "")).strip() or PEND


def frase_clases(filas):
    """[(elemento, clase)] -> 'Excelente para Cu y Zn y Aceptable para Ag'."""
    grupos = {}
    for e, c in filas:
        grupos.setdefault(c, []).append(e)
    if len(grupos) == 1:
        c, es = next(iter(grupos.items()))
        return f"{c} para {'todos los elementos (' + lista(es) + ')' if len(es) > 1 else es[0]}"
    orden = sorted(grupos, key=lambda c: ORDEN_CLASE.index(c) if c in ORDEN_CLASE else 99)
    return lista([f"{c} para {lista(grupos[c])}" for c in orden])


# ------------------------------------------------------------- manejo de XML
def poner_texto(p, texto):
    """Deja un solo run (el primero, con su formato) con `texto`."""
    runs = p.findall(qn("w:r"))
    base = next((r for r in runs if r.find(qn("w:t")) is not None), runs[0] if runs else None)
    for ch in list(p):
        if ch.tag in (qn("w:r"), qn("w:proofErr"), qn("w:bookmarkStart"), qn("w:bookmarkEnd")) and ch is not base:
            p.remove(ch)
    if base is None:
        base = OxmlElement("w:r")
        ppr = p.find(qn("w:pPr"))
        rpr = ppr.find(qn("w:rPr")) if ppr is not None else None
        if rpr is not None:
            base.append(copy.deepcopy(rpr))
        p.append(base)
    for ch in list(base):
        if ch.tag != qn("w:rPr"):
            base.remove(ch)
    t = OxmlElement("w:t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = texto
    base.append(t)
    return p


def poner_tamano(tc, puntos):
    for rpr in tc.iter(qn("w:rPr")):
        for tag in ("w:sz", "w:szCs"):
            e = rpr.find(qn(tag))
            if e is None:
                e = OxmlElement(tag)
                rpr.append(e)
            e.set(qn("w:val"), str(int(puntos * 2)))


def poner_celda(tc, texto, relleno=None, puntos=None):
    ps = tc.findall(qn("w:p"))
    for extra in ps[1:]:
        tc.remove(extra)
    poner_texto(ps[0], texto)
    if relleno:
        tcpr = tc.find(qn("w:tcPr"))
        if tcpr is None:
            tcpr = OxmlElement("w:tcPr")
            tc.insert(0, tcpr)
        shd = tcpr.find(qn("w:shd"))
        if shd is None:
            shd = OxmlElement("w:shd")
            tcpr.append(shd)
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), relleno)
    if puntos:
        poner_tamano(tc, puntos)


def celdas(tr):
    return tr.findall(qn("w:tc"))


def filas(tbl):
    return tbl.findall(qn("w:tr"))


class Informe:
    def __init__(self, ruta_modelo=None):
        self.doc = docx.Document(ruta_modelo or ruta_plantilla())
        cuerpo = self.doc.element.body
        hijos = list(cuerpo.iterchildren())
        self.sect = cuerpo.find(qn("w:sectPr"))
        self.proto = {k: copy.deepcopy(hijos[i]) for k, i in IDX.items()}
        for el in hijos:
            if el is not self.sect:
                cuerpo.remove(el)
        self.n_tabla = self.n_graf = 0

    # -- bloques basicos
    def add(self, el):
        self.sect.addprevious(el)
        return el

    def p(self, proto, texto=None):
        el = copy.deepcopy(self.proto[proto])
        if texto is not None:
            poner_texto(el, texto)
        return self.add(el)

    def vacio(self):
        return self.add(copy.deepcopy(self.proto["vacio"]))

    def salto(self):
        el = OxmlElement("w:p")
        r = OxmlElement("w:r")
        br = OxmlElement("w:br")
        br.set(qn("w:type"), "page")
        r.append(br)
        el.append(r)
        return self.add(el)

    def leyenda_grafico(self, texto):
        """Leyenda del grafico; 'keepNext' la mantiene en la misma pagina que la imagen."""
        el = self.p("capg", texto)
        ppr = el.find(qn("w:pPr"))
        if ppr is not None and ppr.find(qn("w:keepNext")) is None:
            kn = OxmlElement("w:keepNext")
            ppr.insert(1 if ppr.find(qn("w:pStyle")) is not None else 0, kn)
        return el

    def leyenda_tabla(self, texto):
        self.n_tabla += 1
        return self.p("cap", f"Tabla {self.n_tabla}: {texto}")

    def figura(self, grafico, titulo, ancho_cm, dpi=170):
        """Leyenda 'Gráfico N. titulo' y la imagen del grafico (objeto dd_export.Grafico)."""
        self.n_graf += 1
        self.leyenda_grafico(f"Gráfico {self.n_graf}. {titulo}")
        fig = dx.figura(grafico)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
        buf.seek(0)
        el = copy.deepcopy(self.proto["fig"])
        for r in el.findall(qn("w:r")):
            el.remove(r)
        self.add(el)
        Paragraph(el, self.doc._body).add_run().add_picture(buf, width=Cm(ancho_cm))
        return self.n_graf

    # -- tablas
    def _tabla(self, nombre):
        return self.add(copy.deepcopy(self.proto[nombre]))

    def tabla_agrupada(self, nombre, n_cab, datos, rellenos=None, puntos=None):
        """Tabla con la primera columna combinada por grupo. datos: filas de texto; una fila cuyo
        primer valor es '' continua el grupo anterior. rellenos: {(fila, columna): color}."""
        tbl = self._tabla(nombre)
        trs = filas(tbl)
        primera, continua = trs[n_cab], trs[n_cab + 1]
        for tr in trs[n_cab:]:
            tbl.remove(tr)
        for i, fila in enumerate(datos):
            tr = copy.deepcopy(primera if fila[0] != "" else continua)
            tbl.append(tr)
            for j, tc in enumerate(celdas(tr)):
                if j == 0 and fila[0] == "":
                    continue
                poner_celda(tc, str(fila[j]), (rellenos or {}).get((i, j)), puntos)
        return tbl

    def tabla_simple(self, nombre, n_cab, datos, puntos=None):
        tbl = self._tabla(nombre)
        trs = filas(tbl)
        modelo = trs[n_cab]
        for tr in trs[n_cab:]:
            tbl.remove(tr)
        for fila in datos:
            tr = copy.deepcopy(modelo)
            tbl.append(tr)
            for tc, valor in zip(celdas(tr), fila):
                poner_celda(tc, str(valor), None, puntos)
        return tbl

    def tabla_generica(self, cabecera, datos, puntos=8.5, ancho=8500, pesos=None):
        """Tabla con el aspecto de la Tabla 6 para cualquier numero de columnas."""
        tbl = self._tabla("t6")
        trs = filas(tbl)
        cab_tc, primera_tc, otra_tc = celdas(trs[0])[0], celdas(trs[1])[0], celdas(trs[1])[1]
        for tr in trs:
            tbl.remove(tr)
        grid = tbl.find(qn("w:tblGrid"))
        n = len(cabecera)
        for g in list(grid):
            grid.remove(g)
        pesos = pesos or [1] * n
        anchos = [int(ancho * x / sum(pesos)) for x in pesos]
        for a_ in anchos:
            g = OxmlElement("w:gridCol")
            g.set(qn("w:w"), str(a_))
            grid.append(g)

        def fila(proto_tcs, valores):
            tr = OxmlElement("w:tr")
            for k, valor in enumerate(valores):
                tc = copy.deepcopy(proto_tcs[min(k, len(proto_tcs) - 1)])
                tcw = tc.find(qn("w:tcPr")).find(qn("w:tcW"))
                tcw.set(qn("w:w"), str(anchos[k]))
                tcw.set(qn("w:type"), "dxa")
                poner_celda(tc, str(valor), None, puntos)
                tr.append(tc)
            tbl.append(tr)
        fila([cab_tc], cabecera)
        for f in datos:
            fila([primera_tc, otra_tc], f)
        return tbl


# --------------------------------------------------------------------- datos
def _ajustes_por_categoria(res):
    """Frases sobre muestras retiradas y reasignadas, por categoria (precision, exactitud, contaminacion)."""
    bit = res.bitacora
    m0 = res.m_original.drop_duplicates("COD_LAB").set_index("COD_LAB").TIPO
    m1 = res.m_ajustada.drop_duplicates("COD_LAB").set_index("COD_LAB").TIPO
    retiradas, cambios = {}, {}
    for cod in dict.fromkeys(bit[bit.accion == "Omitir"].cod_lab):
        t = m0.get(cod)
        if t in CAT_TIPO:
            retiradas.setdefault(CAT_TIPO[t], {}).setdefault(t, []).append(cod)
    for cod, t1 in m1.items():
        t0 = m0.get(cod)
        if t0 is not None and t0 != t1:
            cat = CAT_TIPO.get(t1) or CAT_TIPO.get(t0)
            if cat:
                cambios.setdefault(cat, []).append((cod, t0, t1))
    out = {}
    for cat in ("precision", "exactitud", "contaminacion"):
        frases = []
        if cat in retiradas:
            partes = [f"{lista(c)} ({dp.CORTO[t]})" for t, c in retiradas[cat].items()]
            frases.append("Durante la evaluación se retiraron las muestras " + lista(partes) + ".")
        if cat in cambios:
            partes = []
            for cod, t0, t1 in cambios[cat]:
                antes = "ASSAY" if t0 == dp.T_ASSAY else dp.CORTO.get(t0, t0)
                ahora = "ASSAY" if t1 == dp.T_ASSAY else dp.CORTO.get(t1, t1)
                partes.append(f"la muestra {cod} se reasignó como {ahora} (inicialmente {antes})")
            frases.append("Asimismo, " + lista(partes) + ".")
        out[cat] = " ".join(frases)
    return out, retiradas, cambios


def contexto(est, datos):
    """Cifras y textos del informe a partir del estado del proyecto (dd_estado.Estado)."""
    res, p = est.res, est.p
    t = res.tablas(True)
    manual = est.manual
    c = {"res": res, "p": p, "t": t}
    c["total"] = len(res.m_original)
    cont = res.conteo_tipos()
    c["ordinarias"] = int(cont.get(dp.T_ASSAY, 0))
    c["controles_lab"] = c["total"] - c["ordinarias"]
    c["t2"] = {r[0]: (int(r[1]), float(r[2])) for r in t["T2_RatioInsercion"].itertuples(index=False)}
    t3 = t["T3_Precision"].copy()
    t3.columns = ["control", "elem", "N", "fallas", "TE", "clase"] + list(t3.columns[6:])
    c["t3"] = t3
    t4 = t["T4_Exactitud"].copy()
    t4.columns = ["elem", "std", "BV", "media", "N", "MFC", "sesgo", "CV", "clase"] + list(t4.columns[9:])
    c["t4"] = t4
    t5 = t["T5_Contaminacion"].copy()
    t5.columns = ["control", "elem", "N", "fallos", "TE", "clase"] + list(t5.columns[6:])
    c["t5"] = t5
    # El cuerpo del informe sigue el modelo (elementos base); los adicionales van en un anexo propio.
    c["extras"] = [e for e in dp.ELEM if e not in dp.ELEM_BASE]
    c["t3_extra"], c["t4_extra"], c["t5_extra"] = (x[x.elem.isin(c["extras"])] for x in (t3, t4, t5))
    c["t3"], c["t4"], c["t5"] = (x[x.elem.isin(dp.ELEM_BASE)] for x in (t3, t4, t5))
    c["ajustes"], c["retiradas"], c["cambios"] = _ajustes_por_categoria(res)
    c["manual"] = manual
    return c


# ------------------------------------------------------------- generacion
def generar(ruta, est, datos, incluir_graficos=True, incluir_anexo=True, avance=None):
    """Escribe el informe Word en `ruta` y devuelve la ruta."""
    c = contexto(est, datos)
    res, p, t = c["res"], c["p"], c["t"]
    t1, t3, t4, t5 = t["T1_Batches"], c["t3"], c["t4"], c["t5"]
    inf = Informe()
    n_batches = len(t1)
    texto_batches = rango_texto(t1.BATCH)
    ri = lambda clave: c["t2"][clave][1]          # noqa: E731
    n_ctrl = lambda clave: c["t2"][clave][0]      # noqa: E731
    DC, DG, DP, BF, BG = "Duplicado Campo (ddh)", "Duplicado Grueso (Rechazo)", "Duplicado Pulpa", "Blanco Fino", "Blanco Grueso (Caliza)"
    n_estd = n_ctrl("Estándar")

    # ---- cabecera
    inf.p("titulo", "REPORTE QA/QC")
    inf.vacio()
    memo = inf.add(copy.deepcopy(inf.proto["memo"]))
    for tr, valor in zip(filas(memo), (v(datos, "para"), v(datos, "de"), fecha_corta(datos), v(datos, "asunto"))):
        poner_celda(celdas(tr)[1], valor)
    inf.vacio()

    # ---- 1. resumen
    inf.p("h1", "RESUMEN")
    cierre = fecha_larga(datos.get("fecha_cierre", ""))
    lab = v(datos, "laboratorio")
    inf.p("texto", f"Desde el {fecha_larga(datos.get('fecha_inicio_envios', ''))} hasta la fecha de cierre del presente "
                   f"reporte ({cierre}), se enviaron un total de {v(datos, 'muestras_enviadas')} muestras de perforación "
                   f"diamantina al laboratorio {lab} para su preparación, que comprende los procesos de chancado y "
                   f"pulverizado. Estas muestras fueron distribuidas en {v(datos, 'batches_enviados')} batches. "
                   f"Considerando la inserción de muestras de control por parte del laboratorio, el número total de "
                   f"muestras contempladas en estos envíos asciende a {v(datos, 'muestras_con_controles_lab')}.")
    previo = ""
    if str(datos.get("batches_previos", "")).strip():
        previo = (f" Cabe señalar que el informe anterior abarcó la revisión de los resultados correspondientes a los "
                  f"batches {datos['batches_previos'].strip()}, recibidos hasta el {fecha_larga(datos.get('fecha_previa', ''))}."
                  f" En consecuencia, el presente {str(datos.get('informe_ordinal', '')).strip() or ''} informe comprende")
    else:
        previo = " El presente informe comprende"
    inf.p("texto", f"Al {cierre}, se recibieron los resultados de análisis químico correspondiente a "
                   f"{v(datos, 'batches_recibidos')} batches, que comprenden un total de {v(datos, 'muestras_recibidas')} muestras."
                   f"{previo.replace('  ', ' ')} el análisis y la revisión de los resultados correspondientes a los batches "
                   f"{texto_batches}, que incluyen {c['total']} muestras, recibidos hasta la fecha "
                   f"de cierre indicada.")
    inf.vacio()
    inf.leyenda_tabla("Detalle de muestras evaluadas en este informe")
    inf.tabla_simple("t1", 1, [[r.BATCH, r.SONDAJE, r.DISPATCH, r.LABJOB, r.N_MUESTRAS] for r in t1.itertuples(index=False)])
    inf.vacio()
    inf.p("texto", f"De las {num(c['total'])} muestras que tienen resultados de análisis químico, {num(c['ordinarias'])} "
                   f"corresponden a muestras ordinarias obtenidas de los sondajes de perforación diamantina y "
                   f"{num(c['controles_lab'])} corresponden a muestras de control: Blanco Fino, Blanco Grueso (Caliza), "
                   f"Duplicado de campo (ddh), Duplicado Grueso (Rechazo), Duplicado de Pulpa, Estándar Alto, Estándar Medio, "
                   f"Estándar Bajo. A continuación, se detalla el ratio de inserción de las muestras de control (Tabla 2).")
    inf.leyenda_tabla("Ratio de inserción por cada tipo de control")
    t2 = inf.add(copy.deepcopy(inf.proto["t2"]))
    tr = filas(t2)
    poner_celda(celdas(tr[0])[1], str(datos.get("anio") or datetime.now().year))
    poner_celda(celdas(tr[0])[2], str(datos.get("mes") or MESES[datetime.now().month - 1].capitalize()))
    poner_celda(celdas(tr[1])[1], str(c["total"]))
    for i, r in enumerate(res.tablas(True)["T2_RatioInsercion"].itertuples(index=False)):
        cs = celdas(tr[3 + i])
        poner_celda(cs[1], str(int(r[1])))
        poner_celda(cs[2], f"{r[2]:.2f}%")
    inf.vacio()

    # ---- resumen de precision
    inf.p("subtit", "Evaluación de la precisión:")
    sub = {t_: t3[t3.control == t_] for t_ in (DC, DG, DP)}
    filas_cls = lambda d: [(r.elem, r.clase) for r in d.itertuples()]    # noqa: E731
    dc_malos = [f"{r.elem} ({r.TE:.2f}%)" for r in sub[DC].itertuples() if r.clase in ("Marginal", "Pobre")]
    txt = (f"Para la evaluación de la precisión se utilizaron Duplicados de Campo, Duplicados de rechazo y Duplicados de "
           f"Pulpa. Los resultados de los duplicados de campo presentan una precisión {frase_clases(filas_cls(sub[DC]))}"
           + (f" (Tasa de Error de {lista(dc_malos)} para los elementos de precisión baja)." if dc_malos else "."))
    inf.p("texto", txt)
    if str(datos.get("obs_precision", "")).strip():
        inf.p("texto", datos["obs_precision"].strip())
    else:
        inf.p("texto", "[Geólogo QAQC: escriba aquí su comentario sobre la precisión (causas, anomalías observadas, acciones)]")
    if c["ajustes"]["precision"]:
        inf.p("texto", c["ajustes"]["precision"])
    inf.p("texto", f"Por otro lado, los duplicados gruesos presentan una precisión {frase_clases(filas_cls(sub[DG]))} y "
                   f"los duplicados de pulpa una precisión {frase_clases(filas_cls(sub[DP]))}.")
    inf.vacio()
    inf.leyenda_tabla("Resultados de Precisión")
    datos3, rel3 = [], {}
    nombre_dup = {DC: "Duplicado de Campo", DG: "Duplicado Grueso", DP: "Duplicado de Pulpa"}
    for tipo in (DC, DG, DP):
        for k, r in enumerate(sub[tipo].itertuples()):
            datos3.append([nombre_dup[tipo] if k == 0 else "", ETIQ[r.elem], r.N, r.fallas, f"{r.TE:.2f}%", r.clase])
            rel3[(len(datos3) - 1, 5)] = RELLENO_CLASE.get(r.clase)
    inf.tabla_agrupada("t3", 1, datos3, rel3)
    inf.p("texto", "(La evaluación de la precisión está en función del porcentaje de la tasa de error (%TE); 0-5 %TE=Excelente "
                   "Precisión, 5-10 %TE=Aceptable Precisión, 10-20%TE= Precisión Marginal, >20% Precisión Pobre)")
    inf.vacio()

    # ---- resumen de exactitud
    inf.p("subtit", "Evaluación de la Exactitud:")
    n_ok = int((t4.clase == "Aceptable").sum())
    malos = t4[t4.clase != "Aceptable"]
    txt = ("Para la evaluación de la exactitud se utilizaron muestras estándar de concentración alta (CHNA-18), media "
           "(CHNM-17) y baja (CHNB-16). ")
    if malos.empty:
        txt += "Los resultados obtenidos muestran que todos los elementos y estándares evaluados presentan un sesgo entre 0 y 5%, correspondiente al rango de exactitud Aceptable."
    else:
        partes = []
        for e in dp.ELEM_BASE:
            d = malos[malos.elem == e]
            if len(d):
                partes.append(f"{e} ({'%' if e != 'Ag' else 'g/t'}), con un sesgo de " + lista(
                    [f"{r.sesgo:.2f}% en el estándar {NIVEL[_t_std(r.std)]} ({r.clase})" for r in d.itertuples()]))
        txt += (f"Los resultados obtenidos muestran que, para {n_ok} de {len(t4)} combinaciones de estándar y elemento, el "
                f"porcentaje de sesgo se encuentra entre 0 y 5%, correspondiente al rango de exactitud Aceptable. Las excepciones "
                f"corresponden a: " + "; ".join(partes) + ".")
    inf.p("texto", txt)
    if str(datos.get("obs_exactitud", "")).strip():
        inf.p("texto", datos["obs_exactitud"].strip())
    else:
        inf.p("texto", "[Geólogo QAQC: escriba aquí su comentario sobre la exactitud (causas, anomalías observadas, acciones)]")
    if c["ajustes"]["exactitud"]:
        inf.p("texto", c["ajustes"]["exactitud"])
    inf.vacio()
    inf.leyenda_tabla("Resultados de Exactitud")
    datos4, rel4 = [], {}
    manual = c["manual"]
    orden_std = ["CHNB-16", "CHNM-17", "CHNA-18"]
    for e in dp.ELEM_BASE:
        for k, s in enumerate(orden_std):
            r = t4[(t4.elem == e) & (t4["std"] == s)]
            if r.empty:
                continue
            r = r.iloc[0]
            clave = f"{s}|{e}"
            datos4.append([ETIQ[e] if k == 0 else "", s, f"{r.BV:g}", f"{r.media:.6g}", int(r.N), int(r.MFC), f"{r.sesgo:.2f}",
                           f"{r.CV:.2f}", r.clase, manual.get("certificado", {}).get(clave, "Certificado") or "Certificado",
                           manual.get("rr", {}).get(clave, "")])
            rel4[(len(datos4) - 1, 1)] = RELLENO_STD[s]
            rel4[(len(datos4) - 1, 8)] = RELLENO_CLASE.get(r.clase)
    inf.tabla_agrupada("t4", 1, datos4, rel4)
    inf.p("texto", "La evaluación del sesgo considera los siguientes rangos: Aceptable: 0-5%; Cuestionable: 5-10%; Inaceptable: >10%")
    inf.p("texto", "MFC: Muestras fuera de control")
    inf.vacio()

    # ---- resumen de contaminacion
    inf.p("subtit", "Evaluación de la contaminación:")
    inf.p("texto", f"Para la evaluación de la contaminación se utilizaron muestras de control correspondientes a Blancos Finos y "
                   f"Blancos Gruesos. Como criterio de aceptación, se consideró un límite equivalente a "
                   f"{p['FC_BLANCO'][dp.T_BF]:g} veces el Límite Práctico de Detección (LPD) para los Blancos Finos y "
                   f"{p['FC_BLANCO'][dp.T_BG]:g} veces el LPD para los Blancos Gruesos.")
    te_max = float(t5.TE.max()) if len(t5) else 0
    if te_max <= 5:
        inf.p("texto", "Los resultados obtenidos tanto para los Blancos Finos como para los Blancos Gruesos presentan una Tasa de "
                       "Error (TE%) menor al 5 % por lo que fueron considerados dentro del rango Aceptable, sin evidenciar indicios "
                       "significativos de contaminación durante el proceso analítico.")
    else:
        malos5 = t5[t5.TE > 5]
        inf.p("texto", "Se observan tasas de error superiores al 5 % (rango Inaceptable) en: " +
              lista([f"{r.control} {r.elem} (TE = {r.TE:.2f}%)" for r in malos5.itertuples()]) +
              ", lo que indica posible contaminación durante la preparación o el análisis.")
    if str(datos.get("obs_contaminacion", "")).strip():
        inf.p("texto", datos["obs_contaminacion"].strip())
    else:
        inf.p("texto", "[Geólogo QAQC: escriba aquí su comentario sobre la contaminación (causas, anomalías observadas, acciones)]")
    if c["ajustes"]["contaminacion"]:
        inf.p("texto", c["ajustes"]["contaminacion"])
    inf.vacio()
    inf.leyenda_tabla("Resultados de Contaminación")
    datos5, rel5 = [], {}
    for tipo, nom in ((BG, "Blanco Grueso"), (BF, "Blanco Fino")):
        for k, r in enumerate(t5[t5.control == tipo].itertuples()):
            datos5.append([nom if k == 0 else "", ETIQ[r.elem], r.N, r.fallos, f"{r.TE:.2f}%", r.clase])
            rel5[(len(datos5) - 1, 5)] = RELLENO_CLASE.get(r.clase)
    inf.tabla_agrupada("t5", 1, datos5, rel5)
    inf.p("texto", "La evaluación de la contaminación considera los siguientes rangos en función del %TE: Aceptable: TE ≤ 5%, "
                   "Inaceptable: TE > 5%.")
    inf.vacio()

    # ---- 2. metodos
    inf.p("sec", "2. MÉTODOS DE EVALUACIÓN")
    inf.vacio()
    inf.p("subsec", "2.1.  EVALUACIÓN DE LA PRECISIÓN:")
    inf.p("texto", "Para evaluar la precisión se usó tres tipos de muestras de control: Duplicados de campo, Duplicados de rechazos "
                   "gruesos (90% pasante malla ASTM 1/4\"), Duplicados de pulpa (95% pasante malla ASTM 200). Se han realizado "
                   "gráficos empleando el método hiperbólico (A. Simón), usando las siguientes variables")
    inf.p("texto", "Error Relativo")
    e_t = inf.add(copy.deepcopy(inf.proto["t_err"]))
    for tr, tipo in zip(filas(e_t), (dp.T_DC, dp.T_DG, dp.T_DP)):
        poner_celda(celdas(tr)[1], f"= {p['DUP'][tipo][0]:g}%")
    for _ in range(4):          # las tablas pequenas son flotantes: el espacio lo dan los parrafos vacios
        inf.vacio()
    inf.p("texto", "Factor de Intercepto:")
    f_t = inf.add(copy.deepcopy(inf.proto["t_fac"]))
    for tr, tipo in zip(filas(f_t), (dp.T_DC, dp.T_DG, dp.T_DP)):
        poner_celda(celdas(tr)[1], f"= {p['DUP'][tipo][1]:g}")
    for _ in range(3):
        inf.vacio()
    inf.p("texto", "Límite de detección o Limite practico de detección:")
    inf.leyenda_tabla("Límite de Detección (LD) y Límite práctico de detección (LPD)")
    t6 = inf.add(copy.deepcopy(inf.proto["t6"]))
    for tr, e in zip(filas(t6)[1:], dp.ELEM_BASE):
        cs = celdas(tr)
        poner_celda(cs[1], f"{p['LD'][e]:g}")
        poner_celda(cs[2], f"{p['LPD'][e]:g}")
    inf.vacio()

    graficos = {}
    if incluir_graficos:
        for g in dx.catalogo(res, True, est.rr, est.dens_para("alter", 2)):
            graficos[(g.categoria, g.tipo, g.elemento)] = g
    total_fig = (15 + 15 + 10 + 10 + 10) if incluir_graficos else 0
    hecho = [0]

    def figuras(categoria, tipo, titulo, ancho):
        if not incluir_graficos:
            return
        for e in dp.ELEM_BASE:
            g = graficos.get((categoria, tipo, e))
            if g is not None:
                inf.figura(g, titulo.format(e=e, etq=ETIQ[e]), ancho)
                hecho[0] += 1
                if avance:
                    avance(hecho[0], total_fig, g.nombre)

    def duplicado(num_sec, titulo, tipo, intro, tabla_nombre):
        r = sub[tipo]
        malos_ = [(x.elem, x.clase, x.TE) for x in r.itertuples()]
        inf.p("subsub", f"{num_sec} {titulo}")
        inf.p("texto", intro.format(n=n_ctrl(tipo), ri=ri(tipo)) +
              (" " + c["ajustes"]["precision"] if tipo == DC and c["ajustes"]["precision"] else ""))
        inf.p("texto", "Los porcentajes de muestras fuera del criterio de aceptación fueron: " +
              ", ".join(f"{x.elem} = {x.TE:.1f}%" for x in r.itertuples()) + " (ver Tabla 3).")
        inf.p("texto", f"Los resultados obtenidos muestran una precisión {frase_clases([(a, b) for a, b, _ in malos_])}.")
        figuras("Duplicados", {DC: dp.T_DC, DG: dp.T_DG, DP: dp.T_DP}[tipo],
                "Evaluación de la precisión – " + tabla_nombre + " {e}", 10)

    duplicado("2.1.1", "Duplicados de Campo", DC,
              "Las muestras correspondientes a los Duplicados de Campo fueron obtenidas a partir de la segunda mitad del testigo "
              "de perforación. Para esta evaluación se consideraron {n} muestras de Duplicados de Campo, analizadas para Cu, Ag, Mo, "
              "As y Zn, representando un ratio de inserción (RI) de {ri:.2f}% respecto al total de muestras evaluadas (ver Tabla 2).",
              "Duplicado de Campo")
    duplicado("2.1.2", "Duplicados Gruesos:", DG,
              "Las muestras de Duplicados Gruesos fueron conformadas con la segunda mitad del material obtenido del chancado primario. "
              "Para esta evaluación se consideraron {n} muestras de Duplicados Gruesos, correspondientes a un Ratio de Inserción (RI) de "
              "{ri:.2f}% respecto al total de muestras evaluadas (ver Tabla 2). Las muestras fueron analizadas para Cu, Ag, Mo, As y Zn.",
              "Duplicado Grueso")
    duplicado("2.1.3", "Duplicado de Pulpa (Malla 200):", DP,
              "Las muestras de Duplicado de Pulpa fueron extraídas en un sobre adicional después del proceso de pulverizado de las "
              "muestras. Para esta evaluación se consideraron {n} muestras de Duplicados de Pulpa, correspondientes a un Ratio de "
              "Inserción (RI) de {ri:.2f}% respecto al total de muestras evaluadas (ver Tabla 2). Las muestras fueron analizadas para "
              "Cu, Ag, Mo, As y Zn.", "Duplicado de Pulpa")

    # ---- 2.2 exactitud
    inf.p("subsec", "2.2 EVALUACIÓN DE LA EXACTITUD")
    inf.p("subsub", "2.2.1 Estándares:")
    g_ini = inf.n_graf + 1
    inf.p("texto", f"Durante este periodo se utilizaron {n_estd} muestras de Estándares, correspondientes a los niveles Bajo "
                   f"(CHNB-16), Medio (CHNM-17) y Alto (CHNA-18), lo que representa un Ratio de Inserción (RI) de "
                   f"{ri('Estándar'):.2f}% respecto al total de muestras evaluadas (ver Tabla 2"
                   + (f" y Gráficos {g_ini} al {g_ini + 14})." if incluir_graficos else ")."))
    inf.p("texto", "Los límites de control establecidos corresponden a la Media ± 2 STD como límite de control interno y Media ± 3 STD "
                   "como límite de control externo. " + (c["ajustes"]["exactitud"] or ""))
    inf.p("texto", "Los valores de los estándares evaluados son los siguientes:")
    inf.leyenda_tabla("Best Value y tipo de certificado de estándares")
    t7 = inf.add(copy.deepcopy(inf.proto["t7"]))
    to_ppm = lambda e, val: val * (1e4 if e != "Ag" else 1)      # noqa: E731
    for tr, e in zip(filas(t7)[2:], dp.ELEM_BASE):
        cs = celdas(tr)
        for k, tipo in enumerate((dp.T_SB, dp.T_SM, dp.T_SA)):
            clave = f"{dp.NOMBRE_STD[tipo]}|{e}"
            poner_celda(cs[1 + 3 * k], f"{to_ppm(e, p['BV'][tipo][e]):g}")
            poner_celda(cs[2 + 3 * k], f"{p['BV2SD'][tipo][e]:g}")
            poner_celda(cs[3 + 3 * k], manual.get("certificado", {}).get(clave, "Certificado") or "Certificado")
    inf.vacio()
    for tipo in (dp.T_SA, dp.T_SM, dp.T_SB):
        figuras("Estándares", tipo, "Evaluación de la Exactitud – Estándar " + dp.NOMBRE_STD[tipo] + " {etq}", 15)

    # ---- 2.3 contaminacion
    inf.p("subsec", "2.3. EVALUACIÓN DE LA CONTAMINACIÓN")
    inf.p("texto", "La evaluación de la contaminación se realizó mediante muestras de Blanco Grueso (BG) y Blanco Fino (BF). Para los "
                   "Blancos Gruesos se utilizaron calizas provenientes de sondajes antiguos, seleccionándose tramos considerados libres "
                   "de mineralización. Asimismo, se utilizaron Blancos Finos certificados.")
    inf.p("texto", f"El criterio de aceptación establecido corresponde a un valor máximo de {p['FC_BLANCO'][dp.T_BG]:g} veces el Límite "
                   f"Práctico de Detección (LPD) para los Blancos Gruesos y {p['FC_BLANCO'][dp.T_BF]:g} veces el LPD para los Blancos "
                   f"Finos por cada elemento evaluado. Para esta evaluación se utilizó el Límite Práctico de Detección (LPD) indicado en la Tabla 6.")
    for sec, tipo, nom, canon in (("2.3.1", BG, "Blanco Grueso (BG)", dp.T_BG), ("2.3.2", BF, "Blanco Fino (BF)", dp.T_BF)):
        d = t5[t5.control == tipo]
        inf.p("subsub", f"{sec} {nom}.")
        inf.p("texto", f"Para esta evaluación se consideraron {n_ctrl(tipo)} muestras de {nom.split(' (')[0]}, lo que representa un Ratio "
                       f"de Inserción (RI) de {ri(tipo):.2f}% respecto al total de muestras evaluadas. La Tasa de Error (%TE) obtenida "
                       f"fue " + ", ".join(f"{x.elem} = {x.TE:.1f}%" for x in d.itertuples()) + ". " +
              ("Los resultados indican que las muestras evaluadas se encuentran dentro del rango Aceptable para los elementos analizados."
               if (d.TE <= 5).all() else "Los elementos con TE > 5% se encuentran en el rango Inaceptable."))
        figuras("Blancos", canon, "Evaluación de la Contaminación – " + nom.split(" (")[0] + " {etq}", 15)

    # ---- 3. densidad
    inf.p("sec", "3.0 EVALUACIÓN DE LA DENSIDAD")
    dens = est.dens_para("alter", 2)
    if dens is not None:
        dd = est.densidad
        metodo = str(datos.get("metodo_densidad", "")).strip() or "parafina"
        inf.p("texto", f"Para el análisis del peso específico se usó el método de {metodo}. Se analizaron {len(dd['usadas'])} muestras en el "
                       f"laboratorio {lab} hasta el {_fecha_dens(dd, p)}.")
        if incluir_graficos:
            gd = dx.Grafico("Densidad", "SG", (11, 5.5), lambda fig: dd_plots.grafico_densidad(
                fig, dens["df"], dens["grupo_col"], dens["nombres"], dens["iteracion"]))
            inf.n_graf += 1
            inf.leyenda_grafico(f"Gráfico {inf.n_graf}. Densidad (SG) por alteración – 2.ª iteración")
            _imagen(inf, gd, 15)
        r = dens["resumen"]
        cab = ["Cód.", "Alteración", "N total", "N usado", "Desc.", "Media", "SD", "-2SD", "+2SD", "-3SD", "+3SD"]
        filas_d = [[row["grupo"], row["Descripción"], row["N total"], row["N usado"], row["Descartados"],
                    f3(row["Media"]), f3(row["SD"]), f3(row["-2SD"]), f3(row["+2SD"]),
                    f3(row["-3SD"]), f3(row["+3SD"])] for _, row in r.iterrows()]
        inf.leyenda_tabla("Densidad (SG) por alteración: estadísticos tras la 2.ª iteración (±3SD)")
        inf.tabla_generica(cab, filas_d, pesos=[0.8, 3.6, 1.1, 1.1, 1.0, 1.3, 1.2, 1.3, 1.3, 1.3, 1.3])
    else:
        inf.p("texto", "No se cargó el archivo de densidad en este proyecto.")
    inf.vacio()

    # ---- 4. laboratorio secundario (solo si hay datos)
    lab_sec = _seccion_labsec(inf, est, c, incluir_graficos, avance, hecho, total_fig)
    num_concl = "5.0" if lab_sec is not None else "4.0"

    # ---- conclusiones
    inf.p("sec", f"{num_concl} CONCLUSIONES Y RECOMENDACIONES")
    inf.p("texto", f"- Durante el periodo evaluado (batches {texto_batches}), se recibieron resultados de "
                   f"{num(c['total'])} muestras distribuidas en {n_batches} batches, incluyendo muestras ordinarias y muestras de control QA/QC.")
    inf.p("texto", f"- La evaluación de la precisión, mediante Duplicados de Campo, Duplicados Gruesos y Duplicados de Pulpa, presenta los "
                   f"siguientes resultados. Los Duplicados de Campo muestran una precisión {frase_clases(filas_cls(sub[DC]))}. Los duplicados "
                   f"gruesos presentan una precisión {frase_clases(filas_cls(sub[DG]))}. Finalmente, los duplicados de pulpa presentan una "
                   f"precisión {frase_clases(filas_cls(sub[DP]))}.")
    if malos.empty:
        inf.p("texto", "- La evaluación de la exactitud mediante los estándares certificados CHNB-16, CHNM-17 y CHNA-18 muestra "
                       "resultados Aceptables para todos los elementos, con sesgos inferiores al 5% en los diferentes niveles de concentración.")
    else:
        inf.p("texto", f"- La evaluación de la exactitud mediante los estándares certificados CHNB-16, CHNM-17 y CHNA-18 muestra resultados "
                       f"Aceptables en {n_ok} de {len(t4)} combinaciones de estándar y elemento. Presentan desviaciones: " +
              "; ".join(f"{r.elem} en {dp.NOMBRE_STD[_t_std(r.std)]} con sesgo de {r.sesgo:.2f}% ({r.clase})" for r in malos.itertuples()) + ".")
    bg, bf = t5[t5.control == BG], t5[t5.control == BF]
    inf.p("texto", "- La evaluación de la contaminación mediante Blancos Gruesos y Blancos Finos presenta " +
          ("resultados satisfactorios. " if te_max <= 5 else "observaciones. ") +
          "Los Blancos Gruesos muestran una tasa de error de " + lista([f"{x.TE:.1f}% para el {x.elem}" for x in bg.itertuples()]) +
          ". Mientras que los Blancos Finos presentan una tasa de error de " +
          lista([f"{x.TE:.1f}% para el {x.elem}" for x in bf.itertuples()]) + ".")
    retiradas_n = sum(len(cods) for cat in c["retiradas"].values() for cods in cat.values())
    cambios_n = sum(len(x) for x in c["cambios"].values())
    if retiradas_n or cambios_n:
        partes = []
        if retiradas_n:
            partes.append(f"se retiraron {retiradas_n} muestras de control")
        if cambios_n:
            partes.append(f"se reasignó el tipo de {cambios_n} muestras")
        inf.p("texto", "- Durante la revisión y validación de la información " + " y ".join(partes) + " (ver detalle en las secciones de evaluación).")
    for linea in str(datos.get("recomendaciones", "")).splitlines():
        if linea.strip():
            inf.p("texto", "- " + linea.strip().lstrip("-• ").strip())
    if lab_sec:
        inf.p("texto", "- " + lab_sec)
    if not str(datos.get("recomendaciones", "")).strip():
        inf.p("texto", "- [Geólogo QAQC: escriba aquí sus conclusiones finales y recomendaciones]")

    # ---- anexo: densidad por alteracion
    if dens is not None and incluir_anexo and incluir_graficos:
        inf.salto()
        inf.p("anexo", "Anexo 1")
        inf.p("anexo_sub", "Gráficos de las Muestras de Densidad por Alteración")
        for _, row in dens["resumen"].iterrows():
            gr = row["grupo"]
            nombre = row["Descripción"] or str(gr)
            gd = dx.Grafico("Densidad", f"SG_{gr}", (9.5, 4.8), lambda fig, gr=gr, nombre=nombre: dd_plots.grafico_densidad_grupo(
                fig, dens["df"], dens["grupo_col"], gr, nombre, dens["iteracion"]))
            inf.n_graf += 1
            inf.leyenda_grafico(f"Gráfico {inf.n_graf}. {nombre}")
            _imagen(inf, gd, 15)

    # ---- anexo: elementos adicionales (fuera del modelo del informe)
    if c["extras"]:
        sin_nan = lambda filas_: [[("—" if str(x) == "nan" else x) for x in f_] for f_ in filas_]    # noqa: E731
        inf.salto()
        inf.p("anexo", "Anexo 2")
        inf.p("anexo_sub", "Resultados de los elementos adicionales: " + lista(c["extras"]))
        inf.p("texto", "Los elementos adicionales a Cu, Ag, Mo, As y Zn se evalúan con los mismos criterios y parámetros que los demás; "
                       "sus resultados se presentan en las tablas siguientes.")
        inf.leyenda_tabla("Límite de detección (LD) y práctico (LPD) de los elementos adicionales")
        inf.tabla_generica(["Elemento", "Unidad", "LD", "LPD", "Máximo"],
                           [[e, dp.UNIDAD[e], f"{p['LD'][e]:g}", f"{p['LPD'][e]:g}", f"{p['MAX'][e]:g}"] for e in c["extras"]], pesos=[2, 1.5, 1.5, 1.5, 1.5])
        inf.vacio()
        inf.leyenda_tabla("Resultados de Precisión (elementos adicionales)")
        inf.tabla_generica(["Control", "Elemento", "N", "Fallas", "TE (%)", "Clase"],
                           sin_nan([[r.control, r.elem, r.N, r.fallas, f"{r.TE:.2f}", r.clase] for r in c["t3_extra"].itertuples()]), pesos=[3.2, 1.5, 1, 1.2, 1.3, 1.8])
        inf.vacio()
        inf.leyenda_tabla("Resultados de Exactitud (elementos adicionales)")
        inf.tabla_generica(["Elemento", "Estándar", "BV", "Media", "N", "MFC", "Sesgo (%)", "CV (%)", "Clase"],
                           sin_nan([[r.elem, r.std, f"{r.BV:g}", f"{r.media:.6g}", int(r.N), int(r.MFC), f"{r.sesgo:.2f}", f"{r.CV:.2f}", r.clase]
                                    for r in c["t4_extra"].itertuples()]), pesos=[1.3, 1.6, 1.2, 1.4, 0.8, 0.8, 1.3, 1.2, 1.7])
        inf.vacio()
        inf.leyenda_tabla("Resultados de Contaminación (elementos adicionales)")
        inf.tabla_generica(["Control", "Elemento", "N", "Fallos", "TE (%)", "Clase"],
                           sin_nan([[r.control, r.elem, r.N, r.fallos, f"{r.TE:.2f}", r.clase] for r in c["t5_extra"].itertuples()]), pesos=[3.2, 1.5, 1, 1.2, 1.3, 1.8])
        inf.vacio()
        if incluir_graficos:
            for (cat, titulo) in (("Duplicados", "Evaluación de la Precisión – {tipo} {e}"), ("Estándares", "Evaluación de la Exactitud – Estándar {tipo} {e}"),
                                  ("Blancos", "Evaluación de la Contaminación – {tipo} {e}")):
                for e in c["extras"]:
                    for g in (x for x in graficos.values() if x.categoria == cat and x.elemento == e):
                        inf.figura(g, titulo.format(tipo=dp.CORTO.get(g.tipo, ""), e=e), 15)

    resaltar_pendientes(inf.doc)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    inf.doc.save(ruta)
    return ruta


# ------------------------------------------------------------------ utilidades
def resaltar_pendientes(doc):
    """Todo texto entre corchetes [ ... ] (lo que debe completar o revisar el geologo QAQC)
    queda resaltado en amarillo, tambien dentro de las tablas."""
    import re

    from docx.text.run import Run
    patron = re.compile(r"(\[[^\]]*\])")
    for p in list(doc.element.body.iter(qn("w:p"))):
        for r in list(p.findall(qn("w:r"))):
            ts = r.findall(qn("w:t"))
            if len(ts) != 1 or not ts[0].text or "[" not in ts[0].text:
                continue
            partes = [x for x in patron.split(ts[0].text) if x]
            if len(partes) == 1 and not patron.fullmatch(partes[0]):
                continue
            ref = r
            for parte in partes:
                nuevo = copy.deepcopy(r)
                for t_ in nuevo.findall(qn("w:t")):
                    t_.text = parte
                    t_.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                ref.addnext(nuevo)
                ref = nuevo
                if patron.fullmatch(parte):
                    Run(nuevo, None).font.highlight_color = WD_COLOR_INDEX.YELLOW
            p.remove(r)


def _t_std(nombre):
    return {v: k for k, v in dp.NOMBRE_STD.items()}[nombre]


def fecha_corta(datos):
    f = str(datos.get("fecha", "")).strip()
    return f or datetime.now().strftime("%d/%m/%Y")


def fecha_corta_iso(texto):
    try:
        return datetime.strptime(str(texto), "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return str(texto)


def _fecha_dens(dd, p):
    """Fecha de cierre de la densidad: la ultima finalizacion del laboratorio de las muestras usadas (o la fecha de corte del flujo anterior)."""
    u = dd["usadas"]
    if "FIN_LAB" in u and u.FIN_LAB.notna().any():
        return pd.to_datetime(u.FIN_LAB.max()).strftime("%d/%m/%Y")
    return fecha_corta_iso(p["DENS"]["corte"])


def _seccion_labsec(inf, est, c, incluir_graficos, avance, hecho, total_fig):
    """Seccion 4.0: laboratorio primario vs secundario. Devuelve la frase de conclusion (o None si no hay datos)."""
    ls = getattr(est, "labsec", None)
    if ls is None:
        return None
    p, res = c["p"], c["res"]
    batches = {int(x) for x in res.m_original.BATCH.unique()}
    pares = dls.construir_pares(ls["batch"], ls["sec"], est.leyes, p, batches, est.batch) if ls["batch"] is not None and ls["sec"] is not None else {}
    if not pares:
        todos = dls.construir_pares(ls["batch"], ls["sec"], est.leyes, p, None, est.batch) if ls["batch"] is not None and ls["sec"] is not None else {}
        if not todos:
            return None
        lotes = sorted({int(x) for x in pd.to_numeric(est.batch[est.batch.COD_LAB.astype(str).isin(set(next(iter(todos.values())).COD_LAB.astype(str)))].BATCH)})
        inf.p("sec", "4.0 DETERMINACIÓN DEL NIVEL DE PRECISIÓN LABORATORIO PRIMARIO – LABORATORIO SECUNDARIO")
        inf.p("texto", "[Hay muestras re-ensayadas en el laboratorio secundario, pero ninguna pertenece a los batches de este informe. "
                       f"Están en los batches {', '.join(map(str, lotes))}: incluya esos batches al generar el informe para ver los gráficos de hipérbola y RMA.]")
        return ""
    r = dls.resumen(pares).set_index("Elemento")
    suj = dls.sondajes_est(est, batches)
    n_sec = int(suj["Muestras Assay Lab. Secundario"].sum()) if len(suj) else max(len(d) for d in pares.values())
    n_pri = int(suj["Muestras Assay Lab. Primario"].sum()) if len(suj) else n_sec
    nombre = p.get("LAB_SEC", {}).get("nombre", "laboratorio secundario")
    inf.p("sec", "4.0 DETERMINACIÓN DEL NIVEL DE PRECISIÓN LABORATORIO PRIMARIO – LABORATORIO SECUNDARIO")
    inf.p("texto", f"Con el fin de determinar el nivel de precisión entre el laboratorio primario y el laboratorio secundario ({nombre}), "
                   f"se enviaron {n_sec} muestras de las {n_pri} muestras ASSAY analizadas en el laboratorio primario "
                   f"({n_sec / max(n_pri, 1) * 100:.1f}%); se evaluaron {max(len(d) for d in pares.values())} pares con resultado en ambos laboratorios. Los pares se evaluaron con el método hiperbólico de duplicados de pulpa "
                   f"(error e = {p['DUP'][dp.T_DP][0]:g}%, F = {p['DUP'][dp.T_DP][1]:g}) y con la regresión de eje mayor reducido (RMA), "
                   "que permite estimar el sesgo relativo entre ambos laboratorios.")
    for a in ls["avisos"]:
        inf.p("texto", f"[Advertencia: {a}]")
    if len(suj):
        inf.leyenda_tabla("Muestras re-ensayadas en el laboratorio secundario por sondaje")
        filas_s = [[row["Sondaje"], int(row.iloc[1]), int(row.iloc[2]), "—" if pd.isna(row.iloc[3]) else f"{row.iloc[3]:.1f}%"] for _, row in suj.iterrows()]
        inf.tabla_generica(["Sondaje", "Muestras Assay Lab. Primario", "Muestras Assay Lab. Secundario", "% de reproducibilidad"], filas_s,
                           pesos=[2.2, 2, 2, 1.8])
    inf.leyenda_tabla("Precisión y sesgo entre el laboratorio primario y el secundario")
    filas_r = [[e, int(x["Pares"]), int(x["Error"]), f"{x['TE (%)']:.1f}", x["Clase TE"], f"{x['Sesgo RMA (%)']:+.2f}", x["Clase sesgo"],
                f"{x['Pendiente']:.3f}", f"{x['R²']:.3f}"] for e, x in r.iterrows()]
    inf.tabla_generica(["Elemento", "Pares", "Pares con error", "TE (%)", "Clase TE", "Sesgo RMA (%)", "Clase sesgo", "Pendiente", "R²"], filas_r,
                       pesos=[1.1, 1, 1.3, 1, 1.4, 1.4, 1.6, 1.2, 1])
    inf.p("texto", "La precisión se clasifica por la tasa de error (TE): Excelente ≤ 5%, Aceptable ≤ 10%, Marginal ≤ 20%, Pobre > 20%; el sesgo "
                   "RMA se clasifica como Aceptable ≤ 5%, Cuestionable ≤ 10% e Inaceptable > 10%.")
    for e in [x for x in dp.ELEM_BASE if x in pares]:
        inf.p("subsec", f"4.{[x for x in dp.ELEM_BASE if x in pares].index(e) + 1}  {e}")
        inf.p("texto", dls.texto_conclusion(e, r.loc[e], dp.UNIDAD[e]))
        if incluir_graficos:
            for tipo, f_, informe in dlp.TIPOS:
                if not informe:
                    continue
                g = dx.Grafico(dlp.CATEGORIA, f"LABSEC_{tipo}_{e}", (8, 7), functools.partial(f_, d=pares[e], e=e, p=p), tipo, e)
                inf.figura(g, f"{tipo}: laboratorio primario vs secundario – {e}", 10)
                hecho[0] += 1
    malos = [f"{e} ({x['Clase sesgo'].lower()}, sesgo {x['Sesgo RMA (%)']:+.1f}%)" for e, x in r.iterrows() if x["Clase sesgo"] != "Aceptable"]
    peor_te = ", ".join(f"{e} = {x['TE (%)']:.1f}%" for e, x in r.iterrows())
    return (f"La comparación entre el laboratorio primario y el secundario ({n_sec} muestras re-ensayadas) presenta tasas de error de {peor_te}. "
            + ("Los sesgos RMA son Aceptables para todos los elementos." if not malos else "Presentan sesgo fuera del rango Aceptable: " + "; ".join(malos) + "."))


def _imagen(inf, grafico, ancho_cm, dpi=170):
    fig = dx.figura(grafico)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    buf.seek(0)
    el = copy.deepcopy(inf.proto["fig"])
    for r in el.findall(qn("w:r")):
        el.remove(r)
    inf.add(el)
    Paragraph(el, inf.doc._body).add_run().add_picture(buf, width=Cm(ancho_cm))
