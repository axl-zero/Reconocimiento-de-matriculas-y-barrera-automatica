# 🚗 Sistema de Reconocimiento de Matrículas Vehiculares

Sistema híbrido (local + nube) que detecta matrículas vehiculares mediante cámara web, valida acceso contra Google Sheets y simula el control de una barrera automática.

---

## 📁 Estructura del Proyecto

```
intelligent_access_system/
├── main.py              # Orquestador principal
├── camera.py            # Captura de video (OpenCV)
├── ocr.py               # Extracción de texto (EasyOCR / Tesseract)
├── validator.py         # Validación de placa + cooldown
├── sheets_service.py    # Google Sheets API (lectura/escritura)
├── barrier.py           # Simulación de barrera
├── logger.py            # Sistema de logging
├── config.py            # Configuración global
├── credentials.json     # 🔐 Credenciales Service Account (NO subir a Git)
├── requirements.txt     # Dependencias Python
└── logs/                # Carpeta de logs (generada automáticamente)
```

---

## ⚙️ Instalación

### 1. Instalar dependencias Python

```bash
pip install -r requirements.txt
```

### 2. Instalar Tesseract (solo si usas `OCR_ENGINE = "tesseract"`)

- **Windows**: Descarga desde https://github.com/UB-Mannheim/tesseract/wiki
- Instala en: `C:\Program Files\Tesseract-OCR\`
- Verifica en `config.py` que `TESSERACT_CMD` apunte al ejecutable correcto

---

## 🔑 Configuración de Google Sheets

### Paso 1: Habilitar la Google Sheets API

1. Ve a [Google Cloud Console](https://console.cloud.google.com/)
2. Crea un proyecto nuevo o selecciona uno existente
3. Navega a **APIs y Servicios → Biblioteca**
4. Busca **Google Sheets API** y haz clic en **Habilitar**

### Paso 2: Crear Service Account

1. Ve a **APIs y Servicios → Credenciales**
2. Clic en **Crear credenciales → Cuenta de servicio**
3. Completa el nombre (ej: `access-system-sa`) y crea
4. En la cuenta creada, ve a la pestaña **Claves**
5. Clic en **Agregar clave → Crear clave nueva → JSON**
6. Descarga el archivo JSON
7. **Renómbralo a `credentials.json`** y colócalo en la raíz del proyecto

### Paso 3: Crear el Google Spreadsheet

1. Crea un nuevo Google Spreadsheet en [sheets.google.com](https://sheets.google.com)
2. Crea dos hojas con exactamente estos nombres:

   **Hoja: `placas_autorizadas`**
   | placa  |
   |--------|
   | ABC123 |
   | XYZ789 |

   **Hoja: `registros`**
   | fecha | placa | estado |
   |-------|-------|--------|

3. **Copia el ID del Spreadsheet** de la URL:
   ```
   https://docs.google.com/spreadsheets/d/[ESTE_ES_EL_ID]/edit
   ```

### Paso 4: Compartir con la Service Account

1. Abre tu Spreadsheet
2. Clic en **Compartir**
3. Pega el **email de la Service Account** (lo encuentras en el `credentials.json`, campo `client_email`)
4. Dale permiso de **Editor**
5. Clic en **Enviar** (sin notificar)

### Paso 5: Actualizar config.py

Edita `config.py` y reemplaza:
```python
SPREADSHEET_ID = "TU_SPREADSHEET_ID_AQUI"
```
con el ID copiado en el Paso 3.

---

## ▶️ Ejecución

```bash
python main.py
```

### Controles en la ventana de video

| Tecla | Acción |
|-------|--------|
| `Q` / `ESC` | Salir del sistema |
| `R` | Forzar actualización del caché de placas |
| `C` | Limpiar cooldowns activos |
| `B` | Abrir/cerrar barrera manualmente |
| `I` | Mostrar info del sistema en consola |

---

## 🔧 Configuración avanzada (config.py)

| Parámetro | Valor por defecto | Descripción |
|-----------|-------------------|-------------|
| `OCR_ENGINE` | `"easyocr"` | Motor OCR: `"easyocr"` o `"tesseract"` |
| `PLATE_COOLDOWN_SECONDS` | `10` | Tiempo entre lecturas repetidas de la misma placa |
| `CACHE_TTL_SECONDS` | `300` | Tiempo de vida del caché de placas (5 min) |
| `BARRIER_OPEN_DURATION` | `5` | Segundos que la barrera permanece abierta |
| `CAMERA_INDEX` | `0` | Índice de la webcam (0 = cámara por defecto) |
| `PLATE_PATTERN` | `^[A-Z]{2,3}[0-9]{3,4}$` | Regex del formato de placa de tu país |
| `LOG_LEVEL` | `"INFO"` | Nivel de logging: DEBUG, INFO, WARNING, ERROR |

### Cambiar patrón de matrícula

Edita `PLATE_PATTERN` en `config.py` según el formato de tu país:

```python
# Ecuador: AB1234 o ABC1234
PLATE_PATTERN = r"^[A-Z]{2,3}[0-9]{3,4}$"

# España: 1234ABC
PLATE_PATTERN = r"^[0-9]{4}[A-Z]{3}$"

# Colombia: ABC123
PLATE_PATTERN = r"^[A-Z]{3}[0-9]{3}$"
```

---

## 🔐 Seguridad

- **Nunca** subas `credentials.json` a GitHub
- Agrega al `.gitignore`:
  ```
  credentials.json
  logs/
  __pycache__/
  ```
- Las credenciales se leen desde el archivo en tiempo de ejecución (no hardcodeadas)

---

## 🚀 Migración a Raspberry Pi

Los únicos cambios necesarios para migrar al hardware real son en `barrier.py`:

```python
# Reemplazar _simulate_movement() con control GPIO:
import RPi.GPIO as GPIO

SERVO_PIN = 18  # Pin GPIO del servomotor
GPIO.setmode(GPIO.BCM)
GPIO.setup(SERVO_PIN, GPIO.OUT)
servo = GPIO.PWM(SERVO_PIN, 50)

def open(self):
    servo.ChangeDutyCycle(7.5)  # 90° = barrera abierta

def close(self):
    servo.ChangeDutyCycle(2.5)  # 0° = barrera cerrada
```

El resto del código (OCR, Google Sheets, validación) funciona sin cambios en Raspberry Pi.

---

## 📊 Ejemplo de registros en Google Sheets

| fecha | placa | estado |
|-------|-------|--------|
| 2026-03-21 13:05:22 | ABC123 | AUTORIZADO |
| 2026-03-21 13:07:45 | ZZZ999 | DENEGADO |
| 2026-03-21 13:12:10 | XYZ789 | AUTORIZADO |
