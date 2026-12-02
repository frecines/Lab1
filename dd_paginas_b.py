# -*- coding: utf-8 -*-
"""
Paginas 6 a 10 de la ventana de perforacion diamantina: Resultados, Graficos,
Densidad, Round Robin y Exportar. Se mezcla en VentanaDiamantina.

@author: frecines
"""
import os

import pandas as pd
from PyQt5 import QtWidgets

import dd_export as dx
import dd_params as dp
import dd_roundrobin as rrm
from qaqc_ui_comun import Lienzo, boton, etiqueta, llenar_tabla

NOMBRES_T = {"T1_Batches": "1. Batches", "T2_RatioInsercion": "2. Ratio de inserción",
             "T3_Precision": "3. Precisión", "T4_Exactitud": "4. Exactitud", "T5_Contaminacion": "5. Contaminación",
             "T6_LD_LPD": "6. LD y LPD"}
CATEGORIAS = ["Duplicados", "Blancos", "Estándares", "LPD"]
TIPOS_CATEGORIA = {"Duplicados": dp.TIPOS_DUP, "Blancos": dp.TIPOS_BLANCO, "Estándares": dp.TIPOS_STD, "LPD": []}
OPCIONES_RR = ["", "Consistente", "Inconsistente"]
OPCIONES_CERT = ["", "Certificado", "Provisional"]
ENCABEZADOS = {
    "T3_Precision": ["Control", "Elemento", "N", "Fallas", "TE (%)", "Clase"],
    "T4_Exactitud": ["Elemento", "Estándar", "BV", "Media", "N", "MFC", "Sesgo (%)", "CV (%)", "Clase"],
    "T5_Contaminacion": ["Control", "Elemento", "N", "Fallos", "TE (%)", "Clase"],
}


