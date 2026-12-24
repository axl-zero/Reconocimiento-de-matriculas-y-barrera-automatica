"""El programa real contra pines virtuales: un caso por componente del montaje."""

import dataclasses
import time

import pytest

from acceso.config import Barrera
from acceso.dominio.barrera import Orden
from acceso.hardware.pines import CABLES, CONECTOR, comprobar
from acceso.hardware.placa import Placa
from acceso.hardware.simulador import Mundo, Vehiculo
from acceso.puesta_en_marcha import PRUEBAS, probar


@pytest.fixture
def montaje(cfg):
    mundo = Mundo(cfg)
    placa = Placa(cfg, mundo.fabrica)
    mundo.iniciar()
    time.sleep(0.4)
    yield mundo, placa
    placa.cerrar()
    mundo.detener()


def esperar(condicion, limite=3.0):
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(0.02)
    return False


def test_el_cableado_es_coherente():
    assert comprobar() == []
    assert len({c.pin for c in CABLES}) == len(CABLES)
    assert all(CONECTOR[c.pin] == c.funcion for c in CABLES)


@pytest.mark.parametrize("componente", PRUEBAS)
def test_puesta_en_marcha_de_cada_componente(cfg, componente):
    assert probar(cfg, [componente], decir=lambda _: None) == []


def test_el_ultrasonido_mide_con_error_menor_de_2_cm(montaje):
    mundo, placa = montaje
    for real in (30, 70, 150):
        mundo.vehiculo = Vehiculo("", delante_cm=real)
        # El vehículo simulado avanza hasta su punto de detención: se compara con su posición real.
        assert esperar(lambda: abs((placa.leer().distancia_cm or 999) - mundo.distancia_cm) < 2)


def test_ultrasonido_desconectado_no_devuelve_una_distancia_vieja(montaje):
    mundo, placa = montaje
    assert esperar(lambda: placa.leer().distancia_cm is not None)
    mundo.fallas.ultrasonido = True
    assert esperar(lambda: placa.leer().distancia_cm is None)


def test_cable_suelto_de_la_fotocelula_se_lee_como_obstaculo(montaje):
    mundo, placa = montaje
    assert placa.leer().paso_libre
    mundo.fallas.fotocelula = True
    assert esperar(lambda: not placa.leer().paso_libre)


def test_la_prueba_descubre_una_fotocelula_trabada(montaje):
    mundo, placa = montaje
    assert placa.probar_fotocelula()
    assert placa.leer().paso_libre, "el emisor queda encendido después de la prueba"
    mundo.fallas.fotocelula_trabada = mundo.obstaculo = True
    time.sleep(0.1)
    assert placa.leer().paso_libre, "a simple vista parece que no hay nada debajo"
    assert not placa.probar_fotocelula()


def test_el_brazo_se_mueve_poco_a_poco(montaje):
    mundo, placa = montaje
    placa.ejecutar(Orden.SUBIR)
    time.sleep(placa.cfg.barrera.segundos_movimiento / 2)
    assert 20 < mundo.angulo < 70, "a mitad del tiempo va por la mitad del recorrido"
    assert esperar(lambda: mundo.angulo > 88)


def test_la_parada_suelta_el_servo(montaje):
    mundo, placa = montaje
    placa.ejecutar(Orden.SUBIR)
    assert esperar(lambda: mundo.angulo > 30)
    placa.ejecutar(Orden.PARAR)
    quieto = mundo.angulo
    time.sleep(0.3)
    assert abs(mundo.angulo - quieto) < 3


def test_el_rele_da_un_pulso_y_vuelve_a_reposo(cfg):
    cfg = dataclasses.replace(cfg, barrera=Barrera(actuador="rele", pulso_rele_s=0.2))
    placa = Placa(cfg, Mundo(cfg).fabrica)
    placa.ejecutar(Orden.SUBIR)
    assert esperar(lambda: placa.rele.value == 1, 0.5)
    assert esperar(lambda: placa.rele.value == 0, 1)
    placa.ejecutar(Orden.BAJAR)
    assert placa.rele.value == 0, "el cierre lo hace la central de la barrera"
    placa.cerrar()
