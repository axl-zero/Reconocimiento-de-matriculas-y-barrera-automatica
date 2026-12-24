"""Raspberry Pi y carril virtuales.

No sustituye al programa: le da pines falsos. El ultrasonido recibe pulsos ECHO de la
duración exacta, la fotocélula cambia de nivel cuando pasa la carrocería, y el brazo se
mueve según el PWM que llega al pin del servo. Si un cable del programa estuviera en
otro pin, la simulación dejaría de funcionar igual que el montaje real.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field

from gpiozero.pins.mock import MockFactory, MockPWMPin
from gpiozero.pins.pi import PiPin

from ..config import Config
from .pines import CABLES, gpio

VELOCIDAD_SONIDO = 343.26  # m/s, la misma que usa gpiozero
LARGO_VEHICULO = 380.0  # cm
FOTOCELULA_CM = -60.0  # detrás del ultrasonido, bajo el brazo
DETENCION_CM = 70.0  # donde frena el conductor
INICIO_CM = 520.0
VELOCIDAD_SERVO = 600.0  # grados por segundo de un SG90: 0,1 s cada 60 grados


class _PinEco(MockPWMPin):
    def pulso(self, segundos: float) -> None:
        """Flanco de subida y de bajada con marcas de tiempo exactas, sin esperar de verdad."""
        if self._when_changed is None:
            return
        inicio = time.perf_counter()
        PiPin._call_when_changed(self, inicio, True)
        PiPin._call_when_changed(self, inicio + segundos, False)


class _PinDisparo(MockPWMPin):
    mundo: Mundo | None = None

    def _set_state(self, value) -> None:
        super()._set_state(value)
        if value and self.mundo:
            self.mundo.disparo_ultrasonido()


class _Fabrica(MockFactory):
    def __init__(self):
        super().__init__(revision="c03115", pin_class=MockPWMPin)  # Raspberry Pi 4B

    @staticmethod
    def ticks() -> float:
        return time.perf_counter()


@dataclass
class Vehiculo:
    placa: str
    foto: str = ""  # nombre de una foto real, o vacío para dibujar el vehículo
    delante_cm: float = INICIO_CM
    cruzando: bool = False


@dataclass
class Fallas:
    """Averías que se pueden provocar para ver cómo responde el sistema."""

    camara: bool = False
    ultrasonido: bool = False
    fotocelula: bool = False
    fotocelula_trabada: bool = False
    internet: bool = False


@dataclass
class Mundo:
    cfg: Config
    fallas: Fallas = field(default_factory=Fallas)
    rapidez: float = 1.0  # las pruebas hacen circular los vehículos más deprisa

    def __post_init__(self):
        self._candado = threading.RLock()
        self.fabrica = _Fabrica()
        self.cola: deque[Vehiculo] = deque()
        self.vehiculo: Vehiculo | None = None
        self.obstaculo = False
        self.parada_pulsada = False
        self.angulo = self.cfg.barrera.angulo_cerrada
        self._eco = self.fabrica.pin(gpio("eco"), pin_class=_PinEco)
        self._disparo = self.fabrica.pin(gpio("disparo"), pin_class=_PinDisparo)
        self._disparo.mundo = self
        self._activo = threading.Event()
        self._hilo: threading.Thread | None = None

    # Acciones de la persona que prueba ------------------------------------------------

    def llegar(self, placa: str, foto: str = "") -> None:
        with self._candado:
            self.cola.append(Vehiculo(placa=placa, foto=foto))

    def retirar(self) -> None:
        """El vehículo que espera se va marcha atrás."""
        with self._candado:
            if self.vehiculo and not self.vehiculo.cruzando:
                self.vehiculo = None

    def pulsar_abrir(self) -> None:
        pin = self._pin("pulsador")
        pin.drive_low()
        threading.Timer(0.15, pin.drive_high).start()

    # Física del carril ------------------------------------------------------------------

    def iniciar(self) -> None:
        self._activo.set()
        self._hilo = threading.Thread(target=self._bucle, name="carril-simulado", daemon=True)
        self._hilo.start()

    def detener(self) -> None:
        self._activo.clear()
        if self._hilo:
            self._hilo.join(2)

    def _bucle(self) -> None:
        anterior = time.perf_counter()
        while self._activo.is_set():
            ahora = time.perf_counter()
            self.avanzar(min(ahora - anterior, 0.1))
            anterior = ahora
            time.sleep(0.02)

    def avanzar(self, dt: float) -> None:
        with self._candado:
            self._mover_brazo(dt)
            self._mover_vehiculo(dt * self.rapidez)
            self._nivel("fotocelula", self._recibe_haz())
            self._nivel("parada", not self.parada_pulsada)

    def _mover_brazo(self, dt: float) -> None:
        objetivo = self._angulo_pedido()
        if objetivo is None:
            return
        paso = VELOCIDAD_SERVO * dt
        falta = objetivo - self.angulo
        self.angulo += max(-paso, min(paso, falta))

    def _angulo_pedido(self) -> float | None:
        """Interpreta el ancho del pulso como lo haría un servo: de 0,5 a 2,4 ms, de 0 a 180 grados."""
        pin = self.fabrica.pins.get(self._info(gpio("servo")))
        if pin is None or not pin.frequency or not pin.state:
            return None
        ancho = pin.state / pin.frequency
        return max(0.0, min(180.0, (ancho - 0.0005) / 0.0019 * 180))

    def _mover_vehiculo(self, dt: float) -> None:
        if self.vehiculo is None:
            if self.cola:
                self.vehiculo = self.cola.popleft()
            return
        v = self.vehiculo
        brazo_arriba = self.angulo > self.cfg.barrera.angulo_abierta - 12
        if not v.cruzando and v.delante_cm <= DETENCION_CM + 1 and brazo_arriba:
            v.cruzando = True
        if v.cruzando:
            # Si el brazo baja con el vehículo aún delante, el conductor frena.
            if v.delante_cm > FOTOCELULA_CM + 10 and not brazo_arriba:
                v.cruzando = False
                return
            v.delante_cm -= 170 * dt
            if v.delante_cm + LARGO_VEHICULO < FOTOCELULA_CM - 80:
                self.vehiculo = None
        elif v.delante_cm > DETENCION_CM:
            v.delante_cm = max(DETENCION_CM, v.delante_cm - (60 + v.delante_cm * 0.55) * dt)

    # Lo que ven los sensores --------------------------------------------------------------

    @property
    def paso_libre(self) -> bool:
        v = self.vehiculo
        tapada = v is not None and v.delante_cm <= FOTOCELULA_CM <= v.delante_cm + LARGO_VEHICULO
        return not (tapada or self.obstaculo)

    def _recibe_haz(self) -> bool:
        if self.fallas.fotocelula_trabada:
            return True
        return bool(self._pin("emisor").state) and self.paso_libre and not self.fallas.fotocelula

    @property
    def distancia_cm(self) -> float:
        """Distancia al frente o al costado del vehículo; sin nada delante, el límite del sensor."""
        v = self.vehiculo
        if v is None or v.delante_cm + LARGO_VEHICULO < 0:
            return 400.0
        return min(400.0, max(8.0, v.delante_cm))

    def disparo_ultrasonido(self) -> None:
        if not self.fallas.ultrasonido:
            self._eco.pulso(2 * self.distancia_cm / 100 / VELOCIDAD_SONIDO)

    def _info(self, numero: int):
        return next(info for _, info in self.fabrica.board_info.find_pin(numero))

    def _pin(self, senal: str) -> MockPWMPin:
        return self.fabrica.pin(gpio(senal))

    def _nivel(self, senal: str, alto: bool) -> None:
        pin = self._pin(senal)
        if pin.function == "input":
            pin.drive_high() if alto else pin.drive_low()

    def niveles(self) -> dict[int, float]:
        """Nivel de cada pin físico cableado, para pintar el conector en el panel."""
        niveles = {}
        for cable in CABLES:
            if cable.gpio is None:
                niveles[cable.pin] = 0.0 if cable.funcion == "GND" else 1.0
                continue
            pin = self.fabrica.pins.get(self._info(cable.gpio))
            niveles[cable.pin] = round(float(pin.state), 4) if pin is not None else 0.0
        return niveles
