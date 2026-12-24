"""Máquina de estados de la barrera. Aquí viven las reglas de seguridad.

No conoce pines ni hilos: recibe el estado de los sensores y el reloj, y dice hacia
dónde debe ir el brazo. Así cada regla se puede probar sin hardware.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum

from ..config import Barrera as Ajustes


class Estado(StrEnum):
    CERRADA = "CERRADA"
    ABRIENDO = "ABRIENDO"
    ABIERTA = "ABIERTA"
    CERRANDO = "CERRANDO"
    DETENIDA = "DETENIDA"


class Orden(StrEnum):
    SUBIR = "SUBIR"
    BAJAR = "BAJAR"
    PARAR = "PARAR"


@dataclass(frozen=True)
class Entradas:
    # True solo si la fotocélula confirma que no hay nada debajo del brazo.
    # Un cable suelto se lee como obstáculo, y la barrera se queda arriba.
    paso_libre: bool
    # True con la parada pulsada o con su cable cortado.
    emergencia: bool


class ControlBarrera:
    def __init__(
        self, ajustes: Ajustes, reloj: Callable[[], float], probar_fotocelula: Callable[[], bool] = lambda: True
    ):
        self.ajustes = ajustes
        self._reloj = reloj
        self._probar_fotocelula = probar_fotocelula
        self.fotocelula_averiada = False
        self._reintento = 0.0
        self.estado = Estado.CERRADA
        self.motivo = "Sistema iniciado"
        self._desde = reloj()
        self._abierta_desde: float | None = None
        self._libre_desde: float | None = None
        self._paso_vehiculo = False
        self._mantener = False
        # Veces que se tapó la fotocélula en esta apertura: más de una suele ser un colado.
        self.pasos = 0
        self._entradas = Entradas(paso_libre=False, emergencia=False)

    # Peticiones -----------------------------------------------------------------

    def abrir(self, motivo: str, mantener: bool = False) -> Orden | None:
        """Abre, o alarga la apertura si ya lo está. No hace nada con la parada activa."""
        if self.estado is Estado.DETENIDA:
            return None
        self.motivo = motivo
        self._mantener = mantener
        self._paso_vehiculo = False
        ahora = self._reloj()
        if self.estado is Estado.ABIERTA:
            self._abierta_desde = ahora
            return None
        if self.estado is Estado.ABRIENDO:
            return None
        self.pasos = 0
        self._pasar_a(Estado.ABRIENDO)
        return Orden.SUBIR

    def cerrar(self, motivo: str) -> Orden | None:
        """Cierre pedido por una persona: también exige el paso libre y una fotocélula que funcione."""
        self._mantener = False
        if self.estado is not Estado.ABIERTA or not self._entradas.paso_libre:
            return None
        self._reintento = 0.0
        if not self._fotocelula_responde(self._reloj()):
            return None
        self.motivo = motivo
        self._pasar_a(Estado.CERRANDO)
        return Orden.BAJAR

    def detener(self, motivo: str) -> Orden | None:
        if self.estado is Estado.DETENIDA:
            return None
        self.motivo = motivo
        self._pasar_a(Estado.DETENIDA)
        return Orden.PARAR

    def rearmar(self) -> Orden | None:
        """Sale de la parada subiendo el brazo: es el único movimiento que no puede golpear a nadie."""
        if self.estado is not Estado.DETENIDA or self._entradas.emergencia:
            return None
        self.motivo = "Rearmada por el operador"
        self._mantener = False
        self._paso_vehiculo = False
        self._pasar_a(Estado.ABRIENDO)
        return Orden.SUBIR

    # Ciclo ------------------------------------------------------------------------

    def actualizar(self, entradas: Entradas) -> Orden | None:
        """Se llama en cada vuelta del bucle de control, unas 20 veces por segundo."""
        ahora = self._reloj()
        se_tapo = self._entradas.paso_libre and not entradas.paso_libre
        if (
            se_tapo
            and self.estado is Estado.ABIERTA
            and (self.pasos == 0 or (self._libre_desde is not None and ahora - self._libre_desde > 0.4))
        ):
            self.pasos += 1
        self._entradas = entradas
        if entradas.paso_libre:
            self._libre_desde = ahora if self._libre_desde is None else self._libre_desde
        else:
            self._libre_desde = None

        if entradas.emergencia:
            return self.detener("Parada de emergencia")

        if self.estado is Estado.ABRIENDO and ahora - self._desde >= self.ajustes.segundos_movimiento:
            self._pasar_a(Estado.ABIERTA)
            self._abierta_desde = ahora
        elif self.estado is Estado.CERRANDO:
            if not entradas.paso_libre:
                self.motivo = "Obstáculo al bajar"
                self._pasar_a(Estado.ABRIENDO)
                return Orden.SUBIR
            if ahora - self._desde >= self.ajustes.segundos_movimiento:
                self._pasar_a(Estado.CERRADA)
                self._abierta_desde = None
        elif self.estado is Estado.ABIERTA:
            if not entradas.paso_libre:
                self._paso_vehiculo = True
            elif self._debe_cerrar(ahora) and self._fotocelula_responde(ahora):
                self.motivo = "El paso quedó libre" if self._paso_vehiculo else "Nadie pasó"
                self._pasar_a(Estado.CERRANDO)
                return Orden.BAJAR
        return None

    def _debe_cerrar(self, ahora: float) -> bool:
        if self._mantener or self._libre_desde is None or self._abierta_desde is None:
            return False
        abierta = ahora - self._abierta_desde
        if ahora - self._libre_desde < self.ajustes.libre_para_cerrar_s or abierta < self.ajustes.espera_minima_s:
            return False
        return self._paso_vehiculo or abierta >= self.ajustes.espera_maxima_s

    def _fotocelula_responde(self, ahora: float) -> bool:
        """La prueba previa a cada bajada. Si falla, el brazo se queda arriba y se reintenta cada 5 segundos."""
        if ahora < self._reintento:
            return False
        self.fotocelula_averiada = not self._probar_fotocelula()
        if self.fotocelula_averiada:
            self._reintento = ahora + 5
            self.motivo = "La fotocélula no superó la prueba"
        return not self.fotocelula_averiada

    # Consulta ---------------------------------------------------------------------

    @property
    def lleva_mucho_abierta(self) -> bool:
        return (
            self.estado is Estado.ABIERTA
            and not self._mantener
            and self._abierta_desde is not None
            and self._reloj() - self._abierta_desde > self.ajustes.alerta_abierta_s
        )

    @property
    def mantenida(self) -> bool:
        return self._mantener

    def _pasar_a(self, estado: Estado) -> None:
        self.estado = estado
        self._desde = self._reloj()
