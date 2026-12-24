"""Base de datos local. El sistema decide y registra aquí, con o sin internet."""

from __future__ import annotations

import csv
import io
import sqlite3
import threading
import uuid
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from ..dominio.decision import Permiso
from ..dominio.placas import interpretar, normalizar

ESQUEMA = """
CREATE TABLE IF NOT EXISTS permisos (
  placa TEXT PRIMARY KEY,
  titular TEXT NOT NULL DEFAULT '',
  tipo TEXT NOT NULL DEFAULT 'Residente',
  desde TEXT, hasta TEXT,
  dias TEXT NOT NULL DEFAULT '',
  hora_inicio TEXT, hora_fin TEXT,
  bloqueada INTEGER NOT NULL DEFAULT 0 CHECK (bloqueada IN (0, 1)),
  origen TEXT NOT NULL DEFAULT 'panel' CHECK (origen IN ('panel', 'hoja')),
  por_enviar INTEGER NOT NULL DEFAULT 0,
  actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS registros (
  id TEXT PRIMARY KEY,
  momento TEXT NOT NULL,
  placa TEXT NOT NULL DEFAULT '',
  resultado TEXT NOT NULL,
  motivo TEXT NOT NULL DEFAULT '',
  metodo TEXT NOT NULL,
  confianza REAL,
  usuario TEXT NOT NULL DEFAULT '',
  foto TEXT NOT NULL DEFAULT '',
  enviado INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS registros_por_momento ON registros (momento DESC);
CREATE INDEX IF NOT EXISTS registros_por_placa ON registros (placa, momento DESC);
CREATE INDEX IF NOT EXISTS registros_sin_enviar ON registros (momento) WHERE enviado = 0;
CREATE TABLE IF NOT EXISTS usuarios (
  nombre TEXT PRIMARY KEY COLLATE NOCASE,
  clave TEXT NOT NULL,
  rol TEXT NOT NULL CHECK (rol IN ('administrador', 'operador')),
  creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sesiones (
  huella TEXT PRIMARY KEY,
  usuario TEXT NOT NULL REFERENCES usuarios (nombre) ON DELETE CASCADE,
  vence TEXT NOT NULL
);
"""

TIPOS = ("Residente", "Visitante", "Proveedor", "Personal", "Emergencia")


def ahora_utc() -> datetime:
    return datetime.now(UTC)


def _texto(momento: datetime) -> str:
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class ErrorDatos(ValueError):
    """Dato rechazado; el mensaje se muestra tal cual a la persona."""