class PaginasSalida:
    # =============================================================== Resultados
    def _pagina_resultados(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Resultados", "titulo"))
        fila = QtWidgets.QHBoxLayout()
        self.cb_res_version = QtWidgets.QComboBox()
        self.cb_res_version.addItems(["Con cambios (bitácora aplicada)", "Original (sin cambios)"])
        self.cb_res_version.currentIndexChanged.connect(self._poblar_resultados)
        fila.addWidget(etiqueta("Versión:", ajuste=False))
        fila.addWidget(self.cb_res_version)
        fila.addSpacing(18)
        fila.addWidget(etiqueta("Control externo (dato manual):", ajuste=False))
        self.sp_res_ext = QtWidgets.QSpinBox()
        self.sp_res_ext.setRange(0, 999999)
        self.sp_res_ext.editingFinished.connect(self._cambia_control_externo)
        fila.addWidget(self.sp_res_ext)
        fila.addStretch()
        capa.addLayout(fila)
        self.lbl_res_nota = etiqueta("", "nota")
        capa.addWidget(self.lbl_res_nota)
        self.tabs_res = QtWidgets.QTabWidget()
        self.tablas_res = {}
        for clave, nombre in NOMBRES_T.items():
            t = QtWidgets.QTableWidget()
            self.tablas_res[clave] = t
            self.tabs_res.addTab(t, nombre)
        capa.addWidget(self.tabs_res, 1)
        return w

    def _cambia_control_externo(self):
        if self.sp_res_ext.value() != self.estado.p["control_externo"]:
            p = dict(self.estado.p, control_externo=self.sp_res_ext.value())
            self.estado.guardar_parametros(p)
            self.estado.recalcular()
            self._refrescar_todo()

    def _poblar_resultados(self, *_):
        res = self.estado.res
        if res is None:
            for t in self.tablas_res.values():
                t.clear()
                t.setRowCount(0)
            self.lbl_res_nota.setText("Cargue el batch y las leyes (página Entradas) para ver los resultados.")
            return
        con = self.cb_res_version.currentIndex() == 0
        self.sp_res_ext.blockSignals(True)
        self.sp_res_ext.setValue(self.estado.p["control_externo"])
        self.sp_res_ext.blockSignals(False)
        self.lbl_res_nota.setText(
            "Original = datos crudos tal como vienen del batch y del laboratorio. Con cambios = aplicando la "
            "bitácora. Precisión: 0-5 % Excelente, 5-10 % Aceptable, 10-20 % Marginal, > 20 % Pobre. Exactitud: "
            "sesgo 0-5 % Aceptable, 5-10 % Cuestionable, > 10 % Inaceptable (media, sesgo y CV sin los puntos "
            "fuera de ±3SD = MFC). Blancos: TE ≤ 5 % Aceptable.")
        tablas = res.tablas(con)
        for clave, t in self.tablas_res.items():
            df = tablas[clave].copy()
            if clave in ENCABEZADOS:
                df.columns = ENCABEZADOS[clave] + list(df.columns[len(ENCABEZADOS[clave]):])
            llenar_tabla(t, df, decimales=4 if clave in ("T4_Exactitud", "T6_LD_LPD") else 2)
        if con:
            self._columnas_manuales_t4(tablas["T4_Exactitud"])

    def _columnas_manuales_t4(self, t4):
        """Round Robin y estado de certificado: listas desplegables guardadas en el proyecto."""
        t = self.tablas_res["T4_Exactitud"]
        n = t.columnCount()
        t.setColumnCount(n + 2)
        t.setHorizontalHeaderItem(n, QtWidgets.QTableWidgetItem("Round Robin"))
        t.setHorizontalHeaderItem(n + 1, QtWidgets.QTableWidgetItem("Estado certificado"))
        for i, (std, e) in enumerate(zip(t4["std"], t4.elem)):
            clave = f"{std}|{e}"
            for k, (campo, opciones) in enumerate((("rr", OPCIONES_RR), ("certificado", OPCIONES_CERT))):
                cb = QtWidgets.QComboBox()
                cb.addItems(opciones)
                cb.setCurrentText(self.estado.manual.get(campo, {}).get(clave, ""))
                cb.currentTextChanged.connect(lambda v, c=campo, cl=clave: self._guardar_manual(c, cl, v))
                t.setCellWidget(i, n + k, cb)
        t.resizeColumnsToContents()

    def _guardar_manual(self, campo, clave, valor):
        self.estado.manual.setdefault(campo, {})[clave] = valor
        self.estado.guardar_manual()

    # ================================================================= Graficos
    def _pagina_graficos(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Gráficos", "titulo"))
        fila = QtWidgets.QHBoxLayout()
        self.cb_g_cat = QtWidgets.QComboBox()
        self.cb_g_cat.addItems(CATEGORIAS)
        self.cb_g_tipo, self.cb_g_elem = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        self.cb_g_elem.addItems(dp.ELEM)
        self.cb_g_ver = QtWidgets.QComboBox()
        self.cb_g_ver.addItems(["Con cambios", "Original"])
        self.cb_g_cat.currentIndexChanged.connect(self._g_cambia_categoria)
        for cb in (self.cb_g_tipo, self.cb_g_elem, self.cb_g_ver):
            cb.currentIndexChanged.connect(self._dibujar_grafico)
        for texto, cb in (("Gráfico", self.cb_g_cat), ("Control", self.cb_g_tipo),
                          ("Elemento", self.cb_g_elem), ("Versión", self.cb_g_ver)):
            fila.addWidget(etiqueta(texto, ajuste=False))
            fila.addWidget(cb)
        fila.addWidget(boton("◀", lambda: self._g_paso(-1)))
        fila.addWidget(boton("▶", lambda: self._g_paso(1)))
        fila.addStretch()
        fila.addWidget(boton("Guardar PNG…", self._g_guardar))
        capa.addLayout(fila)
        self.lienzo = Lienzo()
        capa.addWidget(self.lienzo, 1)
        self.lbl_g_nota = etiqueta("", "nota")
        capa.addWidget(self.lbl_g_nota)
        self._catalogos = {}
        self._g_cambia_categoria()
        return w

    def _g_cambia_categoria(self, *_):
        tipos = TIPOS_CATEGORIA[self.cb_g_cat.currentText()]
        self.cb_g_tipo.blockSignals(True)
        self.cb_g_tipo.clear()
        self.cb_g_tipo.addItems([dp.CORTO[t] for t in tipos])
        self.cb_g_tipo.setEnabled(bool(tipos))
        self.cb_g_tipo.blockSignals(False)
        self._dibujar_grafico()

    def _g_paso(self, d):
        cb = self.cb_g_elem
        cb.setCurrentIndex((cb.currentIndex() + d) % cb.count())

    def _catalogo(self, con):
        clave = (id(self.estado.res), con)
        if clave not in self._catalogos:
            self._catalogos = {k: v for k, v in self._catalogos.items() if k[0] == id(self.estado.res)}
            self._catalogos[clave] = dx.catalogo(self.estado.res, con)
        return self._catalogos[clave]

    def _grafico_actual(self):
        if self.estado.res is None:
            return None
        cat = self.cb_g_cat.currentText()
        tipos = TIPOS_CATEGORIA[cat]
        tipo = tipos[self.cb_g_tipo.currentIndex()] if tipos and self.cb_g_tipo.currentIndex() >= 0 else None
        elem = self.cb_g_elem.currentText()
        for g in self._catalogo(self.cb_g_ver.currentIndex() == 0):
            if g.categoria == cat and g.tipo == tipo and g.elemento == elem:
                return g
        return None

    def _dibujar_grafico(self, *_):
        g = self._grafico_actual()
        self.lienzo.mostrar(g)
        self.lbl_g_nota.setText("" if g else "Cargue el batch y las leyes para ver los gráficos.")
        if g and g.categoria == "LPD":
            self.lbl_g_nota.setText("Apoyo para el LPD: error relativo por par de pulpa contra su promedio, con el "
                                    "LD y el LPD configurados. El LPD del informe es un parámetro (ver Parámetros).")

    def _g_guardar(self):
        g = self._grafico_actual()
        if g is None:
            return
        carpeta = self.estado.proyecto.carpeta("Resultados", "Graficos")
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar gráfico", os.path.join(carpeta, g.nombre + ".png"),
                                                        "PNG (*.png)")
        if ruta:
            self.lienzo.guardar_png(ruta)
            self.estado.proyecto.registrar("Grafico guardado", os.path.basename(ruta))

    # ================================================================= Densidad
    def _pagina_densidad(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Densidad (SG)", "titulo"))
        self.lbl_dens_info = etiqueta("", "subtitulo")
        capa.addWidget(self.lbl_dens_info)
        fila = QtWidgets.QHBoxLayout()
        self.cb_dens_grupo, self.cb_dens_it = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        self.cb_dens_grupo.addItems(["Alteración", "Litología"])
        self.cb_dens_it.addItems(["Original", "1.ª iteración", "2.ª iteración (informe)"])
        self.cb_dens_it.setCurrentIndex(2)
        for cb in (self.cb_dens_grupo, self.cb_dens_it):
            cb.currentIndexChanged.connect(self._poblar_densidad)
        fila.addWidget(etiqueta("Agrupar por", ajuste=False))
        fila.addWidget(self.cb_dens_grupo)
        fila.addWidget(etiqueta("Depuración", ajuste=False))
        fila.addWidget(self.cb_dens_it)
        fila.addStretch()
        capa.addLayout(fila)
        self.lienzo_dens = Lienzo()
        self.lienzo_dens.setMinimumHeight(330)
        capa.addWidget(self.lienzo_dens, 3)
        self.tbl_dens = QtWidgets.QTableWidget()
        capa.addWidget(self.tbl_dens, 2)
        return w

    def _poblar_densidad(self, *_):
        est = self.estado
        if not est.densidad:
            self.lbl_dens_info.setText("Agregue el Excel de densidad (hoja DENS) en Entradas para ver este módulo.")
            self.lienzo_dens.mostrar(None)
            self.tbl_dens.clear()
            self.tbl_dens.setRowCount(0)
            return
        d = est.dens_para("alter" if self.cb_dens_grupo.currentIndex() == 0 else "lito",
                          self.cb_dens_it.currentIndex())
        dd = est.densidad
        self.lbl_dens_info.setText(
            f"{dd['archivo']}: {len(dd['usadas'])} muestras de «{est.p['DENS']['proyecto']}» con SpG, finalizadas "
            f"hasta {est.p['DENS']['corte']}; {len(dd['excluidas'])} posteriores al corte quedan fuera.")
        if d is None:
            self.lienzo_dens.mostrar(None)
            self.tbl_dens.clear()
            self.tbl_dens.setRowCount(0)
            return
        import functools
        import dd_plots
        g = dx.Grafico("Densidad", "SG", (11, 5.5), functools.partial(
            dd_plots.grafico_densidad, df=d["df"], grupo_col=d["grupo_col"], nombres=d["nombres"],
            iteracion=d["iteracion"]))
        self.lienzo_dens.mostrar(g)
        llenar_tabla(self.tbl_dens, d["resumen"], decimales=4, semaforo=False)

    # ============================================================== Round Robin
    def _pagina_rr(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Round Robin", "titulo"))
        capa.addWidget(etiqueta("Comparación interlaboratorio de los estándares. Mean y ±2SD/±3SD son los valores "
                                "de consenso del archivo (no se recalculan). Cu, Mo, As y Zn en %, Ag en g/t.",
                                "subtitulo"))
        fila = QtWidgets.QHBoxLayout()
        self.cb_rr_std, self.cb_rr_elem = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        self.cb_rr_elem.addItems(dp.ELEM)
        for cb in (self.cb_rr_std, self.cb_rr_elem):
            cb.currentIndexChanged.connect(self._dibujar_rr)
        fila.addWidget(etiqueta("Estándar", ajuste=False))
        fila.addWidget(self.cb_rr_std)
        fila.addWidget(etiqueta("Elemento", ajuste=False))
        fila.addWidget(self.cb_rr_elem)
        fila.addStretch()
        fila.addWidget(boton("Aplicar sugerencias a la tabla de exactitud", self._rr_aplicar))
        capa.addLayout(fila)
        self.lienzo_rr = Lienzo()
        self.lienzo_rr.setMinimumHeight(300)
        capa.addWidget(self.lienzo_rr, 3)
        self.tabs_rr = QtWidgets.QTabWidget()
        self.tbl_rr_sug, self.tbl_rr_lab = QtWidgets.QTableWidget(), QtWidgets.QTableWidget()
        self.tabs_rr.addTab(self.tbl_rr_sug, "Sugerencia Consistente / Inconsistente")
        self.tabs_rr.addTab(self.tbl_rr_lab, "Resumen por laboratorio")
        capa.addWidget(self.tabs_rr, 2)
        return w

    def _poblar_rr(self):
        rr = self.estado.rr
        self.cb_rr_std.blockSignals(True)
        self.cb_rr_std.clear()
        if rr is not None:
            self.cb_rr_std.addItems(list(rr.ESTANDAR.unique()))
        self.cb_rr_std.blockSignals(False)
        if rr is None:
            self.lienzo_rr.mostrar(None)
            for t in (self.tbl_rr_sug, self.tbl_rr_lab):
                t.clear()
                t.setRowCount(0)
            return
        resumen = rrm.resumen_por_lab(rr)
        lab = resumen.rename(columns={"Lab Code": "Lab", "fuera_2SD": "Fuera ±2SD", "fuera_3SD": "Fuera ±3SD"})
        llenar_tabla(self.tbl_rr_lab, lab[["ESTANDAR", "Elemento", "Lab", "n", "media", "sd", "ref", "Fuera ±2SD",
                                           "Fuera ±3SD"]], 4, semaforo=False)
        if self.estado.res is not None:
            sug = rrm.sugerir_consistencia(resumen, self.estado.res.tablas(True)["T4_Exactitud"])
            llenar_tabla(self.tbl_rr_sug, sug, decimales=4)
        self._dibujar_rr()

    def _dibujar_rr(self, *_):
        rr = self.estado.rr
        if rr is None or not self.cb_rr_std.currentText():
            return
        import functools
        import dd_plots
        e = self.cb_rr_elem.currentText()
        g = dx.Grafico("Round Robin", "RR", (9, 5), functools.partial(
            dd_plots.grafico_round_robin, d=rr, estandar=self.cb_rr_std.currentText(), e=e,
            divisor=rrm.DIVISOR[e], unidad="%" if rrm.DIVISOR[e] > 1 else "g/t"))
        self.lienzo_rr.mostrar(g)

    def _rr_aplicar(self):
        if self.estado.rr is None or self.estado.res is None:
            return
        sug = rrm.sugerir_consistencia(rrm.resumen_por_lab(self.estado.rr), self.estado.res.tablas(True)["T4_Exactitud"])
        for r in sug.itertuples(index=False):
            self.estado.manual.setdefault("rr", {})[f"{r[0]}|{r[1]}"] = r.Sugerencia
        self.estado.guardar_manual()
        self.estado.proyecto.registrar("Round Robin", "sugerencias aplicadas a la tabla de exactitud")
        self._poblar_resultados()
        self.mensaje("Sugerencias aplicadas en Resultados → 4. Exactitud (puede cambiarlas allí).")

    # ================================================================= Exportar
    def _pagina_exportar(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Exportar", "titulo"))
        self.lbl_exp_dest = etiqueta("", "subtitulo")
        capa.addWidget(self.lbl_exp_dest)
        g = QtWidgets.QGroupBox("Qué exportar")
        v = QtWidgets.QVBoxLayout(g)
        self.chk_exp_excel = QtWidgets.QCheckBox("Libro de Excel con todas las tablas (T1–T7, sin ajustes, ajustes, "
                                                 "parámetros, Round Robin, datos)")
        self.chk_exp_excel.setChecked(True)
        self.chk_exp_png = {}
        v.addWidget(self.chk_exp_excel)
        for cat in ("Duplicados", "Blancos", "Estándares", "LPD", "Round Robin", "Densidad"):
            chk = QtWidgets.QCheckBox(f"Gráficos PNG: {cat}")
            chk.setChecked(cat in ("Duplicados", "Blancos", "Estándares"))
            self.chk_exp_png[cat] = chk
            v.addWidget(chk)
        self.cb_exp_ver = QtWidgets.QComboBox()
        self.cb_exp_ver.addItems(["Con cambios", "Original (sin cambios)", "Ambas versiones"])
        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(etiqueta("Versión de los gráficos", ajuste=False))
        fila.addWidget(self.cb_exp_ver)
        fila.addStretch()
        v.addLayout(fila)
        capa.addWidget(g)
        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(boton("Exportar", self._exportar, primario=True))
        fila.addWidget(boton("Abrir carpeta de resultados", lambda: self._abrir_ruta(self.estado.proyecto.resultados)))
        fila.addStretch()
        capa.addLayout(fila)
        self.barra_exp = QtWidgets.QProgressBar()
        self.barra_exp.setVisible(False)
        capa.addWidget(self.barra_exp)
        self.lista_exp = QtWidgets.QListWidget()
        capa.addWidget(self.lista_exp, 1)
        return w

    def _exportar(self):
        est = self.estado
        if est.res is None:
            QtWidgets.QMessageBox.information(self, "Exportar", "Cargue el batch y las leyes primero.")
            return
        resultados = est.proyecto.resultados
        versiones = [(True, "ConCambios"), (False, "Original")]
        versiones = versiones[:1] if self.cb_exp_ver.currentIndex() == 0 else versiones[1:] \
            if self.cb_exp_ver.currentIndex() == 1 else versiones
        categorias = [c for c, chk in self.chk_exp_png.items() if chk.isChecked()]
        excel = self.chk_exp_excel.isChecked()
        res, rr = est.res, est.rr
        densidades = [est.dens_para("alter", 2)] if "Densidad" in categorias else []
        manual = dict(est.manual)
        sello = pd.Timestamp.now().strftime("%Y%m%d_%H%M")
        dens_excel = est.dens_para("alter", 2)

        def trabajo(avance):
            hecho = []
            if excel:
                avance(0, 1, "Excel…")
                hojas = dx.hojas_excel(res, dens_excel, rr, manual)
                ruta = os.path.join(resultados, f"Resultados_QAQC_{sello}.xlsx")
                hecho.append(dx.exportar_excel(hojas, ruta))
            for con, sufijo in versiones:
                graficos = [g for g in dx.catalogo(res, con, rr, densidades[0] if densidades else None)
                            if g.categoria in categorias]
                carpeta = os.path.join(resultados, "Graficos", sufijo)
                hecho += dx.exportar_pngs(graficos, carpeta, 200, avance)
            return hecho

        self.barra_exp.setVisible(True)
        self.barra_exp.setRange(0, 0)
        self.lista_exp.clear()
        self.en_segundo_plano("Exportando…", trabajo, self._exportado, "Error al exportar", con_avance=self._avance_exp)

    def _avance_exp(self, i, n, texto):
        self.barra_exp.setRange(0, max(n, 1))
        self.barra_exp.setValue(i)
        self.barra_exp.setFormat(f"{i}/{n}  {texto}")

    def _exportado(self, archivos):
        self.barra_exp.setVisible(False)
        self.lista_exp.addItems([os.path.relpath(a, self.estado.proyecto.ruta) for a in archivos])
        self.estado.proyecto.registrar("Exportacion", f"{len(archivos)} archivos en Resultados")
        self.mensaje(f"Exportado: {len(archivos)} archivos en {self.estado.proyecto.resultados}")
        self._refrescar_proyecto()

