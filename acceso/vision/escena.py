"""Dibuja matrículas colombianas y la escena que ve la cámara simulada."""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from ..dominio.placas import interpretar, separar

FUENTES = Path(__file__).resolve().parent.parent / "web" / "estatico" / "fuentes"
ANCHO, ALTO = 1280, 720
CAMARA_CM = 170.0  # separación entre la cámara y el ultrasonido
FOCAL = 1250.0
PINTURAS = ((38, 68, 110), (150, 32, 34), (208, 211, 214), (46, 50, 54), (30, 92, 74), (196, 160, 108))


@lru_cache(maxsize=32)
def _fuente(nombre: str, tamano: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FUENTES / f"{nombre}.ttf"), tamano)


@lru_cache(maxsize=64)
def dibujar_placa(texto: str, ancho: int = 660, publico: bool = False, ciudad: str = "MUESTRA") -> Image.Image:
    """Placa con las proporciones oficiales (330 × 160 mm) y letras en relieve."""
    e = 2
    w, h = ancho * e, ancho * e * 160 // 330
    fondo = (240, 240, 236) if publico else (247, 196, 0)
    im = Image.new("RGB", (w, h), fondo)
    d = ImageDraw.Draw(im)
    borde = w // 60
    d.rounded_rectangle((borde, borde, w - borde, h - borde), radius=w // 28, outline=(24, 24, 22), width=w // 75)
    for x in (0.12, 0.88):
        for y in (0.13, 0.87):
            d.rounded_rectangle(
                (w * x - w * 0.018, h * y - h * 0.018, w * x + w * 0.018, h * y + h * 0.018),
                radius=h // 40,
                fill=(70, 66, 58),
            )
    placa = interpretar(texto)
    partes = separar(placa.texto if placa else texto).split("·")
    grupos = [p for p in partes if p]
    fuente = _fuente("BarlowCondensed-SemiBold", int(h * 0.70))
    letras = "".join(grupos)
    anchos = [d.textlength(c, font=fuente) for c in letras]
    aire = w * 0.014
    hueco = w * 0.065 if len(grupos) > 1 else 0
    total = sum(anchos) + aire * (len(letras) - 1) + hueco
    escala = min(1.0, w * 0.87 / total)
    if escala < 1:
        fuente = _fuente("BarlowCondensed-SemiBold", int(h * 0.70 * escala))
        anchos = [d.textlength(c, font=fuente) for c in letras]
        total = sum(anchos) + aire * (len(letras) - 1) + hueco
    x, y = (w - total) / 2, h * 0.43
    for i, (c, a) in enumerate(zip(letras, anchos, strict=True)):
        if i == len(grupos[0]) and hueco:
            r = w * 0.012
            d.ellipse((x + hueco / 2 - aire / 2 - r, y - r, x + hueco / 2 - aire / 2 + r, y + r), fill=(24, 24, 22))
            x += hueco
        d.text((x + w * 0.0022, y + w * 0.0026), c, font=fuente, fill=tuple(int(v * 0.72) for v in fondo), anchor="lm")
        d.text((x, y), c, font=fuente, fill=(20, 20, 19), anchor="lm")
        x += a + aire
    d.text(
        (w / 2, h * 0.855),
        ciudad,
        font=_fuente("BarlowCondensed-SemiBold", int(h * 0.135)),
        fill=(24, 24, 22),
        anchor="mm",
    )
    return im.resize((ancho, ancho * 160 // 330), Image.LANCZOS)


@lru_cache(maxsize=12)
def _vehiculo(placa: str) -> np.ndarray:
    """Frente de un automóvil, 180 cm de ancho a 5 px por cm, con transparencia."""
    w, h = 900, 750
    pintura = PINTURAS[sum(map(ord, placa)) % len(PINTURAS)]
    oscura = tuple(int(c * 0.55) for c in pintura)
    clara = tuple(min(255, int(c * 1.18) + 14) for c in pintura)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for x in (70, 700):
        d.rounded_rectangle((x, 560, x + 130, 748), 34, fill=(22, 22, 24, 255))
    d.polygon([(215, 60), (685, 60), (795, 300), (105, 300)], fill=(*oscura, 255))
    d.polygon([(236, 78), (664, 78), (752, 288), (148, 288)], fill=(58, 74, 86, 255))
    d.polygon([(250, 84), (430, 84), (330, 284), (164, 284)], fill=(96, 116, 130, 255))
    for x in (64, 792):
        d.rounded_rectangle((x, 236, x + 44, 284), 14, fill=(*oscura, 255))
    d.rounded_rectangle((46, 286, 854, 660), 70, fill=(*pintura, 255))
    d.polygon([(120, 292), (780, 292), (730, 372), (170, 372)], fill=(*clara, 255))
    d.rounded_rectangle((46, 520, 854, 672), 46, fill=(*oscura, 255))
    for x in (84, 644):
        d.rounded_rectangle((x, 398, x + 172, 462), 26, fill=(236, 240, 242, 255), outline=(90, 94, 98, 255), width=5)
        d.ellipse((x + 58, 404, x + 112, 456), fill=(255, 255, 250, 255), outline=(176, 180, 184, 255), width=4)
    d.rounded_rectangle((286, 402, 614, 470), 14, fill=(26, 28, 30, 255))
    for y in range(414, 468, 14):
        d.line((296, y, 604, y), fill=(92, 96, 100, 255), width=3)
    im = im.filter(ImageFilter.GaussianBlur(0.8))
    pl = dibujar_placa(placa, 200).convert("RGBA")
    d = ImageDraw.Draw(im)
    d.rectangle((342, 536, 558, 642), fill=(18, 18, 18, 255))
    im.alpha_composite(pl.resize((206, 100), Image.LANCZOS), (347, 539))
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGBA2BGRA)


@lru_cache(maxsize=1)
def _fondo() -> np.ndarray:
    """Vía de acceso con andenes, muro y vegetación, en perspectiva."""
    im = Image.new("RGB", (ANCHO, ALTO), (176, 192, 204))
    d = ImageDraw.Draw(im)
    for y in range(300):
        t = y / 300
        d.line((0, y, ANCHO, y), fill=(int(150 + 52 * t), int(176 + 36 * t), int(200 + 20 * t)))
    d.rectangle((0, 196, ANCHO, 306), fill=(128, 134, 128))
    for x in range(-30, ANCHO, 74):
        d.ellipse((x, 128, x + 128, 250), fill=(62 + x % 23, 92 + x % 17, 62))
    d.rectangle((0, 232, ANCHO, 306), fill=(168, 160, 148))
    d.polygon([(0, 306), (ANCHO, 306), (ANCHO, ALTO), (0, ALTO)], fill=(150, 146, 138))
    d.polygon([(520, 306), (760, 306), (1500, ALTO), (-220, ALTO)], fill=(82, 85, 88))
    for a, b in (((520, 306), (-220, ALTO)), ((760, 306), (1500, ALTO))):
        d.line((a, b), fill=(214, 206, 170), width=9)
    im = im.filter(ImageFilter.GaussianBlur(1.6))
    ruido = np.random.default_rng(3).normal(0, 5, (ALTO, ANCHO, 1))
    return np.clip(cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR) + ruido, 0, 255).astype(np.uint8)


def _pegar(lienzo: np.ndarray, capa: np.ndarray, x: int, y: int) -> None:
    h, w = capa.shape[:2]
    x1, y1, x2, y2 = max(0, x), max(0, y), min(lienzo.shape[1], x + w), min(lienzo.shape[0], y + h)
    if x1 >= x2 or y1 >= y2:
        return
    trozo = capa[y1 - y : y2 - y, x1 - x : x2 - x]
    alfa = trozo[..., 3:].astype(np.float32) / 255
    zona = lienzo[y1:y2, x1:x2]
    zona[:] = (trozo[..., :3] * alfa + zona * (1 - alfa)).astype(np.uint8)


def dibujar_escena(placa: str | None, delante_cm: float, angulo: float, luz: float = 1.0) -> np.ndarray:
    """Cuadro de la cámara: el vehículo a su distancia y el brazo en su ángulo real."""
    cuadro = _fondo().copy()
    distancia = delante_cm + CAMARA_CM
    if placa and distancia > 60:
        escala = FOCAL / distancia / 5
        capa = _vehiculo(placa)
        w, h = int(capa.shape[1] * escala), int(capa.shape[0] * escala)
        if w > 12:
            interp = cv2.INTER_AREA if escala < 1 else cv2.INTER_LINEAR
            suelo = int(300 + FOCAL * 88 / distancia)
            sombra = cuadro.copy()
            cv2.ellipse(sombra, (640, suelo), (int(w * 0.52), max(4, int(h * 0.05))), 0, 0, 360, (44, 44, 44), -1)
            cv2.addWeighted(sombra, 0.6, cuadro, 0.4, 0, cuadro)
            _pegar(cuadro, cv2.resize(capa, (w, h), interpolation=interp), 640 - w // 2, suelo - h)
    _brazo(cuadro, angulo)
    if luz != 1.0:
        cuadro = np.clip(cuadro.astype(np.float32) * luz, 0, 255).astype(np.uint8)
    return cuadro


def _brazo(cuadro: np.ndarray, angulo: float) -> None:
    eje, largo = np.array([1130.0, 505.0]), 1010
    cv2.rectangle(cuadro, (1086, 470), (1176, 712), (52, 118, 226), -1)
    cv2.rectangle(cuadro, (1086, 470), (1176, 712), (30, 70, 140), 3)
    a = math.radians(angulo)
    direccion = np.array([-math.cos(a), -math.sin(a)])
    normal = np.array([-direccion[1], direccion[0]]) * 11
    for i in range(10):
        p, q = eje + direccion * largo * i / 10, eje + direccion * largo * (i + 1) / 10
        color = (40, 40, 200) if i % 2 == 0 else (240, 240, 240)
        cv2.fillPoly(cuadro, [np.array([p - normal, q - normal, q + normal, p + normal], np.int32)], color, cv2.LINE_AA)
    cv2.circle(cuadro, tuple(int(v) for v in eje), 21, (40, 42, 46), -1, cv2.LINE_AA)


def encajar(imagen: np.ndarray, ancho: int = ANCHO, alto: int = ALTO) -> np.ndarray:
    """Ajusta una foto al tamaño de la cámara sin deformarla, con su propio fondo desenfocado."""
    h, w = imagen.shape[:2]
    cubrir, caber = max(ancho / w, alto / h), min(ancho / w, alto / h)
    grande = cv2.resize(imagen, (math.ceil(w * cubrir), math.ceil(h * cubrir)))
    y, x = (grande.shape[0] - alto) // 2, (grande.shape[1] - ancho) // 2
    lienzo = cv2.GaussianBlur(grande[y : y + alto, x : x + ancho], (0, 0), 24) // 2
    chica = cv2.resize(imagen, (int(w * caber), int(h * caber)))
    y, x = (alto - chica.shape[0]) // 2, (ancho - chica.shape[1]) // 2
    lienzo[y : y + chica.shape[0], x : x + chica.shape[1]] = chica
    return lienzo
