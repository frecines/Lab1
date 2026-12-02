# -*- coding: utf-8 -*-
"""
Elementos de interfaz compartidos: tema claro/oscuro, tablas desde DataFrames,
lienzo de graficos y tareas en segundo plano.

Identidad propia: gris pizarra con acento cobre/ambar (contexto Cu-Mo).

@author: frecines
"""
import traceback

import numpy as np
import pandas as pd
from PyQt5 import QtWidgets
from PyQt5.QtCore import QObject, QRunnable, Qt, pyqtSignal
from PyQt5.QtGui import QColor

TEMAS = {
    "claro": dict(fondo="#F3F4F6", panel="#FFFFFF", texto="#1F2933", suave="#6B7280",
                  borde="#D5D9E0", acento="#B45F06", acento_hover="#C9741A", acento_texto="#FFFFFF",
                  lateral="#2B323B", lateral_texto="#E5E7EB", lateral_sel="#B45F06",
                  tabla_alt="#F7F8FA", cabecera="#E5E7EB"),
    "oscuro": dict(fondo="#171B20", panel="#222831", texto="#E8EAED", suave="#9AA3AF",
                   borde="#3A424D", acento="#E0953A", acento_hover="#F0A64B", acento_texto="#1B1F24",
                   lateral="#101418", lateral_texto="#D7DBE0", lateral_sel="#C77D22",
                   tabla_alt="#1D232A", cabecera="#2E3640"),
}

# Colores de los semaforos de clasificacion (fondo, texto)
SEMAFORO = {
    "Excelente": ("#C9ECD3", "#0B5D2A"), "Aceptable": ("#DDF2C9", "#2F5D0B"),
    "Cuestionable": ("#FCE8B8", "#7A4B00"), "Marginal": ("#FCE8B8", "#7A4B00"),
    "Inaceptable": ("#F8CFCC", "#8B1A14"), "Pobre": ("#F8CFCC", "#8B1A14"),
    "Consistente": ("#DDF2C9", "#2F5D0B"), "Inconsistente": ("#F8CFCC", "#8B1A14"),
    "Certificado": ("#DDF2C9", "#2F5D0B"), "Provisional": ("#FCE8B8", "#7A4B00"),
}


def hoja_estilo(tema="claro"):
    c = TEMAS[tema]
    return f"""
QWidget {{ background: {c['fondo']}; color: {c['texto']}; font-family: "Segoe UI", "Inter", "Arial"; font-size: 10pt; }}
QLabel {{ background: transparent; }}
QFrame#tarjeta, QGroupBox {{ background: {c['panel']}; border: 1px solid {c['borde']}; border-radius: 8px; }}
QGroupBox {{ margin-top: 14px; padding: 10px; font-weight: 600; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {c['suave']}; background: {c['fondo']}; }}
QLabel#titulo {{ font-size: 17pt; font-weight: 600; }}
QLabel#subtitulo {{ color: {c['suave']}; }}
QLabel#nota {{ color: {c['suave']}; font-size: 9pt; }}
QLabel#error {{ color: #C0392B; }}
QListWidget#lateral {{ background: {c['lateral']}; color: {c['lateral_texto']}; border: none; outline: none; padding: 6px; }}
QListWidget#lateral::item {{ padding: 9px 10px; border-radius: 6px; margin: 1px 0; }}
QListWidget#lateral::item:selected {{ background: {c['lateral_sel']}; color: #FFFFFF; }}
QListWidget#lateral::item:hover:!selected {{ background: rgba(255,255,255,0.08); }}
QFrame#cabecera {{ background: {c['panel']}; border-bottom: 1px solid {c['borde']}; }}
QPushButton {{ background: {c['panel']}; border: 1px solid {c['borde']}; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {c['acento']}; }}
QPushButton:disabled {{ color: {c['suave']}; }}
QPushButton#primario {{ background: {c['acento']}; color: {c['acento_texto']}; border: none; font-weight: 600; }}
QPushButton#primario:hover {{ background: {c['acento_hover']}; }}
QPushButton#primario:disabled {{ background: {c['borde']}; color: {c['suave']}; }}
QPushButton#modo {{ background: {c['panel']}; border: 2px solid {c['borde']}; border-radius: 14px; padding: 18px; font-size: 13pt; }}
QPushButton#modo:hover {{ border-color: {c['acento']}; background: {c['tabla_alt']}; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QPlainTextEdit, QTextEdit {{
    background: {c['panel']}; border: 1px solid {c['borde']}; border-radius: 5px; padding: 4px 6px; selection-background-color: {c['acento']}; selection-color: {c['acento_texto']}; }}
QComboBox QAbstractItemView {{ background: {c['panel']}; selection-background-color: {c['acento']}; selection-color: {c['acento_texto']}; }}
QTableWidget, QListWidget, QTreeWidget {{ background: {c['panel']}; alternate-background-color: {c['tabla_alt']};
    border: 1px solid {c['borde']}; gridline-color: {c['borde']}; selection-background-color: {c['acento']}; selection-color: {c['acento_texto']}; }}
QHeaderView::section {{ background: {c['cabecera']}; color: {c['texto']}; border: none; border-right: 1px solid {c['borde']};
    border-bottom: 1px solid {c['borde']}; padding: 5px 6px; font-weight: 600; }}
QTabWidget::pane {{ border: 1px solid {c['borde']}; border-radius: 6px; background: {c['panel']}; top: -1px; }}
QTabBar::tab {{ background: transparent; padding: 7px 14px; border: none; color: {c['suave']}; }}
QTabBar::tab:selected {{ color: {c['texto']}; border-bottom: 3px solid {c['acento']}; font-weight: 600; }}
QProgressBar {{ border: 1px solid {c['borde']}; border-radius: 5px; background: {c['panel']}; text-align: center; height: 16px; }}
QProgressBar::chunk {{ background: {c['acento']}; border-radius: 4px; }}
QStatusBar {{ background: {c['panel']}; color: {c['suave']}; }}
QScrollBar:vertical {{ background: transparent; width: 11px; }}
QScrollBar::handle:vertical {{ background: {c['borde']}; border-radius: 5px; min-height: 28px; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; }}
QScrollBar::handle:horizontal {{ background: {c['borde']}; border-radius: 5px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QToolTip {{ background: {c['panel']}; color: {c['texto']}; border: 1px solid {c['borde']}; }}
"""


