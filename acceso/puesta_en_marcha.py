"""Pruebas guiadas de cada componente, para usar mientras se arma el sistema.

Con la Raspberry Pi preguntan a la persona qué vio u oyó. En modo simulado hacen ellas
mismas el gesto que se pediría y comprueban el resultado en los pines virtuales.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from .config import Config
from .dominio.barrera import Orden
from .hardware.placa import Placa, fabrica_real
from .hardware.simulador import Mundo, Vehiculo


@dataclass(frozen=True)
class Prueba:
    nombre: str
    cables: str
    pedido: str  # qué debe hacer u observar la persona
    si_falla: str
    comprobar: Callable[[Banco], bool]


class Banco:
    """Une la placa con quien prueba: una persona, o el simulador en su lugar."""

    def __init__(self, cfg: Config, preguntar: Callable[[str], str] = input, segundos: float = 15):
        self.cfg, self.preguntar, self.segundos = cfg, preguntar, segundos
        self.mundo = Mundo(cfg) if cfg.simulado else None
        self.placa = Placa(cfg, self.mundo.fabrica if self.mundo else fabrica_real())
        if self.mundo:
            self.mundo.iniciar()
        time.sleep(0.3)

    def cerrar(self) -> None:
        self.placa.cerrar()
        if self.mundo:
            self.mundo.detener()

    def hacer(self, *pasos: Callable[[], None]) -> None:
        """En la simulación, ejecuta el gesto de la persona mientras se leen los sensores."""
        if not self.mundo:
            return

        def ejecutar():
            for paso in pasos:
                time.sleep(0.5)
                paso()

        threading.Thread(target=ejecutar, daemon=True).start()

    def observar(self, *condiciones: Callable[[], bool]) -> bool:
        """Verdadero si se cumplen todas las condiciones, en ese orden, antes de que acabe el tiempo."""
        limite = time.monotonic() + self.segundos
        pendientes = list(condiciones)
        while pendientes and time.monotonic() < limite:
            if pendientes[0]():
                pendientes.pop(0)
            time.sleep(0.05)
        return not pendientes

    def vio(self, pregunta: str, simulado: Callable[[], bool]) -> bool:
        if self.mundo:
            return simulado()
        return self.preguntar(f"  {pregunta} [s/n] ").strip().lower().startswith("s")


def _semaforo(b: Banco) -> bool:
    b.placa.semaforo(pasa=True)
    verde = b.placa.verde.is_lit and not b.placa.rojo.is_lit
    time.sleep(1.5 if not b.mundo else 0.1)
    b.placa.semaforo(pasa=False)
    rojo = b.placa.rojo.is_lit and not b.placa.verde.is_lit
    time.sleep(1.5 if not b.mundo else 0.1)
    return b.vio("¿Encendió primero el verde y después el rojo?", lambda: verde and rojo)


def _zumbador(b: Banco) -> bool:
    b.placa.avisar(2, 0.2)
    sono = b.observar(lambda: bool(b.placa.zumbador.value)) if b.mundo else True
    time.sleep(1)
    return b.vio("¿Sonó dos veces?", lambda: sono)


def _servo(b: Banco) -> bool:
    b.placa.ejecutar(Orden.SUBIR)
    time.sleep(b.cfg.barrera.segundos_movimiento + 0.3)
    arriba = b.mundo.angulo if b.mundo else 0
    b.placa.ejecutar(Orden.BAJAR)
    time.sleep(b.cfg.barrera.segundos_movimiento + 0.3)
    abajo = b.mundo.angulo if b.mundo else 0
    return b.vio(
        "¿Subió el brazo hasta la vertical y volvió a quedar horizontal?",
        lambda: abs(arriba - b.cfg.barrera.angulo_abierta) < 3 and abs(abajo - b.cfg.barrera.angulo_cerrada) < 3,
    )


def _rele(b: Banco) -> bool:
    b.placa.rele.blink(on_time=b.cfg.barrera.pulso_rele_s, off_time=0, n=1)
    activo = b.observar(lambda: bool(b.placa.rele.value)) if b.mundo else True
    time.sleep(b.cfg.barrera.pulso_rele_s + 0.2)
    return b.vio("¿Se oyó el clic del relé, dos veces?", lambda: activo and not b.placa.rele.value)


def _ultrasonido(b: Banco) -> bool:
    def acercar():
        b.mundo.vehiculo = Vehiculo("", delante_cm=70)

    b.hacer(acercar, lambda: b.mundo.retirar())
    cerca, lejos = 60 if not b.mundo else 80, 100
    medir = lambda: b.placa.leer().distancia_cm  # noqa: E731
    return b.observar(
        lambda: (d := medir()) is not None and d < cerca, lambda: (d := medir()) is not None and d > lejos
    )


def _fotocelula(b: Banco) -> bool:
    b.hacer(lambda: setattr(b.mundo, "obstaculo", True), lambda: setattr(b.mundo, "obstaculo", False))
    sigue_el_haz = b.observar(
        lambda: b.placa.leer().paso_libre, lambda: not b.placa.leer().paso_libre, lambda: b.placa.leer().paso_libre
    )
    return sigue_el_haz and b.placa.probar_fotocelula()


def _parada(b: Banco) -> bool:
    b.hacer(lambda: setattr(b.mundo, "parada_pulsada", True), lambda: setattr(b.mundo, "parada_pulsada", False))
    return b.observar(
        lambda: not b.placa.leer().emergencia, lambda: b.placa.leer().emergencia, lambda: not b.placa.leer().emergencia
    )


def _pulsador(b: Banco) -> bool:
    b.hacer(lambda: b.mundo.pulsar_abrir())
    return b.observar(lambda: b.placa.leer().pulsador)


PRUEBAS: dict[str, Prueba] = {
    "semaforo": Prueba(
        "Semáforo",
        "C12 y C13",
        "Mira el semáforo.",
        "Revisa la patilla larga de cada LED y las resistencias R6 y R7.",
        _semaforo,
    ),
    "zumbador": Prueba(
        "Zumbador", "C10", "Escucha el zumbador.", "Revisa la orientación de Q1 y la polaridad del zumbador.", _zumbador
    ),
    "servo": Prueba(
        "Servo",
        "C9",
        "Aléjate del brazo: se va a mover.",
        "Comprueba su fuente propia, la tierra común y que la parada esté suelta.",
        _servo,
    ),
    "rele": Prueba(
        "Relé", "C4", "Escucha el relé.", "Comprueba que el módulo acepte 3,3 V y se active en alto.", _rele
    ),
    "ultrasonido": Prueba(
        "Ultrasonido",
        "C6 y C7",
        "Pon la mano a menos de 60 cm del sensor y luego retírala.",
        "Revisa el divisor R1 y R2 y que TRIG y ECHO no estén cruzados.",
        _ultrasonido,
    ),
    "fotocelula": Prueba(
        "Fotocélula",
        "C8 y C15",
        "Tapa el haz y vuelve a dejarlo libre.",
        "Alinea emisor y receptor. Revisa que R8 esté junto al receptor y que Q2 apague el emisor.",
        _fotocelula,
    ),
    "parada": Prueba(
        "Parada de emergencia",
        "C5",
        "Pulsa la parada y vuelve a soltarla.",
        "Debe usar el contacto NC, con 3V3 en el otro lado.",
        _parada,
    ),
    "pulsador": Prueba(
        "Pulsador de abrir",
        "C11",
        "Pulsa el botón de abrir.",
        "Debe usar el contacto NA, con GND en el otro lado.",
        _pulsador,
    ),
}


def probar(cfg: Config, nombres: list[str], decir: Callable[[str], None] = print, **opciones) -> list[str]:
    """Ejecuta las pruebas pedidas y devuelve los nombres de las que fallaron."""
    banco = Banco(cfg, **opciones)
    fallidas = []
    try:
        for clave in nombres:
            p = PRUEBAS[clave]
            decir(f"\n{p.nombre} ({p.cables})\n  {p.pedido}")
            if p.comprobar(banco):
                decir("  Correcto.")
            else:
                decir(f"  No pasó. {p.si_falla}")
                fallidas.append(clave)
    finally:
        banco.cerrar()
    return fallidas