class Base:
    def __init__(self, archivo: Path | str):
        self.archivo = Path(archivo)
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._conexiones: list[sqlite3.Connection] = []
        with self.con as con:
            con.executescript(ESQUEMA)

    @property
    def con(self) -> sqlite3.Connection:
        """Una conexión por hilo: SQLite no permite compartirlas."""
        if not hasattr(self._local, "con"):
            con = sqlite3.connect(self.archivo, timeout=10, check_same_thread=False)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA journal_mode = WAL")
            con.execute("PRAGMA synchronous = NORMAL")
            con.execute("PRAGMA foreign_keys = ON")
            self._local.con = con
            self._conexiones.append(con)
        return self._local.con

    def cerrar(self) -> None:
        for con in self._conexiones:
            con.close()
        self._conexiones.clear()
        self._local = threading.local()

    def respaldar(self, destino: Path) -> Path:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(destino) as copia:
            self.con.backup(copia)
        copia.close()
        return destino

    # Permisos -------------------------------------------------------------------------

    def permiso(self, placa: str) -> Permiso | None:
        fila = self.con.execute("SELECT * FROM permisos WHERE placa = ?", (placa,)).fetchone()
        return _a_permiso(fila) if fila else None

    def placas(self) -> set[str]:
        return {f[0] for f in self.con.execute("SELECT placa FROM permisos WHERE bloqueada = 0")}

    def permisos(self, buscar: str = "") -> list[dict]:
        patron = f"%{buscar.strip()}%"
        placa = f"%{normalizar(buscar)}%" if normalizar(buscar) else patron
        filas = self.con.execute(
            "SELECT * FROM permisos WHERE placa LIKE ? OR titular LIKE ? OR tipo LIKE ? ORDER BY placa",
            (placa, patron, patron),
        )
        return [dict(f) for f in filas]

    def guardar_permiso(self, p: Permiso, por_enviar: bool = False) -> None:
        with self.con as con:
            con.execute(
                """INSERT INTO permisos (placa, titular, tipo, desde, hasta, dias, hora_inicio, hora_fin,
                                         bloqueada, origen, por_enviar, actualizado)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT (placa) DO UPDATE SET titular = excluded.titular, tipo = excluded.tipo,
                     desde = excluded.desde, hasta = excluded.hasta, dias = excluded.dias,
                     hora_inicio = excluded.hora_inicio, hora_fin = excluded.hora_fin,
                     bloqueada = excluded.bloqueada, origen = excluded.origen,
                     por_enviar = excluded.por_enviar, actualizado = excluded.actualizado""",
                (*_campos(p), p.origen, int(por_enviar), _texto(ahora_utc())),
            )

    def borrar_permiso(self, placa: str) -> bool:
        with self.con as con:
            return con.execute("DELETE FROM permisos WHERE placa = ?", (placa,)).rowcount > 0

    def reemplazar_de_hoja(self, permisos: list[Permiso]) -> tuple[int, int]:
        """Deja los permisos de la hoja idénticos a ella, sin tocar los creados en el panel."""
        with self.con as con:
            del_panel = {f[0] for f in con.execute("SELECT placa FROM permisos WHERE origen = 'panel'")}
            antes = {f[0] for f in con.execute("SELECT placa FROM permisos WHERE origen = 'hoja'")}
            con.execute("DELETE FROM permisos WHERE origen = 'hoja'")
            nuevos = {p.placa: p for p in permisos if p.placa not in del_panel}
            con.executemany(
                """INSERT INTO permisos (placa, titular, tipo, desde, hasta, dias, hora_inicio, hora_fin,
                                         bloqueada, origen, actualizado)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'hoja', ?)""",
                [(*_campos(p), _texto(ahora_utc())) for p in nuevos.values()],
            )
        return len(set(nuevos) - antes), len(antes - set(nuevos))

    def permisos_por_enviar(self) -> list[Permiso]:
        return [_a_permiso(f) for f in self.con.execute("SELECT * FROM permisos WHERE por_enviar = 1")]

    def permiso_enviado(self, placa: str) -> None:
        with self.con as con:
            con.execute("UPDATE permisos SET por_enviar = 0 WHERE placa = ?", (placa,))

    # Registros --------------------------------------------------------------------------

    def registrar(
        self,
        *,
        placa: str,
        resultado: str,
        motivo: str,
        metodo: str,
        confianza: float | None = None,
        usuario: str = "",
        foto: str = "",
        momento: datetime | None = None,
    ) -> dict:
        fila = {
            "id": uuid.uuid4().hex,
            "momento": _texto(momento or ahora_utc()),
            "placa": placa,
            "resultado": resultado,
            "motivo": motivo,
            "metodo": metodo,
            "confianza": confianza,
            "usuario": usuario,
            "foto": foto,
        }
        with self.con as con:
            con.execute(
                "INSERT INTO registros (id, momento, placa, resultado, motivo, metodo, confianza, usuario, foto) "
                "VALUES (:id, :momento, :placa, :resultado, :motivo, :metodo, :confianza, :usuario, :foto)",
                fila,
            )
        return fila

    def registros(
        self,
        *,
        buscar: str = "",
        resultado: str = "",
        desde: datetime | None = None,
        hasta: datetime | None = None,
        limite: int = 50,
        salto: int = 0,
    ) -> tuple[list[dict], int]:
        donde, valores = ["1 = 1"], []
        if normalizar(buscar):
            donde.append("placa LIKE ?")
            valores.append(f"%{normalizar(buscar)}%")
        if resultado:
            donde.append("resultado = ?")
            valores.append(resultado)
        if desde:
            donde.append("momento >= ?")
            valores.append(_texto(desde))
        if hasta:
            donde.append("momento < ?")
            valores.append(_texto(hasta))
        filtro = " AND ".join(donde)
        total = self.con.execute(f"SELECT count(*) FROM registros WHERE {filtro}", valores).fetchone()[0]
        filas = self.con.execute(
            f"SELECT * FROM registros WHERE {filtro} ORDER BY momento DESC, rowid DESC LIMIT ? OFFSET ?",
            [*valores, limite, salto],
        )
        return [dict(f) for f in filas], total

    def registro(self, id_: str) -> dict | None:
        fila = self.con.execute("SELECT * FROM registros WHERE id = ?", (id_,)).fetchone()
        return dict(fila) if fila else None

    def resumen(self, desde: datetime) -> dict[str, int]:
        filas = self.con.execute(
            "SELECT resultado, count(*) FROM registros WHERE momento >= ? GROUP BY resultado", (_texto(desde),)
        )
        return {f[0]: f[1] for f in filas}

    def sin_enviar(self, limite: int = 200) -> list[dict]:
        filas = self.con.execute("SELECT * FROM registros WHERE enviado = 0 ORDER BY momento LIMIT ?", (limite,))
        return [dict(f) for f in filas]

    def contar_sin_enviar(self) -> int:
        return self.con.execute("SELECT count(*) FROM registros WHERE enviado = 0").fetchone()[0]

    def marcar_enviados(self, ids: list[str]) -> None:
        with self.con as con:
            con.executemany("UPDATE registros SET enviado = 1 WHERE id = ?", [(i,) for i in ids])

    def limpiar(self, dias_registros: int, dias_fotos: int, conservar_sin_enviar: bool) -> list[str]:
        """Aplica la retención y devuelve las fotos que ya se pueden borrar del disco."""
        ahora = ahora_utc()
        limite_fotos = _texto(ahora - timedelta(days=dias_fotos))
        limite = _texto(ahora - timedelta(days=dias_registros))
        pendientes = " AND enviado = 1" if conservar_sin_enviar else ""
        with self.con as con:
            fotos = [
                f[0]
                for f in con.execute("SELECT foto FROM registros WHERE foto <> '' AND momento < ?", (limite_fotos,))
            ]
            con.execute("UPDATE registros SET foto = '' WHERE momento < ?", (limite_fotos,))
            con.execute(f"DELETE FROM registros WHERE momento < ?{pendientes}", (limite,))
            con.execute("DELETE FROM sesiones WHERE vence < ?", (_texto(ahora),))
        return fotos


