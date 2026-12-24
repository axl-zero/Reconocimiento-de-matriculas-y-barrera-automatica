"""Configuración del sistema: valores por defecto, archivo TOML y validación."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVO_POR_DEFECTO = RAIZ / "configuracion.toml"


class ErrorConfiguracion(ValueError):
    """La configuración no se puede usar; el mensaje dice qué corregir."""


@dataclass(frozen=True)
class Camara:
    fuente: str = "simulada"
    ancho: int = 1280
    alto: int = 720
    # Parte útil de la imagen: arriba, abajo, izquierda, derecha (0 a 1).
    zona: tuple[float, float, float, float] = (0.0, 1.0, 0.0, 1.0)


@dataclass(frozen=True)
class Lectura:
    detector: str = "yolo-v9-t-384-license-plate-end2end"
    ocr: str = "cct-xs-v2-global-model"
    confianza_detector: float = 0.35
    confianza_minima: float = 0.80
    # Con placas más pequeñas aparecen lecturas equivocadas que parecen seguras.
    ancho_minimo_px: int = 70
    lecturas_iguales: int = 3
    ventana_s: float = 2.5
    hilos: int = 2


@dataclass(frozen=True)
class Barrera:
    actuador: str = "servo"
    angulo_cerrada: float = 0.0
    angulo_abierta: float = 90.0
    segundos_movimiento: float = 1.2
    espera_minima_s: float = 3.0
    libre_para_cerrar_s: float = 1.5
    espera_maxima_s: float = 20.0
    alerta_abierta_s: float = 60.0
    pulso_rele_s: float = 0.8


@dataclass(frozen=True)
class Sensores:
    presencia_cm: float = 120.0
    alcance_cm: float = 400.0
    sin_eco_s: float = 1.5


@dataclass(frozen=True)
class Hoja:
    activa: bool = False
    id: str = ""
    credenciales: str = "credenciales-google.json"
    pestana_placas: str = "placas_autorizadas"
    pestana_registros: str = "registros"
    cada_s: float = 60.0


@dataclass(frozen=True)
class Web:
    host: str = "127.0.0.1"
    puerto: int = 8080
    horas_sesion: float = 12.0
    # Certificado y llave para servir por HTTPS; vacíos significa HTTP.
    certificado: str = ""
    llave: str = ""


@dataclass(frozen=True)
class Retencion:
    dias_fotos: int = 30
    dias_registros: int = 365
    max_mb_fotos: int = 1000


@dataclass(frozen=True)
class Config:
    modo: str = "simulado"
    nombre: str = "Portería principal"
    zona_horaria: str = "America/Bogota"
    carpeta_datos: str = "datos"
    camara: Camara = field(default_factory=Camara)
    lectura: Lectura = field(default_factory=Lectura)
    barrera: Barrera = field(default_factory=Barrera)
    sensores: Sensores = field(default_factory=Sensores)
    hoja: Hoja = field(default_factory=Hoja)
    web: Web = field(default_factory=Web)
    retencion: Retencion = field(default_factory=Retencion)

    @property
    def simulado(self) -> bool:
        return self.modo == "simulado"

    @property
    def zona(self) -> ZoneInfo:
        return ZoneInfo(self.zona_horaria)

    @property
    def datos(self) -> Path:
        return self.ruta(self.carpeta_datos)

    @staticmethod
    def ruta(valor: str) -> Path:
        """Las rutas relativas se cuentan desde la raíz del proyecto."""
        ruta = Path(valor).expanduser()
        return ruta if ruta.is_absolute() else RAIZ / ruta


def _construir(clase, datos: dict, donde: str = ""):
    conocidos = {f.name: f for f in fields(clase)}
    sobran = sorted(set(datos) - set(conocidos))
    if sobran:
        raise ErrorConfiguracion(
            f"No reconozco {', '.join(donde + s for s in sobran)}. Opciones válidas: {', '.join(sorted(conocidos))}."
        )
    valores = {}
    for nombre, valor in datos.items():
        defecto = conocidos[nombre].default
        fabrica = conocidos[nombre].default_factory
        if callable(fabrica) and is_dataclass(fabrica):
            if not isinstance(valor, dict):
                raise ErrorConfiguracion(f"[{nombre}] debe ser una sección.")
            valores[nombre] = _construir(fabrica, valor, f"{nombre}.")
            continue
        if isinstance(defecto, bool):
            correcto = isinstance(valor, bool)
        elif isinstance(defecto, float):
            correcto = isinstance(valor, (int, float)) and not isinstance(valor, bool)
            valor = float(valor) if correcto else valor
        elif isinstance(defecto, int):
            correcto = isinstance(valor, int) and not isinstance(valor, bool)
        elif isinstance(defecto, tuple):
            correcto = isinstance(valor, list) and len(valor) == len(defecto)
            valor = tuple(float(v) for v in valor) if correcto else valor
        else:
            correcto = isinstance(valor, str)
        if not correcto:
            raise ErrorConfiguracion(f"{donde}{nombre} tiene un valor no válido: {valor!r}. Ejemplo: {defecto!r}.")
        valores[nombre] = valor
    return clase(**valores)


def validar(cfg: Config) -> Config:
    """Rechaza combinaciones que harían el sistema inseguro o inservible."""

    def exige(condicion: bool, mensaje: str) -> None:
        if not condicion:
            raise ErrorConfiguracion(mensaje)

    exige(cfg.modo in ("simulado", "real"), 'modo debe ser "simulado" o "real".')
    exige(cfg.barrera.actuador in ("servo", "rele"), 'barrera.actuador debe ser "servo" o "rele".')
    exige(
        cfg.modo == "simulado" or cfg.camara.fuente != "simulada",
        'En modo "real" indica una cámara: "usb:0", "csi" o una dirección "rtsp://...".',
    )
    arriba, abajo, izquierda, derecha = cfg.camara.zona
    exige(
        0 <= arriba < abajo <= 1 and 0 <= izquierda < derecha <= 1,
        "camara.zona debe ser [arriba, abajo, izquierda, derecha] entre 0 y 1.",
    )
    exige(
        cfg.lectura.lecturas_iguales >= 2,
        "lectura.lecturas_iguales debe ser 2 o más: una sola lectura no puede abrir la barrera.",
    )
    exige(0.5 <= cfg.lectura.confianza_minima <= 1, "lectura.confianza_minima debe estar entre 0.5 y 1.")
    exige(cfg.lectura.ancho_minimo_px >= 40, "lectura.ancho_minimo_px debe ser 40 o más.")
    exige(
        cfg.barrera.libre_para_cerrar_s >= 0.5,
        "barrera.libre_para_cerrar_s debe ser 0.5 o más: la barrera no puede cerrar pegada al vehículo.",
    )
    exige(
        cfg.barrera.segundos_movimiento >= 0.4,
        "barrera.segundos_movimiento debe ser 0.4 o más: más rápido no da tiempo a detectar un obstáculo.",
    )
    exige(
        cfg.barrera.angulo_abierta != cfg.barrera.angulo_cerrada
        and all(0 <= a <= 180 for a in (cfg.barrera.angulo_abierta, cfg.barrera.angulo_cerrada)),
        "barrera.angulo_abierta y angulo_cerrada deben ser distintos y estar entre 0 y 180.",
    )
    exige(
        cfg.sensores.presencia_cm < cfg.sensores.alcance_cm <= 400,
        "sensores.presencia_cm debe ser menor que alcance_cm, y este 400 como máximo (límite del HC-SR04).",
    )
    exige(1 <= cfg.web.puerto <= 65535, "web.puerto debe estar entre 1 y 65535.")
    exige(bool(cfg.web.certificado) == bool(cfg.web.llave), "Indica web.certificado y web.llave, o ninguno de los dos.")
    exige(not cfg.hoja.activa or bool(cfg.hoja.id), "hoja.activa está en true pero falta hoja.id.")
    exige(cfg.hoja.cada_s >= 15, "hoja.cada_s debe ser 15 o más para no agotar la cuota de Google.")
    try:
        _ = cfg.zona
    except Exception as error:
        raise ErrorConfiguracion(f"zona_horaria no existe: {cfg.zona_horaria!r}.") from error
    return cfg


def cargar(ruta: Path | str | None = None) -> Config:
    """Lee el TOML indicado; sin archivo usa los valores por defecto (modo simulado)."""
    archivo = Path(ruta) if ruta else ARCHIVO_POR_DEFECTO
    if not archivo.exists():
        if ruta:
            raise ErrorConfiguracion(f"No existe el archivo de configuración {archivo}.")
        return validar(Config())
    try:
        datos = tomllib.loads(archivo.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ErrorConfiguracion(f"{archivo.name} no es un TOML válido: {error}.") from error
    return validar(_construir(Config, datos))
