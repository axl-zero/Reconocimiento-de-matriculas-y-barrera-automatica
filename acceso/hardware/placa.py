"""Sensores y actuadores a través de gpiozero.

El mismo código funciona con pines reales y simulados: solo cambia la fábrica de pines.
"""

from __future__ import annotations

import logging
import threading
import warnings
from dataclasses import dataclass
from time import monotonic

from gpiozero import (
    LED,
    AngularServo,
    Button,
    Buzzer,
    DigitalInputDevice,
    DigitalOutputDevice,
    DistanceSensor,
    DistanceSensorNoEcho,
    PWMSoftwareFallback,
)

from ..config import Config
from ..dominio.barrera import Orden
from .pines import CABLES, gpio

registro = logging.getLogger(__name__)
warnings.filterwarnings("ignore", category=DistanceSensorNoEcho)
# El aviso recomienda pigpio, que no funciona en la Raspberry Pi 5.
warnings.filterwarnings("ignore", category=PWMSoftwareFallback)
PASO_S = 0.02


class _Ultrasonido(DistanceSensor):
    """gpiozero conserva la última distancia si el sensor deja de responder; aquí se detecta."""

    ultimo_eco = 0.0

    def _read(self):
        valor = super()._read()
        if valor is not None:
            self.ultimo_eco = monotonic()
        return valor

    def close(self):
        # gpiozero suelta el pin TRIG antes de parar el hilo que lo usa, y ese hilo falla al cerrar.
        if getattr(self, "_queue", None):
            self._queue.stop()
        super().close()


@dataclass(frozen=True)
class Lecturas:
    distancia_cm: float | None  # None si el ultrasonido no responde
    paso_libre: bool
    emergencia: bool
    pulsador: bool


def fabrica_real():
    from gpiozero.pins.lgpio import LGPIOFactory

    return LGPIOFactory()


