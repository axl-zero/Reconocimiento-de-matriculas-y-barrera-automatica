"""Las cuatro láminas del sistema. El cableado sale de hardware/pines.py."""

from __future__ import annotations

from .. import __version__
from ..config import Config
from ..datos.hoja import COLUMNAS_PLACAS, COLUMNAS_REGISTROS
from ..hardware.pines import CABLES, CONECTOR
from .lamina import COLORES, FONDO, SUAVE, TINTA, TRAZO, Lamina

TOTAL = 4
CABLE = {c.numero: c for c in CABLES}


# 1. Bloques ------------------------------------------------------------------------------------


def bloques() -> Lamina:
    p = Lamina("Diagrama de bloques", 1, TOTAL, __version__, "Qué hace cada parte y qué información pasa entre ellas.")

    def bloque(x, y, ancho, alto, titulo, texto="", relleno=FONDO):
        p.caja(x, y, ancho, alto, relleno=relleno, grosor=0.55, radio=1.2)
        p.texto(x + 4, y + 7, titulo, 4, peso=600)
        if texto:
            p.texto(x + 4, y + 13, texto, 3, color=SUAVE)

    p.texto(18, 42, "En el carril", 4.4, peso=600)
    entradas = (
        ("Cámara", "Imagen de la placa.\nUSB, CSI o RTSP", "video"),
        ("Ultrasonido HC-SR04", "Distancia al vehículo", "C6 y C7"),
        ("Fotocélula", "Algo bajo el brazo", "C8 y C15"),
        ("Parada de emergencia", "Contacto NC: corta y avisa", "C5"),
        ("Pulsador de abrir", "Apertura desde la portería", "C11"),
    )
    for i, (titulo, texto, cable) in enumerate(entradas):
        y = 47 + i * 29
        bloque(18, y, 74, 23, titulo, texto)
        p.flecha((92, y + 11.5), (128, y + 11.5))
        p.texto(110, y + 9.5, cable, 3, "middle", 500)

    p.caja(128, 38, 152, 164, relleno="#fff", grosor=0.8, radio=2)
    p.texto(134, 47, "Raspberry Pi: un solo programa, sin depender de internet", 4.2, peso=600)
    bloque(136, 54, 62, 30, "1. Leer", "Localiza la placa y lee\nsu texto en la propia CPU")
    bloque(210, 54, 62, 30, "2. Confirmar", "Tres lecturas iguales y\nseguras en 2,5 segundos")
    bloque(210, 98, 62, 30, "3. Decidir", "Lista, fechas, horario y\nplacas bloqueadas")
    bloque(136, 98, 62, 30, "Base de datos", "Placas, registros, fotos\ny usuarios (SQLite)")
    bloque(136, 142, 136, 24, "4. Mover la barrera", "Revisa los sensores 20 veces por segundo. Nunca baja si hay algo debajo,\n"
        "y antes de cada bajada comprueba que la fotocélula funcione.")  # fmt: skip
    bloque(
        136, 174, 136, 21, "Panel web", "Muestra la cámara, la decisión y las conexiones. Pide usuario y contraseña."
    )
    p.flecha((198, 69), (210, 69))
    p.flecha((241, 84), (241, 98))
    p.flecha((210, 113), (198, 113), doble=True)
    p.flecha((241, 128), (241, 142))

    p.texto(318, 42, "Lo que mueve o enciende", 4.4, peso=600)
    salidas = (
        ("Servo o relé", "Brazo de la maqueta, o\norden a una barrera real", "C9 o C4"),
        ("Semáforo", "Verde: pasar. Rojo: esperar", "C12 y C13"),
        ("Zumbador", "Avisa a la portería", "C10"),
    )
    for i, (titulo, texto, cable) in enumerate(salidas):
        y = 47 + i * 29
        bloque(318, y, 82, 23, titulo, texto)
        p.linea((272, 154), (296, 154), (296, y + 11.5), grosor=0.45)
        p.flecha((296, y + 11.5), (318, y + 11.5))
        p.texto(307, y + 9.5, cable, 3, "middle", 500)

    p.texto(318, 144, "Por la red", 4.4, peso=600)
    bloque(318, 149, 82, 23, "Navegador", "Celular o computador de la\nportería, en la red local")
    bloque(318, 178, 82, 23, "Google Sheets, opcional", "Lista compartida y copia\nde los registros")
    p.flecha((272, 181), (304, 181), (304, 160.5), (318, 160.5), doble=True)
    p.flecha((280, 189.5), (318, 189.5), doble=True, trazos="1.6 1.2")

    p.texto(18, 217, "Alimentación", 4.4, peso=600)
    bloque(18, 222, 90, 26, "Fuente de la Raspberry Pi", "5 V y 3 A por USB-C (Pi 4).\nTambién alimenta los sensores.")
    bloque(116, 222, 90, 26, "Fuente del servo", "5 V y 3 A, separada. Solo comparte\nla tierra con la Raspberry Pi.")
    p.texto(216, 217, "Si algo falla", 4.4, peso=600)
    p.texto(216, 227, "Sin internet: el acceso sigue igual y los registros se envían después.\n"
            "Sin cámara o sin lectura: decide el portero con el panel o el pulsador.\n"
            "Sin ultrasonido: la cámara sigue detectando los vehículos.\n"
            "Sin fotocélula: la barrera abre, pero se queda arriba.", 3.3)  # fmt: skip
    return p


