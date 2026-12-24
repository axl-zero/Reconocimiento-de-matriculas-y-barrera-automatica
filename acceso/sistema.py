"""Coordina cámara, lectura, decisión, barrera y registro.

Hay un hilo por ritmo de trabajo: control de la barrera (20 veces por segundo y sin nada
lento dentro), lectura de matrículas, hoja de cálculo y mantenimiento.
"""

from __future__ import annotations

import logging
import os
import socket
import threading
import time
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from .config import Config
from .datos.base import Base, ErrorDatos, ahora_utc, permiso_desde
from .datos.hoja import ClienteHoja
from .datos.hoja_simulada import HojaSimulada
from .datos.sincronizador import Sincronizador
from .dominio.barrera import ControlBarrera, Entradas, Estado, Orden
from .dominio.consenso import Acuerdo, Consenso
from .dominio.decision import Resultado, decidir
from .dominio.placas import Placa as Matricula
from .dominio.placas import interpretar, parecida, separar
from .hardware.placa import Lecturas, Placa, fabrica_real
from .hardware.simulador import Mundo
from .vision.camara import Camara
from .vision.lector import Lector, Lectura

registro = logging.getLogger(__name__)
CICLO_S = 0.05
SE_FUE_S = 3.0
ILEGIBLE_S = 8.0
MISMA_PLACA_S = 12.0


class ErrorOperacion(ValueError):
    """La acción pedida no se puede hacer ahora; el mensaje explica por qué."""


@dataclass
class Visita:
    """Un vehículo frente a la barrera, desde que se identifica hasta que se va."""

    placa: str
    resultado: Resultado
    motivo: str
    confianza: float | None = None
    foto: str = ""
    permiso: dict | None = None
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    inicio: float = field(default_factory=time.monotonic)
    momento: datetime = field(default_factory=ahora_utc)
    atendida: bool = False

    def como_dict(self) -> dict:
        return {
            "id": self.id,
            "placa": self.placa,
            "legible": separar(self.placa) if self.placa else "",
            "resultado": self.resultado.value,
            "motivo": self.motivo,
            "confianza": self.confianza,
            "foto": self.foto,
            "permiso": self.permiso,
            "atendida": self.atendida,
            "momento": self.momento.isoformat(),
        }


