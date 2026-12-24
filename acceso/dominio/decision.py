"""Reglas que deciden si una matrícula entra sola, espera a una persona o se rechaza."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from enum import StrEnum

from .placas import Placa, separar

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


class Resultado(StrEnum):
    AUTORIZADO = "AUTORIZADO"
    EN_ESPERA = "EN ESPERA"
    DENEGADO = "DENEGADO"


@dataclass(frozen=True)
class Permiso:
    placa: str
    titular: str = ""
    tipo: str = "Residente"
    desde: date | None = None
    hasta: date | None = None
    # Días permitidos como texto de 0 (lunes) a 6 (domingo); vacío significa todos.
    dias: str = ""
    hora_inicio: time | None = None
    hora_fin: time | None = None
    bloqueada: bool = False
    origen: str = "panel"


@dataclass(frozen=True)
class Decision:
    resultado: Resultado
    motivo: str

    @property
    def abre(self) -> bool:
        return self.resultado is Resultado.AUTORIZADO


def _en_horario(permiso: Permiso, ahora: datetime) -> bool:
    inicio, fin = permiso.hora_inicio, permiso.hora_fin
    dia = ahora.weekday()
    if inicio and fin and inicio > fin:
        # Turno que cruza la medianoche: la madrugada pertenece al día anterior.
        if ahora.time() < fin:
            dia = (dia - 1) % 7
        dentro = ahora.time() >= inicio or ahora.time() < fin
    else:
        dentro = (not inicio or ahora.time() >= inicio) and (not fin or ahora.time() < fin)
    return dentro and (not permiso.dias or str(dia) in permiso.dias)


def decidir(placa: Placa, permiso: Permiso | None, ahora: datetime, parecida: str | None = None) -> Decision:
    if permiso is None:
        pista = f" Se parece a {separar(parecida)}, que sí está en la lista." if parecida else ""
        return Decision(Resultado.EN_ESPERA, f"No está en la lista.{pista}")
    if permiso.bloqueada:
        return Decision(Resultado.DENEGADO, "Está bloqueada.")
    if permiso.desde and ahora.date() < permiso.desde:
        return Decision(Resultado.EN_ESPERA, f"Su permiso empieza el {permiso.desde:%d/%m/%Y}.")
    if permiso.hasta and ahora.date() > permiso.hasta:
        return Decision(Resultado.EN_ESPERA, f"Su permiso venció el {permiso.hasta:%d/%m/%Y}.")
    if not _en_horario(permiso, ahora):
        return Decision(Resultado.EN_ESPERA, "Está fuera de su horario.")
    if placa.ambigua:
        return Decision(Resultado.EN_ESPERA, "La lectura podría estar incompleta: compárala con la imagen.")
    return Decision(Resultado.AUTORIZADO, permiso.tipo or "En la lista")
