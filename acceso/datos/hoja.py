"""Cliente de Google Sheets con cuenta de servicio.

Traduce cada fallo de Google a una frase que dice qué revisar, y distingue los fallos
pasajeros (se reintentan) de los de configuración (necesitan a una persona).
"""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from urllib.parse import quote

import requests
from google.auth.exceptions import GoogleAuthError, RefreshError, TransportError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials

from ..config import Hoja
from ..dominio.decision import Permiso
from .base import ErrorDatos, permiso_desde

PERMISO_GOOGLE = "https://www.googleapis.com/auth/spreadsheets"
COLUMNAS_PLACAS = ("placa", "titular", "tipo", "desde", "hasta", "dias", "hora_inicio", "hora_fin", "bloqueada")
COLUMNAS_REGISTROS = ("fecha", "placa", "estado", "motivo", "metodo", "confianza", "operador", "id")
OTROS_NOMBRES = {
    "nombre": "titular",
    "propietario": "titular",
    "inicio": "hora_inicio",
    "fin": "hora_fin",
    "vence": "hasta",
    "vencimiento": "hasta",
    "matricula": "placa",
}


class ErrorHoja(Exception):
    def __init__(self, mensaje: str, pasajero: bool = False):
        super().__init__(mensaje)
        self.pasajero = pasajero


def _clave(texto: str) -> str:
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", str(texto)) if unicodedata.category(c) != "Mn")
    clave = sin_tildes.strip().lower().replace(" ", "_")
    return OTROS_NOMBRES.get(clave, clave)


