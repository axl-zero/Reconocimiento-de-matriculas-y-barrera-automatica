#!/bin/bash

# Script de configuración automática para Intelligent Access System en RPi 4
# Autor: Gemini CLI

echo "🚀 Iniciando configuración en Raspberry Pi..."

# 1. Aumentar Swap a 1GB (Necesario para 1GB RAM)
echo "📦 Ajustando memoria Swap..."
sudo sed -i 's/CONF_SWAPSIZE=100/CONF_SWAPSIZE=1024/' /etc/dphys-swapfile
sudo /etc/init.d/dphys-swapfile restart

# 2. Instalar dependencias del sistema
echo "🛠️ Instalando dependencias de sistema (Tesseract, OpenCV)..."
sudo apt update
sudo apt install -y tesseract-ocr tesseract-ocr-spa libatlas-base-dev libopenjp2-7 libtiff6 libqt5gui5 libqt5test5 libqt5core5a python3-venv

# 3. Crear entorno virtual
echo "🐍 Creando entorno virtual Python..."
python3 -m venv venv_pi
source venv_pi/bin/activate

# 4. Instalar librerías de Python
echo "📚 Instalando librerías de Python..."
pip install --upgrade pip
pip install opencv-python pytesseract google-api-python-client google-auth-httplib2 google-auth-oauthlib numpy

echo "✅ Configuración completada!"
echo "Para iniciar el sistema, usa:"
echo "source venv_pi/bin/activate && python3 main.py"
