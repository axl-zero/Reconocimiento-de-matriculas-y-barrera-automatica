"""Servidor del panel: API, video en vivo y archivos estáticos."""

# Sin «from __future__ import annotations»: FastAPI debe poder ver los permisos (Persona, Admin)
# que se definen dentro de crear_app.
import asyncio
import json
import logging
import mimetypes
import re
import secrets
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated
from urllib.parse import urlparse

import cv2
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .. import __version__
from ..config import RAIZ
from ..datos.base import COLUMNAS_CSV, ErrorDatos, a_csv, desde_csv, permiso_desde
from ..dominio.placas import interpretar, separar
from ..hardware.pines import CABLES, CONECTOR
from ..sistema import ErrorOperacion, Sistema
from .seguridad import Intentos, Usuarios

registro = logging.getLogger(__name__)
ESTATICO = Path(__file__).parent / "estatico"
# Windows puede tener estos tipos mal registrados, y el navegador rechaza el código que llega como texto.
for _tipo, _extension in (
    ("text/javascript", ".js"),
    ("text/css", ".css"),
    ("image/svg+xml", ".svg"),
    ("font/ttf", ".ttf"),
):
    mimetypes.add_type(_tipo, _extension)
GALLETA = "acceso_sesion"
CABECERAS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; "
    "frame-ancestors 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
}


class Entrada(BaseModel):
    usuario: str = Field(max_length=60)
    clave: str = Field(max_length=200)


class Configurar(Entrada):
    codigo: str = Field(default="", max_length=40)


class NuevoUsuario(Entrada):
    rol: str = "operador"


class DatosPermiso(BaseModel):
    placa: str = Field(max_length=20)
    titular: str = Field(default="", max_length=80)
    tipo: str = Field(default="Residente", max_length=30)
    desde: str = Field(default="", max_length=10)
    hasta: str = Field(default="", max_length=10)
    dias: str = Field(default="", max_length=7)
    hora_inicio: str = Field(default="", max_length=8)
    hora_fin: str = Field(default="", max_length=8)
    bloqueada: bool = False


class Apertura(BaseModel):
    mantener: bool = False


class Aprobacion(BaseModel):
    placa: str = Field(default="", max_length=20)
    agregar: bool = False
    titular: str = Field(default="", max_length=80)


class Llegada(BaseModel):
    placa: str = Field(default="", max_length=20)
    foto: str = Field(default="", max_length=80)


class Prueba(BaseModel):
    nombre: str
    activa: bool


class _Video:
    """Codifica cada cuadro una sola vez aunque lo miren varias personas."""

    def __init__(self, sistema: Sistema):
        self.sistema = sistema
        self._numero = -1
        self._jpeg = b""
        self._candado = threading.Lock()

    def cuadros(self):
        numero, fallos = 0, 0
        while fallos < 40:
            cuadro, numero = self.sistema.camara.esperar(numero, 0.5)
            if cuadro is None:
                fallos += 1
                continue
            fallos = 0
            with self._candado:
                if self._numero != numero:
                    if cuadro.shape[1] > 960:
                        cuadro = cv2.resize(cuadro, (960, round(cuadro.shape[0] * 960 / cuadro.shape[1])))
                    self._jpeg = cv2.imencode(".jpg", cuadro, [cv2.IMWRITE_JPEG_QUALITY, 74])[1].tobytes()
                    self._numero = numero
                datos = self._jpeg
            yield b"--cuadro\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n%s\r\n" % (len(datos), datos)
            time.sleep(0.08)


