"""Mide el lector contra un conjunto de fotos etiquetadas."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from ..config import Config
from ..dominio.placas import interpretar
from .escena import encajar
from .lector import Lector


@dataclass(frozen=True)
class Medida:
    archivo: str
    grupo: str
    esperada: str  # vacía si la imagen no debe dar ninguna lectura válida
    leida: str
    confianza: float
    segura: bool  # cumple las condiciones para abrir la barrera
    milisegundos: float

    @property
    def acierto(self) -> bool:
        return self.leida == self.esperada if self.esperada else not self.segura

    @property
    def error_seguro(self) -> bool:
        return self.segura and not self.acierto


def evaluar(carpeta: Path, cfg: Config) -> list[Medida]:
    """Lee cada foto de etiquetas.csv con las mismas exigencias que usa el sistema."""
    lector = Lector(cfg.lectura)
    lector.cargar()
    medidas = []
    with (carpeta / "etiquetas.csv").open(encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            datos = np.fromfile(carpeta / "fotos" / fila["archivo"], np.uint8)
            imagen = encajar(cv2.imdecode(datos, cv2.IMREAD_COLOR), cfg.camara.ancho, cfg.camara.alto)
            if not medidas:
                lector.leer(imagen)  # la primera lectura incluye la preparación del modelo
            lecturas = lector.leer(imagen)
            placa = interpretar(lecturas[0].texto) if lecturas else None
            confianza = lecturas[0].confianza if lecturas else 0.0
            segura = (
                placa is not None
                and placa.exacta
                and not placa.ambigua
                and confianza >= cfg.lectura.confianza_minima
                and lecturas[0].ancho >= cfg.lectura.ancho_minimo_px
            )
            medidas.append(
                Medida(
                    fila["archivo"],
                    fila["grupo"],
                    fila["placa"],
                    placa.texto if placa else "",
                    confianza,
                    segura,
                    lector.milisegundos,
                )
            )
    return medidas