class Placa:
    def __init__(self, cfg: Config, fabrica):
        self.cfg = cfg
        self.fabrica = fabrica
        b, s = cfg.barrera, cfg.sensores
        con = {"pin_factory": fabrica}
        self._movimiento: tuple[threading.Thread, threading.Event] | None = None
        self._pulsado = threading.Event()

        self.rele = DigitalOutputDevice(gpio("rele"), active_high=True, initial_value=False, **con)
        self.servo = AngularServo(
            gpio("servo"),
            initial_angle=None,
            min_angle=0,
            max_angle=180,
            min_pulse_width=0.0005,
            max_pulse_width=0.0024,
            **con,
        )
        self.verde = LED(gpio("verde"), **con)
        self.rojo = LED(gpio("rojo"), initial_value=True, **con)
        self.zumbador = Buzzer(gpio("zumbador"), **con)
        self.emisor = DigitalOutputDevice(gpio("emisor"), initial_value=True, **con)
        self.fotocelula = DigitalInputDevice(gpio("fotocelula"), pull_up=False, **con)
        self.parada = DigitalInputDevice(gpio("parada"), pull_up=False, **con)
        self.pulsador = Button(gpio("pulsador"), pull_up=True, bounce_time=None, **con)
        self.pulsador.when_pressed = self._pulsado.set
        self.ultrasonido = _Ultrasonido(
            echo=gpio("eco"), trigger=gpio("disparo"), max_distance=s.alcance_cm / 100, queue_len=5, partial=True, **con
        )
        self._angulo = b.angulo_cerrada

    # Entradas -------------------------------------------------------------------

    def leer(self) -> Lecturas:
        con_eco = monotonic() - self.ultrasonido.ultimo_eco < self.cfg.sensores.sin_eco_s
        pulsado = self._pulsado.is_set()
        self._pulsado.clear()
        return Lecturas(
            distancia_cm=round(self.ultrasonido.distance * 100, 1) if con_eco else None,
            paso_libre=bool(self.fotocelula.value),
            emergencia=not self.parada.value,
            pulsador=pulsado,
        )

    def probar_fotocelula(self, limite_s: float = 0.15) -> bool:
        """Apaga el emisor un instante. Si el receptor no lo nota, su señal no es de fiar.

        Detecta lo que una lectura normal no puede ver: una salida trabada en «libre», un
        cable en corto con 3V3 o un receptor sin tierra.
        """
        self.emisor.off()
        try:
            return self.fotocelula.wait_for_inactive(limite_s)
        finally:
            self.emisor.on()
            self.fotocelula.wait_for_active(limite_s)

    # Salidas ----------------------------------------------------------------------

    def ejecutar(self, orden: Orden) -> None:
        b = self.cfg.barrera
        if b.actuador == "rele":
            # La central de una barrera comercial cierra sola y gestiona sus fotocélulas:
            # aquí solo se pide abrir, igual que haría un pulsador.
            if orden is Orden.SUBIR:
                self.rele.blink(on_time=b.pulso_rele_s, off_time=0, n=1)
            elif orden is Orden.PARAR:
                self.rele.off()
            return
        self._cancelar_movimiento()
        if orden is Orden.PARAR:
            self.servo.detach()
            return
        cambio = threading.Event()
        destino = b.angulo_abierta if orden is Orden.SUBIR else b.angulo_cerrada
        hilo = threading.Thread(target=self._mover, args=(destino, cambio), name="servo", daemon=True)
        self._movimiento = (hilo, cambio)
        hilo.start()

    def _mover(self, destino: float, cambio: threading.Event) -> None:
        """Lleva el brazo poco a poco: de golpe, un servo baja en 0,2 s y no da tiempo a reaccionar."""
        b = self.cfg.barrera
        origen, inicio = self._angulo, monotonic()
        duracion = b.segundos_movimiento * abs(destino - origen) / abs(b.angulo_abierta - b.angulo_cerrada)
        avance = 0.0
        while avance < 1:
            avance = min(1.0, (monotonic() - inicio) / duracion) if duracion else 1.0
            self._angulo = origen + (destino - origen) * avance
            self.servo.angle = self._angulo
            if cambio.wait(PASO_S):
                return
        # Sin señal el servo no tiembla ni se calienta mientras está quieto.
        if not cambio.wait(0.4):
            self.servo.detach()

    def _cancelar_movimiento(self) -> None:
        if self._movimiento:
            hilo, cambio = self._movimiento
            cambio.set()
            hilo.join(1)
            self._movimiento = None

    def semaforo(self, pasa: bool, atencion: bool = False) -> None:
        """Verde fijo si se puede pasar; rojo fijo si no; rojo intermitente si algo pide atención."""
        modo = "verde" if pasa else "atencion" if atencion else "rojo"
        if modo == getattr(self, "_modo", None):
            return
        self._modo = modo
        self.verde.value = pasa
        if modo == "atencion":
            self.rojo.blink(0.4, 0.4)
        else:
            self.rojo.value = not pasa

    def avisar(self, veces: int, duracion: float = 0.12) -> None:
        self.zumbador.beep(on_time=duracion, off_time=0.1, n=veces)

    @property
    def angulo(self) -> float:
        """Ángulo pedido en este momento: un servo no informa de su posición real."""
        return self._angulo

    def niveles(self) -> dict[int, float]:
        """Nivel de cada pin físico cableado, para pintar el conector en el panel."""
        por_senal = {
            "rele": self.rele.value,
            "servo": 0.0 if self.servo.angle is None else 0.075,
            "verde": self.verde.value,
            "rojo": self.rojo.value,
            "zumbador": self.zumbador.value,
            "fotocelula": self.fotocelula.value,
            "emisor": self.emisor.value,
            "parada": self.parada.value,
            "pulsador": 0.0 if self.pulsador.is_pressed else 1.0,
            "disparo": 0.0,
            "eco": 0.0,
        }
        return {c.pin: float(por_senal.get(c.senal, 0.0 if c.funcion == "GND" else 1.0)) for c in CABLES}

    def cerrar(self) -> None:
        self._cancelar_movimiento()
        for dispositivo in (
            self.ultrasonido,
            self.pulsador,
            self.parada,
            self.fotocelula,
            self.emisor,
            self.zumbador,
            self.verde,
            self.rojo,
            self.servo,
            self.rele,
        ):
            try:
                dispositivo.close()
            except Exception:
                registro.exception("No se pudo liberar %s", dispositivo)
        self.fabrica.close()