# 2. Plano eléctrico ----------------------------------------------------------------------------------

PASO, Y0 = 8.6, 48.0


def _y_pin(pin: int) -> float:
    return Y0 + (pin - 1) // 2 * PASO


def electrico() -> Lamina:
    p = Lamina("Plano eléctrico", 2, TOTAL, __version__,
               "Cada cable lleva su número y su color real. Los triángulos son conexiones a los rieles de la protoboard.")  # fmt: skip
    _conector(p)
    destinos = {
        "C1": (124, 40), "C4": (124, 74), "C5": (124, 118),
        "C15": (124, 152), "C11": (124, 206), "C14": (124, 226),
        "C2": (296, 40), "C3": (296, 54), "C6": (296, 76), "C7": (296, 88), "C8": (296, 125),
        "C9": (296, 156), "C10": (296, 206), "C12": (296, 236), "C13": (296, 250),
    }  # fmt: skip
    assert set(destinos) == set(CABLE), "Falta dibujar algún cable"
    for izquierda in (True, False):
        _enrutar(p, {n: d for n, d in destinos.items() if (d[0] < 210) is izquierda}, izquierda)

    # Lado izquierdo
    p.linea((124, 40), (114, 40), grosor=0.5)
    p.riel(114, 40, "3V3")
    p.texto(108, 38, "Riel 3V3 de la\nprotoboard", 2.8, "end", color=SUAVE)

    p.modulo(66, 62, 40, 32, "Relé", {"VCC": 67, "IN": 74, "GND": 88}, "derecha", "3,3 V, activo\nen alto")
    p.linea((106, 74), (124, 74), grosor=0.5)
    p.linea((106, 67), (112, 67), grosor=0.5)
    p.riel(112, 67, "5V")
    p.linea((106, 88), (112, 88), grosor=0.5)
    p.masa(112, 88)
    p.modulo(16, 66, 32, 26, "Barrera\ncomercial", {"ABRIR": 72, "COM": 86}, "derecha")
    for y, nombre in ((72, "NA"), (86, "COM")):
        p.linea((48, y), (66, y), grosor=0.5, trazos="1.4 1")
        p.circulo(66, y, 1)
        p.texto(68.4, y + 1, nombre, 2.8, peso=600)
    p.texto(16, 98, "Opcional: entrada de contacto seco\nde la central, sin voltaje del Pi.", 2.7, color=SUAVE)

    p.texto(16, 113, "Parada de emergencia", 3.2, peso=600)
    p.texto(16, 117.4, "Seta con enclavamiento,\ndos contactos NC", 2.7, color=SUAVE)
    p.linea((58, 118), (63, 118), grosor=0.5)
    p.riel(58, 118, "3V3")
    p.contacto(72, 118, 18, cerrado=True, nombre="contacto 1, NC")
    p.linea((81, 118), (90, 118), grosor=0.5)
    p.resistencia((90, 118), (124, 118), "R4 1 kΩ")

    p.modulo(16, 131, 44, 24, "Emisor de la\nfotocélula", {"V+": 136, "GND": 147}, "derecha")
    p.linea((60, 136), (68, 136), grosor=0.5)
    p.riel(68, 136, "5V")
    p.linea((60, 147), (89, 147), (89, 148.6), grosor=0.5)
    p.transistor(93, 152, "Q2 2N2222", lado=-1)
    p.linea((89, 155.4), (89, 158), grosor=0.5)
    p.masa(89, 158)
    p.resistencia((124, 152), (95.7, 152), "R9 1 kΩ")
    p.texto(
        16,
        160,
        "Va al otro lado del carril.\nEl programa lo apaga un instante\nantes de cada bajada.",
        2.7,
        color=SUAVE,
    )

    p.texto(16, 202, "Pulsador de abrir", 3.2, peso=600)
    p.texto(16, 206.4, "Contacto NA, en la portería", 2.7, color=SUAVE)
    p.linea((58, 206), (63, 206), grosor=0.5)
    p.masa(58, 206)
    p.contacto(72, 206, 18, cerrado=False, nombre="NA")
    p.linea((81, 206), (90, 206), grosor=0.5)
    p.resistencia((90, 206), (124, 206), "R3 1 kΩ")

    p.linea((124, 226), (114, 226), grosor=0.5)
    p.masa(114, 226)
    p.texto(108, 226, "Riel GND de la\nprotoboard", 2.8, "end", color=SUAVE)

    p.caja(16, 239, 108, 42, relleno=FONDO, borde=TRAZO, radio=1.2)
    p.texto(20, 246, "Antes de conectar", 3.6, peso=600)
    p.texto(20, 252, "Arma todo con las dos fuentes desconectadas.\n"
            "El servo nunca se alimenta del pin de 5V: al arrancar pide más\n"
            "corriente de la que ese pin puede dar y el Pi se reinicia.\n"
            "Los pines GPIO soportan 3,3 V. Sin R1 y R2, el ECHO los daña.\n"
            "La cámara va aparte: a un puerto USB o al conector CSI.\n"
            "La Raspberry Pi se alimenta por su USB-C, con 5 V y 3 A.\n"
            "Une las tierras: Pi, protoboard y fuente del servo.", 2.9)  # fmt: skip

    # Lado derecho
    p.linea((296, 40), (306, 40), grosor=0.5)
    p.riel(306, 40, "5V")
    p.texto(312, 39, "Riel 5V: ultrasonido, emisor, relé y zumbador", 2.8, color=SUAVE)
    p.linea((296, 54), (306, 54), grosor=0.5)
    p.masa(306, 54)
    p.texto(312, 55, "Riel GND, unido a la fuente del servo", 2.8, color=SUAVE)

    p.modulo(360, 65, 42, 38, "Ultrasonido\nHC-SR04", {"VCC": 69, "TRIG": 76, "ECHO": 88, "GND": 98})
    p.linea((296, 76), (360, 76), grosor=0.5)
    p.linea((296, 88), (318, 88), grosor=0.5)
    p.resistencia((318, 88), (360, 88), "R1 1 kΩ")
    p.nodo(318, 88)
    p.resistencia((318, 88), (318, 104), "R2 2 kΩ", lado=-1)
    p.masa(318, 104)
    p.linea((360, 69), (352, 69), grosor=0.5)
    p.riel(352, 69, "5V")
    p.linea((360, 98), (352, 98), grosor=0.5)
    p.masa(352, 98)

    p.modulo(360, 108, 42, 32, "Receptor de la\nfotocélula", {"V+": 112, "OUT": 125, "GND": 136})
    p.linea((296, 125), (360, 125), grosor=0.5)
    p.linea((360, 112), (346, 112), grosor=0.5)
    p.riel(346, 112, "3V3")
    p.nodo(346, 112)
    p.resistencia((346, 125), (346, 112), "R8 10 kΩ", lado=-1)
    p.nodo(346, 125)
    p.texto(296, 132, "R8 va junto al receptor: así un cable\ncortado se lee como obstáculo.", 2.7, color=SUAVE)
    p.linea((360, 136), (352, 136), grosor=0.5)
    p.masa(352, 136)

    p.modulo(360, 151, 42, 33, "Servo", {"Señal": 156, "V+": 168, "GND": 180}, nota="SG90 o\nMG996R")
    p.linea((296, 156), (360, 156), grosor=0.5)
    p.modulo(296, 164, 25, 20, "Fuente\n5 V, 3 A", {"+": 168, "–": 180}, "derecha")
    p.contacto(333, 168, 16, cerrado=True)
    p.texto(333, 161, "parada, contacto 2, NC", 2.7, "middle", 500)
    p.linea((321, 168), (325, 168), color=TINTA, grosor=0.5)
    p.linea((341, 168), (360, 168), grosor=0.5)
    p.linea((321, 180), (360, 180), grosor=0.5)
    p.condensador(349, 168, 180, "")
    p.nodo(349, 168)
    p.nodo(349, 180)
    p.nodo(330, 180)
    p.masa(330, 180)
    p.texto(343.5, 190, "Condensador de 470 µF y 16 V, junto al servo", 2.7, "middle", 500)

    p.linea((296, 206), (300, 206), grosor=0.5)
    p.resistencia((300, 206), (325.3, 206), "R5 1 kΩ")
    p.transistor(328, 206, "Q1 2N2222")
    p.linea((332, 209.4), (332, 214), grosor=0.5)
    p.masa(332, 214)
    # Q1 conecta a tierra el negativo del zumbador; D1 absorbe el pico de tensión al apagarlo.
    p.linea((332, 202.6), (332, 199), (372, 199), grosor=0.5)
    p.modulo(372, 195, 30, 20, "Zumbador", {"–": 199, "+": 211}, nota="activo, 5 V")
    p.linea((372, 211), (352, 211), grosor=0.5)
    p.linea((358, 199), (358, 203.4), grosor=0.5)
    p.linea((358, 206.6), (358, 211), grosor=0.5)
    p.diodo(358, 205, "D1")
    p.nodo(358, 199)
    p.nodo(358, 211)
    p.riel(352, 211, "5V", "abajo")
    return p


