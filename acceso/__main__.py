"""Línea de comandos: python -m acceso <comando>."""

from __future__ import annotations

import argparse
import getpass
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import __version__
from .config import RAIZ, Config, ErrorConfiguracion, cargar
from .datos.base import Base, ErrorDatos


def _iniciar(cfg: Config, args) -> int:
    import uvicorn

    from .sistema import Sistema
    from .web.app import crear_app
    from .web.seguridad import Usuarios

    host, puerto = args.host or cfg.web.host, args.puerto or cfg.web.puerto
    sistema = Sistema(cfg)
    app = crear_app(sistema)
    esquema = "https" if cfg.web.certificado else "http"
    print(f"Panel: {esquema}://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{puerto}", flush=True)
    if not Usuarios(sistema.base, 1).hay():
        print(
            f"Primer uso. Código para crear el administrador desde otro equipo: {app.state.codigo_inicial}", flush=True
        )
    sistema.iniciar()
    try:
        uvicorn.run(
            app,
            host=host,
            port=puerto,
            log_config=None,
            access_log=False,
            server_header=False,
            proxy_headers=False,
            timeout_graceful_shutdown=2,
            ssl_certfile=cfg.ruta(cfg.web.certificado) if cfg.web.certificado else None,
            ssl_keyfile=cfg.ruta(cfg.web.llave) if cfg.web.llave else None,
        )
    finally:
        sistema.detener()
    return 0


def _diagnostico(cfg: Config, _args) -> int:
    from .diagnostico import revisar

    print(f"Modo {cfg.modo}\n")
    fallos = 0
    for punto in revisar(cfg):
        marca = {True: "Bien", False: "REVISAR", None: "–"}[punto.bien]
        print(f"{marca:<8} {punto.nombre:<20} {punto.detalle}", flush=True)
        fallos += punto.bien is False
    print(f"\n{'Todo listo.' if not fallos else f'Hay {fallos} por revisar.'}")
    return 1 if fallos else 0


def _probar(cfg: Config, args) -> int:
    from .puesta_en_marcha import PRUEBAS, probar

    fallidas = probar(cfg, args.componente or list(PRUEBAS))
    print(f"\nPor revisar: {', '.join(fallidas)}." if fallidas else "\nTodas las pruebas pasaron.")
    return 1 if fallidas else 0


def _preparar(cfg: Config, _args) -> int:
    from .datos.hoja import ClienteHoja, ErrorHoja
    from .vision.lector import Lector

    print("Descargando los modelos de lectura, si hace falta…", flush=True)
    Lector(cfg.lectura).cargar()
    print("Lector listo.")
    if cfg.hoja.activa:
        try:
            cambios = ClienteHoja(cfg.hoja, cfg.ruta(cfg.hoja.credenciales)).preparar()
        except ErrorHoja as error:
            print(f"Hoja de cálculo: {error}")
            return 1
        print("\n".join(cambios) or "La hoja de cálculo ya estaba preparada.")
    return 0


def _usuario(cfg: Config, args) -> int:
    from .web.seguridad import Usuarios

    base = Base(cfg.datos / "acceso.db")
    usuarios = Usuarios(base, 1)
    try:
        if args.accion == "listar":
            for u in usuarios.lista():
                print(f"{u['nombre']:<24} {u['rol']}")
            return 0
        if not args.nombre:
            raise ErrorDatos("Falta el nombre del usuario.")
        if args.accion == "borrar":
            usuarios.borrar(args.nombre)
        else:
            clave = getpass.getpass("Contraseña: ")
            if clave != getpass.getpass("Repítela: "):
                raise ErrorDatos("Las contraseñas no coinciden.")
            if args.accion == "crear":
                usuarios.crear(args.nombre, clave, args.rol)
            else:
                usuarios.cambiar_clave(args.nombre, clave)
        print("Hecho.")
        return 0
    finally:
        base.cerrar()


