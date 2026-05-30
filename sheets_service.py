"""
sheets_service.py — Servicio de integración con Google Sheets
Gestiona lectura de placas autorizadas y escritura de registros de acceso.
Incluye caché local y manejo de errores de conexión.
"""

import time
import logging
from datetime import datetime
from typing import Optional
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

import config

logger = logging.getLogger(__name__)


class SheetsService:
    """
    Cliente para interactuar con Google Sheets via Service Account.
    Proporciona caché local para reducir llamadas a la API.
    """

    def __init__(self):
        self._service = None
        self._cache_placas: set = set()
        self._cache_timestamp: float = 0.0
        self._connected = False
        self._connect()

    # ──────────────────────────────────────────
    # Conexión
    # ──────────────────────────────────────────

    def _connect(self) -> None:
        """Establece conexión con la Google Sheets API usando Service Account."""
        try:
            credentials = service_account.Credentials.from_service_account_file(
                config.CREDENTIALS_FILE,
                scopes=config.SCOPES
            )
            self._service = build("sheets", "v4", credentials=credentials)
            self._connected = True
            logger.info("✅ Conectado a Google Sheets correctamente.")
        except FileNotFoundError:
            logger.error(
                f"❌ No se encontró credentials.json en: {config.CREDENTIALS_FILE}"
            )
            self._connected = False
        except Exception as e:
            logger.error(f"❌ Error al conectar con Google Sheets: {e}")
            self._connected = False

    @property
    def is_connected(self) -> bool:
        return self._connected

    # ──────────────────────────────────────────
    # Leer placas autorizadas
    # ──────────────────────────────────────────

    def _fetch_placas_from_sheets(self) -> set:
        """Lee todas las placas autorizadas directamente desde Google Sheets."""
        try:
            result = (
                self._service.spreadsheets()
                .values()
                .get(
                    spreadsheetId=config.SPREADSHEET_ID,
                    range=f"{config.SHEET_AUTORIZADAS}!A2:A",
                )
                .execute()
            )
            rows = result.get("values", [])
            placas = {row[0].strip().upper() for row in rows if row}
            logger.info(f"📋 {len(placas)} placas autorizadas cargadas desde Sheets.")
            return placas
        except HttpError as e:
            logger.error(f"❌ Error HTTP al leer placas: {e}")
            return set()
        except Exception as e:
            logger.error(f"❌ Error inesperado al leer placas: {e}")
            return set()

    def get_placas_autorizadas(self, force_refresh: bool = False) -> set:
        """
        Retorna el set de placas autorizadas.
        force_refresh: Si es True, ignora el caché y consulta directamente a la API.
        """
        now = time.time()
        cache_expired = (now - self._cache_timestamp) > config.CACHE_TTL_SECONDS

        if force_refresh or not config.CACHE_ENABLED or cache_expired:
            if self._connected:
                nuevas_placas = self._fetch_placas_from_sheets()
                if nuevas_placas:
                    self._cache_placas = nuevas_placas
                    self._cache_timestamp = now
                    logger.debug("🔄 Caché de placas actualizado.")
                elif self._cache_placas:
                    logger.warning("⚠️ Fallo al actualizar caché. Usando datos previos.")
            else:
                logger.warning("⚠️ Sin conexión a Sheets. Usando caché local.")

        return self._cache_placas

    def is_authorized(self, placa: str) -> bool:
        """Verifica si una placa está en la lista de autorizadas."""
        autorizadas = self.get_placas_autorizadas()
        return placa.strip().upper() in autorizadas

    # ──────────────────────────────────────────
    # Registrar acceso
    # ──────────────────────────────────────────

    def registrar_acceso(self, placa: str, estado: str) -> bool:
        """
        Registra un intento de acceso en la hoja 'registros'.

        Args:
            placa: Placa detectada
            estado: 'AUTORIZADO' o 'DENEGADO'

        Returns:
            True si se registró correctamente, False en caso de error.
        """
        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        fila = [[fecha, placa.upper(), estado]]

        if not self._connected:
            logger.warning(
                f"⚠️ Sin conexión. Registro no guardado en Sheets: {placa} | {estado}"
            )
            return False

        try:
            self._service.spreadsheets().values().append(
                spreadsheetId=config.SPREADSHEET_ID,
                range=f"{config.SHEET_REGISTROS}!A:C",
                valueInputOption="USER_ENTERED",
                body={"values": fila},
            ).execute()
            logger.info(f"📝 Acceso registrado en Sheets: {placa} → {estado}")
            return True
        except HttpError as e:
            logger.error(f"❌ Error HTTP al registrar acceso: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Error inesperado al registrar acceso: {e}")
            return False

    # ──────────────────────────────────────────
    # Utilidades
    # ──────────────────────────────────────────

    def autorizar_placa_manualmente(self, placa: str) -> bool:
        """
        Añade una placa a la lista de autorizadas en Google Sheets.
        """
        if not self._connected: return False
        
        try:
            fila = [[placa.upper()]]
            self._service.spreadsheets().values().append(
                spreadsheetId=config.SPREADSHEET_ID,
                range=f"{config.SHEET_AUTORIZADAS}!A:A",
                valueInputOption="USER_ENTERED",
                body={"values": fila},
            ).execute()
            
            # Forzar refresco de caché local para incluir la nueva placa
            self.get_placas_autorizadas(force_refresh=True)
            logger.info(f"🆕 Placa {placa} añadida a autorizadas por supervisor.")
            return True
        except Exception as e:
            logger.error(f"❌ Error al añadir placa autorizada: {e}")
            return False

    def get_cache_info(self) -> dict:
        """Retorna información del estado del caché."""
        age = time.time() - self._cache_timestamp if self._cache_timestamp else None
        return {
            "total_autorizadas": len(self._cache_placas),
            "cache_age_seconds": round(age, 1) if age else None,
            "cache_valid": age is not None and age < config.CACHE_TTL_SECONDS,
            "connected": self._connected,
        }
