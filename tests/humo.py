"""Prueba de humo de una instalación nueva en modo simulado: llega un vehículo autorizado y la barrera abre y baja.

    python tests/humo.py https://localhost:8080

Crea el primer administrador, así que solo sirve en una instalación nueva. No necesita bibliotecas.
"""

import http.cookiejar
import json
import secrets
import ssl
import sys
import time
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
sin_verificar = ssl.create_default_context()
sin_verificar.check_hostname, sin_verificar.verify_mode = False, ssl.CERT_NONE  # certificado propio, en el mismo equipo
abrir = urllib.request.build_opener(
    urllib.request.HTTPSHandler(context=sin_verificar),
    urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
).open


def pedir(metodo: str, ruta: str, datos: dict | None = None) -> dict:
    cabeceras = {"X-Acceso": "panel", "Origin": BASE, "Content-Type": "application/json"}
    cuerpo = json.dumps(datos).encode() if datos is not None else None
    with abrir(urllib.request.Request(BASE + ruta, cuerpo, cabeceras, method=metodo), timeout=10) as r:
        return json.load(r)


def esperar(condicion, que: str, segundos: float = 40) -> dict:
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        estado = pedir("GET", "/api/estado")
        if condicion(estado):
            return estado
        time.sleep(0.05)
    sys.exit(f"No ocurrió en {segundos:.0f} s: {que}. Último estado: {json.dumps(estado, ensure_ascii=False)[:1500]}")


pedir("POST", "/api/configurar", {"usuario": "humo", "clave": secrets.token_urlsafe(24)})
esperar(lambda e: e["lector"]["listo"] and e["camara"]["funciona"], "que carguen los modelos y la cámara")
inicio = time.monotonic()
pedir("POST", "/api/simulador/llegar", {"placa": "ABC123"})
abierta = esperar(lambda e: e["barrera"]["estado"] == "ABIERTA", "que la barrera abra")
print(f"Barrera abierta {time.monotonic() - inicio:.1f} s después de enviar el vehículo")
print(f"Lectura: {abierta['lector']['ms']} ms. Cámara: {abierta['camara']['fps']:.0f} imágenes por segundo")
esperar(lambda e: e["barrera"]["estado"] == "CERRADA" and not e["visita"], "que el vehículo pase y la barrera baje")
print("El vehículo pasó y la barrera bajó sola")
