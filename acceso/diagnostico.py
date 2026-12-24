"""Revisión sin intervención: dice qué funciona, qué no, y cómo arreglarlo."""

from __future__ import annotations

import shutil
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .config import Config
from .datos.hoja import ClienteHoja, ErrorHoja
from .hardware.pines import comprobar
from .vision.camara import Camara
from .vision.escena import dibujar_escena
from .vision.lector import Lector


@dataclass(frozen=True)
class Punto:
    nombre: str
    bien: bool | None  # None: no aplica o no está configurado
    detalle: str


def revisar(cfg: Config) -> Iterator[Punto]:
    yield from (_cableado(), _disco(cfg), _lector(cfg), _camara(cfg), _hoja(cfg), _red(cfg))
    if not cfg.simulado:
        yield from (_pines(), _energia(), _reloj())


def _cableado() -> Punto:
    errores = comprobar()
    return Punto("Tabla de cableado", not errores, " ".join(errores) or "Sin pines repetidos ni sentidos equivocados.")


def _disco(cfg: Config) -> Punto:
    cfg.datos.mkdir(parents=True, exist_ok=True)
    libre = shutil.disk_usage(cfg.datos).free / 1e9
    return Punto("Espacio en disco", libre > 1, f"{libre:.1f} GB libres en {cfg.datos}.")


def _lector(cfg: Config) -> Punto:
    lector = Lector(cfg.lectura)
    try:
        lector.cargar()
        lector.leer(dibujar_escena("KRT582", 70, 90))
        lecturas = lector.leer(dibujar_escena("KRT582", 70, 90))
    except Exception as error:
        return Punto("Lector de placas", False, f"No cargan los modelos; la primera vez hace falta internet. ({error})")
    bien = bool(lecturas) and lecturas[0].texto == "KRT582"
    return Punto(
        "Lector de placas",
        bien,
        f"Lee la placa de muestra en {lector.milisegundos:.0f} ms."
        if bien
        else "Carga, pero no lee la placa de muestra.",
    )


def _camara(cfg: Config) -> Punto:
    if cfg.camara.fuente == "simulada":
        return Punto("Cámara", None, "Se usa la cámara simulada.")
    camara = Camara(cfg.camara)
    camara.iniciar()
    try:
        limite = time.monotonic() + 12
        while time.monotonic() < limite:
            cuadro, _ = camara.esperar(0, 0.5)
            if cuadro is not None:
                brillo = cuadro.mean()
                nota = " La imagen está casi negra: revisa la luz o la tapa del lente." if brillo < 15 else ""
                return Punto("Cámara", brillo >= 15, f"Imagen de {cuadro.shape[1]} × {cuadro.shape[0]}.{nota}")
        return Punto("Cámara", False, camara.error or "No llegó ninguna imagen en 12 segundos.")
    finally:
        camara.detener()


def _hoja(cfg: Config) -> Punto:
    if not cfg.hoja.activa:
        return Punto("Hoja de cálculo", None, "No está configurada. El sistema funciona igual, con la lista local.")
    cliente = ClienteHoja(cfg.hoja, cfg.ruta(cfg.hoja.credenciales))
    try:
        datos = cliente.probar()
        if datos["faltan"]:
            return Punto(
                "Hoja de cálculo",
                False,
                f"Abre «{datos['titulo']}», pero le faltan pestañas: "
                f"{', '.join(datos['faltan'])}. Ejecuta: python -m acceso preparar",
            )
        permisos, errores = cliente.leer_permisos()
    except ErrorHoja as error:
        return Punto("Hoja de cálculo", False, str(error))
    nota = f" {len(errores)} filas con errores: {errores[0]}" if errores else ""
    return Punto("Hoja de cálculo", not errores, f"«{datos['titulo']}» con {len(permisos)} placas.{nota}")


def _red(cfg: Config) -> Punto:
    if cfg.web.host in ("127.0.0.1", "localhost", "::1"):
        return Punto("Panel web", True, "Solo se abre desde este equipo.")
    if not cfg.web.certificado:
        return Punto(
            "Panel web",
            False,
            "Se abre desde la red sin HTTPS: las contraseñas viajan sin cifrar. Configura web.certificado y web.llave.",
        )
    faltan = [a for a in (cfg.web.certificado, cfg.web.llave) if not cfg.ruta(a).exists()]
    return Punto("Panel web", not faltan, f"Faltan archivos: {', '.join(faltan)}." if faltan else "Con HTTPS.")


def _pines() -> Punto:
    try:
        from .hardware.placa import fabrica_real

        fabrica = fabrica_real()
        modelo = fabrica.board_info.model
        fabrica.close()
        return Punto("Pines GPIO", True, f"Raspberry Pi {modelo} lista.")
    except Exception as error:
        return Punto("Pines GPIO", False, f"No se pueden usar los pines: {error}. Agrega tu usuario al grupo gpio.")


def _energia() -> Punto:
    try:
        salida = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=5).stdout
        valor = int(salida.strip().split("=")[1], 16)
    except (OSError, IndexError, ValueError, subprocess.TimeoutExpired):
        return Punto("Alimentación", None, "No se pudo consultar.")
    if valor & 0x1:
        return Punto("Alimentación", False, "Hay bajo voltaje ahora mismo. Usa la fuente oficial y un cable corto.")
    if valor & 0x10000:
        return Punto("Alimentación", False, "Hubo bajo voltaje desde el arranque. Revisa la fuente.")
    if valor & 0x4:
        return Punto("Alimentación", False, "El procesador está frenado por calor. Mejora la ventilación.")
    return Punto("Alimentación", True, "Voltaje y temperatura correctos.")


def _reloj() -> Punto:
    bien = Path("/run/systemd/timesync/synchronized").exists()
    return Punto(
        "Hora del equipo",
        bien,
        "Sincronizada por internet." if bien else "Sin sincronizar. Afecta a los horarios y a la conexión con Google.",
    )
