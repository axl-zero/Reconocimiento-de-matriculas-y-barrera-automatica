"""
logger.py — Configuración del sistema de logging
Configura logging a consola y archivo, con formato coloreado en terminal.
"""

import os
import logging
import logging.handlers
from datetime import datetime

import config


def setup_logging() -> None:
    """
    Configura el sistema de logging global.
    - Consola: salida con formato legible
    - Archivo: rotación diaria, guarda historial de 30 días
    """
    # Crear directorio de logs si no existe
    os.makedirs(config.LOG_DIR, exist_ok=True)

    # Nombre del archivo de log con fecha
    log_filename = os.path.join(
        config.LOG_DIR,
        f"access_system_{datetime.now().strftime('%Y%m%d')}.log"
    )

    # Nivel de log según configuración
    level = getattr(logging, config.LOG_LEVEL.upper(), logging.INFO)

    # Formato detallado para archivos
    file_formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Formato limpio para consola
    console_formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%H:%M:%S"
    )

    # Handler de archivo con rotación diaria
    file_handler = logging.handlers.TimedRotatingFileHandler(
        log_filename,
        when="midnight",
        interval=1,
        backupCount=30,
        encoding="utf-8"
    )
    file_handler.setFormatter(file_formatter)
    file_handler.setLevel(level)

    # Handler de consola
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(console_formatter)
    console_handler.setLevel(level)

    # Configurar logger raíz
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Evitar duplicar handlers si se llama varias veces
    if not root_logger.handlers:
        root_logger.addHandler(file_handler)
        root_logger.addHandler(console_handler)

    # Silenciar logs verbosos de librerías externas
    logging.getLogger("googleapiclient").setLevel(logging.WARNING)
    logging.getLogger("google.auth").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)

    logger = logging.getLogger(__name__)
    logger.info(f"📁 Log guardándose en: {log_filename}")
    logger.info(f"📊 Nivel de log: {config.LOG_LEVEL}")


def get_logger(name: str) -> logging.Logger:
    """
    Retorna un logger con el nombre especificado.
    Usar en cada módulo: logger = get_logger(__name__)
    """
    return logging.getLogger(name)
