# -*- coding: utf-8 -*-
"""
Ventana de Perforacion diamantina.

Flujo lineal: Proyecto -> Entradas -> Parametros -> Datos -> Ajustes -> Resultados ->
Graficos -> Densidad -> Round Robin -> Exportar. Todo se lee de la carpeta del
proyecto; el dato crudo nunca se modifica (los ajustes van a una bitacora).

@author: frecines
"""
import traceback
from datetime import datetime

from PyQt5 import QtWidgets
from PyQt5.QtCore import QSettings, Qt, QThreadPool, pyqtSignal

import dd_estado
from dd_paginas_a import PaginasEntrada
from dd_paginas_b import PaginasSalida
from qaqc_ui_comun import Tarea, boton, etiqueta, hoja_estilo

PASOS = [("Proyecto", "_pagina_proyecto", "_refrescar_proyecto"),
         ("Entradas", "_pagina_entradas", "_refrescar_entradas"),
         ("Parámetros", "_pagina_parametros", "_refrescar_parametros"),
         ("Datos", "_pagina_datos", "_refrescar_datos"),
         ("Ajustes", "_pagina_ajustes", "_refrescar_ajustes"),
         ("Resultados", "_pagina_resultados", "_poblar_resultados"),
         ("Gráficos", "_pagina_graficos", "_dibujar_grafico"),
         ("Densidad", "_pagina_densidad", "_poblar_densidad"),
         ("Round Robin", "_pagina_rr", "_poblar_rr"),
         ("Exportar", "_pagina_exportar", None)]
PAGINAS_PESADAS = {"_dibujar_grafico", "_poblar_densidad", "_poblar_rr"}   # se dibujan al abrirlas


