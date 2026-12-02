# -*- coding: utf-8 -*-
"""
Pantalla de inicio: dos botones (Operacion mina / Perforacion diamantina) y, tras elegir,
la seleccion de la carpeta de proyectos y del proyecto. El Controlador abre la ventana del
modulo elegido y vuelve aqui cuando el usuario pide cambiar de proyecto o modulo.

@author: frecines
"""
import os

from PyQt5 import QtWidgets
from PyQt5.QtCore import QSettings, Qt, pyqtSignal

import qaqc_proyecto as qp
from qaqc_ui_comun import boton, etiqueta, hoja_estilo

ORGANIZACION, APLICACION = "ModuloQAQC", "Launcher"


def carpeta_por_defecto():
    return os.path.join(os.path.expanduser("~"), "Documents", "Proyectos QAQC")


class Lanzador(QtWidgets.QWidget):
    """Pagina 0: elegir modulo. Pagina 1: carpeta de proyectos + proyecto."""
    abrir = pyqtSignal(object)          # Proyecto elegido

    def __init__(self, tema="claro"):
        super().__init__()
        self.ajustes = QSettings(ORGANIZACION, APLICACION)
        self.tema = tema
        self.modo = None
        self.setWindowTitle("Módulo QAQC")
        self.resize(900, 620)
        raiz = QtWidgets.QVBoxLayout(self)
        raiz.setContentsMargins(40, 24, 40, 24)
        arriba = QtWidgets.QHBoxLayout()
        arriba.addStretch(1)
        self.btn_tema = boton("", self._alternar_tema)
        arriba.addWidget(self.btn_tema)
        raiz.addLayout(arriba)
        self.pila = QtWidgets.QStackedWidget()
        raiz.addWidget(self.pila, 1)
        self.pila.addWidget(self._pagina_modulos())
        self.pila.addWidget(self._pagina_proyectos())
        self._aplicar_tema()

    # ------------------------------------------------------------------- tema
    def _aplicar_tema(self):
        self.setStyleSheet(hoja_estilo(self.tema))
        self.btn_tema.setText("Tema oscuro" if self.tema == "claro" else "Tema claro")

    def _alternar_tema(self):
        self.tema = "oscuro" if self.tema == "claro" else "claro"
        self.ajustes.setValue("tema", self.tema)
        self._aplicar_tema()

    # --------------------------------------------------------- pagina de modulos
    def _pagina_modulos(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        capa.addStretch(1)
        capa.addWidget(etiqueta("Módulo QAQC", "titulo"), 0, Qt.AlignHCenter)
        capa.addWidget(etiqueta("Elija el tipo de muestras que va a controlar", "subtitulo"), 0, Qt.AlignHCenter)
        capa.addSpacing(24)
        fila = QtWidgets.QHBoxLayout()
        fila.setSpacing(24)
        for modo, info in qp.MODOS.items():
            b = QtWidgets.QPushButton(f"{info['titulo']}\n\n{info['subtitulo']}")
            b.setObjectName("modo")
            b.setMinimumSize(300, 190)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, m=modo: self.elegir_modo(m))
            fila.addWidget(b)
        capa.addLayout(fila)
        capa.addStretch(2)
        return w

    # ------------------------------------------------------- pagina de proyectos
    def _pagina_proyectos(self):
        w = QtWidgets.QWidget()
        capa = QtWidgets.QVBoxLayout(w)
        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(boton("← Volver", lambda: self.pila.setCurrentIndex(0)))
        self.lbl_modo = etiqueta("", "titulo", ajuste=False)
        fila.addWidget(self.lbl_modo, 1)
        capa.addLayout(fila)
        capa.addWidget(etiqueta("Todos los archivos del proyecto se copian a su carpeta y la aplicación "
                                "importa desde ahí; los originales no se modifican.", "subtitulo"))

        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(QtWidgets.QLabel("Carpeta de proyectos:"))
        self.txt_raiz = QtWidgets.QLineEdit()
        self.txt_raiz.editingFinished.connect(self._cambia_raiz)
        fila.addWidget(self.txt_raiz, 1)
        fila.addWidget(boton("Examinar…", self._examinar))
        capa.addLayout(fila)

        self.lista = QtWidgets.QListWidget()
        self.lista.itemDoubleClicked.connect(lambda _i: self._abrir_seleccion())
        self.lista.currentRowChanged.connect(self._fila_cambiada)
        capa.addWidget(self.lista, 1)
        self.lbl_detalle = etiqueta("", "nota")
        capa.addWidget(self.lbl_detalle)

        fila = QtWidgets.QHBoxLayout()
        self.txt_nuevo = QtWidgets.QLineEdit()
        self.txt_nuevo.setPlaceholderText("Nombre del proyecto nuevo (ej. MREDP Setiembre 2026)")
        self.txt_nuevo.returnPressed.connect(self._crear)
        fila.addWidget(self.txt_nuevo, 1)
        fila.addWidget(boton("Crear proyecto", self._crear))
        self.btn_abrir = boton("Abrir proyecto", self._abrir_seleccion, primario=True)
        self.btn_abrir.setEnabled(False)
        fila.addWidget(self.btn_abrir)
        capa.addLayout(fila)
        self.lbl_error = etiqueta("", "error")
        capa.addWidget(self.lbl_error)
        return w

    def elegir_modo(self, modo):
        self.modo = modo
        info = qp.MODOS[modo]
        self.lbl_modo.setText(f"{info['titulo']} — proyectos")
        self.txt_raiz.setText(self.ajustes.value("raiz", carpeta_por_defecto()))
        self.lbl_error.setText("")
        self._listar()
        self.pila.setCurrentIndex(1)

    def raiz(self):
        return self.txt_raiz.text().strip() or carpeta_por_defecto()

    def _cambia_raiz(self):
        self.ajustes.setValue("raiz", self.raiz())
        self._listar()

    def _examinar(self):
        carpeta = QtWidgets.QFileDialog.getExistingDirectory(self, "Carpeta de proyectos", self.raiz())
        if carpeta:
            self.txt_raiz.setText(carpeta)
            self._cambia_raiz()

    def _listar(self):
        self.lista.clear()
        self.proyectos = qp.Proyecto.listar(self.raiz(), self.modo)
        from datetime import datetime
        for p in self.proyectos:
            n = sum(p.resumen_entradas().values())
            fecha = datetime.fromtimestamp(p.ultima_modificacion()).strftime("%d/%m/%Y %H:%M")
            self.lista.addItem(f"{p.nombre}    ·    {n} archivos    ·    {fecha}")
        if not self.proyectos:
            self.lbl_detalle.setText("No hay proyectos en esta carpeta: escriba un nombre y cree uno.")
        self.btn_abrir.setEnabled(False)
        if self.proyectos:
            self.lista.setCurrentRow(0)

    def _fila_cambiada(self, fila):
        ok = 0 <= fila < len(self.proyectos)
        self.btn_abrir.setEnabled(ok)
        if ok:
            p = self.proyectos[fila]
            partes = [f"{qp.MODOS[p.modo]['entradas'][t].split(' (')[0]}: {n}"
                      for t, n in p.resumen_entradas().items()]
            self.lbl_detalle.setText(p.ruta + "\n" + "   ".join(partes))

    def _crear(self):
        try:
            p = qp.Proyecto.crear(self.raiz(), self.txt_nuevo.text(), self.modo)
        except (qp.ErrorProyecto, OSError) as e:
            self.lbl_error.setText(str(e))
            return
        self.ajustes.setValue("raiz", self.raiz())
        self.txt_nuevo.clear()
        self.abrir.emit(p)

    def _abrir_seleccion(self):
        fila = self.lista.currentRow()
        if 0 <= fila < len(self.proyectos):
            self.ajustes.setValue("raiz", self.raiz())
            self.abrir.emit(self.proyectos[fila])


class Controlador:
    """Mantiene una sola ventana activa: lanzador o modulo. Abre la nueva antes de cerrar la anterior."""

    def __init__(self, app, clase_mina=None):
        self.app = app
        self.clase_mina = clase_mina
        self.ventana = None
        self.tema = QSettings(ORGANIZACION, APLICACION).value("tema", "claro")

    def _mostrar(self, nueva, anterior):
        nueva.show()
        if anterior is not None:
            anterior.close()
            anterior.deleteLater()
        self.ventana = nueva

    def iniciar(self, modo=None):
        anterior = self.ventana
        lanzador = Lanzador(self.tema)
        lanzador.abrir.connect(self.abrir_proyecto)
        self._mostrar(lanzador, anterior)

    def abrir_proyecto(self, proyecto):
        anterior = self.ventana
        if proyecto.modo == "mina":
            if self.clase_mina is None:
                from qaqc import MyApp as clase
            else:
                clase = self.clase_mina
            nueva = clase(proyecto)
        else:
            from dd_window import VentanaDiamantina
            nueva = VentanaDiamantina(proyecto, self.tema)
        nueva.cambiar_proyecto.connect(self.iniciar)
        self._mostrar(nueva, anterior)
