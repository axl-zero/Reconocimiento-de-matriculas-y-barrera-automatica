#!/usr/bin/env bash
# Instala o actualiza el sistema como servicio. Se puede repetir: conserva datos y configuración.
#
#   sudo bash instalacion/instalar.sh          cámara USB o de red
#   sudo bash instalacion/instalar.sh --csi    cámara de cinta de la Raspberry Pi
set -euo pipefail

ORIGEN=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
DESTINO=/opt/acceso-vehicular
AJUSTES=/etc/acceso-vehicular
DATOS=/var/lib/acceso-vehicular
USUARIO=acceso
EQUIPO=$(hostname)

decir() { printf '\n%s\n' "$*"; }
fallar() { printf '\n%s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fallar "Ejecútalo con sudo."
case "$(uname -m)" in
  aarch64 | x86_64) ;;
  *) fallar "Hace falta un sistema de 64 bits: el lector de placas no existe para 32 bits." ;;
esac
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || fallar "Hace falta Python 3.11 o más reciente."

decir "1 de 6. Paquetes del sistema"
# lgpio y picamera2 se toman del sistema: ahí siempre corresponden a su versión de Python.
paquetes=(python3-venv python3-lgpio openssl)
if [ "${1:-}" = "--csi" ]; then paquetes+=(python3-picamera2); fi
apt-get update -qq
apt-get install -y -qq --no-install-recommends "${paquetes[@]}"

decir "2 de 6. Usuario del servicio, sin contraseña ni consola"
id "$USUARIO" >/dev/null 2>&1 || useradd --system --user-group --home-dir "$DATOS" --shell /usr/sbin/nologin "$USUARIO"
for grupo in gpio video; do
  if getent group "$grupo" >/dev/null; then usermod -aG "$grupo" "$USUARIO"; fi
done

decir "3 de 6. Programa en $DESTINO"
install -d -m 755 "$DESTINO" "$DESTINO/app"
install -d -m 750 -o root -g "$USUARIO" "$AJUSTES"
install -d -m 750 -o "$USUARIO" -g "$USUARIO" "$DATOS"
rm -rf "$DESTINO/app/acceso" "$DESTINO/app/docs"
cp -r "$ORIGEN/acceso" "$ORIGEN/docs" "$ORIGEN/pyproject.toml" "$ORIGEN/README.md" "$DESTINO/app/"
[ -x "$DESTINO/venv/bin/python" ] || python3 -m venv --system-site-packages "$DESTINO/venv"
"$DESTINO/venv/bin/pip" install --quiet --upgrade pip
"$DESTINO/venv/bin/pip" install --quiet --editable "$DESTINO/app[raspberry]"

decir "4 de 6. Configuración y certificado en $AJUSTES"
if [ ! -f "$AJUSTES/panel.crt" ]; then
  ip=$(hostname -I 2>/dev/null | awk '{print $1}')
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 3650 -subj "/CN=$EQUIPO.local" \
    -addext "subjectAltName=DNS:$EQUIPO.local,DNS:$EQUIPO,DNS:localhost,IP:${ip:-127.0.0.1}" \
    -keyout "$AJUSTES/panel.key" -out "$AJUSTES/panel.crt" 2>/dev/null
fi
if [ ! -f "$AJUSTES/configuracion.toml" ]; then
  sed -e "s|^carpeta_datos = .*|carpeta_datos = \"$DATOS\"|" \
    -e "s|^credenciales = .*|credenciales = \"$AJUSTES/credenciales-google.json\"|" \
    -e 's|^host = .*|host = "0.0.0.0"|' \
    -e "s|^certificado = .*|certificado = \"$AJUSTES/panel.crt\"|" \
    -e "s|^llave = .*|llave = \"$AJUSTES/panel.key\"|" \
    "$ORIGEN/configuracion.ejemplo.toml" >"$AJUSTES/configuracion.toml"
fi
chown root:"$USUARIO" "$AJUSTES"/*
chmod 640 "$AJUSTES"/*

decir "5 de 6. Modelos de lectura (solo la primera vez necesita internet)"
(cd "$DATOS" && runuser -u "$USUARIO" -- env HOME="$DATOS" \
  "$DESTINO/venv/bin/python" -m acceso --config "$AJUSTES/configuracion.toml" preparar)

decir "6 de 6. Servicio"
# «acceso <orden>» ejecuta el programa con el usuario y la configuración del servicio.
cat >/usr/local/bin/acceso <<FIN
#!/bin/sh
cd $DATOS && exec sudo -u $USUARIO env HOME=$DATOS $DESTINO/venv/bin/python -m acceso --config $AJUSTES/configuracion.toml "\$@"
FIN
chmod 755 /usr/local/bin/acceso
install -m 644 "$ORIGEN"/instalacion/acceso-*.service "$ORIGEN"/instalacion/acceso-*.timer /etc/systemd/system/
if [ -e /dev/watchdog ] && grep -qi raspberry /proc/device-tree/model 2>/dev/null; then
  # Si el sistema entero se cuelga, el temporizador de la propia placa la reinicia.
  install -d /etc/systemd/system.conf.d
  printf '[Manager]\nRuntimeWatchdogSec=15\n' >/etc/systemd/system.conf.d/acceso-watchdog.conf
fi
systemctl daemon-reload
systemctl enable --quiet acceso-vehicular.service acceso-respaldo.timer
systemctl restart acceso-vehicular.service acceso-respaldo.timer

decir "Listo. Abre https://$EQUIPO.local:8080 desde un equipo de la misma red."
echo "El navegador avisará de que el certificado es propio: es lo esperado en una red local."
codigo=$(journalctl -u acceso-vehicular --since "-2 min" -o cat 2>/dev/null | sed -n 's/^Primer uso\..*: //p' | tail -1)
[ -z "$codigo" ] || echo "Código para crear el administrador: $codigo"
echo "Mientras modo sea \"simulado\", nada mueve los pines. Cámbialo en $AJUSTES/configuracion.toml"