class VentanaDiamantina(PaginasEntrada, PaginasSalida, QtWidgets.QMainWindow):
    cambiar_proyecto = pyqtSignal()        # el usuario pidio volver al selector

    def __init__(self, proyecto, tema=None):
        super().__init__()
        self.estado = dd_estado.Estado(proyecto)
        self.ajustes = QSettings("ModuloQAQC", "Perforacion")
        self.tema = tema or self.ajustes.value("tema", "claro")
        self._tareas, self._pendientes = set(), set()
        self.setWindowTitle(f"Módulo QAQC — Perforación diamantina — {proyecto.nombre}")
        self.resize(1280, 820)

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        raiz = QtWidgets.QHBoxLayout(central)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        lateral = QtWidgets.QWidget()
        lateral.setFixedWidth(210)
        lateral.setObjectName("lateralcont")
        capa_lat = QtWidgets.QVBoxLayout(lateral)
        capa_lat.setContentsMargins(0, 0, 0, 0)
        self.menu = QtWidgets.QListWidget()
        self.menu.setObjectName("lateral")
        capa_lat.addWidget(self.menu, 1)
        raiz.addWidget(lateral)

        derecha = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(derecha)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        cabecera = QtWidgets.QFrame()
        cabecera.setObjectName("cabecera")
        fila = QtWidgets.QHBoxLayout(cabecera)
        fila.setContentsMargins(18, 10, 18, 10)
        self.lbl_cabecera = etiqueta(f"<b>Perforación diamantina</b> · {proyecto.nombre}", ajuste=False)
        fila.addWidget(self.lbl_cabecera, 1)
        self.btn_tema = boton("", self._alternar_tema)
        fila.addWidget(self.btn_tema)
        fila.addWidget(boton("Cambiar proyecto / módulo", self.cambiar_proyecto.emit))
        capa.addWidget(cabecera)
        self.pila = QtWidgets.QStackedWidget()
        capa.addWidget(self.pila, 1)
        raiz.addWidget(derecha, 1)

        self.refrescadores = []
        for nombre, construir, refrescar in PASOS:
            self.menu.addItem(nombre)
            self.pila.addWidget(getattr(self, construir)())
            self.refrescadores.append(refrescar)
        self.menu.currentRowChanged.connect(self._cambia_pagina)
        self.menu.setCurrentRow(0)

        self.progreso = QtWidgets.QProgressBar()
        self.progreso.setRange(0, 0)
        self.progreso.setMaximumWidth(190)
        self.progreso.hide()
        self.statusBar().addPermanentWidget(self.progreso)
        self.menuBar().hide()
        self._aplicar_tema()
        self.recargar()

    # ----------------------------------------------------------------- tema
    def _aplicar_tema(self):
        self.setStyleSheet(hoja_estilo(self.tema))
        self.btn_tema.setText("Tema oscuro" if self.tema == "claro" else "Tema claro")

    def _alternar_tema(self):
        self.tema = "oscuro" if self.tema == "claro" else "claro"
        self.ajustes.setValue("tema", self.tema)
        self._aplicar_tema()

    # ------------------------------------------------------------- utilidades
    def mensaje(self, texto):
        self.statusBar().showMessage(texto, 9000)

    def _cambia_pagina(self, fila):
        if fila < 0:
            return
        self.pila.setCurrentIndex(fila)
        refrescar = self.refrescadores[fila]
        if refrescar in PAGINAS_PESADAS and refrescar in self._pendientes:
            self._pendientes.discard(refrescar)
            getattr(self, refrescar)()

    def _mostrar_error(self, titulo, error, detalle=""):
        self.estado.proyecto.registrar("Error", f"{titulo}: {error}")
        self.mensaje(f"{titulo}: {error}")
        QtWidgets.QMessageBox.critical(self, titulo, str(error))
        try:
            import os
            with open(os.path.join(os.path.expanduser("~"), "QAQC_errores.log"), "a", encoding="utf-8") as f:
                f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {titulo}\n{detalle}")
        except OSError:
            pass

    def en_segundo_plano(self, mensaje, funcion, al_terminar, titulo_error, con_avance=None):
        """Ejecuta `funcion(avance)` en otro hilo y luego `al_terminar(resultado)` en el de la interfaz."""
        tarea = Tarea(funcion)
        self._tareas.add(tarea)

        def fin():
            self._tareas.discard(tarea)
            self.pila.setEnabled(True)
            self.menu.setEnabled(True)
            self.progreso.hide()
            QtWidgets.QApplication.restoreOverrideCursor()

        def ok(resultado):
            fin()
            try:
                al_terminar(resultado)
            except Exception as e:  # noqa: BLE001
                self._mostrar_error(titulo_error, e, traceback.format_exc())

        def error(e, detalle):
            fin()
            self._mostrar_error(titulo_error, e, detalle)

        tarea.senales.terminado.connect(ok)
        tarea.senales.fallo.connect(error)
        if con_avance:
            tarea.senales.avance.connect(con_avance)
        self.pila.setEnabled(False)
        self.menu.setEnabled(False)
        self.progreso.show()
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        self.mensaje(mensaje)
        QThreadPool.globalInstance().start(tarea)

    # --------------------------------------------------------------- carga
    def recargar(self):
        """Lee de nuevo todo lo que hay en la carpeta del proyecto y recalcula."""
        self.en_segundo_plano("Leyendo el proyecto…", lambda avance: self.estado.cargar(),
                              self._cargado, "Error al cargar el proyecto")

    def _cargado(self, _):
        self.estado.proyecto.registrar("Proyecto cargado", f"{len(self.estado.res.m_original)} muestras"
                                       if self.estado.res is not None else "sin datos suficientes")
        self._refrescar_todo()
        if self.estado.res is not None:
            self.mensaje(f"Proyecto cargado: {len(self.estado.res.m_original)} muestras evaluadas.")
        else:
            self.mensaje("Faltan entradas: " + ", ".join(self.estado.faltantes) + ".")

    def _refrescar_todo(self):
        actual = self.refrescadores[self.pila.currentIndex()]
        for refrescar in self.refrescadores:
            if not refrescar:
                continue
            if refrescar in PAGINAS_PESADAS and refrescar != actual:
                self._pendientes.add(refrescar)
            else:
                getattr(self, refrescar)()

    def closeEvent(self, evento):
        QThreadPool.globalInstance().waitForDone(3000)
        super().closeEvent(evento)

