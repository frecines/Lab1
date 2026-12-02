# -*- coding: utf-8 -*-
"""
Paginas 1 a 5 de la ventana de perforacion diamantina: Proyecto, Entradas,
Parametros, Datos y Ajustes (bitacora). Se mezcla en VentanaDiamantina.

@author: frecines
"""
import os

import pandas as pd
from PyQt5 import QtWidgets
from PyQt5.QtCore import QDate, QUrl, Qt
from PyQt5.QtGui import QDesktopServices

import dd_calc as dc
import dd_params as dp
from qaqc_ui_comun import boton, etiqueta, llenar_tabla

FILTRO_EXCEL = "Archivos Excel (*.xlsx *.xlsm *.xls)"
FILTRO_CSV = "Archivos CSV (*.csv *.CSV)"
ENTRADAS = {   # tipo -> (titulo, ayuda, filtro de archivos, varios)
    "Batch": ("Batch de muestreo", "Excel con la hoja del batch (BATCH, HOLE_NUMBER, QC, MUESTRA LAB2...). "
              "Si hay varios se usa el más reciente.", FILTRO_EXCEL, False),
    "Leyes": ("Leyes del laboratorio", "CSV de cada entrega (PELIM...). Los .a/.b/.c continúan el mismo "
              "batch; los .r (reanálisis), CMACSV y Subjob se guardan pero no se usan.", FILTRO_CSV, True),
    "Densidad": ("Densidad y leyendas", "Excel maestro de densidad (hoja DENS) y leyendas de alteración "
                 "y litología. Se reconocen por el nombre de sus hojas.", FILTRO_EXCEL, True),
    "RoundRobin": ("Round Robin", "ALL_DATA_ROUND_ROBIN.xlsx (consenso por estándar y elemento).",
                   FILTRO_EXCEL, False),
}
ETIQUETA_COLUMNA = {"BATCH": "N° de batch", "HOLE": "Sondaje", "FROM": "Desde (m)", "TO": "Hasta (m)",
                    "COD_MINA": "Código de mina", "QC": "Tipo de muestra (QC)", "COD_LAB": "Código de laboratorio"}


def _num(texto, nombre):
    try:
        return float(str(texto).strip().replace(",", "."))
    except ValueError:
        raise dp.ErrorParametros(f"'{texto}' no es un número válido en {nombre}.") from None


def _scroll(contenido):
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QtWidgets.QFrame.NoFrame)
    area.setWidget(contenido)
    return area


