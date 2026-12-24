"""Vuelve a crear las imágenes generadas del conjunto de prueba: python datos_prueba/generar.py"""

import csv
import sys
from pathlib import Path

import cv2
import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))

from acceso.vision.escena import dibujar_escena, dibujar_placa, encajar  # noqa: E402

azar = np.random.default_rng(2026)


def ruido(im, fuerza):
    return np.clip(im + azar.normal(0, fuerza, im.shape), 0, 255).astype(np.uint8)


def movimiento(im, largo):
    nucleo = np.zeros((largo, largo), np.float32)
    nucleo[largo // 2] = 1 / largo
    return cv2.filter2D(im, -1, nucleo)


def lluvia(im):
    capa = np.zeros(im.shape[:2], np.uint8)
    for x, y in zip(azar.integers(0, im.shape[1], 900), azar.integers(0, im.shape[0], 900), strict=True):
        cv2.line(capa, (int(x), int(y)), (int(x) + 4, int(y) + 22), 170, 1)
    return cv2.addWeighted(cv2.GaussianBlur(im, (0, 0), 1.6), 0.9, cv2.cvtColor(capa, cv2.COLOR_GRAY2BGR), 0.35, 0)


def inclinar(im, grados, giro):
    h, w = im.shape[:2]
    dx = w * np.sin(np.radians(giro)) * 0.32
    origen = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    destino = np.float32([[0, dx * 0.5], [w - abs(dx), 0], [w - abs(dx), h], [0, h - dx * 0.5]])
    im = cv2.warpPerspective(im, cv2.getPerspectiveTransform(origen, destino), (w, h), borderValue=(90, 92, 94))
    return cv2.warpAffine(im, cv2.getRotationMatrix2D((w / 2, h / 2), grados, 1), (w, h), borderValue=(90, 92, 94))


def tapar(im):
    """Cubre de barro la mitad derecha de la placa: solo se leen los primeros caracteres."""
    im = im.copy()
    im[518:620, 642:750] = (58, 74, 92)
    return im


# archivo, placa esperada (vacía si no debe abrir), grupo, imagen
CASOS = [
    *[
        (f"distancia-{cm}cm", p, "distancia", dibujar_escena(p, cm, 90))
        for cm, p in (
            (70, "HTR482"),
            (120, "KJP619"),
            (200, "MWD357"),
            (300, "ZQF941"),
            (400, "BXN268"),
            (450, "UYL753"),
        )
    ],
    *[
        (f"noche-{i}", p, "poca luz", ruido(dibujar_escena(p, 90, 90, luz), r))
        for i, (p, luz, r) in enumerate((("RVG174", 0.35, 6), ("JCM835", 0.22, 9), ("TKS296", 0.15, 8)), 1)
    ],
    ("contraluz", "FNB517", "poca luz", cv2.convertScaleAbs(dibujar_escena("FNB517", 90, 90), alpha=0.45, beta=120)),
    *[
        (f"movimiento-{largo}px", p, "movimiento", movimiento(dibujar_escena(p, 90, 90), largo))
        for largo, p in ((9, "GHD683"), (17, "LWP429"), (25, "XRC918"))
    ],
    *[
        (f"inclinada-{i}", p, "ángulo", inclinar(dibujar_escena(p, 90, 90), g, v))
        for i, (p, g, v) in enumerate((("DZT345", 8, 0), ("NKV762", -12, 20), ("SBJ871", 5, 40)), 1)
    ],
    ("lluvia-1", "PQM594", "lluvia", lluvia(dibujar_escena("PQM594", 90, 90))),
    ("lluvia-2", "WFR236", "lluvia", ruido(lluvia(dibujar_escena("WFR236", 160, 90, 0.6)), 6)),
    ("motocicleta-1", "KLM45D", "motocicleta", dibujar_escena("KLM45D", 90, 90)),
    ("motocicleta-2", "RTY62F", "motocicleta", dibujar_escena("RTY62F", 180, 90)),
    ("sin-vehiculo", "", "no debe abrir", dibujar_escena(None, 0, 0)),
    ("brazo-sobre-la-placa", "", "no debe abrir", dibujar_escena("GFV958", 150, 0)),
    ("placa-tapada", "", "no debe abrir", tapar(dibujar_escena("HJK318", 90, 90))),
    (
        "letrero",
        "",
        "no debe abrir",
        encajar(cv2.cvtColor(np.asarray(dibujar_placa("SALIDA", 600)), cv2.COLOR_RGB2BGR)),
    ),
]

if __name__ == "__main__":
    fotos = AQUI / "fotos"
    reales = sorted(f.name for f in fotos.glob("real-*.jpg"))
    filas = [(f, f.rsplit("-", 1)[1].split(".")[0].upper(), "foto real") for f in reales]
    for nombre, placa, grupo, imagen in CASOS:
        archivo = f"generada-{nombre}.jpg"
        chica = cv2.resize(imagen, (960, 540), interpolation=cv2.INTER_AREA)
        cv2.imencode(".jpg", chica, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tofile(fotos / archivo)
        filas.append((archivo, placa, grupo))
    with (AQUI / "etiquetas.csv").open("w", encoding="utf-8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows([("archivo", "placa", "grupo"), *filas])
    print(f"{len(filas)} imágenes etiquetadas")
