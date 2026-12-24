"""Cableado del sistema. Es la única fuente de verdad.

De esta tabla salen los pines que usa el programa, el tablero del panel, el plano
eléctrico y la tabla del manual. Si cambias un cable, cámbialo aquí y ejecuta
`python -m acceso plano` para volver a generar los planos.
"""

from __future__ import annotations

from dataclasses import dataclass

# Conector de 40 pines, igual en todas las Raspberry Pi desde la B+: físico -> función.
CONECTOR: dict[int, str] = {
    1: "3V3", 2: "5V", 3: "GPIO2", 4: "5V", 5: "GPIO3", 6: "GND", 7: "GPIO4", 8: "GPIO14",
    9: "GND", 10: "GPIO15", 11: "GPIO17", 12: "GPIO18", 13: "GPIO27", 14: "GND", 15: "GPIO22", 16: "GPIO23",
    17: "3V3", 18: "GPIO24", 19: "GPIO10", 20: "GND", 21: "GPIO9", 22: "GPIO25", 23: "GPIO11", 24: "GPIO8",
    25: "GND", 26: "GPIO7", 27: "GPIO0", 28: "GPIO1", 29: "GPIO5", 30: "GND", 31: "GPIO6", 32: "GPIO12",
    33: "GPIO13", 34: "GND", 35: "GPIO19", 36: "GPIO16", 37: "GPIO26", 38: "GPIO20", 39: "GND", 40: "GPIO21",
}  # fmt: skip


@dataclass(frozen=True)
class Cable:
    numero: str
    pin: int
    color: str
    componente: str
    terminal: str
    sentido: str  # "alimentación", "entrada" o "salida"
    senal: str
    detalle: str

    @property
    def funcion(self) -> str:
        return CONECTOR[self.pin]

    @property
    def gpio(self) -> int | None:
        return int(self.funcion[4:]) if self.funcion.startswith("GPIO") else None


# Las salidas usan solo GPIO 9 a 27: arrancan con resistencia a tierra, así que nada
# se activa mientras la Raspberry Pi enciende. Los GPIO 0 a 8 arrancan en alto
# (hoja de datos del BCM2835, página 102).
CABLES: tuple[Cable, ...] = (
    Cable("C1", 1, "naranja", "Protoboard", "Riel 3V3", "alimentación", "3V3",
          "Alimenta el receptor de la fotocélula y el contacto de la parada."),
    Cable("C2", 2, "rojo", "Protoboard", "Riel 5V", "alimentación", "5V",
          "Alimenta el ultrasonido, el emisor de la fotocélula, el relé y el zumbador. Nunca el servo."),
    Cable("C3", 6, "negro", "Protoboard", "Riel GND", "alimentación", "GND",
          "Tierra común con la fuente del servo."),
    Cable("C4", 11, "marrón", "Relé", "IN", "salida", "rele",
          "Pulso para una barrera comercial. Módulo compatible con 3,3 V y disparo en alto."),
    Cable("C5", 13, "violeta", "Parada de emergencia", "NC", "entrada", "parada",
          "Contacto normalmente cerrado hacia 3V3, con R4 de 1 kΩ. Cable cortado equivale a parada."),
    Cable("C15", 15, "gris", "Emisor de la fotocélula", "Base Q2", "salida", "emisor",
          "Con R9 de 1 kΩ. Se apaga un instante antes de cada bajada para comprobar que el receptor lo nota."),
    Cable("C6", 16, "amarillo", "Ultrasonido HC-SR04", "TRIG", "salida", "disparo",
          "Pulso de 10 µs que inicia cada medida."),
    Cable("C7", 18, "verde", "Ultrasonido HC-SR04", "ECHO", "entrada", "eco",
          "A través del divisor R1 de 1 kΩ y R2 de 2 kΩ: baja de 5 V a 3,3 V."),
    Cable("C8", 22, "azul", "Fotocélula", "OUT", "entrada", "fotocelula",
          "En alto con el paso libre. R8 de 10 kΩ a 3V3, junto al receptor: con el cable cortado se lee en bajo."),
    Cable("C9", 32, "blanco", "Servo", "Señal", "salida", "servo",
          "PWM de 50 Hz. El servo se alimenta de su propia fuente."),
    Cable("C10", 36, "gris", "Zumbador", "Base Q1", "salida", "zumbador",
          "Con R5 de 1 kΩ a la base del transistor 2N2222."),
    Cable("C11", 37, "amarillo", "Pulsador abrir", "NA", "entrada", "pulsador",
          "Contacto normalmente abierto hacia GND, con R3 de 1 kΩ."),
    Cable("C12", 38, "verde", "Semáforo verde", "Ánodo", "salida", "verde",
          "Con R6 de 330 Ω en serie."),
    Cable("C13", 40, "marrón", "Semáforo rojo", "Ánodo", "salida", "rojo",
          "Con R7 de 330 Ω en serie."),
    Cable("C14", 39, "negro", "Protoboard", "Riel GND", "alimentación", "GND",
          "Segunda tierra, junto al semáforo."),
)  # fmt: skip

SENALES: dict[str, Cable] = {c.senal: c for c in CABLES if c.gpio is not None}


def gpio(senal: str) -> int:
    return SENALES[senal].gpio  # type: ignore[return-value]


def comprobar() -> list[str]:
    """Errores del cableado; una lista vacía significa que es coherente."""
    errores = []
    usados: dict[int, str] = {}
    for c in CABLES:
        if c.pin in usados:
            errores.append(f"{c.numero} y {usados[c.pin]} comparten el pin {c.pin}.")
        usados[c.pin] = c.numero
        if (c.gpio is None) != (c.sentido == "alimentación"):
            errores.append(f"{c.numero}: el pin {c.pin} ({c.funcion}) no sirve como {c.sentido}.")
        if c.sentido == "salida" and c.gpio is not None and not 9 <= c.gpio <= 27:
            errores.append(f"{c.numero}: GPIO{c.gpio} arranca en alto y activaría {c.componente} al encender.")
    if SENALES["servo"].gpio not in (12, 13, 18, 19):
        errores.append("El servo debe ir en un pin con PWM por hardware: GPIO 12, 13, 18 o 19.")
    return errores
