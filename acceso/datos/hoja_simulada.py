"""Google Sheets de mentira, en este mismo equipo.

Responde a las mismas direcciones que el servicio real: valida la firma de la cuenta de
servicio, entrega el permiso temporal y guarda las celdas en memoria. Sirve para probar la
conexión completa sin cuenta de Google y para ensayar cortes y errores.
"""

from __future__ import annotations

import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from google.auth import jwt

CUENTA = "simulador@acceso-vehicular.iam.gserviceaccount.com"
# google-auth firma siempre para esta dirección, aunque el permiso se pida en otra.
AUDIENCIA = "https://oauth2.googleapis.com/token"


class HojaSimulada:
    ID = "hoja-simulada"

    def __init__(self, pestanas: dict[str, list[list[str]]] | None = None):
        self.pestanas = (
            pestanas
            if pestanas is not None
            else {
                "placas_autorizadas": [
                    ["placa", "titular", "tipo", "desde", "hasta"],
                    ["ABC123", "Apartamento 402", "Residente", "", ""],
                    ["XYZ789", "Lavandería Sol", "Proveedor", "", ""],
                    ["KLM45D", "Apartamento 101", "Residente", "", ""],
                    ["VEN001", "Apartamento 305", "Visitante", "", "01/12/2026"],
                ],
                "registros": [["fecha", "placa", "estado"]],
            }
        )
        self.fallos: list[int] = []  # códigos HTTP que se devolverán en las próximas peticiones
        self.perder_respuesta = False  # guarda el dato, pero corta antes de contestar
        self.compartida = True
        self.peticiones: list[str] = []
        self._clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self._candado = threading.Lock()
        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), self._manejador())
        self._servidor.daemon_threads = True
        self.url = f"http://127.0.0.1:{self._servidor.server_port}"
        threading.Thread(target=self._servidor.serve_forever, name="hoja-simulada", daemon=True).start()

    @property
    def base(self) -> str:
        return f"{self.url}/v4/spreadsheets"

    def escribir_credenciales(self, archivo: Path) -> Path:
        privada = self._clave.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ).decode()
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(
            json.dumps(
                {
                    "type": "service_account",
                    "project_id": "simulador",
                    "private_key_id": "simulada",
                    "private_key": privada,
                    "client_email": CUENTA,
                    "client_id": "0",
                    "token_uri": f"{self.url}/token",
                }
            ),
            encoding="utf-8",
        )
        return archivo

    def cerrar(self) -> None:
        self._servidor.shutdown()
        self._servidor.server_close()

    # Servidor ------------------------------------------------------------------------------

    def _certificado(self) -> str:
        return (
            self._clave.public_key()
            .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
            .decode()
        )

    def _responder(self, metodo: str, ruta: str, consulta: dict, cuerpo: bytes, permiso: str) -> tuple[int, dict]:
        if ruta == "/token":
            firma = parse_qs(cuerpo.decode())["assertion"][0]
            try:
                datos = jwt.decode(firma, certs=self._certificado(), audience=AUDIENCIA)
            except Exception:
                return 400, {"error": "invalid_grant", "error_description": "Invalid JWT Signature."}
            return 200, {"access_token": f"permiso-{datos['iss']}", "expires_in": 3600, "token_type": "Bearer"}
        if permiso != f"Bearer permiso-{CUENTA}":
            return 401, {"error": {"code": 401, "status": "UNAUTHENTICATED"}}
        if self.fallos:
            return self.fallos.pop(0), {"error": {"message": "fallo provocado"}}
        partes = re.fullmatch(r"/v4/spreadsheets/([^/:]+)(:batchUpdate|/values/(.+?)(:append)?)?", ruta)
        if not partes or partes[1] != self.ID:
            return 404, {"error": {"code": 404, "status": "NOT_FOUND"}}
        if not self.compartida:
            return 403, {"error": {"code": 403, "status": "PERMISSION_DENIED"}}
        if partes[2] is None:
            hojas = [{"properties": {"title": t}} for t in self.pestanas]
            return 200, {"properties": {"title": "Control de acceso (simulada)"}, "sheets": hojas}
        datos = json.loads(cuerpo or b"{}")
        if partes[2] == ":batchUpdate":
            for pedido in datos["requests"]:
                self.pestanas.setdefault(pedido["addSheet"]["properties"]["title"], [])
            return 200, {}
        return self._celdas(metodo, unquote(partes[3]), bool(partes[4]), datos)

    def _celdas(self, metodo: str, rango: str, agregar: bool, datos: dict) -> tuple[int, dict]:
        pestana, celdas = re.fullmatch(r"'(.+)'!(.+)", rango).groups()
        filas = self.pestanas.get(pestana)
        if filas is None:
            return 400, {"error": {"code": 400, "message": f"Unable to parse range: {rango}"}}
        if agregar:
            filas.extend([[str(c) for c in f] for f in datos["values"]])
            return 200, {"updates": {"updatedRows": len(datos["values"])}}
        if celdas == "1:1":
            return 200, {"values": filas[:1]} if filas and filas[0] else {}
        col1, fila1, col2, fila2 = re.fullmatch(r"([A-Z])(\d+)(?::([A-Z])(\d*))?", celdas).groups()
        desde, hasta = ord(col1) - 65, ord(col2 or col1) - 65
        if metodo == "PUT":
            while len(filas) < int(fila1):
                filas.append([])
            fila = filas[int(fila1) - 1]
            fila.extend([""] * (desde + len(datos["values"][0]) - len(fila)))
            fila[desde : desde + len(datos["values"][0])] = datos["values"][0]
            return 200, {}
        ultimas = filas[int(fila1) - 1 : int(fila2) if fila2 else None]
        return 200, {"values": [f[desde : hasta + 1] for f in ultimas]}

    def _manejador(self):
        hoja = self

        class Manejador(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def _atender(self):
                url = urlparse(self.path)
                cuerpo = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                with hoja._candado:
                    hoja.peticiones.append(f"{self.command} {url.path}")
                    codigo, datos = hoja._responder(
                        self.command, url.path, parse_qs(url.query), cuerpo, self.headers.get("Authorization", "")
                    )
                    perder = hoja.perder_respuesta and ":append" in url.path and codigo == 200
                    if perder:
                        hoja.perder_respuesta = False
                if perder:
                    time.sleep(0.05)
                    self.close_connection = True
                    self.connection.close()
                    return
                respuesta = json.dumps(datos).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(respuesta)))
                self.end_headers()
                self.wfile.write(respuesta)

            do_GET = do_POST = do_PUT = _atender

            def log_message(self, *_):
                pass

        return Manejador
