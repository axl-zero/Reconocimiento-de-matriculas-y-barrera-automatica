"""Intercambio periódico entre la base local y la hoja de cálculo."""

from __future__ import annotations

import logging
import random
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from .base import Base
from .hoja import ClienteHoja, ErrorHoja

registro = logging.getLogger(__name__)
ESPERA_MAXIMA_S = 900


class Sincronizador:
    def __init__(
        self,
        base: Base,
        cliente: ClienteHoja,
        zona: ZoneInfo,
        cada_s: float,
        hay_red: Callable[[], bool] = lambda: True,
    ):
        self.base, self.cliente, self.zona, self.cada_s, self._hay_red = base, cliente, zona, cada_s, hay_red
        self.conectada = False
        self.error = ""
        self.avisos: list[str] = []
        self.ultima: datetime | None = None
        self._fallos = 0
        # Al arrancar no se sabe si el último envío llegó antes de que el programa se cerrara.
        self._envio_dudoso = True
        self._preparada = False
        self._parar = threading.Event()
        self._despertar = threading.Event()
        self._hilo: threading.Thread | None = None

    def iniciar(self) -> None:
        self._hilo = threading.Thread(target=self._bucle, name="hoja", daemon=True)
        self._hilo.start()

    def detener(self) -> None:
        self._parar.set()
        self._despertar.set()
        if self._hilo:
            self._hilo.join(3)

    def pedir(self) -> None:
        self._despertar.set()

    def _bucle(self) -> None:
        while not self._parar.is_set():
            self.sincronizar()
            self._despertar.wait(self.proxima_espera())
            self._despertar.clear()

    def proxima_espera(self) -> float:
        """Con fallos seguidos espera cada vez más, con algo de azar para no insistir en bloque."""
        if not self._fallos:
            return self.cada_s
        return min(ESPERA_MAXIMA_S, self.cada_s * 2 ** min(self._fallos - 1, 6)) * random.uniform(0.8, 1.2)

    def sincronizar(self) -> bool:
        try:
            if not self._hay_red():
                raise ErrorHoja("No hay conexión con Google.", pasajero=True)
            if not self._preparada:
                self.cliente.preparar()
                self._preparada = True
            self._enviar()
            permisos, self.avisos = self.cliente.leer_permisos()
            altas, bajas = self.base.reemplazar_de_hoja(permisos)
            if altas or bajas:
                registro.info("Hoja: %d placas nuevas y %d retiradas", altas, bajas)
        except ErrorHoja as error:
            if self.error != str(error):
                registro.warning("Hoja: %s", error)
            self.conectada, self.error = False, str(error)
            self._fallos += 1
            return False
        except Exception:
            registro.exception("Fallo inesperado al sincronizar la hoja")
            self.conectada, self.error = False, "Fallo inesperado. Revisa el archivo de registro."
            self._fallos += 1
            return False
        self.conectada, self.error, self._fallos = True, "", 0
        self.ultima = datetime.now(UTC)
        return True

    def _enviar(self) -> None:
        for permiso in self.base.permisos_por_enviar():
            self.cliente.agregar_permiso(permiso)
            self.base.permiso_enviado(permiso.placa)
        while pendientes := self.base.sin_enviar():
            if self._envio_dudoso:
                ya = self.cliente.ids_enviados()
                self.base.marcar_enviados([p["id"] for p in pendientes if p["id"] in ya])
                pendientes = [p for p in pendientes if p["id"] not in ya]
                self._envio_dudoso = False
                if not pendientes:
                    continue
            try:
                self.cliente.enviar_registros([self._fila(p) for p in pendientes])
            except ErrorHoja as error:
                # Google pudo guardar las filas aunque la respuesta no llegara.
                self._envio_dudoso = error.pasajero
                raise
            self.base.marcar_enviados([p["id"] for p in pendientes])

    def _fila(self, r: dict) -> list:
        fecha = datetime.fromisoformat(r["momento"]).astimezone(self.zona).strftime("%Y-%m-%d %H:%M:%S")
        return [
            fecha,
            r["placa"],
            r["resultado"],
            r["motivo"],
            r["metodo"],
            "" if r["confianza"] is None else r["confianza"],
            r["usuario"],
            r["id"],
        ]

    def estado(self) -> dict:
        return {
            "conectada": self.conectada,
            "error": self.error,
            "avisos": self.avisos[:20],
            "ultima": self.ultima.isoformat() if self.ultima else None,
            "sin_enviar": self.base.contar_sin_enviar(),
        }
