@echo off
setlocal

set RPI_USER=axl
set RPI_HOST=Intellingent-Access-System.local
set RPI_DEST=/home/axl/Intelligent-Access-System

echo 📦 Preparando migración a %RPI_USER%@%RPI_HOST%...

:: Crear directorio remoto
echo 📁 Creando carpeta remota...
ssh %RPI_USER%@%RPI_HOST% "mkdir -p %RPI_DEST%"

:: Transferir archivos (excluyendo carpetas pesadas)
echo 📤 Transfiriendo archivos (esto pedirá tu contraseña)...
scp *.py credentials.json requirements.txt setup_pi.sh GUIA_RASPBERRY_PI.md %RPI_USER%@%RPI_HOST%:%RPI_DEST%

echo.
echo ✅ Archivos transferidos exitosamente.
echo.
echo 🛠️ Para terminar la instalación, entra a tu Raspberry Pi y ejecuta:
echo ssh %RPI_USER%@%RPI_HOST%
echo cd %RPI_DEST%
echo chmod +x setup_pi.sh
echo ./setup_pi.sh
echo.
pause