class ClienteHoja:
    def __init__(self, cfg: Hoja, credenciales: Path, base: str = "https://sheets.googleapis.com/v4/spreadsheets"):
        self.cfg = cfg
        self.archivo = credenciales
        self.base = base
        self._sesion: AuthorizedSession | None = None
        self.cuenta = ""

    def _conectar(self) -> AuthorizedSession:
        if self._sesion is None:
            if not self.archivo.exists():
                raise ErrorHoja(f"Falta el archivo de la cuenta de servicio: {self.archivo.name}.")
            try:
                credenciales = Credentials.from_service_account_file(str(self.archivo), scopes=[PERMISO_GOOGLE])
            except (ValueError, KeyError, json.JSONDecodeError) as error:
                raise ErrorHoja(f"{self.archivo.name} no es una clave de cuenta de servicio válida.") from error
            self.cuenta = credenciales.service_account_email
            self._sesion = AuthorizedSession(credenciales)
        return self._sesion

    def _pedir(self, metodo: str, ruta: str = "", **opciones) -> dict:
        sesion = self._conectar()
        try:
            r = sesion.request(metodo, f"{self.base}/{self.cfg.id}{ruta}", timeout=20, **opciones)
        except RefreshError as error:
            detalle = str(error).lower()
            if "short-lived" in detalle or "iat" in detalle:
                raise ErrorHoja(
                    "El reloj del equipo está desajustado y Google rechaza la clave. Activa la hora automática."
                ) from error
            if "invalid_grant" in detalle or "not found" in detalle or "disabled" in detalle:
                raise ErrorHoja(
                    "La clave de la cuenta de servicio fue borrada o desactivada. Crea una nueva en Google Cloud."
                ) from error
            raise ErrorHoja("Google no aceptó la clave de la cuenta de servicio.", pasajero=True) from error
        except (TransportError, GoogleAuthError, requests.RequestException) as error:
            raise ErrorHoja("No hay conexión con Google.", pasajero=True) from error
        if r.ok:
            return r.json() if r.content else {}
        self._explicar(r)
        raise AssertionError("inalcanzable")

    def _explicar(self, r: requests.Response) -> None:
        texto = r.text
        if r.status_code == 429:
            raise ErrorHoja("Google pidió bajar el ritmo de consultas.", pasajero=True)
        if r.status_code >= 500:
            raise ErrorHoja(f"Google tiene un fallo temporal ({r.status_code}).", pasajero=True)
        if r.status_code == 404:
            raise ErrorHoja("No existe ninguna hoja con ese ID. Revisa hoja.id en configuracion.toml.")
        if r.status_code == 403 and ("SERVICE_DISABLED" in texto or "has not been used" in texto):
            raise ErrorHoja("La API de Google Sheets está desactivada en tu proyecto de Google Cloud.")
        if r.status_code in (401, 403):
            raise ErrorHoja(f"La hoja no está compartida con {self.cuenta}. Compártela como editor.")
        if r.status_code == 400 and "Unable to parse range" in texto:
            raise ErrorHoja(
                f"La hoja no tiene las pestañas «{self.cfg.pestana_placas}» y «{self.cfg.pestana_registros}»."
            )
        raise ErrorHoja(f"Google respondió con un error {r.status_code}.", pasajero=True)

    def _rango(self, pestana: str, celdas: str) -> str:
        nombre = pestana.replace("'", "''")
        return quote(f"'{nombre}'!{celdas}", safe="")

    def _valores(self, pestana: str, celdas: str) -> list[list[str]]:
        return self._pedir("GET", f"/values/{self._rango(pestana, celdas)}").get("values", [])

    # Operaciones ------------------------------------------------------------------------

    def probar(self) -> dict:
        datos = self._pedir("GET", params={"fields": "properties.title,sheets.properties.title"})
        pestanas = [h["properties"]["title"] for h in datos.get("sheets", [])]
        faltan = [p for p in (self.cfg.pestana_placas, self.cfg.pestana_registros) if p not in pestanas]
        return {"titulo": datos["properties"]["title"], "pestanas": pestanas, "faltan": faltan, "cuenta": self.cuenta}

    def preparar(self) -> list[str]:
        """Crea las pestañas y encabezados que falten. Nunca cambia un encabezado que ya exista."""
        hecho = []
        faltan = self.probar()["faltan"]
        if faltan:
            pedidos = [{"addSheet": {"properties": {"title": p}}} for p in faltan]
            self._pedir("POST", ":batchUpdate", json={"requests": pedidos})
            hecho += [f"Pestaña «{p}» creada" for p in faltan]
        for pestana, columnas in (
            (self.cfg.pestana_placas, COLUMNAS_PLACAS),
            (self.cfg.pestana_registros, COLUMNAS_REGISTROS),
        ):
            actual = (self._valores(pestana, "1:1") or [[]])[0]
            conocidas = {_clave(c) for c in actual}
            nuevas = [c for c in columnas if c not in conocidas]
            # En «registros» se agregan al final para no mover las tres columnas originales.
            if nuevas and (not actual or pestana == self.cfg.pestana_registros):
                inicio = _letra(len(actual))
                rango = self._rango(pestana, f"{inicio}1:{_letra(len(actual) + len(nuevas) - 1)}1")
                self._pedir("PUT", f"/values/{rango}", params={"valueInputOption": "RAW"}, json={"values": [nuevas]})
                hecho.append(f"Encabezados de «{pestana}»: {', '.join(nuevas)}")
        return hecho

    def leer_permisos(self) -> tuple[list[Permiso], list[str]]:
        filas = self._valores(self.cfg.pestana_placas, "A1:Z")
        encabezado = [_clave(c) for c in filas[0]] if filas else []
        if "placa" not in encabezado:
            # Sin encabezado no se sabe si la lista está vacía o alguien la borró: no se toca nada.
            raise ErrorHoja(f"La pestaña «{self.cfg.pestana_placas}» no tiene la columna «placa» en la primera fila.")
        permisos, errores = {}, []
        for numero, fila in enumerate(filas[1:], start=2):
            datos = dict(zip(encabezado, fila, strict=False))
            if not str(datos.get("placa") or "").strip():
                continue
            try:
                permiso = permiso_desde(datos, origen="hoja")
                permisos[permiso.placa] = permiso
            except ErrorDatos as error:
                errores.append(f"Fila {numero}: {error}")
        return list(permisos.values()), errores

    def agregar_permiso(self, p: Permiso) -> None:
        encabezado = [_clave(c) for c in (self._valores(self.cfg.pestana_placas, "1:1") or [["placa"]])[0]]
        datos = {
            "placa": p.placa,
            "titular": p.titular,
            "tipo": p.tipo,
            "dias": p.dias,
            "desde": p.desde.isoformat() if p.desde else "",
            "hasta": p.hasta.isoformat() if p.hasta else "",
            "hora_inicio": p.hora_inicio.strftime("%H:%M") if p.hora_inicio else "",
            "hora_fin": p.hora_fin.strftime("%H:%M") if p.hora_fin else "",
        }
        self._agregar(self.cfg.pestana_placas, [[datos.get(c, "") for c in encabezado]])

    def enviar_registros(self, filas: list[list]) -> None:
        self._agregar(self.cfg.pestana_registros, filas)

    def ids_enviados(self) -> set[str]:
        """IDs que ya están en la hoja, para no duplicar un envío cuya respuesta se perdió."""
        columna = _letra(COLUMNAS_REGISTROS.index("id"))
        return {f[0] for f in self._valores(self.cfg.pestana_registros, f"{columna}2:{columna}") if f}

    def _agregar(self, pestana: str, filas: list[list]) -> None:
        self._pedir(
            "POST",
            f"/values/{self._rango(pestana, 'A1')}:append",
            # RAW: el texto se guarda tal cual y nunca se interpreta como fórmula.
            params={"valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"},
            json={"values": filas},
        )


def _letra(indice: int) -> str:
    return chr(ord("A") + indice)
