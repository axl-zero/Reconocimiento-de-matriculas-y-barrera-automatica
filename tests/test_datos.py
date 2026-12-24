from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest

from acceso.config import Hoja
from acceso.datos.base import COLUMNAS_CSV, ErrorDatos, a_csv, ahora_utc, desde_csv, permiso_desde
from acceso.datos.hoja import ClienteHoja, ErrorHoja
from acceso.datos.hoja_simulada import HojaSimulada
from acceso.datos.sincronizador import Sincronizador

BOGOTA = ZoneInfo("America/Bogota")


@pytest.fixture
def hoja():
    h = HojaSimulada()
    yield h
    h.cerrar()


@pytest.fixture
def cliente(hoja, tmp_path):
    return ClienteHoja(Hoja(activa=True, id=hoja.ID), hoja.escribir_credenciales(tmp_path / "clave.json"), hoja.base)


@pytest.fixture
def sincro(base, cliente):
    return Sincronizador(base, cliente, BOGOTA, 60)


def anotar(base, placa="ABC123"):
    return base.registrar(placa=placa, resultado="AUTORIZADO", motivo="Residente", metodo="automático", confianza=0.98)


# Base local ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "datos",
    [
        {"placa": "ABC1"},
        {"placa": ""},
        {"placa": "ABC123", "desde": "31/02/2026"},
        {"placa": "ABC123", "desde": "2026-12-31", "hasta": "2026-01-01"},
        {"placa": "ABC123", "hora_inicio": "08:00"},
        {"placa": "ABC123", "dias": "9"},
    ],
)
def test_un_permiso_dudoso_se_rechaza_en_vez_de_autorizar_a_medias(datos):
    with pytest.raises(ErrorDatos):
        permiso_desde(datos)


def test_csv_ida_y_vuelta_y_filas_malas(base):
    permisos, errores = desde_csv("Placa;Titular;Hasta\nABC123;Casa 1;31/12/2026\nMALA;x;\nKLM45D;Casa 2;\n")
    assert [p.placa for p in permisos] == ["ABC123", "KLM45D"]
    assert len(errores) == 1 and "Fila 3" in errores[0]
    for p in permisos:
        base.guardar_permiso(p)
    otra_vez, _ = desde_csv(a_csv(base.permisos(), COLUMNAS_CSV))
    assert otra_vez == permisos


def test_el_csv_no_deja_formulas_que_excel_ejecute():
    assert "'=HYPERLINK" in a_csv([{"titular": "=HYPERLINK(1)"}], ("titular",))


def test_retencion_borra_fotos_y_registros_vencidos(base):
    hoy = ahora_utc()
    for dias in (0, 40, 400):
        base.registrar(placa="ABC123", resultado="AUTORIZADO", motivo="", metodo="x", foto=f"{dias}.jpg",
                       momento=hoy - timedelta(days=dias))  # fmt: skip
    assert sorted(base.limpiar(365, 30, conservar_sin_enviar=False)) == ["40.jpg", "400.jpg"]
    filas, total = base.registros()
    assert total == 2 and [f["foto"] for f in filas] == ["0.jpg", ""]


def test_el_respaldo_es_una_base_completa(base, tmp_path):
    anotar(base)
    copia = base.respaldar(tmp_path / "copia" / "r.db")
    from acceso.datos.base import Base

    otra = Base(copia)
    assert otra.registros()[1] == 1
    otra.cerrar()


# Hoja de cálculo ----------------------------------------------------------------------------


def test_primera_conexion_respeta_las_columnas_originales(base, hoja, sincro):
    registro = anotar(base)
    assert sincro.sincronizar()
    assert base.placas() == {"ABC123", "XYZ789", "KLM45D", "VEN001"}
    encabezado, fila = hoja.pestanas["registros"]
    assert encabezado[:3] == ["fecha", "placa", "estado"]
    assert fila[1:3] == ["ABC123", "AUTORIZADO"] and fila[-1] == registro["id"]


def test_sin_internet_se_guarda_y_se_envia_al_volver(base, hoja, cliente):
    hay_red = False
    s = Sincronizador(base, cliente, BOGOTA, 60, lambda: hay_red)
    anotar(base)
    assert not s.sincronizar() and base.contar_sin_enviar() == 1
    hay_red = True
    assert s.sincronizar() and base.contar_sin_enviar() == 0


def test_si_se_pierde_la_respuesta_no_se_duplica_el_registro(base, hoja, sincro):
    sincro.sincronizar()
    anotar(base)
    hoja.perder_respuesta = True
    assert not sincro.sincronizar()
    assert sincro.sincronizar()
    assert len(hoja.pestanas["registros"]) == 2, "encabezado y una sola fila"


def test_reiniciar_tras_un_envio_dudoso_tampoco_duplica(base, hoja, sincro, cliente):
    sincro.sincronizar()
    anotar(base)
    hoja.perder_respuesta = True
    sincro.sincronizar()
    assert Sincronizador(base, cliente, BOGOTA, 60).sincronizar()
    assert len(hoja.pestanas["registros"]) == 2


def test_borrar_la_hoja_por_error_no_vacia_la_lista(base, hoja, sincro):
    sincro.sincronizar()
    hoja.pestanas["placas_autorizadas"].clear()
    # Con la pestaña vacía se vuelven a escribir los encabezados solo al arrancar; en marcha se avisa.
    assert not sincro.sincronizar()
    assert "columna «placa»" in sincro.error
    assert "ABC123" in base.placas()


def test_quitar_una_placa_de_la_hoja_la_quita_aqui_pero_no_las_del_panel(base, hoja, sincro):
    base.guardar_permiso(permiso_desde({"placa": "PAN111"}))
    sincro.sincronizar()
    hoja.pestanas["placas_autorizadas"][:] = [["placa"], ["XYZ789"]]
    sincro.sincronizar()
    assert base.placas() == {"PAN111", "XYZ789"}


@pytest.mark.parametrize(
    ("romper", "texto", "pasajero"),
    [
        (lambda h, c: h.fallos.append(429), "bajar el ritmo", True),
        (lambda h, c: h.fallos.append(503), "fallo temporal", True),
        (lambda h, c: setattr(h, "compartida", False), "no está compartida", False),
        (lambda h, c: setattr(c, "cfg", Hoja(activa=True, id="otra")), "No existe ninguna hoja", False),
        (lambda h, c: c.archivo.unlink(), "Falta el archivo", False),
        (lambda h, c: c.archivo.write_text("{}"), "no es una clave", False),
    ],
)
def test_cada_fallo_dice_que_revisar(hoja, cliente, romper, texto, pasajero):
    romper(hoja, cliente)
    with pytest.raises(ErrorHoja, match=texto) as error:
        cliente.probar()
    assert error.value.pasajero is pasajero


def test_una_clave_revocada_se_reconoce(hoja, tmp_path):
    otra = HojaSimulada()
    ajena = otra.escribir_credenciales(tmp_path / "ajena.json")
    ajena.write_text(ajena.read_text().replace(otra.url, hoja.url))
    otra.cerrar()
    with pytest.raises(ErrorHoja, match="borrada o desactivada"):
        ClienteHoja(Hoja(activa=True, id=hoja.ID), ajena, hoja.base).probar()


def test_los_reintentos_se_espacian(base, hoja, sincro):
    esperas = []
    for _ in range(6):
        hoja.fallos = [500]
        sincro.sincronizar()
        esperas.append(sincro.proxima_espera())
    assert esperas[0] < 80 and esperas[-1] > 600 and max(esperas) <= 900 * 1.2
