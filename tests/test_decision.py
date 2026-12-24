from datetime import date, datetime, time

import pytest

from acceso.dominio.consenso import Consenso
from acceso.dominio.decision import Permiso, Resultado, decidir
from acceso.dominio.placas import interpretar

JUEVES_10 = datetime(2026, 12, 24, 10, 0)
PLACA = interpretar("ABC123")


def decide(ahora=JUEVES_10, placa=PLACA, **permiso):
    return decidir(placa, Permiso(placa=placa.texto, **permiso), ahora).resultado


def test_en_la_lista_entra_y_fuera_de_ella_espera():
    assert decide() is Resultado.AUTORIZADO
    assert decidir(PLACA, None, JUEVES_10).resultado is Resultado.EN_ESPERA


def test_bloqueada_se_rechaza_aunque_este_en_la_lista():
    assert decide(bloqueada=True) is Resultado.DENEGADO


@pytest.mark.parametrize(
    ("desde", "hasta", "abre"),
    [
        (None, date(2026, 12, 24), True),
        (None, date(2026, 12, 23), False),
        (date(2026, 12, 24), None, True),
        (date(2026, 12, 25), None, False),
    ],
)
def test_fechas_de_vigencia_incluidas(desde, hasta, abre):
    assert (decide(desde=desde, hasta=hasta) is Resultado.AUTORIZADO) is abre


def test_dias_y_horas():
    horario = {"dias": "01234", "hora_inicio": time(7), "hora_fin": time(18)}
    assert decide(**horario) is Resultado.AUTORIZADO
    assert decide(datetime(2026, 12, 24, 18, 0), **horario) is Resultado.EN_ESPERA
    assert decide(datetime(2026, 12, 26, 10, 0), **horario) is Resultado.EN_ESPERA


def test_turno_de_noche_pertenece_al_dia_en_que_empezo():
    noche = {"dias": "3", "hora_inicio": time(22), "hora_fin": time(6)}  # noche del jueves
    assert decide(datetime(2026, 12, 24, 23, 0), **noche) is Resultado.AUTORIZADO
    assert decide(datetime(2026, 12, 25, 5, 0), **noche) is Resultado.AUTORIZADO
    assert decide(datetime(2026, 12, 25, 23, 0), **noche) is Resultado.EN_ESPERA
    assert decide(datetime(2026, 12, 24, 5, 0), **noche) is Resultado.EN_ESPERA


def test_una_placa_ambigua_no_abre_sola_aunque_coincida():
    corta = interpretar("ABC12")
    if corta is not None:
        assert decide(placa=corta) is Resultado.EN_ESPERA


def test_consenso_necesita_varias_lecturas_iguales_y_seguras():
    c = Consenso(3, 2.5, 0.8)
    otra = interpretar("ABC128")
    assert c.agregar(0.0, PLACA, 0.95) is None
    assert c.agregar(0.1, otra, 0.95) is None
    assert c.agregar(0.2, PLACA, 0.40) is None, "una lectura dudosa no suma"
    assert c.agregar(0.3, PLACA, 0.95) is None
    acuerdo = c.agregar(0.4, PLACA, 0.95)
    assert acuerdo and acuerdo.placa.texto == "ABC123"


def test_consenso_olvida_lecturas_viejas():
    c = Consenso(3, 2.5, 0.8)
    c.agregar(0.0, PLACA, 0.95)
    c.agregar(0.1, PLACA, 0.95)
    assert c.agregar(9.0, PLACA, 0.95) is None
