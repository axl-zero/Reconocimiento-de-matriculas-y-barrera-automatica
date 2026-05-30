"""
camera.py — Módulo de captura de video optimizado (Threaded)
Mantiene un hilo independiente para la captura de frames, evitando bloqueos.
"""

import cv2
import logging
import threading
import time
import config

logger = logging.getLogger(__name__)

class Camera:
    """
    Captura de video en un hilo separado para máxima fluidez.
    Implementa el patrón de lectura no bloqueante.
    """

    def __init__(self, index: int = config.CAMERA_INDEX):
        self.index = index
        self._cap = None
        self._ret = False
        self._frame = None
        self._running = False
        self._thread = None
        self._lock = threading.Lock()

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()

    def open(self) -> bool:
        logger.info(f"📷 Inicializando cámara (Threaded) índice: {self.index}...")
        self._cap = cv2.VideoCapture(self.index)

        if not self._cap.isOpened():
            logger.error(f"❌ Error al abrir cámara {self.index}")
            return False

        # Configuración de hardware
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.CAMERA_WIDTH)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.CAMERA_HEIGHT)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1) # Minimizar latencia de buffer

        self._running = True
        self._thread = threading.Thread(target=self._update, daemon=True)
        self._thread.start()
        
        # Esperar al primer frame
        time.sleep(0.5)
        logger.info(f"✅ Cámara activa: {config.CAMERA_WIDTH}x{config.CAMERA_HEIGHT}")
        return True

    def _update(self):
        """Hilo de actualización continua de frames."""
        while self._running:
            if self._cap.isOpened():
                ret, frame = self._cap.read()
                with self._lock:
                    self._ret = ret
                    self._frame = frame
            time.sleep(0.01) # Pequeña espera para no saturar bus

    def read_frame(self):
        """Retorna el último frame capturado sin bloquear."""
        with self._lock:
            return self._ret, self._frame

    def release(self):
        self._running = False
        if self._thread:
            self._thread.join()
        if self._cap:
            self._cap.release()
        logger.info("📷 Cámara liberada.")

    @property
    def is_open(self) -> bool:
        return self._running
