# 🍓 Guía de Instalación: Intelligent Access System en Raspberry Pi 4 (1GB)

Esta guía te permitirá correr el software en tu Raspberry Pi 4 con 1GB de RAM de forma fluida.

## 1. Configuración Inicial del Sistema (Swap)
Dado que tienes 1GB de RAM, es vital aumentar la memoria de intercambio (Swap) para evitar que el programa se cierre.

```bash
sudo nano /etc/dphys-swapfile
```
Cambia `CONF_SWAPSIZE=100` por `CONF_SWAPSIZE=1024`. Guarda (Ctrl+O, Enter) y sal (Ctrl+X).
Luego reinicia el servicio:
```bash
sudo /etc/init.d/dphys-swapfile restart
```

## 2. Instalación de Dependencias del Sistema (Linux)
Ejecuta estos comandos en la terminal de tu Raspberry Pi:

```bash
sudo apt update
sudo apt install -y tesseract-ocr tesseract-ocr-spa libatlas-base-dev libopenjp2-7 libtiff6 libqt5gui5 libqt5test5 libqt5core5a
```

## 3. Preparación del Entorno Python
Te recomiendo crear un entorno virtual nuevo en la Pi:

```bash
cd /ruta/de/tu/proyecto
python -m venv venv_pi
source venv_pi/bin/activate
pip install --upgrade pip
pip install -r requirements_pi.txt
```

## 4. Archivo requirements_pi.txt
Crea un archivo llamado `requirements_pi.txt` con este contenido (optimizado para RPi):
```text
opencv-python
pytesseract
google-api-python-client
google-auth-httplib2
google-auth-oauthlib
numpy
```

## 5. Ejecución
Para iniciar el sistema:
```bash
python main.py
```

---

### Notas de Rendimiento:
- **Cámara:** El sistema usará `/dev/video0`. Si usas la PiCam oficial, asegúrate de tenerla habilitada en `sudo raspi-config`.
- **Ahorro de Energía:** Si notas lentitud extrema, cambia `SHOW_WINDOW = False` en `config.py`. El sistema seguirá funcionando y registrando en la nube, pero no gastará RAM en mostrar el video.
- **Teclado:** La tecla **'A'** para autorizar manualmente sigue funcionando igual.
