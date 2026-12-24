"""Recorrido completo: vehículo, sensores, lectura, decisión, barrera y registro."""

import dataclasses
import time

import pytest
from conftest import LectorDeMentira

from acceso import sistema as modulo
from acceso.config import Barrera
from acceso.datos.base import permiso_desde
from acceso.dominio.barrera import Estado
from acceso.hardware.simulador import Mundo
from acceso.sistema import ErrorOperacion, Sistema

RAPIDA = Barrera(segundos_movimiento=0.4, espera_minima_s=0.4, libre_para_cerrar_s=0.5, espera_maxima_s=3)


@pytest.fixture
def s(cfg, monkeypatch):
    monkeypatch.setattr(modulo, "SE_FUE_S", 0.8)
    cfg = dataclasses.replace(cfg, barrera=RAPIDA)
    lector = LectorDeMentira()
    mundo = lector.mundo = Mundo(cfg, rapidez=4)
    sistema = Sistema(cfg, lector=lector, mundo=mundo)
    sistema.base.guardar_permiso(permiso_desde({"placa": "ABC123", "titular": "Apartamento 402"}))
    sistema.base.guardar_permiso(permiso_desde({"placa": "BLO999", "bloqueada": True}))
    sistema.iniciar()
    yield sistema
    sistema.detener()


def esperar(condicion, limite=8.0):
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        if valor := condicion():
            return valor
        time.sleep(0.02)
    raise AssertionError("No ocurrió a tiempo")


def registros(s):
    return [(r["placa"], r["resultado"], r["metodo"]) for r in s.base.registros()[0]]


def test_un_vehiculo_de_la_lista_entra_sin_ayuda_y_deja_un_solo_registro(s, monkeypatch):
    monkeypatch.setattr(modulo, "ILEGIBLE_S", 1.0)
    # La barrera termina de cerrarse antes de que el sensor dé por ido al vehículo.
    monkeypatch.setattr(modulo, "SE_FUE_S", 5.0)
    s.mundo.llegar("ABC123")
    esperar(lambda: s.barrera.estado is Estado.ABIERTA)
    esperar(lambda: s.mundo.vehiculo is None)
    esperar(lambda: s.barrera.estado is Estado.CERRADA)
    # Regresión: tras el paso aparecía a veces una «placa ilegible» que no existía.
    time.sleep(1.8)
    assert registros(s) == [("ABC123", "AUTORIZADO", "simulado")]
    assert s.visita is None
    foto = s.base.registros()[0][0]["foto"]
    assert (s.fotos / foto).stat().st_size > 5000


def test_uno_desconocido_espera_y_el_portero_decide(s):
    s.mundo.llegar("QWE456")
    visita = esperar(lambda: s.visita)
    assert visita.resultado == "EN ESPERA" and s.barrera.estado is Estado.CERRADA
    s.aprobar(visita.id, "ana", agregar=True, titular="Visitas")
    esperar(lambda: s.mundo.vehiculo is None)
    assert ("QWE456", "AUTORIZADO", "operador") in registros(s)
    assert s.base.permiso("QWE456").titular == "Visitas"
    esperar(lambda: any(fila[0] == "QWE456" for fila in s.hoja_simulada.pestanas["placas_autorizadas"]))


def test_rechazar_no_abre_y_la_visita_termina_cuando_se_va(s):
    s.mundo.llegar("QWE456")
    visita = esperar(lambda: s.visita)
    s.rechazar(visita.id, "ana")
    with pytest.raises(ErrorOperacion):
        s.aprobar(visita.id, "ana")
    assert s.barrera.estado is Estado.CERRADA
    s.mundo.retirar()
    esperar(lambda: s.visita is None)


def test_una_placa_bloqueada_no_abre(s):
    s.mundo.llegar("BLO999")
    assert esperar(lambda: s.visita).resultado == "DENEGADO"
    time.sleep(0.4)
    assert s.barrera.estado is Estado.CERRADA