# ----------------------------------------------------------------- tareas
class _Senales(QObject):
    terminado = pyqtSignal(object)
    fallo = pyqtSignal(object, str)
    avance = pyqtSignal(int, int, str)


class Tarea(QRunnable):
    """Ejecuta `funcion(avance)` en un hilo; `avance(i, n, texto)` actualiza la barra."""

    def __init__(self, funcion):
        super().__init__()
        self.funcion = funcion
        self.senales = _Senales()

    def run(self):
        try:
            resultado = self.funcion(self.senales.avance.emit)
        except Exception as e:  # noqa: BLE001 - se reenvia al hilo principal
            self.senales.fallo.emit(e, traceback.format_exc())
        else:
            self.senales.terminado.emit(resultado)


# ----------------------------------------------------------------- tablas
def _formato(valor, decimales):
    if valor is None or (not isinstance(valor, str) and pd.isna(valor)):
        return ""
    if isinstance(valor, (bool, np.bool_)):
        return "Sí" if valor else ""
    if isinstance(valor, (float, np.floating)):
        if valor != 0 and abs(valor) < 10 ** (-decimales):
            return f"{valor:.2e}"
        return f"{valor:.{decimales}f}".rstrip("0").rstrip(".") if decimales > 2 else f"{valor:.{decimales}f}"
    if isinstance(valor, (pd.Timestamp,)):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


def llenar_tabla(tabla, df, decimales=4, semaforo=True, ajustar=True, max_filas=None):
    """Muestra un DataFrame en un QTableWidget (solo lectura) con semaforo en las clases."""
    tabla.setSortingEnabled(False)
    tabla.clear()
    if max_filas is not None:
        df = df.head(max_filas)
    tabla.setRowCount(df.shape[0])
    tabla.setColumnCount(df.shape[1])
    tabla.setHorizontalHeaderLabels([str(c) for c in df.columns])
    tabla.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
    tabla.setAlternatingRowColors(True)
    tabla.verticalHeader().setVisible(False)
    for i in range(df.shape[0]):
        for j in range(df.shape[1]):
            valor = df.iat[i, j]
            item = QtWidgets.QTableWidgetItem(_formato(valor, decimales))
            if isinstance(valor, (int, float, np.integer, np.floating)) and not isinstance(valor, bool):
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if semaforo and isinstance(valor, str) and valor in SEMAFORO:
                fondo, texto = SEMAFORO[valor]
                item.setBackground(QColor(fondo))
                item.setForeground(QColor(texto))
            tabla.setItem(i, j, item)
    if ajustar:
        tabla.resizeColumnsToContents()
    return tabla


def tabla_vacia(texto_columnas=()):
    t = QtWidgets.QTableWidget(0, len(texto_columnas))
    t.setHorizontalHeaderLabels(list(texto_columnas))
    t.setAlternatingRowColors(True)
    return t


def etiqueta(texto, nombre=None, ajuste=True):
    lb = QtWidgets.QLabel(texto)
    if nombre:
        lb.setObjectName(nombre)
    lb.setWordWrap(ajuste)
    return lb


def boton(texto, slot=None, primario=False):
    b = QtWidgets.QPushButton(texto)
    if primario:
        b.setObjectName("primario")
    if slot is not None:
        b.clicked.connect(lambda _=False: slot())
    return b


# ----------------------------------------------------------------- graficos
class Lienzo(QtWidgets.QWidget):
    """Figura de matplotlib con barra de herramientas (zoom, desplazamiento, guardar)."""

    def __init__(self, padre=None):
        super().__init__(padre)
        from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg, NavigationToolbar2QT
        from matplotlib.figure import Figure
        self._Figure = Figure
        self.fig = Figure(figsize=(9, 5.5), facecolor="white")
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.barra = NavigationToolbar2QT(self.canvas, self)
        capa = QtWidgets.QVBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.addWidget(self.barra)
        capa.addWidget(self.canvas, 1)
        self.grafico = None

    def mostrar(self, grafico):
        """Dibuja un dd_export.Grafico (o None para limpiar)."""
        self.grafico = grafico
        for cursor in getattr(self.fig, "_cursores", []):
            try:
                cursor.remove()
            except Exception:  # noqa: BLE001 - el cursor ya no existe
                pass
        self.fig.clear()
        self.fig._cursores = []
        if grafico is not None:
            grafico.dibujar(fig=self.fig)
        self.canvas.draw_idle()

    def guardar_png(self, ruta, dpi=200):
        self.fig.savefig(ruta, dpi=dpi, bbox_inches="tight")