def _campos(p: Permiso) -> tuple:
    hora = lambda h: h.strftime("%H:%M") if h else None  # noqa: E731
    return (
        p.placa,
        p.titular.strip(),
        p.tipo.strip() or "Residente",
        p.desde and p.desde.isoformat(),
        p.hasta and p.hasta.isoformat(),
        p.dias,
        hora(p.hora_inicio),
        hora(p.hora_fin),
        int(p.bloqueada),
    )


def _a_permiso(f: sqlite3.Row) -> Permiso:
    return Permiso(
        placa=f["placa"],
        titular=f["titular"],
        tipo=f["tipo"],
        desde=date.fromisoformat(f["desde"]) if f["desde"] else None,
        hasta=date.fromisoformat(f["hasta"]) if f["hasta"] else None,
        dias=f["dias"],
        hora_inicio=time.fromisoformat(f["hora_inicio"]) if f["hora_inicio"] else None,
        hora_fin=time.fromisoformat(f["hora_fin"]) if f["hora_fin"] else None,
        bloqueada=bool(f["bloqueada"]),
        origen=f["origen"],
    )


# Lectura de datos escritos por personas (panel, CSV y hoja de cálculo) -------------------


def _fecha(valor: str, campo: str) -> date | None:
    valor = (valor or "").strip()
    if not valor:
        return None
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(valor, formato).date()
        except ValueError:
            continue
    raise ErrorDatos(f"La fecha de «{campo}» no se entiende: {valor}. Escríbela como 31/12/2026.")