def _conector(p: Lamina) -> None:
    usados = {c.pin: c for c in CABLES}
    alto = 19 * PASO
    p.texto(210, Y0 - 11.5, "Raspberry Pi, conector de 40 pines", 3.6, "middle", 600)
    p.texto(210, Y0 - 7.2, "Puertos USB hacia abajo", 2.8, "middle", color=SUAVE)
    p.caja(197, Y0 - 5, 26, alto + 10, relleno="#1c2327", radio=1.5)
    for pin, funcion in CONECTOR.items():
        izquierda = pin % 2 == 1
        x, y = (204 if izquierda else 216), _y_pin(pin)
        c = usados.get(pin)
        relleno = "#fff" if c else "#4a565d"
        if pin == 1:
            p.caja(x - 3, y - 3, 6, 6, relleno=relleno, borde="none", radio=0.5)
        else:
            p.circulo(x, y, 3, relleno=relleno, borde="none")
        p.texto(x, y + 1.05, str(pin), 3, "middle", 600, color=TINTA if c else "#d5dcdf")
        p.texto(194 if izquierda else 226, y - 1.3 if c else y + 1, funcion, 2.7, "end" if izquierda else "start",
                600 if c else 400, color=TINTA if c else TRAZO)  # fmt: skip


def _enrutar(p: Lamina, destinos: dict[str, tuple[float, float]], izquierda: bool) -> None:
    """Lleva cada cable de su pin a su destino sin cruces.

    Los pines y los destinos siguen el mismo orden de arriba abajo. Con eso basta con
    que los cables que suben ocupen canales cada vez más lejanos, y los que bajan, al revés.
    """
    s = -1 if izquierda else 1
    orden = sorted(destinos, key=lambda n: _y_pin(CABLE[n].pin))
    alturas = [destinos[n][1] for n in orden]
    assert alturas == sorted(alturas), "Los destinos deben respetar el orden de los pines"
    suben = [n for n in orden if destinos[n][1] < _y_pin(CABLE[n].pin)]
    bajan = [n for n in orden if n not in suben]
    canal = {n: i for i, n in enumerate(suben)} | {n: i for i, n in enumerate(reversed(bajan))}
    for n in orden:
        c = CABLE[n]
        x0, y0 = 210 + s * 13, _y_pin(c.pin)
        x1, y1 = destinos[n]
        xc = 210 + s * (31 + canal[n] * 6)
        p.cable((x0, y0), (xc, y0), (xc, y1), (x1, y1), color=c.color)
        p.etiqueta(x1 - s * 9, y1, n)


