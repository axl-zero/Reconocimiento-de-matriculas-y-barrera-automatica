"""Captura de video en un hilo propio, con reconexión automática."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from collections.abc import Callable

import cv2
import numpy as np

from ..config import RAIZ
from ..config import Camara as Ajustes
from .escena import dibujar_escena, encajar

registro = logging.getLogger(__name__)
SIN_IMAGEN_S = 4.0


class ErrorCamara(RuntimeError):
    pass


def _abrir_opencv(origen: int | str, ajustes: Ajustes) -> tuple[Callable[[], np.ndarray], Callable[[], None]]:
    captura = cv2.VideoCapture(origen)
    if not captura.isOpened():
        captura.release()
        raise ErrorCamara("La cámara no responde. Revisa el cable o la dirección.")
    if isinstance(origen, int):
        captura.set(cv2.CAP_PROP_FRAME_WIDTH, ajustes.ancho)
        captura.set(cv2.CAP_PROP_FRAME_HEIGHT, ajustes.alto)
    captura.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    def leer() -> np.ndarray:
        bien, cuadro = captura.read()
        if not bien or cuadro is None:
            raise ErrorCamara("La cámara dejó de enviar imagen.")
        return cuadro

    return leer, captura.release


def _abrir_csi(ajustes: Ajustes) -> tuple[Callable[[], np.ndarray], Callable[[], None]]:
    try:
        from picamera2 import Picamera2
    except ImportError as error:
        raise ErrorCamara("Falta picamera2. Instálalo con: sudo apt install python3-picamera2") from error
    camara = Picamera2()
    # En picamera2, «RGB888» entrega los canales en el orden BGR que usa OpenCV.
    camara.configure(camara.create_video_configuration({"size": (ajustes.ancho, ajustes.alto), "format": "RGB888"}))
    camara.start()

    def cerrar() -> None:
        camara.stop()
        camara.close()

    return camara.capture_array, cerrar


def _abrir_simulada(mundo) -> tuple[Callable[[], np.ndarray], Callable[[], None]]:
    fotos: dict[str, np.ndarray] = {}

    def leer() -> np.ndarray:
        if mundo.fallas.camara:
            raise ErrorCamara("La cámara dejó de enviar imagen.")
        time.sleep(0.07)
        v = mundo.vehiculo
        if v and v.foto and v.delante_cm < 330:
            if v.foto not in fotos:
                imagen = cv2.imdecode(np.fromfile(RAIZ / "datos_prueba" / "fotos" / v.foto, np.uint8), cv2.IMREAD_COLOR)
                if imagen is None:
                    raise ErrorCamara(f"No se pudo abrir la foto {v.foto}.")
                fotos[v.foto] = encajar(imagen)
            if not v.cruzando:
                return fotos[v.foto].copy()
        visible = v.placa if v and not v.foto else None
        return dibujar_escena(visible, v.delante_cm if v else 0, mundo.angulo)

    return leer, lambda: None


class Camara:
    def __init__(self, ajustes: Ajustes, mundo=None):
        self.ajustes = ajustes
        self._mundo = mundo
        self._nuevo = threading.Condition()
        self._cuadro: np.ndarray | None = None
        self._momento = 0.0
        self._numero = 0
        self._tiempos: deque[float] = deque(maxlen=30)
        self.error = "Iniciando la cámara."
        self._activa = threading.Event()
        self._hilo: threading.Thread | None = None

    def iniciar(self) -> None:
        self._activa.set()
        self._hilo = threading.Thread(target=self._bucle, name="camara", daemon=True)
        self._hilo.start()

    def detener(self) -> None:
        self._activa.clear()
        if self._hilo:
            self._hilo.join(3)

    def _abrir(self):
        fuente = self.ajustes.fuente
        if fuente == "simulada":
            return _abrir_simulada(self._mundo)
        if fuente == "csi":
            return _abrir_csi(self.ajustes)
        if fuente.startswith("usb:"):
            return _abrir_opencv(int(fuente[4:]), self.ajustes)
        return _abrir_opencv(fuente, self.ajustes)

    def _bucle(self) -> None:
        espera = 1.0
        while self._activa.is_set():
            cerrar = lambda: None  # noqa: E731
            try:
                leer, cerrar = self._abrir()
                while self._activa.is_set():
                    cuadro = leer()
                    espera = 1.0
                    with self._nuevo:
                        self._cuadro, self._momento = cuadro, time.monotonic()
                        self._numero += 1
                        self._tiempos.append(self._momento)
                        self.error = ""
                        self._nuevo.notify_all()
            except Exception as error:
                mensaje = str(error) if isinstance(error, ErrorCamara) else f"Fallo de la cámara: {error}"
                if mensaje != self.error:
                    registro.warning("%s Reintento cada pocos segundos.", mensaje)
                self.error = mensaje
            finally:
                cerrar()
            if self._activa.wait(0) and self._mundo is None:
                time.sleep(espera)
                espera = min(espera * 2, 15.0)
            else:
                time.sleep(0.5)

    def esperar(self, desde: int, limite_s: float = 0.5) -> tuple[np.ndarray | None, int]:
        """Devuelve el cuadro más reciente si es posterior a `desde`; si no llega, None."""
        with self._nuevo:
            if self._numero <= desde:
                self._nuevo.wait(limite_s)
            if self._numero <= desde or self._cuadro is None:
                return None, desde
            return self._cuadro, self._numero

    @property
    def funciona(self) -> bool:
        return not self.error and time.monotonic() - self._momento < SIN_IMAGEN_S

    @property
    def fps(self) -> float:
        t = self._tiempos
        return round((len(t) - 1) / (t[-1] - t[0]), 1) if len(t) > 1 and t[-1] > t[0] and self.funciona else 0.0
