"""Localiza matrículas en una imagen y lee su texto, sin conexión a internet."""

from __future__ import annotations

import statistics
import time
from dataclasses import dataclass

import numpy as np

from ..config import Lectura as Ajustes


@dataclass(frozen=True)
class Lectura:
    texto: str
    confianza: float
    caja: tuple[int, int, int, int]  # x1, y1, x2, y2

    @property
    def ancho(self) -> int:
        return self.caja[2] - self.caja[0]

    @property
    def area(self) -> int:
        x1, y1, x2, y2 = self.caja
        return max(0, x2 - x1) * max(0, y2 - y1)


class Lector:
    """Detector YOLOv9 y OCR CCT de fast-alpr, ejecutados con ONNX Runtime en la CPU."""

    def __init__(self, ajustes: Ajustes):
        self.ajustes = ajustes
        self._alpr = None
        self.milisegundos = 0.0

    def cargar(self) -> None:
        if self._alpr is not None:
            return
        import onnxruntime
        from fast_alpr import ALPR

        opciones = onnxruntime.SessionOptions()
        # Deja núcleos libres para el control de la barrera y el panel.
        opciones.intra_op_num_threads = self.ajustes.hilos
        opciones.inter_op_num_threads = 1
        cpu = ["CPUExecutionProvider"]
        self._alpr = ALPR(
            detector_model=self.ajustes.detector,
            detector_conf_thresh=self.ajustes.confianza_detector,
            detector_providers=cpu,
            detector_sess_options=opciones,
            ocr_model=self.ajustes.ocr,
            ocr_providers=cpu,
            ocr_sess_options=opciones,
        )

    def leer(self, imagen: np.ndarray) -> list[Lectura]:
        """Matrículas encontradas, de la más grande (la más cercana) a la más pequeña."""
        self.cargar()
        inicio = time.perf_counter()
        encontradas = []
        for r in self._alpr.predict(imagen):
            if r.ocr is None or not r.ocr.text:
                continue
            c = r.ocr.confidence
            # La lectura vale lo que su carácter más dudoso, no el promedio.
            confianza = min(c) if isinstance(c, (list, tuple, np.ndarray)) else float(c)
            media = statistics.mean(c) if isinstance(c, (list, tuple, np.ndarray)) else float(c)
            b = r.detection.bounding_box
            encontradas.append(
                Lectura(
                    r.ocr.text,
                    round(float(min(media, confianza + 0.15)), 3),
                    (int(b.x1), int(b.y1), int(b.x2), int(b.y2)),
                )
            )
        self.milisegundos = (time.perf_counter() - inicio) * 1000
        return sorted(encontradas, key=lambda x: x.area, reverse=True)
