"""
barrier.py — Simulación de barrera de acceso
En la versión real (Raspberry Pi), controlará un servomotor mediante GPIO.
En esta versión local, simula el comportamiento con logs, prints y estados.
"""

import time
import threading
import logging

import config

logger = logging.getLogger(__name__)


class Barrier:
    """
    Simula el control de una barrera vehicular.

    Versión PC: usa threading para simular el tiempo de cierre automático.
    Versión Raspberry Pi: reemplaza los métodos open/close con señales GPIO.
    """

    # Estados posibles de la barrera
    STATE_CLOSED = "CERRADA"
    STATE_OPEN = "ABIERTA"
    STATE_OPENING = "ABRIENDO"
    STATE_CLOSING = "CERRANDO"

    def __init__(self):
        self._state = self.STATE_CLOSED
        self._lock = threading.Lock()
        self._close_timer: threading.Timer = None
        logger.info("🚧 Barrera inicializada en estado: CERRADA")

    # ──────────────────────────────────────────
    # Control
    # ──────────────────────────────────────────

    def open(self, duration: float = config.BARRIER_OPEN_DURATION) -> None:
        """
        Abre la barrera y programa su cierre automático.

        Args:
            duration: Segundos que permanecerá abierta antes de cerrarse.
        """
        with self._lock:
            # Cancelar cierre previo si estaba programado
            if self._close_timer and self._close_timer.is_alive():
                self._close_timer.cancel()
                logger.debug("⏱️ Timer de cierre anterior cancelado.")

            self._set_state(self.STATE_OPENING)

        # Simular tiempo de apertura (en hardware real: mover servo)
        self._simulate_movement("apertura", duration_ms=500)

        with self._lock:
            self._set_state(self.STATE_OPEN)
            logger.info(
                f"✅ 🟢 BARRERA ABIERTA — se cerrará en {duration}s"
            )
            print(f"\n{'='*50}")
            print(f"  🟢 BARRERA ABIERTA — Acceso permitido")
            print(f"  ⏱️  Se cerrará automáticamente en {duration}s")
            print(f"{'='*50}\n")

            # Programar cierre automático
            self._close_timer = threading.Timer(duration, self._auto_close)
            self._close_timer.daemon = True
            self._close_timer.start()

    def close(self) -> None:
        """Cierra la barrera inmediatamente."""
        with self._lock:
            if self._close_timer and self._close_timer.is_alive():
                self._close_timer.cancel()

            self._set_state(self.STATE_CLOSING)

        self._simulate_movement("cierre", duration_ms=500)

        with self._lock:
            self._set_state(self.STATE_CLOSED)
            logger.info("🔴 BARRERA CERRADA")
            print(f"\n{'='*50}")
            print(f"  🔴 BARRERA CERRADA")
            print(f"{'='*50}\n")

    def deny_access(self) -> None:
        """Acción ejecutada cuando se deniega el acceso (barrera permanece cerrada)."""
        logger.info("❌ 🔴 ACCESO DENEGADO — Barrera permanece cerrada.")
        print(f"\n{'='*50}")
        print(f"  ❌ ACCESO DENEGADO — Barrera cerrada")
        print(f"{'='*50}\n")

    # ──────────────────────────────────────────
    # Internos
    # ──────────────────────────────────────────

    def _auto_close(self) -> None:
        """Callback del timer: cierra la barrera automáticamente."""
        logger.info("⏱️ Tiempo expirado. Cerrando barrera automáticamente...")
        with self._lock:
            self._set_state(self.STATE_CLOSING)

        self._simulate_movement("cierre automático", duration_ms=500)

        with self._lock:
            self._set_state(self.STATE_CLOSED)
            logger.info("🔴 Barrera cerrada automáticamente.")

    def _set_state(self, state: str) -> None:
        """Actualiza el estado interno de la barrera."""
        self._state = state
        logger.debug(f"🚧 Estado barrera → {state}")

    def _simulate_movement(self, action: str, duration_ms: int = 500) -> None:
        """
        Simula el tiempo de movimiento físico de la barrera.
        En Raspberry Pi: aquí irían los pulsos PWM al servomotor.
        """
        logger.debug(f"⚙️ Simulando movimiento ({action})...")
        time.sleep(duration_ms / 1000)

    # ──────────────────────────────────────────
    # Propiedades
    # ──────────────────────────────────────────

    @property
    def state(self) -> str:
        return self._state

    @property
    def is_open(self) -> bool:
        return self._state == self.STATE_OPEN

    @property
    def is_closed(self) -> bool:
        return self._state == self.STATE_CLOSED

    def __del__(self):
        """Limpieza: cancelar timer al destruir el objeto."""
        if self._close_timer and self._close_timer.is_alive():
            self._close_timer.cancel()
