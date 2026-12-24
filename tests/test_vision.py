"""Lector real contra las fotos etiquetadas. Descarga los modelos la primera vez."""

import pytest

from acceso.config import RAIZ, Config, cargar
from acceso.vision.evaluacion import evaluar

pytestmark = pytest.mark.vision


@pytest.fixture(scope="module")
def medidas():
    return evaluar(RAIZ / "datos_prueba", Config())


def test_lee_todas_las_fotos_reales(medidas):
    reales = [m for m in medidas if m.grupo == "foto real"]
    assert len(reales) >= 4
    assert [m.leida for m in reales] == [m.esperada for m in reales]


def test_acierta_nueve_de_cada_diez_placas(medidas):
    con_placa = [m for m in medidas if m.esperada]
    assert len(con_placa) >= 20
    assert sum(m.acierto for m in con_placa) / len(con_placa) >= 0.9


def test_ninguna_placa_mal_leida_podria_abrir(medidas):
    # Un letrero que imita una placa sí se lee: queda en espera porque no está en la lista.
    assert [m.archivo for m in medidas if m.error_seguro] == ["generada-letrero.jpg"]


def test_el_ejemplo_de_configuracion_es_igual_a_los_valores_por_defecto():
    assert cargar(RAIZ / "configuracion.ejemplo.toml") == Config()
