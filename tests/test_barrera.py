import pytest

from acceso.config import Barrera
from acceso.dominio.barrera import ControlBarrera, Entradas, Estado, Orden

LIBRE = Entradas(paso_libre=True, emergencia=False)
TAPADA = Entradas(paso_libre=False, emergencia=False)
PARADA = Entradas(paso_libre=True, emergencia=True)


@pytest.fixture
def barrera(reloj):
    b = ControlBarrera(Barrera(), reloj)
    b.actualizar(LIBRE)
    return b


def avanzar(b, reloj, segundos, entradas=LIBRE):
    ordenes = []
    for _ in range(round(segundos / 0.05)):
        reloj.pasar(0.05)
        if orden := b.actualizar(entradas):
            ordenes.append(orden)
    return ordenes


def abierta(b, reloj):
    assert b.abrir("prueba") is Orden.SUBIR
    avanzar(b, reloj, 1.3)
    assert b.estado is Estado.ABIERTA
    return b


def test_ciclo_normal(barrera, reloj):
    abierta(barrera, reloj)
    avanzar(barrera, reloj, 4, TAPADA)
    assert barrera.estado is Estado.ABIERTA
    assert avanzar(barrera, reloj, 3) == [Orden.BAJAR]
    assert barrera.estado is Estado.CERRADA


def test_nunca_baja_con_algo_debajo_por_mucho_que_tarde(barrera, reloj):
    abierta(barrera, reloj)
    assert avanzar(barrera, reloj, 600, TAPADA) == []
    assert barrera.estado is Estado.ABIERTA
    assert barrera.lleva_mucho_abierta


def test_si_aparece_un_obstaculo_al_bajar_vuelve_a_subir(barrera, reloj):
    abierta(barrera, reloj)
    avanzar(barrera, reloj, 2, TAPADA)
    avanzar(barrera, reloj, 1.8)
    assert barrera.estado is Estado.CERRANDO
    assert avanzar(barrera, reloj, 0.05, TAPADA) == [Orden.SUBIR]
    assert barrera.estado is Estado.ABRIENDO


def test_si_nadie_pasa_se_cierra_sola(barrera, reloj):
    abierta(barrera, reloj)
    assert avanzar(barrera, reloj, 19) == []
    assert avanzar(barrera, reloj, 2) == [Orden.BAJAR]


def test_dejarla_abierta_desactiva_el_cierre_automatico(barrera, reloj):
    barrera.abrir("mudanza", mantener=True)
    assert avanzar(barrera, reloj, 3600) == []
    assert barrera.estado is Estado.ABIERTA and not barrera.lleva_mucho_abierta
    assert barrera.cerrar("fin") is Orden.BAJAR


def test_nadie_puede_cerrarla_con_un_obstaculo(barrera, reloj):
    abierta(barrera, reloj)
    avanzar(barrera, reloj, 1, TAPADA)
    assert barrera.cerrar("orden del operador") is None
    assert barrera.estado is Estado.ABIERTA


@pytest.mark.parametrize("cuando", ["cerrada", "abriendo", "abierta", "cerrando"])
def test_la_parada_manda_en_cualquier_momento(barrera, reloj, cuando):
    if cuando != "cerrada":
        barrera.abrir("prueba")
        if cuando != "abriendo":
            avanzar(barrera, reloj, 1.3)
        if cuando == "cerrando":
            avanzar(barrera, reloj, 2, TAPADA)
            avanzar(barrera, reloj, 1.8)
            assert barrera.estado is Estado.CERRANDO
    assert avanzar(barrera, reloj, 0.05, PARADA) == [Orden.PARAR]
    assert barrera.estado is Estado.DETENIDA
    assert barrera.abrir("no debe abrir") is None


def test_tras_la_parada_exige_rearme_y_solo_sube(barrera, reloj):
    avanzar(barrera, reloj, 0.05, PARADA)
    assert barrera.rearmar() is None, "no se rearma con la parada pulsada"
    avanzar(barrera, reloj, 5, LIBRE)
    assert barrera.estado is Estado.DETENIDA, "soltar la parada no basta"
    assert barrera.rearmar() is Orden.SUBIR


def test_cuenta_los_vehiculos_que_pasan_en_una_apertura(barrera, reloj):
    abierta(barrera, reloj)
    avanzar(barrera, reloj, 2, TAPADA)
    avanzar(barrera, reloj, 0.8)
    avanzar(barrera, reloj, 2, TAPADA)
    assert barrera.pasos == 2


def test_un_rebote_breve_no_cuenta_como_otro_vehiculo(barrera, reloj):
    abierta(barrera, reloj)
    avanzar(barrera, reloj, 1, TAPADA)
    avanzar(barrera, reloj, 0.2)
    avanzar(barrera, reloj, 1, TAPADA)
    assert barrera.pasos == 1


def test_no_baja_si_la_fotocelula_no_supera_su_prueba(reloj):
    responde, intentos = [False], []
    b = ControlBarrera(Barrera(), reloj, lambda: intentos.append(1) or responde[0])
    b.actualizar(LIBRE)
    abierta(b, reloj)
    avanzar(b, reloj, 2, TAPADA)
    assert avanzar(b, reloj, 12) == []
    assert b.estado is Estado.ABIERTA and b.fotocelula_averiada
    assert len(intentos) == 3, "se reintenta cada 5 segundos, no en cada ciclo"
    assert b.cerrar("a mano") is None, "tampoco baja si lo pide una persona"

    responde[0] = True
    assert avanzar(b, reloj, 6) == [Orden.BAJAR]
    assert not b.fotocelula_averiada
