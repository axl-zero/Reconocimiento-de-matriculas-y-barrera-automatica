"""
validator.py — Módulo de Validación Blindado (Normativa Colombia)
Implementa limpieza, blacklist de ruido OCR y validación sintáctica estricta
según los formatos del RUNT y el Ministerio de Transporte.
Incluye lógica de "Sala de Espera" para aprobación por supervisor.
"""

import re
import time
import logging
from typing import Optional, Tuple

import config
from sheets_service import SheetsService

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────────────────────────
# CONSTANTES DE NORMATIVA (COLOMBIA)
# ─────────────────────────────────────────────────────────────────────────────

# Blacklist reducida para permitir tus placas de prueba
BLACKLIST_RUIDO = {
    "STATION", "WAGON", "SERVICE", "TRANSPORTE", "REPUBLICA", "SANTANDER"
}

# Alfabeto completo (A-Z) para evitar problemas con OCR que confunde 0 con O
ALPHABET = "A-Z" 

# Diccionario de RegEx por tipo de vehículo (Formatos Legales)
FORMATOS_COLOMBIA = {
    "Particular/Publico": rf"^[{ALPHABET}]{{3}}[0-9]{{3}}$",            # AAA123
    "Moto (Nuevo/Antiguo)": rf"^[{ALPHABET}]{{3}}[0-9]{{2}}[{ALPHABET}]$|^[{ALPHABET}]{{3}}[0-9]{{3}}$", # AAA12B o AAA123
    "Diplomatico": rf"^(CD|CC|MI|OI|AT)[0-9]{{4}}$",                   # CD1234
    "Remolque": rf"^[{ALPHABET}]{{1}}[0-9]{{5}}$",                      # R12345
    "Maquinaria": rf"^[{ALPHABET}]{{3}}[0-9]{{4}}$",                   # AAA1234
}

# ─────────────────────────────────────────────────────────────────────────────
# FUNCIONES DE VALIDACIÓN SINTÁCTICA
# ─────────────────────────────────────────────────────────────────────────────

def validar_sintaxis_placa(placa_raw: str) -> Tuple[bool, str]:
    """
    Blindaje de entrada: Limpia, filtra ruidos y valida contra normativa Colombiana.
    """
    if not placa_raw:
        return False, "Invalida"

    # 1. LIMPIEZA TOTAL
    placa_clean = re.sub(r"[^A-Z0-9]", "", placa_raw.upper())

    # 2. FILTRADO DE BLACKLIST (Ruido OCR)
    if placa_clean in BLACKLIST_RUIDO:
        return False, "Ruido OCR"

    # 3. VALIDACIÓN DE FORMATOS LEGALES (RegEx)
    for tipo, pattern in FORMATOS_COLOMBIA.items():
        if re.match(pattern, placa_clean):
            return True, tipo

    # 4. RECHAZO SI NO CUMPLE NADA
    return False, "Estructura No Valida"


