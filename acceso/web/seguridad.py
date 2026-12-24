"""Usuarios, sesiones y límites de intentos del panel."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from datetime import timedelta

from ..datos.base import Base, ErrorDatos, _texto, ahora_utc

# Parámetros de scrypt recomendados por OWASP para 32 MB de memoria.
N, R, P = 2**15, 8, 3
MINIMO_CLAVE = 10


def _derivar(clave: str, sal: bytes) -> bytes:
    return hashlib.scrypt(clave.encode(), salt=sal, n=N, r=R, p=P, maxmem=2**26, dklen=32)


def cifrar(clave: str) -> str:
    sal = secrets.token_bytes(16)
    return f"scrypt${sal.hex()}${_derivar(clave, sal).hex()}"


# Se compara contra esta clave cuando el usuario no existe: así la respuesta
# tarda lo mismo y no revela qué nombres están registrados.
_SENUELO = cifrar(secrets.token_hex(16))


def coincide(clave: str, guardada: str) -> bool:
    _, sal, esperado = guardada.split("$")
    return hmac.compare_digest(_derivar(clave, bytes.fromhex(sal)).hex(), esperado)


class Intentos:
    """Bloquea durante unos minutos tras varios fallos seguidos desde el mismo origen."""

    def __init__(self, maximo: int = 5, ventana_s: float = 300):
        self.maximo, self.ventana_s = maximo, ventana_s
        self._fallos: dict[str, list[float]] = {}
        self._candado = threading.Lock()

    def bloqueado(self, origen: str) -> bool:
        with self._candado:
            recientes = [t for t in self._fallos.get(origen, []) if time.monotonic() - t < self.ventana_s]
            self._fallos[origen] = recientes
            return len(recientes) >= self.maximo

    def fallo(self, origen: str) -> None:
        with self._candado:
            self._fallos.setdefault(origen, []).append(time.monotonic())
            if len(self._fallos) > 2000:
                self._fallos.pop(next(iter(self._fallos)))

    def limpiar(self, origen: str) -> None:
        with self._candado:
            self._fallos.pop(origen, None)


class Usuarios:
    def __init__(self, base: Base, horas: float):
        self.base, self.horas = base, horas

    def hay(self) -> bool:
        return self.base.con.execute("SELECT 1 FROM usuarios LIMIT 1").fetchone() is not None

    def lista(self) -> list[dict]:
        return [dict(f) for f in self.base.con.execute("SELECT nombre, rol, creado FROM usuarios ORDER BY nombre")]

    def crear(self, nombre: str, clave: str, rol: str = "operador") -> None:
        nombre = nombre.strip()
        if not 3 <= len(nombre) <= 40:
            raise ErrorDatos("El nombre de usuario debe tener entre 3 y 40 caracteres.")
        if len(clave) < MINIMO_CLAVE:
            raise ErrorDatos(f"La contraseña debe tener al menos {MINIMO_CLAVE} caracteres.")
        if clave.lower() == nombre.lower() or len(set(clave)) < 4:
            raise ErrorDatos("Esa contraseña es demasiado fácil de adivinar.")
        if rol not in ("administrador", "operador"):
            raise ErrorDatos("El rol debe ser administrador u operador.")
        with self.base.con as con:
            if con.execute("SELECT 1 FROM usuarios WHERE nombre = ?", (nombre,)).fetchone():
                raise ErrorDatos(f"Ya existe el usuario {nombre}.")
            con.execute("INSERT INTO usuarios VALUES (?, ?, ?, ?)", (nombre, cifrar(clave), rol, _texto(ahora_utc())))

    def cambiar_clave(self, nombre: str, clave: str) -> None:
        if len(clave) < MINIMO_CLAVE:
            raise ErrorDatos(f"La contraseña debe tener al menos {MINIMO_CLAVE} caracteres.")
        with self.base.con as con:
            if not con.execute("UPDATE usuarios SET clave = ? WHERE nombre = ?", (cifrar(clave), nombre)).rowcount:
                raise ErrorDatos(f"No existe el usuario {nombre}.")
            con.execute("DELETE FROM sesiones WHERE usuario = ?", (nombre,))

    def borrar(self, nombre: str) -> None:
        with self.base.con as con:
            fila = con.execute("SELECT rol FROM usuarios WHERE nombre = ?", (nombre,)).fetchone()
            if not fila:
                raise ErrorDatos(f"No existe el usuario {nombre}.")
            total = con.execute("SELECT count(*) FROM usuarios WHERE rol = 'administrador'").fetchone()[0]
            if fila["rol"] == "administrador" and total == 1:
                raise ErrorDatos("Es el único administrador. Crea otro antes de borrarlo.")
            con.execute("DELETE FROM usuarios WHERE nombre = ?", (nombre,))

    def entrar(self, nombre: str, clave: str) -> tuple[str, dict] | None:
        """Devuelve el testigo de la sesión y el usuario, o None si no coincide."""
        fila = self.base.con.execute("SELECT * FROM usuarios WHERE nombre = ?", (nombre.strip(),)).fetchone()
        if not coincide(clave, fila["clave"] if fila else _SENUELO) or not fila:
            return None
        testigo = secrets.token_urlsafe(32)
        vence = ahora_utc() + timedelta(hours=self.horas)
        with self.base.con as con:
            # Se guarda solo la huella: quien copie la base no puede usar las sesiones.
            con.execute("INSERT INTO sesiones VALUES (?, ?, ?)", (_huella(testigo), fila["nombre"], _texto(vence)))
        return testigo, {"nombre": fila["nombre"], "rol": fila["rol"]}

    def de_sesion(self, testigo: str | None) -> dict | None:
        if not testigo:
            return None
        fila = self.base.con.execute(
            "SELECT u.nombre, u.rol FROM sesiones s JOIN usuarios u ON u.nombre = s.usuario "
            "WHERE s.huella = ? AND s.vence > ?",
            (_huella(testigo), _texto(ahora_utc())),
        ).fetchone()
        return dict(fila) if fila else None

    def salir(self, testigo: str | None) -> None:
        if testigo:
            with self.base.con as con:
                con.execute("DELETE FROM sesiones WHERE huella = ?", (_huella(testigo),))


def _huella(testigo: str) -> str:
    return hashlib.sha256(testigo.encode()).hexdigest()