def crear_app(sistema: Sistema, codigo_inicial: str | None = None) -> FastAPI:
    app = FastAPI(title="Acceso vehicular", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)
    usuarios = Usuarios(sistema.base, sistema.cfg.web.horas_sesion)
    # El límite por equipo es estricto; el del usuario es más amplio para que nadie pueda
    # dejar fuera al portero solo por equivocarse a propósito con su nombre.
    por_equipo, por_usuario = Intentos(5), Intentos(20)
    video = _Video(sistema)
    codigo_inicial = codigo_inicial or secrets.token_hex(4)
    app.state.codigo_inicial = codigo_inicial
    zona = sistema.cfg.zona

    # Protección común ---------------------------------------------------------------------------

    @app.middleware("http")
    async def proteger(peticion: Request, seguir):
        if peticion.method not in ("GET", "HEAD") and not _mismo_origen(peticion):
            respuesta: Response = JSONResponse({"detail": "Petición rechazada por venir de otra página."}, 403)
        else:
            respuesta = await seguir(peticion)
        for nombre, valor in CABECERAS.items():
            respuesta.headers.setdefault(nombre, valor)
        if peticion.url.path.startswith("/api/"):
            respuesta.headers.setdefault("Cache-Control", "no-store")
        return respuesta

    @app.exception_handler(ErrorDatos)
    @app.exception_handler(ErrorOperacion)
    async def explicar(_: Request, error: Exception):
        return JSONResponse({"detail": str(error)}, 409 if isinstance(error, ErrorOperacion) else 422)

    def usuario(peticion: Request) -> dict:
        actual = usuarios.de_sesion(peticion.cookies.get(GALLETA))
        if not actual:
            raise HTTPException(401, "Entra para continuar.")
        return actual

    def administrador(actual: Annotated[dict, Depends(usuario)]) -> dict:
        if actual["rol"] != "administrador":
            raise HTTPException(403, "Solo un administrador puede hacer esto.")
        return actual

    Persona = Annotated[dict, Depends(usuario)]
    Admin = Annotated[dict, Depends(administrador)]

    def solo_simulado():
        if not sistema.mundo:
            raise HTTPException(404, "Solo disponible en modo simulado.")
        return sistema.mundo

    # Sesión ---------------------------------------------------------------------------------------

    def _abrir_sesion(peticion: Request, respuesta: Response, nombre: str, clave: str) -> dict:
        equipo, cuenta = _equipo(peticion), nombre.strip().lower()
        if por_equipo.bloqueado(equipo) or por_usuario.bloqueado(cuenta):
            raise HTTPException(429, "Demasiados intentos. Espera cinco minutos.")
        sesion = usuarios.entrar(nombre, clave)
        if not sesion:
            por_equipo.fallo(equipo)
            por_usuario.fallo(cuenta)
            raise HTTPException(401, "El usuario o la contraseña no coinciden.")
        por_equipo.limpiar(equipo)
        por_usuario.limpiar(cuenta)
        testigo, actual = sesion
        respuesta.set_cookie(
            GALLETA,
            testigo,
            httponly=True,
            samesite="strict",
            secure=peticion.url.scheme == "https",
            max_age=int(sistema.cfg.web.horas_sesion * 3600),
        )
        return actual

    @app.get("/api/sesion")
    def ver_sesion(peticion: Request):
        actual = usuarios.de_sesion(peticion.cookies.get(GALLETA))
        return {
            "usuario": actual,
            "configurar": not usuarios.hay(),
            "local": _es_local(peticion),
            "nombre": sistema.cfg.nombre,
            "modo": sistema.cfg.modo,
        }

    @app.post("/api/sesion")
    def entrar(datos: Entrada, peticion: Request, respuesta: Response):
        return _abrir_sesion(peticion, respuesta, datos.usuario, datos.clave)

    @app.delete("/api/sesion")
    def salir(peticion: Request, respuesta: Response):
        usuarios.salir(peticion.cookies.get(GALLETA))
        respuesta.delete_cookie(GALLETA)
        return {}

    @app.post("/api/configurar")
    def configurar(datos: Configurar, peticion: Request, respuesta: Response):
        """Crea el primer administrador. Desde otro equipo exige el código que muestra la consola."""
        if usuarios.hay():
            raise HTTPException(409, "Este sistema ya tiene un administrador.")
        if not _es_local(peticion):
            if por_equipo.bloqueado(_equipo(peticion)):
                raise HTTPException(429, "Demasiados intentos. Espera cinco minutos.")
            if not secrets.compare_digest(datos.codigo.strip().lower().encode(), codigo_inicial.encode()):
                por_equipo.fallo(_equipo(peticion))
                raise HTTPException(403, "El código no coincide con el que muestra la consola del equipo.")
        usuarios.crear(datos.usuario, datos.clave, "administrador")
        return _abrir_sesion(peticion, respuesta, datos.usuario, datos.clave)

    @app.get("/api/usuarios")
    def ver_usuarios(_: Admin):
        return usuarios.lista()

    @app.post("/api/usuarios", status_code=201)
    def crear_usuario(datos: NuevoUsuario, _: Admin):
        usuarios.crear(datos.usuario, datos.clave, datos.rol)
        return usuarios.lista()

    @app.delete("/api/usuarios/{nombre}")
    def borrar_usuario(nombre: str, _: Admin):
        usuarios.borrar(nombre)
        return usuarios.lista()

    # Estado en vivo ---------------------------------------------------------------------------------

    reciente: list = [0.0, {}]

    def _estado() -> dict:
        # Varias pantallas abiertas comparten la misma foto del estado.
        if time.monotonic() - reciente[0] > 0.1:
            reciente[1] = {**sistema.estado(), "avisos": sistema.avisos()}
            reciente[0] = time.monotonic()
        return reciente[1]

    @app.get("/api/estado")
    def ver_estado(_: Persona):
        return _estado()

    @app.get("/api/flujo")
    async def flujo(peticion: Request, _: Persona):
        async def eventos():
            anterior, silencio = "", 0.0
            while not await peticion.is_disconnected():
                actual = json.dumps(await run_in_threadpool(_estado), ensure_ascii=False)
                if actual != anterior or silencio > 10:
                    yield f"data: {actual}\n\n"
                    anterior, silencio = actual, 0.0
                await asyncio.sleep(0.15)
                silencio += 0.15
                if not usuarios.de_sesion(peticion.cookies.get(GALLETA)):
                    yield "event: salir\ndata: {}\n\n"
                    return

        return StreamingResponse(eventos(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})

    @app.get("/api/video")
    def ver_video(_: Persona):
        return StreamingResponse(video.cuadros(), media_type="multipart/x-mixed-replace; boundary=cuadro")

    @app.get("/salud")
    def salud():
        """Para vigilancia externa: responde 503 si el sistema no puede atender vehículos."""
        bien = sistema.camara.funciona and sistema.lector_listo and sistema.barrera.estado.value != "DETENIDA"
        return JSONResponse({"bien": bien}, 200 if bien else 503)

    # Barrera y vehículo en espera ----------------------------------------------------------------------

    @app.post("/api/barrera/abrir")
    def abrir(datos: Apertura, actual: Persona):
        sistema.abrir(actual["nombre"], datos.mantener)
        return {}

    @app.post("/api/barrera/cerrar")
    def cerrar(actual: Persona):
        sistema.cerrar(actual["nombre"])
        return {}

    @app.post("/api/barrera/detener")
    def detener(actual: Persona):
        sistema.parar(actual["nombre"])
        return {}

    @app.post("/api/barrera/rearmar")
    def rearmar(actual: Persona):
        sistema.rearmar(actual["nombre"])
        return {}

    @app.post("/api/espera/{id_}/aprobar")
    def aprobar(id_: str, datos: Aprobacion, actual: Persona):
        if datos.agregar and actual["rol"] != "administrador":
            raise HTTPException(403, "Solo un administrador puede agregar placas a la lista.")
        sistema.aprobar(id_, actual["nombre"], datos.placa, datos.agregar, datos.titular)
        return {}

    @app.post("/api/espera/{id_}/rechazar")
    def rechazar(id_: str, actual: Persona):
        sistema.rechazar(id_, actual["nombre"])
        return {}

    # Placas ------------------------------------------------------------------------------------------------

    def _permiso_dict(fila: dict) -> dict:
        return {**fila, "legible": separar(fila["placa"]), "bloqueada": bool(fila["bloqueada"])}

    @app.get("/api/placas")
    def ver_placas(_: Persona, buscar: str = ""):
        return [_permiso_dict(f) for f in sistema.base.permisos(buscar)]

    @app.post("/api/placas", status_code=201)
    def crear_placa(datos: DatosPermiso, _: Admin):
        permiso = permiso_desde(datos.model_dump())
        if sistema.base.permiso(permiso.placa):
            raise ErrorDatos(f"{separar(permiso.placa)} ya está en la lista.")
        sistema.base.guardar_permiso(permiso)
        return {"placa": permiso.placa}

    @app.put("/api/placas/{placa}")
    def cambiar_placa(placa: str, datos: DatosPermiso, _: Admin):
        actual = sistema.base.permiso(placa)
        if not actual:
            raise HTTPException(404, "Esa placa ya no está en la lista.")
        if actual.origen == "hoja":
            raise ErrorDatos("Esta placa viene de la hoja de cálculo. Cámbiala allí.")
        nuevo = permiso_desde(datos.model_dump())
        if nuevo.placa != placa:
            if sistema.base.permiso(nuevo.placa):
                raise ErrorDatos(f"{separar(nuevo.placa)} ya está en la lista.")
            sistema.base.borrar_permiso(placa)
        sistema.base.guardar_permiso(nuevo)
        return {"placa": nuevo.placa}

    @app.delete("/api/placas/{placa}")
    def quitar_placa(placa: str, _: Admin):
        actual = sistema.base.permiso(placa)
        if actual and actual.origen == "hoja":
            raise ErrorDatos("Esta placa viene de la hoja de cálculo. Bórrala allí.")
        if not sistema.base.borrar_permiso(placa):
            raise HTTPException(404, "Esa placa ya no está en la lista.")
        return {}

    @app.post("/api/placas/importar")
    async def importar(peticion: Request, _: Admin):
        cuerpo = await peticion.body()
        if len(cuerpo) > 1_000_000:
            raise ErrorDatos("El archivo pesa más de 1 MB.")
        try:
            texto = cuerpo.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto = cuerpo.decode("cp1252", "replace")  # Excel en español guarda así sus CSV
        permisos, errores = desde_csv(texto)

        def guardar():
            for permiso in permisos:
                sistema.base.guardar_permiso(permiso)

        await run_in_threadpool(guardar)
        return {"guardadas": len(permisos), "errores": errores}

    @app.get("/api/placas.csv")
    def exportar_placas(_: Persona):
        return _descarga(a_csv(sistema.base.permisos(), COLUMNAS_CSV), "placas.csv")

    # Registros -----------------------------------------------------------------------------------------------

    def _filtros(buscar: str, resultado: str, desde: str, hasta: str) -> dict:
        def dia(valor: str) -> datetime | None:
            try:
                return datetime.strptime(valor, "%Y-%m-%d").replace(tzinfo=zona) if valor else None
            except ValueError as error:
                raise ErrorDatos("La fecha no es válida.") from error

        fin = dia(hasta)
        return {
            "buscar": buscar,
            "resultado": resultado,
            "desde": dia(desde),
            "hasta": fin + timedelta(days=1) if fin else None,
        }

    def _registro_dict(fila: dict) -> dict:
        momento = datetime.fromisoformat(fila["momento"]).astimezone(zona)
        return {
            **fila,
            "legible": separar(fila["placa"]) if fila["placa"] else "",
            "momento": momento.isoformat(),
            "fecha": momento.strftime("%Y-%m-%d %H:%M:%S"),
        }

    @app.get("/api/registros")
    def ver_registros(
        _: Persona,
        buscar: str = "",
        resultado: str = "",
        desde: str = "",
        hasta: str = "",
        limite: Annotated[int, Query(ge=1, le=200)] = 50,
        salto: Annotated[int, Query(ge=0)] = 0,
    ):
        filas, total = sistema.base.registros(**_filtros(buscar, resultado, desde, hasta), limite=limite, salto=salto)
        hoy = datetime.now(zona).replace(hour=0, minute=0, second=0, microsecond=0)
        return {"filas": [_registro_dict(f) for f in filas], "total": total, "hoy": sistema.base.resumen(hoy)}

    @app.get("/api/registros.csv")
    def exportar_registros(_: Persona, buscar: str = "", resultado: str = "", desde: str = "", hasta: str = ""):
        filas, _total = sistema.base.registros(**_filtros(buscar, resultado, desde, hasta), limite=100_000)
        columnas = ("fecha", "placa", "resultado", "motivo", "metodo", "confianza", "usuario", "id")
        return _descarga(a_csv([_registro_dict(f) for f in filas], columnas), "registros.csv")

    @app.get("/api/fotos/{mes}/{archivo}")
    def ver_foto(mes: str, archivo: str, _: Persona):
        if not re.fullmatch(r"\d{4}-\d{2}", mes) or not re.fullmatch(r"[0-9a-f]{32}\.jpg", archivo):
            raise HTTPException(404, "La foto no existe.")
        ruta = sistema.fotos / mes / archivo
        if not ruta.exists():
            raise HTTPException(404, f"La foto ya se borró: solo se guardan {sistema.cfg.retencion.dias_fotos} días.")
        return FileResponse(ruta, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})

    # Conexiones --------------------------------------------------------------------------------------------------

    @app.get("/api/cableado")
    def cableado(_: Persona):
        cables = [{**vars(c), "funcion": c.funcion, "gpio": c.gpio} for c in CABLES]
        return {"conector": CONECTOR, "cables": cables}

    @app.post("/api/hoja/sincronizar")
    def sincronizar(_: Admin):
        if not sistema.hoja:
            raise ErrorOperacion("La hoja de cálculo no está configurada.")
        sistema.hoja.pedir()
        return {}

    # Banco de pruebas (solo en modo simulado) ---------------------------------------------------------------------

    @app.get("/api/simulador/fotos")
    def fotos_prueba(_: Persona):
        solo_simulado()
        carpeta = RAIZ / "datos_prueba" / "fotos"
        nombres = [f.name for f in carpeta.glob("*") if f.suffix.lower() in (".jpg", ".png", ".webp")]
        return sorted(nombres, key=lambda n: (not n.startswith("real"), n))

    @app.post("/api/simulador/llegar")
    def llegar(datos: Llegada, _: Persona):
        mundo = solo_simulado()
        if datos.foto:
            if datos.foto not in fotos_prueba(_):
                raise ErrorDatos("Esa foto no existe.")
            mundo.llegar("", datos.foto)
            return {}
        placa = interpretar(datos.placa)
        if not placa:
            raise ErrorDatos("Escribe una placa colombiana, como ABC123 o ABC12D.")
        if len(mundo.cola) >= 5:
            raise ErrorDatos("Ya hay cinco vehículos en fila.")
        mundo.llegar(placa.texto)
        return {}

    @app.post("/api/simulador/retirar")
    def retirar(_: Persona):
        solo_simulado().retirar()
        return {}

    @app.post("/api/simulador/pulsador")
    def pulsador(_: Persona):
        solo_simulado().pulsar_abrir()
        return {}

    @app.post("/api/simulador/probar")
    def probar(datos: Prueba, _: Persona):
        mundo = solo_simulado()
        if datos.nombre == "obstaculo":
            mundo.obstaculo = datos.activa
        elif datos.nombre == "parada":
            mundo.parada_pulsada = datos.activa
        elif datos.nombre in vars(mundo.fallas):
            setattr(mundo.fallas, datos.nombre, datos.activa)
            if datos.nombre == "internet" and sistema.hoja:
                sistema.hoja.pedir()
        else:
            raise ErrorDatos("Prueba desconocida.")
        return {}

    # Archivos del panel ---------------------------------------------------------------------------------------------

    @app.get("/", include_in_schema=False)
    def inicio():
        return FileResponse(ESTATICO / "index.html", headers={"Cache-Control": "no-cache"})

    @app.get("/planos/{nombre}")
    def plano(nombre: str, _: Persona):
        if not re.fullmatch(r"[a-z0-9-]+\.svg", nombre) or not (RAIZ / "docs" / "plano" / nombre).exists():
            raise HTTPException(404, "Ese plano no existe.")
        # Los planos traen estilos propios; se abren aislados, sin acceso a la sesión.
        return FileResponse(
            RAIZ / "docs" / "plano" / nombre,
            media_type="image/svg+xml",
            headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"},
        )

    app.mount("/", StaticFiles(directory=ESTATICO), name="estatico")
    return app


def _equipo(peticion: Request) -> str:
    return peticion.client.host if peticion.client else "?"


def _es_local(peticion: Request) -> bool:
    """Solo es local quien abre el panel en el propio equipo, sin proxy de por medio."""
    reenviada = "x-forwarded-for" in peticion.headers or "forwarded" in peticion.headers
    nombre = urlparse(f"//{peticion.headers.get('host', '')}").hostname
    return _equipo(peticion) in ("127.0.0.1", "::1") and nombre in ("127.0.0.1", "::1", "localhost") and not reenviada


def _mismo_origen(peticion: Request) -> bool:
    """Exige una cabecera que otra página no puede enviar, y que el origen sea este mismo servidor."""
    origen = peticion.headers.get("origin")
    if origen and urlparse(origen).netloc != peticion.headers.get("host"):
        return False
    return peticion.headers.get("x-acceso") == "panel"


def _descarga(texto: str, nombre: str) -> Response:
    return Response(
        texto, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{nombre}"'}
    )