def _hora(valor: str, campo: str) -> time | None:
    valor = (valor or "").strip()
    if not valor:
        return None
    for formato in ("%H:%M", "%H:%M:%S", "%I:%M %p"):
        try:
            return datetime.strptime(valor.upper(), formato).time()
        except ValueError:
            continue
    raise ErrorDatos(f"La hora de «{campo}» no se entiende: {valor}. Escríbela como 18:30.")


def permiso_desde(datos: dict, origen: str = "panel") -> Permiso:
    """Valida un permiso escrito a mano. Ante un dato dudoso falla: nunca autoriza a medias."""
    texto = str(datos.get("placa") or "")
    placa = interpretar(texto)
    if placa is None or not placa.exacta:
        raise ErrorDatos(f"«{texto.strip() or 'vacía'}» no es una placa colombiana válida. Ejemplos: ABC123, ABC12D.")
    desde, hasta = _fecha(str(datos.get("desde") or ""), "desde"), _fecha(str(datos.get("hasta") or ""), "hasta")
    if desde and hasta and desde > hasta:
        raise ErrorDatos("La fecha «desde» es posterior a la fecha «hasta».")
    dias = "".join(sorted(set(str(datos.get("dias") or ""))))
    if set(dias) - set("0123456"):
        raise ErrorDatos("Los días se escriben con números, de 0 (lunes) a 6 (domingo).")
    inicio, fin = (
        _hora(str(datos.get("hora_inicio") or ""), "desde la hora"),
        _hora(str(datos.get("hora_fin") or ""), "hasta la hora"),
    )
    if bool(inicio) != bool(fin):
        raise ErrorDatos("Indica las dos horas, la de inicio y la de fin, o ninguna.")
    if inicio and inicio == fin:
        raise ErrorDatos("La hora de inicio y la de fin son iguales.")
    bloqueada = datos.get("bloqueada")
    if isinstance(bloqueada, str):
        bloqueada = bloqueada.strip().lower() in ("1", "si", "sí", "x", "true", "verdadero", "bloqueada")
    return Permiso(
        placa=placa.texto,
        titular=str(datos.get("titular") or "").strip()[:80],
        tipo=str(datos.get("tipo") or "Residente").strip()[:30],
        desde=desde,
        hasta=hasta,
        dias="" if len(dias) == 7 else dias,
        hora_inicio=inicio,
        hora_fin=fin,
        bloqueada=bool(bloqueada),
        origen=origen,
    )


COLUMNAS_CSV = ("placa", "titular", "tipo", "desde", "hasta", "dias", "hora_inicio", "hora_fin", "bloqueada")


def a_csv(filas: list[dict], columnas: tuple[str, ...]) -> str:
    salida = io.StringIO()
    escritor = csv.writer(salida, lineterminator="\r\n")
    escritor.writerow(columnas)
    for fila in filas:
        # Excel ejecutaría como fórmula un texto que empiece por estos signos.
        celdas = ["" if fila.get(c) is None else str(fila.get(c)) for c in columnas]
        escritor.writerow(["'" + c if c[:1] in ("=", "+", "-", "@", "\t", "\r") else c for c in celdas])
    return "\ufeff" + salida.getvalue()


def desde_csv(texto: str) -> tuple[list[Permiso], list[str]]:
    texto = texto.lstrip("\ufeff")
    separador = ";" if texto.split("\n", 1)[0].count(";") > texto.split("\n", 1)[0].count(",") else ","
    lector = csv.DictReader(io.StringIO(texto), delimiter=separador)
    lector.fieldnames = [(c or "").strip().lower() for c in lector.fieldnames or []]
    if "placa" not in lector.fieldnames:
        raise ErrorDatos("El archivo no tiene una columna «placa» en la primera fila.")
    permisos, errores = [], []
    for numero, fila in enumerate(lector, start=2):
        if not any((v or "").strip() for v in fila.values() if isinstance(v, str)):
            continue
        try:
            permisos.append(permiso_desde(fila))
        except ErrorDatos as error:
            errores.append(f"Fila {numero}: {error}")
    return permisos, errores
