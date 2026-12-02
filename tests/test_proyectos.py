# -*- coding: utf-8 -*-
"""Proyectos y lanzador (Qt sin pantalla)."""
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt5")

import qaqc_proyecto as qp  # noqa: E402


def test_proyecto_importa_y_limpia(tmp_path):
    p = qp.Proyecto.crear(str(tmp_path), "Campaña 1", "mina")
    origen = tmp_path / "BD leyes#U00a0.xlsx"
    origen.write_bytes(b"x")
    destino, accion = p.importar("BD_Leyes", str(origen))
    assert accion == "copiado" and os.path.basename(destino) == "BD leyes.xlsx"
    assert origen.exists()                                  # el original no se toca
    assert p.importar("BD_Leyes", str(origen))[1] in ("sin cambios", "reemplazado")
    assert p.archivo_reciente("BD_Leyes") == destino
    with pytest.raises(qp.ErrorProyecto):
        qp.Proyecto.crear(str(tmp_path), "Campaña 1", "mina")
    assert [x.nombre for x in qp.Proyecto.listar(str(tmp_path), "diamantina")] == []


def test_lanzador_abre_ambos_modulos(tmp_path):
    from PyQt5 import QtWidgets
    from PyQt5.QtCore import QSettings
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    QSettings("ModuloQAQC", "Launcher").setValue("raiz", str(tmp_path))
    import qaqc
    from qaqc_launcher import Controlador, Lanzador
    c = Controlador(app, qaqc.MyApp)
    c.iniciar()
    assert isinstance(c.ventana, Lanzador)
    c.ventana.elegir_modo("mina")
    c.ventana.txt_nuevo.setText("M1")
    c.ventana._crear()
    assert isinstance(c.ventana, qaqc.MyApp)
    assert c.ventana.carpeta_salida == str(tmp_path / "M1" / "Resultados")
    c.ventana.cambiar_proyecto.emit()
    assert isinstance(c.ventana, Lanzador)
    c.ventana.elegir_modo("diamantina")
    c.ventana.txt_nuevo.setText("D1")
    c.ventana._crear()
    assert type(c.ventana).__name__ == "VentanaDiamantina"
    c.ventana.close()