class PaginasEntrada:
    # ================================================================ Proyecto
    def _pagina_proyecto(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Proyecto", "titulo"))
        self.lbl_proyecto = etiqueta("", "subtitulo")
        self.lbl_proyecto.setTextInteractionFlags(Qt.TextSelectableByMouse)
        capa.addWidget(self.lbl_proyecto)
        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(boton("Abrir carpeta del proyecto", lambda: self._abrir_ruta(self.estado.proyecto.ruta)))
        fila.addWidget(boton("Recalcular todo", self.recargar, primario=True))
        fila.addStretch()
        capa.addLayout(fila)
        grupo = QtWidgets.QGroupBox("Entradas del proyecto")
        g = QtWidgets.QVBoxLayout(grupo)
        self.tbl_resumen_entradas = QtWidgets.QTableWidget()
        self.tbl_resumen_entradas.setMaximumHeight(165)
        g.addWidget(self.tbl_resumen_entradas)
        capa.addWidget(grupo)
        grupo = QtWidgets.QGroupBox("Avisos")
        g = QtWidgets.QVBoxLayout(grupo)
        self.txt_avisos = QtWidgets.QPlainTextEdit()
        self.txt_avisos.setReadOnly(True)
        self.txt_avisos.setMaximumHeight(110)
        g.addWidget(self.txt_avisos)
        capa.addWidget(grupo)
        grupo = QtWidgets.QGroupBox("Registro de actividad (auditoría)")
        g = QtWidgets.QVBoxLayout(grupo)
        self.txt_actividad = QtWidgets.QPlainTextEdit()
        self.txt_actividad.setReadOnly(True)
        g.addWidget(self.txt_actividad)
        capa.addWidget(grupo, 1)
        return w

    def _refrescar_proyecto(self):
        pr = self.estado.proyecto
        self.lbl_proyecto.setText(f"{pr.nombre}  ·  {pr.meta.get('creado', '')}  ·  {pr.ruta}")
        filas = self.estado.resumen_entradas()
        df = pd.DataFrame([(d, n, "✓ Cargado" if n else ("Falta (obligatorio)" if not ok else "Opcional"))
                           for _, d, n, ok in filas], columns=["Entrada", "Archivos", "Estado"])
        llenar_tabla(self.tbl_resumen_entradas, df, semaforo=False)
        self.tbl_resumen_entradas.horizontalHeader().setStretchLastSection(True)
        self.txt_avisos.setPlainText("\n".join("• " + a.strip(" ") for a in self.estado.avisos)
                                     or "Sin avisos.")
        self.txt_actividad.setPlainText("\n".join(pr.leer_actividad(150)))
        self.txt_actividad.verticalScrollBar().setValue(self.txt_actividad.verticalScrollBar().maximum())

    # ================================================================ Entradas
    def _pagina_entradas(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Entradas", "titulo"))
        capa.addWidget(etiqueta("Los archivos se copian a la carpeta del proyecto (Entradas/…); el original "
                                "no se modifica. Al agregar archivos se recalcula todo.", "subtitulo"))
        self.listas_entradas = {}
        for tipo, (titulo, ayuda, filtro, varios) in ENTRADAS.items():
            grupo = QtWidgets.QGroupBox(titulo)
            g = QtWidgets.QVBoxLayout(grupo)
            g.addWidget(etiqueta(ayuda, "nota"))
            lista = QtWidgets.QListWidget()
            lista.setMaximumHeight(80 if tipo != "Leyes" else 110)
            self.listas_entradas[tipo] = lista
            g.addWidget(lista)
            fila = QtWidgets.QHBoxLayout()
            fila.addWidget(boton("Agregar archivos…" if varios else "Agregar archivo…",
                                 lambda t=tipo: self._agregar_archivos(t)))
            if tipo == "Leyes":
                fila.addWidget(boton("Agregar carpeta…", self._agregar_carpeta_leyes))
            fila.addWidget(boton("Quitar seleccionado", lambda t=tipo: self._quitar_archivo(t)))
            fila.addWidget(boton("Abrir carpeta", lambda t=tipo: self._abrir_ruta(self.estado.proyecto.entradas(t))))
            fila.addStretch()
            g.addLayout(fila)
            capa.addWidget(grupo)
        grupo = QtWidgets.QGroupBox("Resumen de archivos de leyes")
        g = QtWidgets.QVBoxLayout(grupo)
        self.tbl_leyes = QtWidgets.QTableWidget()
        self.tbl_leyes.setMinimumHeight(200)
        g.addWidget(self.tbl_leyes)
        capa.addWidget(grupo, 1)
        return _scroll(w)

    def _refrescar_entradas(self):
        pr = self.estado.proyecto
        for tipo, lista in self.listas_entradas.items():
            lista.clear()
            lista.addItems([os.path.basename(f) for f in pr.archivos(tipo)])
        df = self.estado.archivos_leyes
        if df is not None and len(df):
            llenar_tabla(self.tbl_leyes, df, semaforo=False)
        else:
            self.tbl_leyes.clear()
            self.tbl_leyes.setRowCount(0)

    def _agregar_archivos(self, tipo):
        titulo, _, filtro, varios = ENTRADAS[tipo]
        if varios:
            rutas, _ = QtWidgets.QFileDialog.getOpenFileNames(self, f"Agregar: {titulo}", "", filtro)
        else:
            ruta, _ = QtWidgets.QFileDialog.getOpenFileName(self, f"Agregar: {titulo}", "", filtro)
            rutas = [ruta] if ruta else []
        self._importar(tipo, rutas)

    def _agregar_carpeta_leyes(self):
        carpeta = QtWidgets.QFileDialog.getExistingDirectory(self, "Carpeta con los CSV de leyes")
        if carpeta:
            rutas = [os.path.join(carpeta, n) for n in sorted(os.listdir(carpeta)) if n.lower().endswith(".csv")]
            self._importar("Leyes", rutas)

    def _importar(self, tipo, rutas):
        if not rutas:
            return
        cuenta, errores = self.estado.proyecto.importar_varios(tipo, rutas)
        resumen = ", ".join(f"{n} {a}" for a, n in cuenta.items()) or "nada nuevo"
        self.mensaje(f"{ENTRADAS[tipo][0]}: {resumen}.")
        if errores:
            QtWidgets.QMessageBox.warning(self, "Algunos archivos no se copiaron", "\n".join(errores[:12]))
        if cuenta.get("copiado") or cuenta.get("reemplazado"):
            self.recargar()
        else:
            self._refrescar_entradas()

    def _quitar_archivo(self, tipo):
        item = self.listas_entradas[tipo].currentItem()
        if not item:
            return
        if QtWidgets.QMessageBox.question(
                self, "Quitar archivo", f"¿Quitar {item.text()} del proyecto?\n(Se mueve a la subcarpeta "
                "_quitados; no se borra.)") == QtWidgets.QMessageBox.Yes:
            self.estado.proyecto.quitar(tipo, item.text())
            self.recargar()

    # =============================================================== Parametros
    def _pagina_parametros(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Parámetros", "titulo"))
        capa.addWidget(etiqueta(
            "Valores iniciales del informe de setiembre 2026. Se guardan en el proyecto "
            "(Parametros/parametros.json) y cada cambio queda en el registro de actividad. "
            "Nota: el LPD de Cu y Mo del informe (0.003 y 0.001) difiere del guardado en Qorec "
            "(0.03 y 0.0025); confirme cuál corresponde.", "subtitulo"))
        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(boton("Guardar y recalcular", self._guardar_parametros, primario=True))
        fila.addWidget(boton("Restablecer valores del informe", self._restablecer_parametros))
        fila.addWidget(boton("Importar parametros.json…", self._importar_parametros))
        fila.addStretch()
        capa.addLayout(fila)
        self.lbl_param_error = etiqueta("", "error")
        capa.addWidget(self.lbl_param_error)

        def tabla(filas, columnas, ancho=105):
            t = QtWidgets.QTableWidget(len(filas), len(columnas))
            t.setVerticalHeaderLabels(filas)
            t.setHorizontalHeaderLabels(columnas)
            t.setMaximumHeight(34 + 30 * len(filas))
            t.horizontalHeader().setDefaultSectionSize(ancho)
            return t

        fila = QtWidgets.QHBoxLayout()
        g1 = QtWidgets.QGroupBox("Límites de detección (%, Ag en g/t)")
        v = QtWidgets.QVBoxLayout(g1)
        self.tp_lim = tabla(dp.ELEM, ["LD", "Máximo", "LPD"])
        v.addWidget(self.tp_lim)
        fila.addWidget(g1)
        g2 = QtWidgets.QGroupBox("Duplicados (método hiperbólico)")
        v = QtWidgets.QVBoxLayout(g2)
        self.tp_dup = tabla([dp.CORTO[t] for t in dp.TIPOS_DUP], ["Error e (%)", "Factor F"])
        v.addWidget(self.tp_dup)
        v.addWidget(etiqueta("m = (2+e)/(2−e);  b = LPD × F;  f(x) = √(m²x² + b²)", "nota"))
        fila.addWidget(g2)
        capa.addLayout(fila)

        fila = QtWidgets.QHBoxLayout()
        g3 = QtWidgets.QGroupBox("Estándares: mejor valor (BV)")
        v = QtWidgets.QVBoxLayout(g3)
        self.tp_bv = tabla([f"{dp.CORTO[t]} ({dp.NOMBRE_STD[t]})" for t in dp.TIPOS_STD], dp.ELEM, 85)
        v.addWidget(self.tp_bv)
        fila.addWidget(g3, 2)
        g4 = QtWidgets.QGroupBox("Blancos y valores fuera de rango")
        form = QtWidgets.QFormLayout(g4)
        self.sp_fc = {}
        for t in dp.TIPOS_BLANCO:
            sp = QtWidgets.QDoubleSpinBox()
            sp.setRange(0.1, 1000)
            sp.setDecimals(2)
            self.sp_fc[t] = sp
            form.addRow(f"Factor {dp.CORTO[t]} (× LPD)", sp)
        self.sp_fmin = QtWidgets.QDoubleSpinBox()
        self.sp_fmin.setRange(0.01, 1)
        self.sp_fmin.setDecimals(2)
        form.addRow("'<x' → factor × LD", self.sp_fmin)
        self.sp_fmax = QtWidgets.QDoubleSpinBox()
        self.sp_fmax.setRange(1, 10)
        self.sp_fmax.setDecimals(2)
        form.addRow("'>x' → factor × máximo", self.sp_fmax)
        fila.addWidget(g4, 1)
        capa.addLayout(fila)

        g5 = QtWidgets.QGroupBox("Alcance del informe y datos manuales")
        form = QtWidgets.QFormLayout(g5)
        self.sp_bdesde, self.sp_bhasta, self.sp_ext = (QtWidgets.QSpinBox() for _ in range(3))
        for sp in (self.sp_bdesde, self.sp_bhasta):
            sp.setRange(0, 99999)
        self.sp_ext.setRange(0, 999999)
        self.le_dens = QtWidgets.QLineEdit()
        self.de_corte = QtWidgets.QDateEdit()
        self.de_corte.setCalendarPopup(True)
        self.de_corte.setDisplayFormat("dd/MM/yyyy")
        self.le_metodo, self.le_sobre = QtWidgets.QLineEdit(), QtWidgets.QLineEdit()
        form.addRow("Batch desde", self.sp_bdesde)
        form.addRow("Batch hasta", self.sp_bhasta)
        form.addRow("Control externo (dato manual)", self.sp_ext)
        form.addRow("Proyecto de densidad (PROJECT)", self.le_dens)
        form.addRow("Densidad: labjobs finalizados hasta", self.de_corte)
        form.addRow("Método de análisis (CSV)", self.le_metodo)
        form.addRow("Método de sobrelímite (CSV)", self.le_sobre)
        capa.addWidget(g5)

        g6 = QtWidgets.QGroupBox("Avanzado: mapeo del batch (cada mina usa nombres distintos)")
        h = QtWidgets.QHBoxLayout(g6)
        self.tp_cols = tabla([ETIQUETA_COLUMNA[k] for k in ETIQUETA_COLUMNA], ["Columna en el archivo"], 190)
        self.tp_cols.setMaximumHeight(16777215)
        self.tp_tipos = tabla([dp.CORTO.get(t, "Muestra de roca (ASSAY)") for t in dp.PREDETERMINADOS["TIPOS"]],
                              ["Texto exacto en la columna QC"], 190)
        self.tp_tipos.setMaximumHeight(16777215)
        h.addWidget(self.tp_cols)
        h.addWidget(self.tp_tipos)
        capa.addWidget(g6)
        capa.addStretch()
        self._llenar_formulario(dp.normalizar({}))
        return _scroll(w)

    def _llenar_formulario(self, p):
        def poner(tabla, fila, col, valor):
            item = QtWidgets.QTableWidgetItem("" if valor is None else repr(float(valor)) if isinstance(
                valor, (int, float)) else str(valor))
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            tabla.setItem(fila, col, item)
        for i, e in enumerate(dp.ELEM):
            for j, k in enumerate(("LD", "MAX", "LPD")):
                poner(self.tp_lim, i, j, p[k][e])
        for i, t in enumerate(dp.TIPOS_DUP):
            poner(self.tp_dup, i, 0, p["DUP"][t][0])
            poner(self.tp_dup, i, 1, p["DUP"][t][1])
        for i, t in enumerate(dp.TIPOS_STD):
            for j, e in enumerate(dp.ELEM):
                poner(self.tp_bv, i, j, p["BV"][t][e])
        for t, sp in self.sp_fc.items():
            sp.setValue(float(p["FC_BLANCO"][t]))
        self.sp_fmin.setValue(float(p["FACTOR_MIN"]))
        self.sp_fmax.setValue(float(p["FACTOR_MAX"]))
        self.sp_bdesde.setValue(p["batch_desde"])
        self.sp_bhasta.setValue(p["batch_hasta"])
        self.sp_ext.setValue(p["control_externo"])
        self.le_dens.setText(p["DENS"]["proyecto"])
        self.de_corte.setDate(QDate.fromString(p["DENS"]["corte"], "yyyy-MM-dd"))
        self.le_metodo.setText(p["METODO"])
        self.le_sobre.setText(p["METODO_SOBRELIMITE"])
        for i, k in enumerate(ETIQUETA_COLUMNA):
            poner(self.tp_cols, i, 0, p["COLUMNAS_BATCH"][k])
            self.tp_cols.item(i, 0).setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for i, t in enumerate(dp.PREDETERMINADOS["TIPOS"]):
            poner(self.tp_tipos, i, 0, p["TIPOS"][t])
            self.tp_tipos.item(i, 0).setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)

    def _leer_formulario(self):
        def cel(tabla, i, j, nombre):
            item = tabla.item(i, j)
            return _num(item.text() if item else "", nombre)
        p = {"LD": {}, "MAX": {}, "LPD": {}, "BV": {}, "DUP": {}, "FC_BLANCO": {}}
        for i, e in enumerate(dp.ELEM):
            for j, k in enumerate(("LD", "MAX", "LPD")):
                p[k][e] = cel(self.tp_lim, i, j, f"{k} de {e}")
        for i, t in enumerate(dp.TIPOS_DUP):
            p["DUP"][t] = [cel(self.tp_dup, i, 0, f"error de {dp.CORTO[t]}"),
                           cel(self.tp_dup, i, 1, f"factor F de {dp.CORTO[t]}")]
        for i, t in enumerate(dp.TIPOS_STD):
            p["BV"][t] = {e: cel(self.tp_bv, i, j, f"BV {dp.CORTO[t]} {e}") for j, e in enumerate(dp.ELEM)}
        p["FC_BLANCO"] = {t: sp.value() for t, sp in self.sp_fc.items()}
        p.update(FACTOR_MIN=self.sp_fmin.value(), FACTOR_MAX=self.sp_fmax.value(),
                 batch_desde=self.sp_bdesde.value(), batch_hasta=self.sp_bhasta.value(),
                 control_externo=self.sp_ext.value(), METODO=self.le_metodo.text().strip(),
                 METODO_SOBRELIMITE=self.le_sobre.text().strip(),
                 DENS={"proyecto": self.le_dens.text().strip(),
                       "corte": self.de_corte.date().toString("yyyy-MM-dd")})
        p["COLUMNAS_BATCH"] = {k: (self.tp_cols.item(i, 0).text().strip() if self.tp_cols.item(i, 0) else "")
                               for i, k in enumerate(ETIQUETA_COLUMNA)}
        p["TIPOS"] = {t: (self.tp_tipos.item(i, 0).text().strip() if self.tp_tipos.item(i, 0) else "")
                      for i, t in enumerate(dp.PREDETERMINADOS["TIPOS"])}
        return p

    def _guardar_parametros(self):
        try:
            nuevo = dp.validar(dp.normalizar(self._leer_formulario()))
        except dp.ErrorParametros as e:
            self.lbl_param_error.setText(f"⚠ {e}")
            return
        self.lbl_param_error.setText("")
        cambios = dp.diferencias(self.estado.p, nuevo)
        if not cambios:
            self.mensaje("No hay cambios en los parámetros.")
            return
        texto = "\n".join(f"{k}: {a} → {b}" for k, a, b in cambios[:20])
        if len(cambios) > 20:
            texto += f"\n… y {len(cambios) - 20} más"
        if QtWidgets.QMessageBox.question(self, "Guardar parámetros", f"Se guardarán {len(cambios)} cambios:\n\n"
                                          f"{texto}\n\nSe recalculará todo. ¿Continuar?") != QtWidgets.QMessageBox.Yes:
            return
        self.estado.guardar_parametros(nuevo)
        self.recargar()

    def _restablecer_parametros(self):
        self._llenar_formulario(dp.normalizar({}))
        self.lbl_param_error.setText("Valores del informe cargados en el formulario; presione Guardar para aplicarlos.")

    def _importar_parametros(self):
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(self, "parametros.json", "", "JSON (*.json)")
        if ruta:
            try:
                self._llenar_formulario(dp.leer(ruta))
                self.lbl_param_error.setText("Parámetros cargados en el formulario; presione Guardar para aplicarlos.")
            except (OSError, ValueError) as e:
                QtWidgets.QMessageBox.critical(self, "No se pudo leer", str(e))

    def _refrescar_parametros(self):
        self._llenar_formulario(self.estado.p)

    # ==================================================================== Datos
    def _pagina_datos(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Datos", "titulo"))
        capa.addWidget(etiqueta("Tabla maestra con cambios aplicados (una fila por muestra). Clic derecho sobre "
                                "una fila para omitirla, cambiar su control o intercambiar códigos: se registra "
                                "en la bitácora con su justificación; el dato crudo no se toca.", "subtitulo"))
        fila = QtWidgets.QHBoxLayout()
        self.cb_d_batch, self.cb_d_tipo = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        self.le_d_buscar = QtWidgets.QLineEdit()
        self.le_d_buscar.setPlaceholderText("Código de laboratorio o sondaje…")
        self.chk_d_ajustes = QtWidgets.QCheckBox("Solo muestras con ajuste")
        for c in (self.cb_d_batch, self.cb_d_tipo):
            c.currentIndexChanged.connect(self._poblar_datos)
        self.le_d_buscar.textChanged.connect(self._poblar_datos)
        self.chk_d_ajustes.stateChanged.connect(self._poblar_datos)
        for texto, wd in (("Batch", self.cb_d_batch), ("Tipo", self.cb_d_tipo)):
            fila.addWidget(etiqueta(texto, ajuste=False))
            fila.addWidget(wd)
        fila.addWidget(self.le_d_buscar, 1)
        fila.addWidget(self.chk_d_ajustes)
        capa.addLayout(fila)
        self.lbl_d_conteo = etiqueta("", "nota")
        capa.addWidget(self.lbl_d_conteo)
        self.tbl_datos = QtWidgets.QTableWidget()
        self.tbl_datos.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tbl_datos.customContextMenuRequested.connect(self._menu_datos)
        self.tbl_datos.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        capa.addWidget(self.tbl_datos, 1)
        return w

    def _refrescar_datos(self):
        res = self.estado.res
        for cb, valores, todos in ((self.cb_d_batch, [] if res is None else sorted(res.m_ajustada.BATCH.unique()), "Todos"),
                                   (self.cb_d_tipo, [] if res is None else sorted(res.m_ajustada.TIPO.unique()), "Todos")):
            cb.blockSignals(True)
            actual = cb.currentText()
            cb.clear()
            cb.addItems([todos] + [str(v) for v in valores])
            if actual in [cb.itemText(i) for i in range(cb.count())]:
                cb.setCurrentText(actual)
            cb.blockSignals(False)
        self._poblar_datos()

    def _poblar_datos(self, *_):
        res = self.estado.res
        if res is None:
            self.tbl_datos.clear()
            self.tbl_datos.setRowCount(0)
            self.lbl_d_conteo.setText("Cargue el batch y las leyes para ver los datos.")
            return
        m = res.m_ajustada
        if self.cb_d_batch.currentIndex() > 0:
            m = m[m.BATCH == int(self.cb_d_batch.currentText())]
        if self.cb_d_tipo.currentIndex() > 0:
            m = m[m.TIPO == self.cb_d_tipo.currentText()]
        texto = self.le_d_buscar.text().strip().lower()
        if texto:
            m = m[m.COD_LAB.str.contains(texto, regex=False) | m.HOLE_NUMBER.astype(str).str.lower().str.contains(texto, regex=False)]
        if self.chk_d_ajustes.isChecked():
            m = m[(m.ACCION != "") | (m.TIPO != m.COD_LAB.map(res.m_original.set_index("COD_LAB").TIPO))]
        cols = ["BATCH", "HOLE_NUMBER", "DEPTH_FROM", "DEPTH_TO", "COD_LAB", "TIPO", "PARENT", "ACCION",
                "LAB_JOB"] + dp.ELEM
        tope = 3000
        llenar_tabla(self.tbl_datos, m[cols], decimales=4, semaforo=False, max_filas=tope)
        self.lbl_d_conteo.setText(f"Mostrando {min(len(m), tope)} de {len(m)} muestras"
                                  + (" (use los filtros para acotar)" if len(m) > tope else "") + ".")
        for i in range(min(len(m), tope)):
            if m.ACCION.iloc[i] == "Omitir":
                for j in range(self.tbl_datos.columnCount()):
                    self.tbl_datos.item(i, j).setForeground(Qt.gray)

    def _menu_datos(self, pos):
        fila = self.tbl_datos.rowAt(pos.y())
        if fila < 0 or self.estado.res is None:
            return
        cod = self.tbl_datos.item(fila, 4).text()
        tipo = self.tbl_datos.item(fila, 5).text()
        menu = QtWidgets.QMenu(self)
        menu.addAction(f"Omitir {cod}", lambda: self._ajuste_rapido(cod, "Omitir"))
        menu.addAction("Cambiar control…", lambda: self._ajuste_rapido(cod, "Cambiar Control", tipo))
        menu.addAction("Intercambiar con otro código…", lambda: self._ajuste_rapido(cod, "Intercambiar"))
        menu.addSeparator()
        menu.addAction("Quitar los ajustes de esta muestra", lambda: self._quitar_ajustes(cod))
        menu.exec_(self.tbl_datos.viewport().mapToGlobal(pos))

    def _ajuste_rapido(self, cod, accion, tipo_actual=""):
        nuevo, parent = "", ""
        if accion == "Cambiar Control":
            tipos = list(self.estado.p["TIPOS"])
            tipo, ok = QtWidgets.QInputDialog.getItem(self, "Cambiar control", f"Nuevo control de {cod}:", tipos,
                                                      max(0, tipos.index(tipo_actual) if tipo_actual in tipos else 0), False)
            if not ok:
                return
            nuevo = tipo
            parent, ok = QtWidgets.QInputDialog.getText(self, "Muestra padre (opcional)", "Código de la muestra padre "
                                                        "(vacío = la anterior):")
            if not ok:
                return
        elif accion == "Intercambiar":
            nuevo, ok = QtWidgets.QInputDialog.getText(self, "Intercambiar", f"Intercambiar el control de {cod} con el código:")
            if not ok or not nuevo.strip():
                return
            nuevo = nuevo.strip()
            if nuevo not in set(self.estado.res.m_original.COD_LAB):
                QtWidgets.QMessageBox.warning(self, "Código inexistente", f"{nuevo} no está en el batch evaluado.")
                return
        obs, ok = QtWidgets.QInputDialog.getText(self, "Justificación", "Observaciones (obligatorio, queda en la bitácora):")
        if not ok or not obs.strip():
            QtWidgets.QMessageBox.information(self, "Justificación requerida", "No se registró el ajuste: la bitácora "
                                              "necesita una justificación.")
            return
        filas = [(cod, accion, nuevo, parent.strip(), obs.strip())]
        if accion == "Intercambiar":
            filas.append((nuevo, accion, cod, "", ""))
        bit = pd.concat([self.estado.bit, pd.DataFrame(filas, columns=dc.COLUMNAS_BITACORA)], ignore_index=True)
        self._aplicar_bitacora(bit, f"{accion} {cod}")

    def _quitar_ajustes(self, cod):
        bit = self.estado.bit
        resto = bit[(bit.cod_lab != cod) & (bit.nuevo_codigo != cod)]
        if len(resto) != len(bit):
            self._aplicar_bitacora(resto.reset_index(drop=True), f"Quitar ajustes de {cod}")

    def _aplicar_bitacora(self, bit, descripcion):
        self.estado.guardar_bitacora(bit)
        self.estado.proyecto.registrar("Ajuste", descripcion)
        self.estado.recalcular()
        self._refrescar_todo()
        self.mensaje(f"{descripcion}: recalculado.")

    # ================================================================== Ajustes
    def _pagina_ajustes(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addWidget(etiqueta("Ajustes (bitácora)", "titulo"))
        capa.addWidget(etiqueta(
            "Omitir excluye la muestra y su par; Intercambiar permuta la etiqueta de control entre dos códigos "
            "(no los valores); Cambiar Control cambia el control y/o fija la muestra padre. El dato crudo no se "
            "modifica: los resultados se calculan «Original» (sin cambios) y «Con cambios».", "subtitulo"))
        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(boton("Agregar fila", self._ajuste_fila))
        fila.addWidget(boton("Quitar filas seleccionadas", self._ajuste_quitar))
        fila.addWidget(boton("Importar CSV…", self._ajuste_importar))
        fila.addWidget(boton("Exportar CSV…", self._ajuste_exportar))
        fila.addStretch()
        fila.addWidget(boton("Descartar cambios", self._refrescar_ajustes))
        fila.addWidget(boton("Guardar y recalcular", self._ajuste_guardar, primario=True))
        capa.addLayout(fila)
        self.tbl_ajustes = QtWidgets.QTableWidget(0, 5)
        self.tbl_ajustes.setHorizontalHeaderLabels(["Código de lab", "Acción", "Nuevo código / control",
                                                    "Muestra padre", "Observaciones (justificación)"])
        self.tbl_ajustes.horizontalHeader().setStretchLastSection(True)
        self.tbl_ajustes.setColumnWidth(0, 120)
        self.tbl_ajustes.setColumnWidth(1, 140)
        self.tbl_ajustes.setColumnWidth(2, 200)
        self.tbl_ajustes.setColumnWidth(3, 120)
        capa.addWidget(self.tbl_ajustes, 1)
        self.lbl_aj_problemas = etiqueta("", "error")
        capa.addWidget(self.lbl_aj_problemas)
        return w

    def _ajuste_fila(self, valores=("", "Omitir", "", "", "")):
        t = self.tbl_ajustes
        i = t.rowCount()
        t.insertRow(i)
        for j, v in enumerate(valores):
            if j == 1:
                cb = QtWidgets.QComboBox()
                cb.addItems(dc.ACCIONES)
                cb.setCurrentText(v if v in dc.ACCIONES else "Omitir")
                t.setCellWidget(i, j, cb)
            else:
                t.setItem(i, j, QtWidgets.QTableWidgetItem(str(v)))

    def _ajuste_quitar(self):
        for i in sorted({ix.row() for ix in self.tbl_ajustes.selectedIndexes()}, reverse=True):
            self.tbl_ajustes.removeRow(i)

    def _tabla_a_bitacora(self):
        filas = []
        for i in range(self.tbl_ajustes.rowCount()):
            def txt(j):
                it = self.tbl_ajustes.item(i, j)
                return it.text().strip() if it else ""
            filas.append((txt(0), self.tbl_ajustes.cellWidget(i, 1).currentText(), txt(2), txt(3), txt(4)))
        return pd.DataFrame(filas, columns=dc.COLUMNAS_BITACORA)

    def _ajuste_guardar(self):
        bit = self._tabla_a_bitacora()
        bit = bit[bit.cod_lab != ""].reset_index(drop=True)
        if self.estado.res is not None:
            problemas = dc.validar_bitacora(self.estado.res.m_original, bit, self.estado.p)
            if problemas:
                self.lbl_aj_problemas.setText("⚠ " + "\n⚠ ".join(problemas[:8]))
                if QtWidgets.QMessageBox.question(
                        self, "La bitácora tiene problemas", "\n".join(problemas[:8])
                        + "\n\n¿Guardar de todos modos? (los ajustes inválidos se ignoran)") != QtWidgets.QMessageBox.Yes:
                    return
        sin_obs = bit[(bit.observaciones == "") & (bit.accion != "Intercambiar")]
        if len(sin_obs) and QtWidgets.QMessageBox.question(
                self, "Faltan justificaciones", f"{len(sin_obs)} ajustes no tienen observaciones. Para la auditoría "
                "conviene justificar cada ajuste. ¿Guardar igual?") != QtWidgets.QMessageBox.Yes:
            return
        self._aplicar_bitacora(bit, f"Bitácora guardada ({len(bit)} ajustes)")

    def _ajuste_importar(self):
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Bitácora de ajustes", "", FILTRO_CSV)
        if ruta:
            try:
                bit = dc.leer_bitacora(ruta)
            except Exception as e:  # noqa: BLE001
                QtWidgets.QMessageBox.critical(self, "No se pudo leer", str(e))
                return
            self._cargar_tabla_ajustes(bit)
            self.mensaje(f"{len(bit)} ajustes leídos; presione «Guardar y recalcular» para aplicarlos.")

    def _ajuste_exportar(self):
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar bitácora", "ajustes_bitacora.csv", FILTRO_CSV)
        if ruta:
            self._tabla_a_bitacora().to_csv(ruta, index=False, encoding="utf-8-sig")

    def _cargar_tabla_ajustes(self, bit):
        self.tbl_ajustes.setRowCount(0)
        for r in bit.itertuples(index=False):
            self._ajuste_fila(tuple(r))

    def _refrescar_ajustes(self):
        self._cargar_tabla_ajustes(self.estado.bit)
        problemas = self.estado.res.problemas_bitacora if self.estado.res else []
        self.lbl_aj_problemas.setText("⚠ " + "\n⚠ ".join(problemas[:8]) if problemas else "")

    def _abrir_ruta(self, ruta):
        QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))