def _semaforo(p: Lamina) -> None:
    for y, r, color, nombre in (
        (236, "R6 330 Ω", COLORES["verde"], "LED verde"),
        (250, "R7 330 Ω", COLORES["rojo"], "LED rojo"),
    ):
        p.linea((296, y), (300, y), grosor=0.5)
        p.resistencia((300, y), (326, y), r)
        p.linea((326, y), (340, y), grosor=0.5)
        p.led(342, y, color)
        p.linea((344, y), (356, y), grosor=0.5)
        p.masa(356, y)
        p.texto(362, y + 1, f"{nombre}. La patilla larga\nva hacia la resistencia.", 2.8, color=SUAVE)


# 3. Montaje ----------------------------------------------------------------------------------------------


def montaje() -> Lamina:
    p = Lamina(
        "Plano de montaje",
        3,
        TOTAL,
        __version__,
        "Medidas de la maqueta en milímetros y referencia para un carril real en metros.",
    )

    # Planta de la maqueta: 1 mm del dibujo son 3 mm reales.
    e = 1 / 3
    x0, y0 = 24, 52
    p.texto(x0, y0 - 8, "Maqueta, vista desde arriba (escala 1:3)", 4.2, peso=600)
    p.caja(x0, y0, 600 * e, 400 * e, relleno="#eef1f1", radio=0)
    via_y, via_h = y0 + 40 * e, 300 * e
    p.caja(x0, via_y, 600 * e, via_h, relleno="#c9d0d2", borde="none", radio=0)
    p.linea((x0, via_y + via_h / 2), (x0 + 600 * e, via_y + via_h / 2), color="#fff", grosor=0.6, trazos="5 4")
    eje_x = x0 + 400 * e
    p.linea((x0 + 340 * e, via_y), (x0 + 340 * e, via_y + via_h), color="#fff", grosor=1.4)
    p.texto(x0 + 334 * e, via_y + 6, "Línea de detención", 2.8, "end")
    p.caja(x0 + 90 * e, via_y + 100 * e, 240 * e, 100 * e, relleno="#fff", borde=SUAVE, radio=5)
    p.texto(x0 + 210 * e, via_y + via_h / 2 - 2, "Automóvil a escala 1:18", 3, "middle", color=SUAVE)
    p.flecha((x0 + 12 * e, via_y + via_h / 2 + 8), (x0 + 78 * e, via_y + via_h / 2 + 8), color=SUAVE)
    p.caja(eje_x - 10, via_y + via_h, 20, 20, relleno="#d86f2c", radio=0.8)
    p.texto(eje_x, via_y + via_h + 11, "Pedestal", 2.9, "middle", 600, color="#fff")
    # El haz va en el mismo plano vertical que el brazo: desplazado, dejaría una franja sin vigilar.
    p.caja(eje_x - 3, via_y - 12, 6, 5, relleno=TINTA, borde="none", radio=0.5)
    p.caja(eje_x - 3, via_y + via_h - 1, 6, 5, relleno=TINTA, borde="none", radio=0.5)
    p.linea((eje_x, via_y - 7), (eje_x, via_y - 3), color="#e0352b", grosor=0.4, trazos="1.2 1")
    p.linea((eje_x, via_y + via_h + 3), (eje_x, via_y - 2), color=COLORES["rojo"], grosor=2.2)
    p.linea((eje_x, via_y + via_h + 3), (eje_x, via_y - 2), color="#fff", grosor=1.2, trazos="4 5")
    p.texto(eje_x + 6, via_y - 7.5, "Fotocélula, justo debajo del brazo", 2.8)
    p.caja(eje_x - 15, via_y + via_h + 2, 5, 14, relleno=COLORES["azul"], borde="none", radio=0.5)
    p.texto(eje_x - 17, via_y + via_h + 9, "Ultrasonido, girado 15°\nhacia el vehículo", 2.8, "end")
    p.caja(x0 + 560 * e, via_y + via_h / 2 - 5, 9, 10, relleno=TINTA, borde="none", radio=0.8)
    p.texto(x0 + 590 * e, via_y + via_h / 2 - 7, "Cámara, a 80 mm de altura", 2.8, "end", 600)
    p.cota((x0, y0 + 400 * e), (x0 + 600 * e, y0 + 400 * e), "600", 13)
    p.cota((x0 + 340 * e, y0 + 400 * e), (eje_x, y0 + 400 * e), "60", 5.5)
    p.cota((eje_x, y0 + 400 * e), (x0 + 560 * e, y0 + 400 * e), "160", 5.5)
    p.cota((x0, via_y), (x0, via_y + via_h), "300", -6)

    # Alzado de la maqueta
    ax, ay = 24, 254
    p.texto(ax, 211, "Maqueta, vista de frente (escala 1:3)", 4.2, peso=600)
    p.linea((ax, ay), (ax + 170, ay), grosor=0.8)
    p.caja(ax + 120, ay - 100 * e, 20, 100 * e, relleno="#d86f2c", radio=0.8)
    ex, ey = ax + 130, ay - 85 * e
    p.linea((ex, ey), (ex - 320 * e, ey), color=COLORES["rojo"], grosor=2.6)
    p.linea((ex, ey), (ex - 320 * e, ey), color="#fff", grosor=1.4, trazos="4 5")
    p.circulo(ex, ey, 2.4, relleno=TINTA)
    p.linea((ex, ey - 5), (ex, ey - 26), color=TRAZO, grosor=0.4, trazos="1.4 1.2")
    p.texto(ex + 2.5, ey - 20, "Abierta, 90°", 2.8, color=SUAVE)
    p.caja(ax + 15, ay - 30 * e, 5, 10, relleno=TINTA, borde="none", radio=0.5)
    p.linea((ax + 20, ay - 25 * e), (ax + 120, ay - 25 * e), color="#e0352b", grosor=0.4, trazos="1.2 1")
    p.texto(ax + 70, ay - 25 * e - 2, "Haz de la fotocélula", 2.8, "middle", color=SUAVE)
    p.cota((ex, ay), (ex - 320 * e, ay), "320", 6)
    p.cota((ax + 140, ay), (ax + 140, ey), "85", 8)
    p.cota((ax, ay), (ax, ay - 25 * e), "25", -4)

    # Referencia real
    rx, ry = 244, 132
    p.texto(rx, 44, "Carril real, vista de lado (referencia)", 4.2, peso=600)
    p.linea((rx, ry), (rx + 156, ry), grosor=0.8)
    m = 22  # 1 m real son 22 mm del dibujo
    barrera = rx + 88
    p.caja(barrera - 4, ry - 1.0 * m, 8, 1.0 * m, relleno="#d86f2c", radio=0.8)
    p.circulo(barrera, ry - 0.9 * m, 1.8, relleno=TINTA)
    p.texto(barrera + 6, ry - 10, "Barrera", 2.9, peso=600)
    alto_v = 1.45 * m
    frente = barrera - 1.5 * m
    p.poligono((frente - 52, ry - 6), (frente - 52, ry - 20), (frente - 46, ry - 22), (frente - 38, ry - alto_v), (frente - 20, ry - alto_v),
               (frente - 11, ry - 20), (frente, ry - 17), (frente, ry - 6), relleno="#e3e8e9", borde=SUAVE, grosor=0.4)  # fmt: skip
    for rueda in (-41, -11):
        p.circulo(frente + rueda, ry - 5.5, 5.5, relleno="#3a444a")
    p.caja(frente - 0.8, ry - 0.55 * m, 1.6, 3.6, relleno="#f7c600", radio=0.2)
    cam = barrera + 2.0 * m
    p.linea((cam, ry), (cam, ry - 2.0 * m), grosor=0.9)
    p.caja(cam - 5, ry - 2.0 * m - 5, 9, 5, relleno=TINTA, borde="none", radio=0.8)
    p.texto(cam, ry - 2.0 * m - 7, "Cámara", 2.9, "middle", 600)
    p.linea((cam - 5, ry - 2.0 * m - 2.5), (frente + 1, ry - 0.48 * m), color=TRAZO, grosor=0.35, trazos="2 1.4")
    p.cota((frente, ry), (barrera, ry), "1,5 m", 6)
    p.cota((barrera, ry), (cam, ry), "2,0 m", 6)
    p.cota((frente, ry), (cam, ry), "3,5 m en el suelo, 3,8 m hasta la placa", 13)
    p.cota((cam, ry), (cam, ry - 2.0 * m), "2,0 m", 7)

    p.texto(rx, 160, "Tamaño de la placa en la imagen", 4.2, peso=600)
    p.texto(
        rx,
        165.5,
        "Calculado para 1280 píxeles de ancho y un lente de 60°. El sistema descarta las de menos de 70; apunta a 90.",
        2.9,
        color=SUAVE,
    )
    filas = [
        ("Distancia", "2 m", "3 m", "4 m", "5 m", "6 m"),
        ("Ancho de la placa", *[f"{1108 * 0.33 / d:.0f} px" for d in (2, 3, 4, 5, 6)]),
    ]
    for i, fila in enumerate(filas):
        for j, celda in enumerate(fila):
            x = rx + (0 if j == 0 else 34 + (j - 1) * 24)
            p.caja(
                x,
                169 + i * 8,
                34 if j == 0 else 24,
                8,
                relleno=FONDO if i == 0 else "#fff",
                borde=TRAZO,
                grosor=0.25,
                radio=0,
            )
            p.texto(
                x + (3 if j == 0 else 12),
                174.4 + i * 8,
                celda,
                3,
                "start" if j == 0 else "middle",
                600 if i == 0 or j == 0 else 400,
            )

    p.texto(rx, 197, "¿Aguanta el servo?", 4.2, peso=600)
    p.texto(rx, 203.5, "Esfuerzo en el eje = peso del brazo × mitad de su largo.\n"
            "Brazo de la maqueta: 10 g y 32 cm necesitan 0,16 kg·cm. Un SG90 da 1,8 kg·cm, once veces más.\n"
            "Brazo de 60 cm y 60 g: 1,8 kg·cm. El SG90 ya no sirve; usa un MG996R y un contrapeso.\n"
            "Barrera real de 3 m: no uses servos. Conecta el relé a una barrera comercial, que trae\n"
            "motor, resorte y protecciones propias.", 3.1)  # fmt: skip
    p.texto(rx, 236, "Al colocar la cámara", 4.2, peso=600)
    p.texto(rx, 242.5, "La línea de visión no debe cruzar el brazo cerrado: por encima en un carril real,\n"
        "por debajo en la maqueta.\n"
            "Mantén la desviación por debajo de 30° en horizontal y en vertical.\n"
            "De noche, ilumina la placa de lado: una luz de frente la quema.\n"
        "En la maqueta, una cámara de foco fijo necesita más distancia: aléjala hasta ver nítida la placa.", 3.1)  # fmt: skip
    return p


