# -*- coding: utf-8 -*-
"""Estilo de graficos configurable, estilo clasico, graficos adicionales y resaltado del informe."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from matplotlib.figure import Figure  # noqa: E402

import estilo_graficos as eg  # noqa: E402
from app_api import Ajustes, Api, _demos_estilo  # noqa: E402
from servidor_dev import DialogosPrueba  # noqa: E402


@pytest.fixture(autouse=True)
def _restaurar():
    yield
    eg.configurar(None)


def test_normalizar_y_defecto():
    n = eg.normalizar({"escala_puntos": "99", "escala_texto": "x", "mostrar_codigos": "true", "sombreado": 0})
    assert n["escala_puntos"] == 3.0 and n["escala_texto"] == 1.0
    assert n["mostrar_codigos"] is True and n["sombreado"] is False
    assert eg.configurar(None) == eg.DEFECTO and eg.DEFECTO["mostrar_codigos"] is False and eg.DEFECTO["sombreado"]


def test_api_guarda_y_recuerda(tmp_path):
    ruta = str(tmp_path / "a.json")
    api = Api(DialogosPrueba(), Ajustes(ruta))
    r = api.estilo_guardar({"escala_puntos": 1.5, "mostrar_codigos": True, "intensidad_sombreado": 20})["datos"]
    assert r["escala_puntos"] == 1.5 and r["mostrar_codigos"] and r["intensidad_sombreado"] == 20
    eg.configurar(None)
    Api(DialogosPrueba(), Ajustes(ruta))                     # un nuevo arranque lee los ajustes guardados
    assert eg.ACTUAL["escala_puntos"] == 1.5
    demo = api.estilo_demo({"sombreado": False})["datos"]
    assert len(demo) == 2 and demo[0]["png"].startswith("data:image/png")
    assert eg.ACTUAL["escala_puntos"] == 1.5                 # la vista previa no cambia lo guardado


def _dibujar(i, cfg=None, clasico=False):
    fn, tam = _demos_estilo()[i]
    fig = Figure(figsize=tam)
    with eg.con_config(cfg or {}), eg.con_clasico(clasico):
        eg.dibujar(fn, fig)
    return fig


def textos(fig):
    return [t.get_text() for t in fig.texts] + [t.get_text() for a in fig.axes for t in a.texts]


def test_codigos_solo_en_estandar_y_no_en_duplicados():
    est = _dibujar(0, {"mostrar_codigos": True})
    assert any(t.startswith("L000") for t in textos(est))
    assert not any(t.startswith("L000") for t in textos(_dibujar(0)))
    dup = _dibujar(1, {"mostrar_codigos": True})
    assert not any(t.startswith("D000") for t in textos(dup))            # los duplicados nunca llevan codigos


def test_sombreado_y_escalas():
    con = _dibujar(0, {"sombreado": True})
    sin = _dibujar(0, {"sombreado": False})
    assert len(con.axes[0].patches) > len(sin.axes[0].patches)
    peq = _dibujar(0, {"escala_puntos": 0.5}).axes[0].collections[0].get_sizes()[0]
    gra = _dibujar(0, {"escala_puntos": 2.0}).axes[0].collections[0].get_sizes()[0]
    assert gra == pytest.approx(peq * 16)
    assert eg.alfa(0.04) < 0.05                                           # tenue por defecto


def test_clasico_conserva_el_grafico_anterior():
    nuevo, viejo = _dibujar(0), _dibujar(0, clasico=True)
    assert nuevo.texts and not viejo.texts                                 # el clasico titula con ax.set_title
    assert viejo.axes[0].get_title()


def test_graficos_adicionales_no_van_al_informe():
    import dd_informe
    import dd_sesion
    fuente = open(dd_informe.__file__, encoding="utf-8").read()
    assert "nuevos_graficos" not in fuente
    assert all(c.startswith("★") for c in dd_sesion.TIPOS_CATEGORIA if c not in dd_sesion.CATEGORIAS)


def test_resaltar_pendientes():
    import docx
    from docx.oxml.ns import qn

    import dd_informe
    d = docx.Document()
    d.add_paragraph("Antes [Geólogo QAQC: escriba aquí] después")
    d.add_paragraph("Sin pendientes")
    dd_informe.resaltar_pendientes(d)
    p = d.paragraphs[0]
    assert p.text == "Antes [Geólogo QAQC: escriba aquí] después"
    marcados = [r.text for r in p.runs if r.font.highlight_color is not None]
    assert marcados == ["[Geólogo QAQC: escriba aquí]"]
    assert all(r.font.highlight_color is None for r in d.paragraphs[1].runs)
    assert qn("w:highlight")
