import dataclasses

import pytest

from acceso.config import Config
from acceso.datos.base import Base
from acceso.vision.lector import Lectura


class Reloj:
    """Reloj que solo avanza cuando la prueba lo pide."""

    def __init__(self):
        self.ahora = 1000.0

    def __call__(self) -> float:
        return self.ahora

    def pasar(self, segundos: float) -> None:
        self.ahora += segundos


class LectorDeMentira:
    """Devuelve la placa del vehículo simulado sin usar los modelos: rápido y repetible."""

    milisegundos = 1.0

    def __init__(self):
        self.mundo = None
        self.leer_como: str | None = None
        self.confianza = 0.99

    def cargar(self) -> None:
        pass

    def leer(self, _imagen) -> list[Lectura]:
        v = self.mundo.vehiculo if self.mundo else None
        if v is None or v.cruzando or v.delante_cm > 250:
            return []
        texto = v.placa if self.leer_como is None else self.leer_como
        return [Lectura(texto, self.confianza, (560, 480, 720, 560))] if texto else []


@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def cfg(tmp_path):
    return dataclasses.replace(Config(), carpeta_datos=str(tmp_path / "datos"))


@pytest.fixture
def base(tmp_path):
    b = Base(tmp_path / "prueba.db")
    yield b
    b.cerrar()
