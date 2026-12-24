"""Formatos de matrícula colombianos y corrección de confusiones típicas del OCR."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Formato:
    nombre: str
    # L = letra, N = número, cualquier otro carácter es literal.
    patron: str
    # Un formato corto coincide con una lectura incompleta de otro más largo:
    # «ABC12» es una moto antigua, pero también «ABC123» sin el último dígito.
    # Esos casos nunca abren la barrera sin que lo confirme una persona.
    ambiguo: bool = False

    def coincide(self, texto: str) -> bool:
        return bool(re.fullmatch(self.patron.replace("N", "[0-9]").replace("L", "[A-Z]"), texto))


FORMATOS = (
    Formato("Automóvil", "LLLNNN"),
    Formato("Motocicleta", "LLLNNL"),
    Formato("Motocarro", "NNNLLL"),
    Formato("Remolque", "[RS]NNNNN"),
    Formato("Diplomático", "(?:CD|CC|MI|OI|AT)NNNN"),
    Formato("Importación temporal", "TNNNN", ambiguo=True),
    Formato("Motocicleta antigua", "LLLNN", ambiguo=True),
)

A_NUMERO = str.maketrans("OQDILZSBG", "000112586")
A_LETRA = str.maketrans("0125688", "OIZSGBB")


@dataclass(frozen=True)
class Placa:
    texto: str
    formato: str
    exacta: bool
    ambigua: bool

    @property
    def legible(self) -> str:
        return separar(self.texto)


def normalizar(texto: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (texto or "").upper())


def separar(texto: str) -> str:
    """Agrega el punto central que llevan las placas: ABC123 pasa a ser ABC·123."""
    corte = 1 if re.fullmatch(r"[RST]\d{4,5}", texto) else 2 if re.fullmatch(r"[A-Z]{2}\d{4}", texto) else 3
    return f"{texto[:corte]}·{texto[corte:]}" if len(texto) > corte else texto


def _clasificar(texto: str) -> Formato | None:
    return next((f for f in FORMATOS if f.coincide(texto)), None)


def interpretar(texto: str) -> Placa | None:
    """Convierte texto del OCR en una placa válida, o None si no encaja.

    Si no coincide tal cual, prueba a corregir confusiones de forma (O/0, I/1, B/8...)
    según qué posiciones deben ser letras y cuáles números. Solo acepta la corrección
    si hay una única posible, y la marca como no exacta.
    """
    limpio = normalizar(texto)
    formato = _clasificar(limpio)
    if formato:
        return Placa(limpio, formato.nombre, True, formato.ambiguo)
    if len(limpio) != 6:
        return None
    posibles = {}
    for molde in ("LLLNNN", "LLLNNL", "NNNLLL"):
        corregido = "".join(
            c.translate(A_LETRA if tipo == "L" else A_NUMERO) for c, tipo in zip(limpio, molde, strict=True)
        )
        cambios = sum(a != b for a, b in zip(limpio, corregido, strict=True))
        encontrado = _clasificar(corregido)
        if encontrado and cambios <= 2:
            posibles.setdefault(cambios, set()).add((corregido, encontrado.nombre))
    if not posibles:
        return None
    mejores = posibles[min(posibles)]
    if len(mejores) != 1:
        return None
    corregido, nombre = mejores.pop()
    return Placa(corregido, nombre, False, False)


def parecida(texto: str, conocidas: list[str] | set[str]) -> str | None:
    """Placa conocida que difiere en un solo carácter. Es una pista para el operador, nunca abre."""
    iguales = [c for c in conocidas if len(c) == len(texto) and sum(a != b for a, b in zip(c, texto, strict=True)) == 1]
    return iguales[0] if len(iguales) == 1 else None