class Sistema:
    def __init__(
        self,
        cfg: Config,
        lector: Lector | None = None,
        mundo: Mundo | None = None,
        cliente_hoja: ClienteHoja | None = None,
    ):
        self.cfg = cfg
        self.base = Base(cfg.datos / "acceso.db")
        self.fotos = cfg.datos / "fotos"
        self.fotos.mkdir(parents=True, exist_ok=True)
        self.mundo = mundo or (Mundo(cfg) if cfg.simulado else None)
        self.placa = Placa(cfg, self.mundo.fabrica if self.mundo else fabrica_real())
        # Con relé, el cierre y sus protecciones son de la central comercial: aquí nunca se baja nada.
        con_servo = cfg.barrera.actuador == "servo"
        self.barrera = ControlBarrera(
            cfg.barrera, time.monotonic, self.placa.probar_fotocelula if con_servo else lambda: True
        )
        self.camara = Camara(cfg.camara, self.mundo)
        self.lector = lector or Lector(cfg.lectura)
        self.consenso = Consenso(cfg.lectura.lecturas_iguales, cfg.lectura.ventana_s, cfg.lectura.confianza_minima)
        self.hoja: Sincronizador | None = None
        self.hoja_simulada: HojaSimulada | None = None
        cliente = cliente_hoja
        if cliente is None and cfg.hoja.activa:
            cliente = ClienteHoja(cfg.hoja, cfg.ruta(cfg.hoja.credenciales))
        elif cliente is None and cfg.simulado:
            falsa = self.hoja_simulada = HojaSimulada()
            credenciales = falsa.escribir_credenciales(cfg.datos / "hoja-simulada.json")
            cliente = ClienteHoja(replace(cfg.hoja, id=falsa.ID), credenciales, falsa.base)
        if cliente:
            self.hoja = Sincronizador(
                self.base, cliente, cfg.zona, cfg.hoja.cada_s, lambda: not (self.mundo and self.mundo.fallas.internet)
            )

        # Con una cámara de verdad y el resto simulado, ver una placa ya cuenta como presencia:
        # así se puede probar el lector mostrando una placa a la cámara web.
        self._presencia_por_camara = cfg.simulado and cfg.camara.fuente != "simulada"
        self._candado = threading.RLock()
        self._parar = threading.Event()
        self._hilos: list[threading.Thread] = []
        self.entradas = Lecturas(None, False, False, False)
        self.visita: Visita | None = None
        self.cajas: list[Lectura] = []
        self.lector_listo = False
        self.error_lector = ""
        self._recientes: dict[str, float] = {}
        self._presente_desde: float | None = None
        self._ultima_presencia = 0.0
        self._ultima_vision = time.monotonic()
        self._ciclos = 0
        self._ultimo_cuadro: np.ndarray | None = None

    # Vida del sistema --------------------------------------------------------------------

    def iniciar(self) -> None:
        if self.mundo:
            self.mundo.iniciar()
        self.camara.iniciar()
        time.sleep(0.2)
        self.entradas = self.placa.leer()
        self._posicion_inicial()
        if self.hoja:
            self.hoja.iniciar()
        for nombre, funcion in (
            ("control", self._bucle_control),
            ("lectura", self._bucle_lectura),
            ("mantenimiento", self._bucle_mantenimiento),
        ):
            hilo = threading.Thread(target=funcion, name=nombre, daemon=True)
            hilo.start()
            self._hilos.append(hilo)
        _avisar_systemd("READY=1")

    def _posicion_inicial(self) -> None:
        """Tras un corte de luz no se sabe dónde quedó el brazo: solo baja si es seguro que no hay nada debajo."""
        if self.cfg.barrera.actuador != "servo" or self.entradas.emergencia:
            return
        if self.entradas.paso_libre and self.placa.probar_fotocelula():
            self.placa.ejecutar(Orden.BAJAR)
        else:
            self._ordenar_abrir("Arranque sin confirmar que el paso esté libre")

    def detener(self) -> None:
        self._parar.set()
        for hilo in self._hilos:
            hilo.join(3)
        self.camara.detener()
        if self.hoja:
            self.hoja.detener()
        self.placa.cerrar()
        if self.mundo:
            self.mundo.detener()
        if self.hoja_simulada:
            self.hoja_simulada.cerrar()
        self.base.cerrar()

    # Control de la barrera -----------------------------------------------------------------

    def _bucle_control(self) -> None:
        while not self._parar.wait(CICLO_S):
            try:
                self._controlar()
            except Exception:
                registro.exception("Fallo en el control de la barrera")
                time.sleep(0.2)

    def _controlar(self) -> None:
        lecturas = self.placa.leer()
        ahora = time.monotonic()
        with self._candado:
            antes = self.barrera.estado
            self.entradas = lecturas
            orden = self.barrera.actualizar(Entradas(lecturas.paso_libre, lecturas.emergencia))
            if orden:
                self.placa.ejecutar(orden)
            if lecturas.pulsador and self.barrera.estado is not Estado.DETENIDA:
                self._abrir_manual("pulsador", "", "Pulsador de la portería")
            if antes is not self.barrera.estado:
                self._al_cambiar_barrera(antes)
            self._seguir_presencia(lecturas, ahora)
            averiada = self.barrera.fotocelula_averiada
            pasa = self.barrera.estado is Estado.ABIERTA and not averiada
            atencion = self.barrera.estado is Estado.DETENIDA or self.barrera.lleva_mucho_abierta or averiada
            self.placa.semaforo(pasa, atencion)
        self._ciclos += 1
        # Si la lectura se queda colgada, systemd reinicia el servicio.
        if self._ciclos % 40 == 0 and ahora - self._ultima_vision < 60:
            _avisar_systemd("WATCHDOG=1")

    def _al_cambiar_barrera(self, antes: Estado) -> None:
        estado = self.barrera.estado
        if estado is Estado.DETENIDA:
            self.placa.avisar(4)
            self.base.registrar(placa="", resultado="PARADA", motivo=self.barrera.motivo, metodo="pulsador")
        elif estado is Estado.ABRIENDO and antes is Estado.CERRANDO:
            self.placa.avisar(2)
        elif estado is Estado.CERRADA:
            if self.barrera.pasos > 1:
                self.base.registrar(
                    placa="",
                    resultado="REVISAR",
                    metodo="automático",
                    motivo=f"La fotocélula se tapó {self.barrera.pasos} veces en una sola apertura",
                    foto=self._guardar_foto(self._ultimo_cuadro, uuid.uuid4().hex),
                )
            if self.visita and self.visita.resultado is Resultado.AUTORIZADO:
                self._recientes[self.visita.placa] = time.monotonic()
                self._terminar_visita()

    def _seguir_presencia(self, lecturas: Lecturas, ahora: float) -> None:
        cerca = lecturas.distancia_cm is not None and lecturas.distancia_cm <= self.cfg.sensores.presencia_cm
        # Sin ultrasonido, una matrícula leída hace poco también cuenta como presencia.
        if cerca or (self._sin_distancia(lecturas) and self.cajas):
            self._ultima_presencia = ahora
            self._presente_desde = self._presente_desde or ahora
        elif ahora - self._ultima_presencia > SE_FUE_S:
            self._presente_desde = None
            if self.visita and self.barrera.estado is Estado.CERRADA:
                self._terminar_visita()

    def _sin_distancia(self, lecturas: Lecturas) -> bool:
        return lecturas.distancia_cm is None or self._presencia_por_camara

    def _terminar_visita(self) -> None:
        self.visita = None
        self.consenso.reiniciar()
        # El siguiente vehículo empieza su propia cuenta de «lleva rato sin poder leerse».
        self._presente_desde = None

    # Lectura de matrículas -------------------------------------------------------------------

    def _bucle_lectura(self) -> None:
        numero, ultimo_reposo = 0, 0.0
        while not self._parar.is_set():
            if not self.lector_listo:
                self._cargar_lector()
                continue
            cuadro, numero = self.camara.esperar(numero)
            self._ultima_vision = time.monotonic()
            if cuadro is None:
                self.cajas = []
                continue
            self._ultimo_cuadro = cuadro
            # Sin vehículo delante basta una lectura por segundo: menos calor y menos consumo.
            en_reposo = not self._sin_distancia(self.entradas) and self._presente_desde is None
            if en_reposo and time.monotonic() - ultimo_reposo < 1.0:
                continue
            ultimo_reposo = time.monotonic()
            try:
                self._leer(cuadro)
            except Exception:
                registro.exception("Fallo al leer la imagen")
                time.sleep(1)

    def _cargar_lector(self) -> None:
        try:
            self.lector.cargar()
            self.lector_listo, self.error_lector = True, ""
        except Exception as error:
            self.error_lector = "No se pudo cargar el lector. La primera vez necesita internet para bajar los modelos."
            registro.error("%s (%s)", self.error_lector, error)
            self._parar.wait(20)

    def _leer(self, cuadro: np.ndarray) -> None:
        alto, ancho = cuadro.shape[:2]
        arriba, abajo, izquierda, derecha = self.cfg.camara.zona
        y, x = int(alto * arriba), int(ancho * izquierda)
        encontradas = self.lector.leer(cuadro[y : int(alto * abajo), x : int(ancho * derecha)])
        self.cajas = [
            Lectura(e.texto, e.confianza, (e.caja[0] + x, e.caja[1] + y, e.caja[2] + x, e.caja[3] + y))
            for e in encontradas
        ]
        with self._candado:
            if self._presente_desde is None and not self._sin_distancia(self.entradas):
                return
            if self.barrera.estado is Estado.DETENIDA:
                return
            # Solo decide el vehículo más cercano: el que viene detrás espera su turno.
            cercana = self.cajas[0] if self.cajas and self.cajas[0].ancho >= self.cfg.lectura.ancho_minimo_px else None
            matricula = interpretar(cercana.texto) if cercana else None
            acuerdo = None
            if matricula:
                acuerdo = self.consenso.agregar(time.monotonic(), matricula, cercana.confianza)
            if acuerdo:
                self._identificar(acuerdo, cuadro)
            elif self._lleva_sin_leerse():
                self._marcar_ilegible(cuadro)

    def _lleva_sin_leerse(self) -> bool:
        return (
            self.visita is None
            and self._presente_desde is not None
            and self.barrera.estado is Estado.CERRADA
            and time.monotonic() - self._presente_desde > ILEGIBLE_S
        )

    def _identificar(self, acuerdo: Acuerdo, cuadro: np.ndarray) -> None:
        texto = acuerdo.placa.texto
        if self.visita and (
            self.visita.placa == texto or self.visita.atendida or self.barrera.estado is not Estado.CERRADA
        ):
            return
        if time.monotonic() - self._recientes.get(texto, -1e9) < MISMA_PLACA_S:
            return
        self._decidir(acuerdo.placa, acuerdo.confianza, cuadro, "simulado" if self.mundo else "automático")

    def _decidir(self, matricula: Matricula, confianza: float | None, cuadro: np.ndarray | None, metodo: str) -> None:
        permiso = self.base.permiso(matricula.texto)
        pista = None if permiso else parecida(matricula.texto, self.base.placas())
        decision = decidir(matricula, permiso, datetime.now(self.cfg.zona), pista)
        ficha = {"titular": permiso.titular, "tipo": permiso.tipo} if permiso else None
        self.visita = Visita(matricula.texto, decision.resultado, decision.motivo, confianza, permiso=ficha)
        self.visita.foto = self._guardar_foto(cuadro, self.visita.id)
        self._registrar_visita(metodo)
        if decision.abre:
            self.visita.atendida = True
            self._ordenar_abrir(f"{matricula.legible} autorizada")
            self.placa.avisar(1)
        else:
            self.placa.avisar(3 if decision.resultado is Resultado.DENEGADO else 2)
        registro.info("%s: %s (%s)", matricula.legible, decision.resultado.value, decision.motivo)

    def _marcar_ilegible(self, cuadro: np.ndarray) -> None:
        self.visita = Visita("", Resultado.EN_ESPERA, "No se pudo leer la placa. Escríbela o decide con la imagen.")
        self.visita.foto = self._guardar_foto(cuadro, self.visita.id)
        self._registrar_visita("simulado" if self.mundo else "automático")
        self.placa.avisar(2)

    def _registrar_visita(self, metodo: str, usuario: str = "") -> None:
        v = self.visita
        self.base.registrar(
            placa=v.placa,
            resultado=v.resultado.value,
            motivo=v.motivo,
            metodo=metodo,
            confianza=v.confianza,
            usuario=usuario,
            foto=v.foto,
        )
        if self.hoja:
            self.hoja.pedir()

    def _guardar_foto(self, cuadro: np.ndarray | None, id_: str) -> str:
        if cuadro is None:
            return ""
        nombre = f"{datetime.now(self.cfg.zona):%Y-%m}/{id_}.jpg"
        archivo = self.fotos / nombre
        try:
            archivo.parent.mkdir(parents=True, exist_ok=True)
            bien, datos = cv2.imencode(".jpg", cuadro, [cv2.IMWRITE_JPEG_QUALITY, 82])
            archivo.write_bytes(datos.tobytes())
            return nombre if bien else ""
        except OSError:
            # Disco lleno o dañado: la barrera debe seguir funcionando sin fotos.
            registro.exception("No se pudo guardar la foto")
            return ""

    # Acciones de las personas -----------------------------------------------------------------

    def _ordenar_abrir(self, motivo: str, mantener: bool = False) -> None:
        orden = self.barrera.abrir(motivo, mantener)
        if orden:
            self.placa.ejecutar(orden)

    def _exigir_armada(self) -> None:
        if self.barrera.estado is Estado.DETENIDA:
            raise ErrorOperacion("La barrera está detenida. Suelta la parada de emergencia y rearma el sistema.")

    def _abrir_manual(self, metodo: str, usuario: str, motivo: str, mantener: bool = False) -> None:
        visita = self.visita if self.visita and not self.visita.atendida else None
        self._ordenar_abrir(motivo, mantener)
        foto = visita.foto if visita else self._guardar_foto(self._ultimo_cuadro, uuid.uuid4().hex)
        self.base.registrar(
            placa=visita.placa if visita else "",
            resultado=Resultado.AUTORIZADO.value,
            motivo=motivo,
            metodo=metodo,
            usuario=usuario,
            foto=foto,
        )
        if visita:
            visita.resultado, visita.motivo, visita.atendida = Resultado.AUTORIZADO, motivo, True

    def abrir(self, usuario: str, mantener: bool = False) -> None:
        with self._candado:
            self._exigir_armada()
            motivo = "Abierta hasta que alguien la cierre" if mantener else "Apertura manual"
            self._abrir_manual("operador", usuario, motivo, mantener)

    def cerrar(self, usuario: str) -> None:
        with self._candado:
            self._exigir_armada()
            if self.cfg.barrera.actuador == "rele":
                raise ErrorOperacion("Con relé, el cierre lo hace la central de la barrera.")
            if not self.entradas.paso_libre:
                raise ErrorOperacion("Hay algo bajo la barrera. Se cerrará sola cuando quede libre.")
            orden = self.barrera.cerrar(f"Cerrada por {usuario}")
            if orden:
                self.placa.ejecutar(orden)
            elif self.barrera.fotocelula_averiada:
                raise ErrorOperacion("La fotocélula no responde a la prueba. La barrera no baja hasta repararla.")

    def parar(self, usuario: str) -> None:
        with self._candado:
            orden = self.barrera.detener(f"Detenida por {usuario}")
            if orden:
                self.placa.ejecutar(orden)
                self.placa.avisar(4)
                self.base.registrar(
                    placa="", resultado="PARADA", motivo=self.barrera.motivo, metodo="operador", usuario=usuario
                )

    def rearmar(self, usuario: str) -> None:
        with self._candado:
            if self.entradas.emergencia:
                raise ErrorOperacion("La parada de emergencia sigue pulsada, o su cable está suelto.")
            orden = self.barrera.rearmar()
            if orden:
                self.placa.ejecutar(orden)
                self.base.registrar(
                    placa="", resultado="REARME", motivo="Sistema rearmado", metodo="operador", usuario=usuario
                )

    def _visita_en_espera(self, id_: str) -> Visita:
        if not self.visita or self.visita.id != id_ or self.visita.atendida:
            raise ErrorOperacion("Ese vehículo ya no está esperando.")
        return self.visita

    def aprobar(self, id_: str, usuario: str, placa: str = "", agregar: bool = False, titular: str = "") -> None:
        with self._candado:
            self._exigir_armada()
            v = self._visita_en_espera(id_)
            if placa:
                corregida = interpretar(placa)
                if corregida is None:
                    raise ErrorDatos(f"«{placa}» no es una placa colombiana válida.")
                v.placa = corregida.texto
            if agregar:
                if not v.placa:
                    raise ErrorDatos("Escribe la placa para agregarla a la lista.")
                nuevo = permiso_desde({"placa": v.placa, "titular": titular})
                self.base.guardar_permiso(nuevo, por_enviar=self.hoja is not None)
            v.resultado, v.atendida = Resultado.AUTORIZADO, True
            v.motivo = f"Aprobada por {usuario}" + (" y agregada a la lista" if agregar else "")
            self._ordenar_abrir(v.motivo)
            self._registrar_visita("operador", usuario)

    def rechazar(self, id_: str, usuario: str) -> None:
        with self._candado:
            v = self._visita_en_espera(id_)
            v.resultado, v.atendida, v.motivo = Resultado.DENEGADO, True, f"Rechazada por {usuario}"
            self._registrar_visita("operador", usuario)
            self.placa.avisar(3)

    # Consulta -------------------------------------------------------------------------------------

    def estado(self) -> dict:
        """Todo lo que el panel necesita para dibujarse, en una sola foto coherente."""
        with self._candado:
            b, e = self.barrera, self.entradas
            datos = {
                "modo": self.cfg.modo,
                "nombre": self.cfg.nombre,
                "actuador": self.cfg.barrera.actuador,
                "barrera": {
                    "estado": b.estado.value,
                    "motivo": b.motivo,
                    "mantenida": b.mantenida,
                    "alerta": b.lleva_mucho_abierta,
                    "angulo": round(self.mundo.angulo) if self.mundo else self.placa.angulo,
                },
                "sensores": {
                    "distancia_cm": e.distancia_cm,
                    "paso_libre": e.paso_libre,
                    "emergencia": e.emergencia,
                    "presencia_cm": self.cfg.sensores.presencia_cm,
                },
                "visita": self.visita.como_dict() if self.visita else None,
            }
        datos["cajas"] = [{"texto": c.texto, "caja": c.caja} for c in self.cajas[:4]]
        datos["cuadro"] = (
            [self._ultimo_cuadro.shape[1], self._ultimo_cuadro.shape[0]] if self._ultimo_cuadro is not None else None
        )
        datos["camara"] = {"funciona": self.camara.funciona, "error": self.camara.error, "fps": self.camara.fps}
        datos["lector"] = {
            "listo": self.lector_listo,
            "error": self.error_lector,
            "ms": round(self.lector.milisegundos),
        }
        datos["hoja"] = {**self.hoja.estado(), "simulada": self.hoja_simulada is not None} if self.hoja else None
        datos["pines"] = self.mundo.niveles() if self.mundo else self.placa.niveles()
        if self.mundo:
            m = self.mundo
            datos["simulador"] = {
                "vehiculo": {
                    "placa": m.vehiculo.placa,
                    "delante_cm": round(m.vehiculo.delante_cm),
                    "cruzando": m.vehiculo.cruzando,
                }
                if m.vehiculo
                else None,
                "cola": [v.placa for v in m.cola],
                "fallas": vars(m.fallas),
                "obstaculo": m.obstaculo,
                "parada": m.parada_pulsada,
            }
        return datos

    def avisos(self) -> list[dict]:
        """Problemas activos, en orden de gravedad y con lo que hay que hacer."""
        lista = []

        def avisar(nivel: str, texto: str) -> None:
            lista.append({"nivel": nivel, "texto": texto})

        if self.barrera.estado is Estado.DETENIDA:
            avisar("alto", "Barrera detenida. Comprueba que no haya nadie debajo antes de rearmar.")
        if self.barrera.fotocelula_averiada:
            avisar("alto", "La fotocélula no responde a la prueba y la barrera se queda arriba. Revisa C8 y C15.")
        elif self.barrera.lleva_mucho_abierta:
            avisar("alto", "La barrera lleva mucho tiempo abierta. Revisa si algo tapa la fotocélula.")
        if not self.camara.funciona:
            avisar("alto", self.camara.error or "La cámara no envía imagen.")
        if self.error_lector:
            avisar("alto", self.error_lector)
        if self.entradas.distancia_cm is None:
            avisar("medio", "El ultrasonido no responde. Las placas se siguen leyendo solo con la cámara.")
        if self.barrera.estado is Estado.CERRADA and not self.entradas.paso_libre:
            avisar("medio", "La fotocélula marca un obstáculo. Si no hay nada, revisa su cable (C8).")
        if self.hoja and self.hoja.error:
            avisar("bajo", f"{self.hoja.error} El acceso sigue funcionando con la lista guardada.")
        return lista

    # Mantenimiento -----------------------------------------------------------------------------------

    def _bucle_mantenimiento(self) -> None:
        while not self._parar.is_set():
            try:
                self.limpiar()
            except Exception:
                registro.exception("Fallo en el mantenimiento")
            self._parar.wait(3600)

    def limpiar(self) -> None:
        r = self.cfg.retencion
        for nombre in self.base.limpiar(r.dias_registros, r.dias_fotos, conservar_sin_enviar=self.hoja is not None):
            (self.fotos / nombre).unlink(missing_ok=True)
        archivos = sorted(self.fotos.rglob("*.jpg"), key=lambda a: a.stat().st_mtime)
        total = sum(a.stat().st_size for a in archivos)
        for archivo in archivos:
            if total <= r.max_mb_fotos * 1_000_000:
                break
            total -= archivo.stat().st_size
            archivo.unlink(missing_ok=True)
        limite = time.monotonic() - 3600
        self._recientes = {p: t for p, t in self._recientes.items() if t > limite}

    def respaldar(self) -> Path:
        return self.base.respaldar(
            self.cfg.datos / "respaldos" / f"acceso-{datetime.now(self.cfg.zona):%Y%m%d-%H%M}.db"
        )


def _avisar_systemd(mensaje: str) -> None:
    destino = os.environ.get("NOTIFY_SOCKET")
    if not destino or not hasattr(socket, "AF_UNIX"):
        return
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        s.connect("\0" + destino[1:] if destino.startswith("@") else destino)
        s.sendall(mensaje.encode())