@pytest.mark.parametrize("texto", ["", "AB", "ABC1"])
def test_una_lectura_parcial_o_nula_acaba_en_manos_del_portero(s, monkeypatch, texto):
    monkeypatch.setattr(modulo, "ILEGIBLE_S", 0.6)
    s.lector.leer_como = texto
    s.mundo.llegar("ABC123")
    visita = esperar(lambda: s.visita)
    assert (visita.placa, visita.resultado) == ("", "EN ESPERA")
    assert s.barrera.estado is Estado.CERRADA
    s.aprobar(visita.id, "ana", placa="abc 123")
    assert ("ABC123", "AUTORIZADO", "operador") in registros(s)


def test_una_lectura_insegura_no_abre(s):
    s.lector.confianza = 0.5
    s.mundo.llegar("ABC123")
    esperar(lambda: s.mundo.vehiculo and s.mundo.vehiculo.delante_cm <= 71)
    time.sleep(0.8)
    assert s.visita is None and s.barrera.estado is Estado.CERRADA


def test_sin_ultrasonido_se_sigue_leyendo_con_la_camara(s):
    s.mundo.fallas.ultrasonido = True
    esperar(lambda: s.entradas.distancia_cm is None)
    assert any("ultrasonido" in a["texto"] for a in s.avisos())
    s.mundo.llegar("ABC123")
    esperar(lambda: s.barrera.estado is Estado.ABIERTA)


def test_con_la_fotocelula_suelta_la_barrera_se_queda_arriba(s):
    s.mundo.llegar("ABC123")
    esperar(lambda: s.barrera.estado is Estado.ABIERTA)
    s.mundo.fallas.fotocelula = True
    esperar(lambda: s.mundo.vehiculo is None)
    time.sleep(1.5)
    assert s.barrera.estado is Estado.ABIERTA


def test_con_la_fotocelula_trabada_en_libre_tampoco_baja(s):
    s.mundo.llegar("ABC123")
    esperar(lambda: s.barrera.estado is Estado.ABIERTA)
    s.mundo.fallas.fotocelula_trabada = True
    esperar(lambda: s.barrera.fotocelula_averiada)
    assert s.entradas.paso_libre and s.barrera.estado is Estado.ABIERTA
    assert any("no responde a la prueba" in a["texto"] for a in s.avisos())
    with pytest.raises(ErrorOperacion, match="no baja hasta repararla"):
        s.cerrar("ana")


def test_parada_de_emergencia_y_rearme(s):
    s.abrir("ana")
    s.mundo.parada_pulsada = True
    esperar(lambda: s.barrera.estado is Estado.DETENIDA)
    with pytest.raises(ErrorOperacion, match="detenida"):
        s.abrir("ana")
    with pytest.raises(ErrorOperacion, match="sigue pulsada"):
        s.rearmar("ana")
    s.mundo.parada_pulsada = False
    esperar(lambda: not s.entradas.emergencia)
    s.rearmar("ana")
    esperar(lambda: s.barrera.estado is Estado.ABIERTA)
    assert {r[1] for r in registros(s)} >= {"PARADA", "REARME"}


def test_sin_camara_queda_el_modo_manual(s):
    s.mundo.fallas.camara = True
    esperar(lambda: s.camara.error)
    s.mundo.pulsar_abrir()
    esperar(lambda: s.barrera.estado is Estado.ABIERTA)
    assert registros(s)[0][1:] == ("AUTORIZADO", "pulsador")


def test_sin_internet_entra_igual_y_el_registro_llega_despues(s):
    esperar(lambda: s.hoja.conectada)
    s.mundo.fallas.internet = True
    s.mundo.llegar("ABC123")
    esperar(lambda: s.barrera.estado is Estado.ABIERTA)
    esperar(lambda: s.hoja.error)
    assert len(s.hoja_simulada.pestanas["registros"]) == 1
    s.mundo.fallas.internet = False
    s.hoja.pedir()
    esperar(lambda: len(s.hoja_simulada.pestanas["registros"]) == 2)


def test_al_arrancar_con_algo_debajo_el_brazo_sube(cfg):
    lector = LectorDeMentira()
    mundo = lector.mundo = Mundo(dataclasses.replace(cfg, barrera=RAPIDA))
    mundo.obstaculo = True
    s = Sistema(mundo.cfg, lector=lector, mundo=mundo)
    s.iniciar()
    try:
        esperar(lambda: s.barrera.estado is Estado.ABIERTA)
    finally:
        s.detener()