# 4. Hoja y red -----------------------------------------------------------------------------------------------


def hoja_y_red() -> Lamina:
    cfg = Config()
    p = Lamina(
        "Hoja de cálculo y red",
        4,
        TOTAL,
        __version__,
        "Qué se crea en Google, qué columnas lee el sistema y qué puertos usa.",
    )

    p.texto(18, 42, "Preparar Google una sola vez", 4.4, peso=600)
    pasos = (
        ("Proyecto", "Crea un proyecto en\nGoogle Cloud."),
        ("API", "Activa «Google\nSheets API»."),
        ("Cuenta de servicio", "Créala sin asignarle\nningún rol."),
        ("Clave", "Descarga la clave JSON\ny guárdala en el Pi."),
        ("Permiso", "Comparte la hoja con el\ncorreo de la cuenta."),
    )
    for i, (titulo, texto) in enumerate(pasos):
        x = 18 + i * 77.5
        p.caja(x, 47, 70, 30, relleno=FONDO, grosor=0.5, radio=1.2)
        p.circulo(x + 7, 55, 4, relleno=TINTA, borde="none")
        p.texto(x + 7, 56.4, str(i + 1), 4, "middle", 600, color="#fff")
        p.texto(x + 14, 56.4, titulo, 3.9, peso=600)
        p.texto(x + 5, 66, texto, 3.1, color=SUAVE)
        if i < len(pasos) - 1:
            p.flecha((x + 70, 62), (x + 77.5, 62))

    def tabla(y, nombre, nota, columnas, ejemplo, obligatorias):
        p.texto(18, y, f"Pestaña «{nombre}»", 4.2, peso=600)
        p.texto(18, y + 5.5, nota, 3.1, color=SUAVE)
        ancho = 384 / len(columnas)
        for j, (col, valor) in enumerate(zip(columnas, ejemplo, strict=True)):
            x = 18 + j * ancho
            p.caja(x, y + 9, ancho, 5.5, relleno="#e3e8e9", borde=TRAZO, grosor=0.25, radio=0)
            p.texto(x + ancho / 2, y + 13, chr(65 + j), 2.8, "middle", color=SUAVE)
            p.caja(
                x,
                y + 14.5,
                ancho,
                8,
                relleno="#dff0e6" if col in obligatorias else "#fff",
                borde=TRAZO,
                grosor=0.25,
                radio=0,
            )
            p.texto(x + 2, y + 19.9, col, 3.1, peso=600)
            p.caja(x, y + 22.5, ancho, 8, borde=TRAZO, grosor=0.25, radio=0)
            p.texto(x + 2, y + 27.9, valor, 2.9)

    tabla(92, cfg.hoja.pestana_placas, "La escribe una persona. En verde, la única columna obligatoria. Vacío significa sin límite. "
          "Días: de 0, lunes, a 6, domingo.", COLUMNAS_PLACAS,
          ("ABC123", "Apartamento 402", "Residente", "01/01/2027", "31/12/2027", "01234", "07:00", "18:00", "no"), {"placa"})  # fmt: skip
    tabla(134, cfg.hoja.pestana_registros, "La escribe el sistema. En verde, las tres columnas de la primera versión, que se conservan. "
          "El id evita filas repetidas.", COLUMNAS_REGISTROS,
          ("2027-01-15 07:42:10", "ABC123", "AUTORIZADO", "Residente", "automático", "0.98", "", "5f2c…"), {"fecha", "placa", "estado"})  # fmt: skip

    p.texto(18, 182, "Red", 4.4, peso=600)

    def bloque(x, ancho, titulo, texto):
        p.caja(x, 190, ancho, 30, relleno=FONDO, grosor=0.55, radio=1.2)
        p.texto(x + 4, 198, titulo, 3.9, peso=600)
        p.texto(x + 4, 204.5, texto, 3, color=SUAVE)

    bloque(18, 76, "Celular o computador", "Navegador. Usuario y\ncontraseña del panel.")
    bloque(150, 88, "Raspberry Pi", f"Panel en el puerto {cfg.web.puerto}.\nIP fija reservada en el router.")
    bloque(314, 88, "Google", "sheets.googleapis.com\noauth2.googleapis.com")
    p.flecha((94, 205), (150, 205), doble=True)
    p.texto(122, 202.5, "HTTPS, red local", 3, "middle", 500)
    p.flecha((238, 205), (314, 205))
    p.texto(276, 202.5, "HTTPS 443, solo de salida", 3, "middle", 500)
    p.texto(
        150,
        226,
        "No abras puertos del router hacia la Raspberry Pi. Para entrar desde fuera, usa una red privada (VPN).",
        3.1,
    )

    p.texto(18, 240, "Qué pasa con cada dato", 4.4, peso=600)
    p.texto(18, 247, f"Cada {cfg.hoja.cada_s:.0f} segundos se envían los registros pendientes y se vuelve a leer la lista.\n"
            "Si la hoja falla o alguien borra su encabezado, se conserva la última lista buena.\n"
            f"Las fotos nunca salen del equipo. Se borran a los {cfg.retencion.dias_fotos} días, y los registros a los {cfg.retencion.dias_registros}.", 3.3)  # fmt: skip
    return p


def todas() -> dict[str, Lamina]:
    plano = electrico()
    _semaforo(plano)
    return {"1-bloques": bloques(), "2-electrico": plano, "3-montaje": montaje(), "4-hoja-y-red": hoja_y_red()}