def _evaluar(cfg: Config, args) -> int:
    from .vision.evaluacion import evaluar

    carpeta = Path(args.carpeta)
    if not (carpeta / "etiquetas.csv").exists():
        print(f"Falta {carpeta / 'etiquetas.csv'}, con las columnas archivo, placa y grupo.")
        return 1
    medidas = evaluar(carpeta, cfg)
    for m in medidas:
        if args.detalle or not m.acierto:
            print(
                f"{'bien' if m.acierto else 'MAL ':<5} {m.archivo:<36} esperada {m.esperada:<7} "
                f"leída {m.leida or '–':<7} confianza {m.confianza:.2f}  {m.milisegundos:.0f} ms"
            )
    print(f"\n{'Grupo':<14}{'Aciertos':>10}{'Errores seguros':>17}{'Mediana':>10}")
    for grupo in dict.fromkeys(m.grupo for m in medidas):
        del_grupo = [m for m in medidas if m.grupo == grupo]
        aciertos = f"{sum(m.acierto for m in del_grupo)}/{len(del_grupo)}"
        mediana = sorted(m.milisegundos for m in del_grupo)[len(del_grupo) // 2]
        print(f"{grupo:<14}{aciertos:>10}{sum(m.error_seguro for m in del_grupo):>17}{mediana:>7.0f} ms")
    print("\nUn error seguro es una placa mal leída con confianza suficiente para contar como lectura válida.")
    return 0


def _plano(_cfg: Config, args) -> int:
    from .planos.generar import generar

    return generar(con_pdf=not args.sin_pdf)


def _respaldo(cfg: Config, args) -> int:
    from datetime import datetime

    destino = Path(args.destino) if args.destino else cfg.datos / "respaldos"
    base = Base(cfg.datos / "acceso.db")
    archivo = base.respaldar(destino / f"acceso-{datetime.now(cfg.zona):%Y%m%d-%H%M%S}.db")
    base.cerrar()
    print(f"Respaldo guardado en {archivo}")
    return 0


def _registro(cfg: Config, detallado: bool) -> None:
    cfg.datos.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    consola = logging.StreamHandler()
    archivo = RotatingFileHandler(cfg.datos / "acceso.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    raiz = logging.getLogger()
    raiz.setLevel(logging.DEBUG if detallado else logging.INFO)
    for salida in (consola, archivo):
        salida.setFormatter(formato)
        raiz.addHandler(salida)
    for ruidoso in ("uvicorn.access", "open_image_models", "fast_plate_ocr", "urllib3", "google"):
        logging.getLogger(ruidoso).setLevel(logging.WARNING)


def main(argumentos: list[str] | None = None) -> int:
    for salida in (sys.stdout, sys.stderr):
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="python -m acceso", description="Control de acceso vehicular por matrícula.")
    p.add_argument("--config", help="archivo de configuración (por defecto, configuracion.toml)")
    p.add_argument("--detallado", action="store_true", help="muestra más información en la consola")
    p.add_argument("--version", action="version", version=__version__)
    comandos = p.add_subparsers(dest="comando", required=True, metavar="comando")

    c = comandos.add_parser("iniciar", help="arranca el sistema y el panel web")
    c.add_argument("--host", help="dirección donde escucha el panel")
    c.add_argument("--puerto", type=int)
    c.set_defaults(funcion=_iniciar)
    comandos.add_parser("diagnostico", help="revisa cámara, lector, hoja y equipo").set_defaults(funcion=_diagnostico)
    c = comandos.add_parser("probar", help="prueba guiada de cada componente del montaje")
    c.add_argument(
        "componente", nargs="*", help="semaforo, zumbador, servo, rele, ultrasonido, fotocelula, parada, pulsador"
    )
    c.set_defaults(funcion=_probar)
    comandos.add_parser("preparar", help="descarga los modelos y prepara la hoja").set_defaults(funcion=_preparar)
    c = comandos.add_parser("usuario", help="administra quién entra en el panel")
    c.add_argument("accion", choices=("crear", "clave", "borrar", "listar"))
    c.add_argument("nombre", nargs="?")
    c.add_argument("--rol", choices=("administrador", "operador"), default="operador")
    c.set_defaults(funcion=_usuario)
    c = comandos.add_parser("evaluar", help="mide los aciertos del lector con imágenes etiquetadas")
    c.add_argument("carpeta", nargs="?", default=str(RAIZ / "datos_prueba"))
    c.add_argument("--detalle", action="store_true", help="muestra también los aciertos")
    c.set_defaults(funcion=_evaluar)
    c = comandos.add_parser("plano", help="vuelve a dibujar los planos a partir del cableado")
    c.add_argument("--sin-pdf", action="store_true", help="solo genera los SVG")
    c.set_defaults(funcion=_plano)
    c = comandos.add_parser("respaldo", help="guarda una copia de la base de datos")
    c.add_argument("destino", nargs="?")
    c.set_defaults(funcion=_respaldo)

    args = p.parse_args(argumentos)
    try:
        if args.comando == "probar" and (malos := set(args.componente) - _componentes()):
            raise ErrorDatos(f"No conozco: {', '.join(malos)}.")
        cfg = cargar(args.config)
        _registro(cfg, args.detallado)
        return args.funcion(cfg, args)
    except (ErrorConfiguracion, ErrorDatos) as error:
        print(error, file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0


def _componentes() -> set[str]:
    from .puesta_en_marcha import PRUEBAS

    return set(PRUEBAS)


if __name__ == "__main__":
    raise SystemExit(main())