class PlateValidator:
    """
    Valida matrículas contra Google Sheets y gestiona:
    - Cooldown (evitar registros repetidos)
    - Estabilidad (evitar lecturas fantasma)
    - Sala de Espera (esperar aprobación del supervisor)
    """

    def __init__(self, sheets_service: SheetsService):
        self._sheets = sheets_service
        self._cooldown_registry: dict[str, float] = {}
        self._stability_buffer: dict[str, list[float]] = {}
        
        # Seguimiento de placas esperando al supervisor
        # placa -> timestamp de la última vez que se vio
        self._pending_approval: dict[str, float] = {}
        # placa -> timestamp de la última vez que se consultó la nube
        self._live_checks_timestamps: dict[str, float] = {}

    def _is_in_cooldown(self, placa: str) -> bool:
        if placa not in self._cooldown_registry:
            return False
        elapsed = time.time() - self._cooldown_registry[placa]
        return elapsed < config.PLATE_COOLDOWN_SECONDS

    def _check_stability(self, placa: str) -> bool:
        now = time.time()
        if placa not in self._stability_buffer:
            self._stability_buffer[placa] = []
        
        self._stability_buffer[placa].append(now)
        self._stability_buffer[placa] = [ts for ts in self._stability_buffer[placa] 
                                        if (now - ts) <= config.STABILITY_WINDOW_SECONDS]
        
        if len(self._stability_buffer[placa]) >= config.STABILITY_THRESHOLD:
            self._stability_buffer[placa] = []
            return True
        return False

    def validate(self, placa_raw: str) -> Optional[dict]:
        """
        Punto de entrada principal para el sistema LPR.
        """
        # 1. VALIDACIÓN SINTÁCTICA (Blindaje Inicial)
        es_valida, categoria = validar_sintaxis_placa(placa_raw)
        
        if not es_valida:
            if categoria == "Ruido OCR":
                logger.debug(f"🗑️ Ruido estático ignorado: {placa_raw}")
            return None

        # Normalizamos la placa
        placa = re.sub(r"[^A-Z0-9]", "", placa_raw.upper())
        now = time.time()

        # 2. COOLDOWN (Si ya entró o se procesó hace poco)
        if self._is_in_cooldown(placa):
            return None

        # 3. ESTABILIDAD (Asegurar que la lectura es consistente)
        if not self._check_stability(placa):
            return None

        # 4. LÓGICA DE SALA DE ESPERA (PENDING APPROVAL)
        if placa in self._pending_approval:
            # Re-verificar contra la nube cada 3 segundos para ESTA placa
            last_check = self._live_checks_timestamps.get(placa, 0)
            if (now - last_check) > 3.0:
                self._live_checks_timestamps[placa] = now
                logger.info(f"⏳ Re-verificando placa pendiente: {placa}...")
                
                # Forzar refresco de caché para detectar cambios del supervisor
                autorizadas = self._sheets.get_placas_autorizadas(force_refresh=True)
                
                if placa in autorizadas:
                    logger.info(f"✨ ¡AUTORIZACIÓN MANUAL DETECTADA! Liberando {placa}")
                    del self._pending_approval[placa]
                    if placa in self._live_checks_timestamps: del self._live_checks_timestamps[placa]
                    # Continuar al registro autorizado
                else:
                    self._pending_approval[placa] = now # Actualizar visto por última vez
                    return {
                        "placa": placa,
                        "autorizado": False,
                        "estado": "ESPERANDO SUPERVISOR",
                        "categoria": categoria,
                        "registrado": False
                    }
            else:
                self._pending_approval[placa] = now # Mantener viva en sala de espera
                return None

        # 5. PROCESO ESTÁNDAR (Primera detección)
        autorizado = self._sheets.is_authorized(placa)
        
        if autorizado:
            estado = "AUTORIZADO"
            self._cooldown_registry[placa] = now
            # Si estaba en pendiente (caso raro), lo quitamos
            if placa in self._pending_approval: del self._pending_approval[placa]
        else:
            estado = "DENEGADO"
            # Entra en sala de espera
            self._pending_approval[placa] = now
            logger.warning(f"⛔ Acceso Denegado. {placa} entra en SALA DE ESPERA por supervisor.")

        # Registrar en Google Sheets
        registrado = self._sheets.registrar_acceso(placa, estado)

        result = {
            "placa": placa,
            "autorizado": autorizado,
            "estado": estado,
            "categoria": categoria,
            "registrado": registrado
        }

        emoji = "✅" if autorizado else "❌"
        logger.info(f"{emoji} [{estado}] ({categoria}) {placa} | Sheets: {registrado}")

        return result

    def cleanup_pending(self):
        """Limpia placas que ya no están frente a la cámara (timeout de 15s)."""
        now = time.time()
        self._pending_approval = {p: ts for p, ts in self._pending_approval.items() 
                                 if (now - ts) < 15.0}
