"""Acuerdo entre varias lecturas antes de dar una matrícula por buena."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .placas import Placa


@dataclass(frozen=True)
class Acuerdo:
    placa: Placa
    confianza: float
    lecturas: int


class Consenso:
    """Exige N lecturas iguales y recientes, mayoritarias y con al menos una exacta."""

    def __init__(self, iguales: int, ventana_s: float, confianza_minima: float):
        self.iguales = iguales
        self.ventana_s = ventana_s
        self.confianza_minima = confianza_minima
        self._lecturas: deque[tuple[float, Placa, float]] = deque(maxlen=60)

    def agregar(self, ahora: float, placa: Placa, confianza: float) -> Acuerdo | None:
        self._lecturas.append((ahora, placa, confianza))
        while self._lecturas and ahora - self._lecturas[0][0] > self.ventana_s:
            self._lecturas.popleft()
        mismas = [(p, c) for _, p, c in self._lecturas if p.texto == placa.texto]
        media = sum(c for _, c in mismas) / len(mismas)
        if (
            len(mismas) < self.iguales
            or len(mismas) / len(self._lecturas) < 0.6
            or media < self.confianza_minima
            or not any(p.exacta for p, _ in mismas)
        ):
            return None
        return Acuerdo(next(p for p, _ in mismas if p.exacta), round(media, 3), len(mismas))

    def reiniciar(self) -> None:
        self._lecturas.clear()
