"""Hoja de dibujo A3 en milímetros, con los símbolos eléctricos que usan los planos."""

from __future__ import annotations

import math
from xml.sax.saxutils import escape

ANCHO, ALTO = 420, 297
TINTA, SUAVE, TRAZO, FONDO = "#1a2125", "#56626a", "#8b979d", "#f2f5f5"
COLORES = {
    "naranja": "#e8792b", "rojo": "#c62828", "negro": "#15191b", "marrón": "#7a4b2a", "violeta": "#7b3fa0",
    "amarillo": "#d9a900", "verde": "#2e8b57", "azul": "#2468b4", "blanco": "#ffffff", "gris": "#8a9297",
}  # fmt: skip
RIELES = {"3V3": "#e8792b", "5V": "#c62828", "+5V SERVO": "#a3155a"}


class Lamina:
    def __init__(self, titulo: str, numero: int, total: int, version: str, nota: str = ""):
        self.partes: list[str] = []
        self.titulo = titulo
        self._marco(numero, total, version, nota)

    # Trazos básicos ------------------------------------------------------------------------

    def linea(self, *puntos: tuple[float, float], color: str = TINTA, grosor: float = 0.35, trazos: str = "") -> None:
        ruta = " ".join(f"{x:.2f},{y:.2f}" for x, y in puntos)
        extra = f' stroke-dasharray="{trazos}"' if trazos else ""
        self.partes.append(
            f'<polyline points="{ruta}" fill="none" stroke="{color}" stroke-width="{grosor}" '
            f'stroke-linejoin="round" stroke-linecap="round"{extra}/>'
        )

    def caja(
        self, x, y, ancho, alto, relleno: str = "#fff", borde: str = TINTA, grosor: float = 0.4, radio: float = 0.8
    ):
        self.partes.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{ancho:.2f}" height="{alto:.2f}" rx="{radio}" '
            f'fill="{relleno}" stroke="{borde}" stroke-width="{grosor}"/>'
        )

    def circulo(self, x, y, radio, relleno: str = "#fff", borde: str = TINTA, grosor: float = 0.35):
        self.partes.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radio}" fill="{relleno}" stroke="{borde}" stroke-width="{grosor}"/>'
        )

    def poligono(self, *puntos, relleno: str = TINTA, borde: str = "none", grosor: float = 0.3):
        ruta = " ".join(f"{x:.2f},{y:.2f}" for x, y in puntos)
        self.partes.append(f'<polygon points="{ruta}" fill="{relleno}" stroke="{borde}" stroke-width="{grosor}"/>')

    def texto(
        self,
        x,
        y,
        contenido,
        tam: float = 3,
        ancla: str = "start",
        peso: int = 400,
        color: str = TINTA,
        giro: float = 0,
    ):
        lineas = contenido.split("\n")
        rotar = f' transform="rotate({giro} {x:.2f} {y:.2f})"' if giro else ""
        cuerpo = "".join(
            f'<tspan x="{x:.2f}" dy="{0 if i == 0 else tam * 1.32:.2f}">{escape(linea)}</tspan>'
            for i, linea in enumerate(lineas)
        )
        self.partes.append(
            f'<text x="{x:.2f}" y="{y:.2f}" font-size="{tam}" text-anchor="{ancla}" font-weight="{peso}" '
            f'fill="{color}"{rotar}>{cuerpo}</text>'
        )

    def flecha(self, *puntos, color: str = TINTA, grosor: float = 0.45, doble: bool = False, trazos: str = ""):
        self.linea(*puntos, color=color, grosor=grosor, trazos=trazos)
        self._punta(puntos[-2], puntos[-1], color)
        if doble:
            self._punta(puntos[1], puntos[0], color)

    def _punta(self, desde, hasta, color, largo: float = 2.4):
        a = math.atan2(hasta[1] - desde[1], hasta[0] - desde[0])
        lados = [(hasta[0] - largo * math.cos(a + d), hasta[1] - largo * math.sin(a + d)) for d in (0.42, -0.42)]
        self.poligono(hasta, *lados, relleno=color)

    def cota(self, a, b, medida: str, separa: float = 6, tam: float = 2.8):
        """Línea de medida entre dos puntos alineados en horizontal o en vertical."""
        horizontal = a[1] == b[1]
        dx, dy = (0, separa) if horizontal else (separa, 0)
        p, q = (a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)
        for origen, fin in ((a, p), (b, q)):
            self.linea(origen, fin, color=TRAZO, grosor=0.18)
        self.linea(p, q, color=SUAVE, grosor=0.25)
        self._punta(q, p, SUAVE, 1.8)
        self._punta(p, q, SUAVE, 1.8)
        x, y = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
        if horizontal:
            self.texto(x, y - 1, medida, tam, "middle", 500)
        else:
            self.texto(x - 1, y, medida, tam, "middle", 500, giro=-90)

    # Cables -----------------------------------------------------------------------------------

    def cable(self, *puntos, color: str):
        # El contorno oscuro permite distinguir el cable blanco sobre el papel.
        self.linea(*puntos, color="#2b3338", grosor=1.35)
        self.linea(*puntos, color=COLORES[color], grosor=0.95)

    def etiqueta(self, x, y, texto):
        ancho = 3 + len(texto) * 1.75
        self.caja(x - ancho / 2, y - 2.3, ancho, 4.6, relleno="#fff", borde=TINTA, grosor=0.3, radio=2.3)
        self.texto(x, y + 1.05, texto, 3, "middle", 600)

    def nodo(self, x, y):
        self.circulo(x, y, 0.8, relleno=TINTA, borde="none", grosor=0)

    # Símbolos eléctricos --------------------------------------------------------------------------

    def riel(self, x, y, nombre: str, lado: str = "arriba"):
        """Conexión a un riel de la protoboard: evita cruzar la hoja con líneas de alimentación."""
        color = RIELES[nombre]
        s = -1 if lado == "arriba" else 1
        self.linea((x, y), (x, y + 3 * s), color=color, grosor=0.5)
        self.poligono((x - 1.6, y + 3 * s), (x + 1.6, y + 3 * s), (x, y + 5.6 * s), relleno=color)
        self.texto(x, y - 6.4 if lado == "arriba" else y + 8.6, nombre, 2.7, "middle", 600, color=color)

    def masa(self, x, y):
        self.linea((x, y), (x, y + 2.4), grosor=0.5)
        for i, medio in enumerate((2.4, 1.5, 0.6)):
            self.linea((x - medio, y + 2.4 + i * 0.9), (x + medio, y + 2.4 + i * 0.9), grosor=0.5)

    def resistencia(self, a, b, nombre: str, lado: int = -1):
        """Resistencia centrada entre dos puntos, en horizontal o en vertical."""
        horizontal = a[1] == b[1]
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        largo, medio = 9, 1.5
        if horizontal:
            s = 1 if b[0] > a[0] else -1
            self.linea(a, (cx - s * largo / 2, cy), grosor=0.5)
            self.linea((cx + s * largo / 2, cy), b, grosor=0.5)
            self.caja(cx - largo / 2, cy - medio, largo, medio * 2, relleno="#e9d9b8", radio=0.6)
            self.texto(cx, cy + (lado * 2.8 if lado < 0 else 4.9), nombre, 2.7, "middle", 500)
        else:
            s = 1 if b[1] > a[1] else -1
            self.linea(a, (cx, cy - s * largo / 2), grosor=0.5)
            self.linea((cx, cy + s * largo / 2), b, grosor=0.5)
            self.caja(cx - medio, cy - largo / 2, medio * 2, largo, relleno="#e9d9b8", radio=0.6)
            self.texto(cx + (2.8 if lado > 0 else -2.8), cy + 1, nombre, 2.7, "start" if lado > 0 else "end", 500)

    def contacto(self, x, y, largo: float = 14, cerrado: bool = True, nombre: str = ""):
        """Contacto de un pulsador: NC (cerrado en reposo) o NA (abierto en reposo)."""
        izq, der = x - largo / 2, x + largo / 2
        self.linea((izq, y), (x - 3.5, y), grosor=0.5)
        self.linea((x + 3.5, y), (der, y), grosor=0.5)
        self.circulo(x - 3.5, y, 0.7)
        self.circulo(x + 3.5, y, 0.7)
        altura = 0.9 if cerrado else -2.6
        self.linea(
            (x - 3.5, y - 0.5 if cerrado else y - 0.6), (x + 4.4, y + altura - (1.7 if cerrado else 0)), grosor=0.6
        )
        self.linea((x, y - (0.9 if cerrado else 1.7)), (x, y - 5.2), grosor=0.4, trazos="0.8 0.7")
        self.linea((x - 2, y - 5.2), (x + 2, y - 5.2), grosor=0.8)
        if nombre:
            self.texto(x, y + 4.4, nombre, 2.7, "middle", 500)

    def led(self, x, y, color: str):
        self.poligono((x - 2, y - 2.4), (x - 2, y + 2.4), (x + 2, y), relleno=color, borde=TINTA, grosor=0.4)
        self.linea((x + 2, y - 2.4), (x + 2, y + 2.4), grosor=0.6)
        for d in (0, 1.8):
            self.flecha((x - 0.4 + d, y - 3), (x + 1.4 + d, y - 5.4), color=SUAVE, grosor=0.25)

    def diodo(self, x, y, nombre: str):
        """Diodo vertical con el cátodo, la franja, hacia abajo."""
        self.poligono((x - 1.8, y - 1.6), (x + 1.8, y - 1.6), (x, y + 1.6), relleno=TINTA)
        self.linea((x - 1.8, y + 1.6), (x + 1.8, y + 1.6), grosor=0.6)
        self.texto(x + 3, y + 1, nombre, 2.7, peso=500)

    def condensador(self, x, y1, y2, nombre: str):
        medio = (y1 + y2) / 2
        self.linea((x, y1), (x, medio - 0.9), grosor=0.5)
        self.linea((x, medio + 0.9), (x, y2), grosor=0.5)
        self.linea((x - 2.4, medio - 0.9), (x + 2.4, medio - 0.9), grosor=0.8)
        self.linea((x - 2.4, medio + 0.9), (x + 2.4, medio + 0.9), grosor=0.8)
        self.texto(x - 3, medio - 1.6, "+", 3, "end", 600)
        self.texto(x + 3.2, medio + 1, nombre, 2.7, peso=500)

    def transistor(self, x, y, nombre: str, lado: int = 1):
        """NPN con la base en x. Colector arriba y emisor abajo, a 4 mm hacia el lado indicado."""
        s = lado
        self.circulo(x + s * 1.6, y, 4.3, relleno="#fff")
        self.linea((x - s * 2.7, y), (x, y), grosor=0.5)
        self.linea((x, y - 2.4), (x, y + 2.4), grosor=0.9)
        self.linea((x, y - 1.1), (x + s * 4, y - 3.4), grosor=0.5)
        self.flecha((x, y + 1.1), (x + s * 4, y + 3.4), grosor=0.5)
        self.texto(x + s * 7, y + 1, nombre, 2.7, "start" if s > 0 else "end", 500)

    def modulo(
        self, x, y, ancho, alto, titulo: str, terminales: dict[str, float], lado: str = "izquierda", nota: str = ""
    ):
        """Caja de un componente con sus terminales rotulados en uno de los lados."""
        self.caja(x, y, ancho, alto, relleno=FONDO, grosor=0.55, radio=1.2)
        borde = x if lado == "izquierda" else x + ancho
        for nombre, ty in terminales.items():
            self.circulo(borde, ty, 1, relleno="#fff")
            self.texto(borde + (2.4 if lado == "izquierda" else -2.4), ty + 1, nombre, 2.8,
                       "start" if lado == "izquierda" else "end", 600)  # fmt: skip
        centro = x + ancho / 2 + (6 if lado == "izquierda" else -6)
        self.texto(centro, y + alto / 2 - (1 if nota else -1), titulo, 3.2, "middle", 600)
        if nota:
            self.texto(centro, y + alto / 2 + 3 + titulo.count("\n") * 4, nota, 2.5, "middle", color=SUAVE)

    # Marco y salida ------------------------------------------------------------------------------------

    def _marco(self, numero, total, version, nota):
        self.caja(8, 8, ANCHO - 16, ALTO - 16, borde=TINTA, grosor=0.6, radio=0)
        self.texto(15, 20.5, self.titulo, 7, peso=600)
        if nota:
            self.texto(15, 27, nota, 3.4, color=SUAVE)
        x, y = ANCHO - 8 - 118, ALTO - 8 - 17
        self.caja(x, y, 118, 17, grosor=0.5, radio=0)
        self.linea((x + 84, y), (x + 84, y + 17), grosor=0.35)
        self.texto(x + 4, y + 7, "Control de acceso vehicular por matrícula", 3.8, peso=600)
        self.texto(x + 4, y + 13, "Generado desde acceso/hardware/pines.py", 2.9, color=SUAVE)
        self.texto(x + 88, y + 7, f"Lámina {numero} de {total}", 3.6, peso=600)
        self.texto(x + 88, y + 13, f"Versión {version}, A3", 2.9, color=SUAVE)

    def svg(self) -> str:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ANCHO} {ALTO}" width="{ANCHO}mm" height="{ALTO}mm" '
            f"font-family=\"Barlow, 'Segoe UI', Arial, sans-serif\"><title>{escape(self.titulo)}</title>"
            f'<rect width="{ANCHO}" height="{ALTO}" fill="#fff"/>{"".join(self.partes)}</svg>\n'
        )
