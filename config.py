"""
config.py — Configuración optimizada para Hardware Limitado (RPi/OrangePi)
"""
import os
import platform

# ─────────────────────────────────────────────
# DETECCIÓN DE SISTEMA Y RUTAS
# ─────────────────────────────────────────────
IS_WINDOWS = platform.system() == "Windows"
BASE_DIR = os.path.dirname(__file__)

# GOOGLE SHEETS
CREDENTIALS_FILE = os.path.join(BASE_DIR, "credentials.json")
SPREADSHEET_ID = "1YDePrViWnXBrnXGOhpVWlP9Ox2EdrSH1C-V4RsSGvMg"
SHEET_AUTORIZADAS = "placas_autorizadas"
SHEET_REGISTROS = "registros"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

# ─────────────────────────────────────────────
# CÁMARA & RENDIMIENTO (OPTIMIZADO PI 4 1GB)
# ─────────────────────────────────────────────
CAMERA_INDEX = 0
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
CAMERA_FPS = 30

# En RPi con 1GB, procesamos menos frames para no saturar RAM
OCR_FRAME_INTERVAL = 15 if IS_WINDOWS else 30 

# Región de Interés (ROI) - [y_min, y_max, x_min, x_max]
ROI_AREA = [0.3, 0.9, 0.1, 0.9] 

# ─────────────────────────────────────────────
# OCR CONFIG
# ─────────────────────────────────────────────
# En Pi 4 (1GB) Tesseract es OBLIGATORIO por memoria
OCR_ENGINE = "tesseract" 

if IS_WINDOWS:
    TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
else:
    TESSERACT_CMD = "/usr/bin/tesseract" # Ruta estándar en Linux (RPi)

TESSERACT_LANG = "eng"
EASYOCR_MIN_CONFIDENCE = 0.20

# ─────────────────────────────────────────────
# LÓGICA DE NEGOCIO
# ─────────────────────────────────────────────
PLATE_COOLDOWN_SECONDS = 15
PLATE_MIN_LENGTH = 5
PLATE_MAX_LENGTH = 12
PLATE_PATTERN = r"[A-Z0-9]{5,10}" 

# Filtro de Estabilidad
# En Pi 4 (1GB) bajamos el umbral porque procesamos menos frames
STABILITY_THRESHOLD = 3 if IS_WINDOWS else 2
STABILITY_WINDOW_SECONDS = 2.0 if IS_WINDOWS else 4.0

# Caché local (Vital para RPi)
CACHE_ENABLED = True
CACHE_TTL_SECONDS = 300 # 5 Minutos

# ─────────────────────────────────────────────
# EXTRAS
# ─────────────────────────────────────────────
SENSOR_MODE = False 
BARRIER_OPEN_DURATION = 5
LOG_DIR = os.path.join(BASE_DIR, "logs")
LOG_LEVEL = "INFO"
SHOW_WINDOW = True # Cambiar a False en RPi si se usa Headless (SSH)
WINDOW_NAME = "Sistema LPR Optimizado (Raspberry Pi)"


# Colores BGR
COLOR_AUTHORIZED = (0, 255, 0)
COLOR_DENIED = (0, 0, 255)
COLOR_DETECTING = (255, 165, 0)
COLOR_PLATE_BOX = (255, 255, 0)
