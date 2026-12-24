import dataclasses

import pytest
from conftest import LectorDeMentira
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from acceso.config import Hoja
from acceso.sistema import Sistema
from acceso.web.app import crear_app

CODIGO = "c0d1g0aa"
CLAVE = "una clave larga"
PANEL = {"X-Acceso": "panel"}


@pytest.fixture
def app(cfg):
    # Sin arrancar los hilos: aquí se prueba el servidor, no el carril.
    s = Sistema(dataclasses.replace(cfg, hoja=Hoja()), lector=LectorDeMentira())
    aplicacion = crear_app(s, codigo_inicial=CODIGO)
    aplicacion.state.sistema = s
    yield aplicacion
    s.placa.cerrar()
    s.hoja_simulada.cerrar()
    s.base.cerrar()


@pytest.fixture
def cliente(app):
    return TestClient(app, headers=PANEL)


@pytest.fixture
def admin(cliente):
    r = cliente.post("/api/configurar", json={"usuario": "ana", "clave": CLAVE, "codigo": CODIGO})
    assert r.status_code == 200, r.text
    return cliente


@pytest.fixture
def operador(app, admin):
    admin.post("/api/usuarios", json={"usuario": "beto", "clave": CLAVE, "rol": "operador"})
    c = TestClient(app, headers=PANEL)
    assert c.post("/api/sesion", json={"usuario": "beto", "clave": CLAVE}).status_code == 200
    return c


def test_sin_sesion_ninguna_ruta_entrega_datos_ni_mueve_nada(app, cliente):
    libres = {"/api/sesion", "/api/configurar", "/salud", "/"}
    revisadas = 0
    for ruta in app.routes:
        if not isinstance(ruta, APIRoute) or ruta.path in libres:
            continue
        direccion = ruta.path.replace("{", "").replace("}", "")
        for metodo in ruta.methods:
            r = cliente.request(metodo, direccion, json={"placa": "ABC123", "nombre": "x", "activa": True,
                                                          "usuario": "x", "clave": "x"})  # fmt: skip
            assert r.status_code == 401, (metodo, ruta.path, r.status_code)
            revisadas += 1
    assert revisadas > 20


def test_el_primer_administrador_exige_el_codigo_desde_otro_equipo(cliente):
    datos = {"usuario": "intrusa", "clave": CLAVE}
    assert cliente.post("/api/configurar", json=datos).status_code == 403
    assert cliente.post("/api/configurar", json={**datos, "codigo": CODIGO}).status_code == 200
    assert cliente.post("/api/configurar", json={**datos, "codigo": CODIGO}).status_code == 409


@pytest.mark.parametrize(
    "cabeceras",
    [{"X-Acceso": ""}, {"X-Acceso": "panel", "Origin": "https://otra-pagina.example"}],
)
def test_otra_pagina_no_puede_abrir_la_barrera(admin, cabeceras):
    assert admin.post("/api/barrera/abrir", json={}, headers=cabeceras).status_code == 403


def test_se_bloquea_tras_cinco_contrasenas_malas(app, admin):
    c = TestClient(app, headers=PANEL)
    codigos = [c.post("/api/sesion", json={"usuario": "ana", "clave": "mala"}).status_code for _ in range(6)]
    assert codigos == [401] * 5 + [429]


def test_la_sesion_termina_al_salir_y_la_galleta_no_es_legible(admin):
    galleta = admin.post("/api/sesion", json={"usuario": "ana", "clave": CLAVE}).headers["set-cookie"].lower()
    assert "httponly" in galleta and "samesite=strict" in galleta
    assert admin.get("/api/estado").status_code == 200
    admin.delete("/api/sesion")
    assert admin.get("/api/estado").status_code == 401


def test_el_operador_maneja_la_barrera_pero_no_la_lista(operador):
    assert operador.post("/api/barrera/abrir", json={"mantener": True}).status_code == 200
    assert operador.get("/api/placas").status_code == 200
    for metodo, ruta in (("POST", "/api/placas"), ("PUT", "/api/placas/ABC123"), ("DELETE", "/api/placas/ABC123"),
                         ("GET", "/api/usuarios"), ("POST", "/api/placas/importar")):  # fmt: skip
        assert operador.request(metodo, ruta, json={"placa": "ABC123"}).status_code == 403, ruta


def test_no_se_puede_borrar_al_ultimo_administrador(admin):
    r = admin.delete("/api/usuarios/ana")
    assert r.status_code == 422 and "único administrador" in r.json()["detail"]


def test_crear_cambiar_y_quitar_una_placa(admin):
    assert admin.post("/api/placas", json={"placa": "abc-123", "titular": "Casa 1"}).json() == {"placa": "ABC123"}
    assert "ya está" in admin.post("/api/placas", json={"placa": "ABC123"}).json()["detail"]
    assert admin.put("/api/placas/ABC123", json={"placa": "ABC124", "bloqueada": True}).status_code == 200
    (fila,) = admin.get("/api/placas").json()
    assert fila["placa"] == "ABC124" and fila["bloqueada"] is True
    assert admin.delete("/api/placas/ABC124").status_code == 200
    assert admin.get("/api/placas").json() == []


def test_importa_el_csv_que_guarda_excel_en_espanol(admin):
    contenido = "placa;titular\r\nABC123;Peñón\r\nXX;mala\r\n".encode("cp1252")
    r = admin.post("/api/placas/importar", content=contenido).json()
    assert r["guardadas"] == 1 and len(r["errores"]) == 1
    assert admin.get("/api/placas").json()[0]["titular"] == "Peñón"


@pytest.mark.parametrize(
    "ruta",
    [
        "/api/fotos/2026-12/..%2f..%2facceso.db",
        "/api/fotos/..%2f/acceso.db",
        "/planos/..%2fREADME.md",
        "/..%2f..%2fconfig.py",
    ],
)
def test_no_se_puede_salir_de_las_carpetas_publicas(admin, ruta):
    assert admin.get(ruta).status_code == 404


def test_filtra_y_exporta_los_registros(app, admin):
    base = app.state.sistema.base
    base.registrar(placa="ABC123", resultado="AUTORIZADO", motivo="Residente", metodo="automático", confianza=0.9)
    base.registrar(placa="QWE456", resultado="EN ESPERA", motivo="", metodo="automático")
    assert admin.get("/api/registros?buscar=abc").json()["total"] == 1
    assert admin.get("/api/registros?resultado=EN ESPERA").json()["filas"][0]["placa"] == "QWE456"
    assert admin.get("/api/registros?desde=2020-01-01&hasta=2020-01-02").json()["total"] == 0
    assert admin.get("/api/registros?desde=ayer").status_code == 422
    csv = admin.get("/api/registros.csv")
    assert csv.headers["content-disposition"].endswith('"registros.csv"') and "ABC123" in csv.text


def test_cabeceras_de_seguridad_y_tipos_de_archivo(cliente):
    r = cliente.get("/js/panel.js")
    assert r.headers["content-type"].startswith("text/javascript")
    assert "script" not in r.headers["content-security-policy"], "no se permiten excepciones para scripts"
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"


def test_salud_avisa_si_no_puede_atender(cliente):
    assert cliente.get("/salud").status_code == 503


def test_el_banco_de_pruebas_valida_lo_que_recibe(admin):
    assert admin.post("/api/simulador/llegar", json={"placa": "NO"}).status_code == 422
    assert admin.post("/api/simulador/llegar", json={"foto": "../../secreto.jpg"}).status_code == 422
    assert admin.post("/api/simulador/probar", json={"nombre": "candado", "activa": True}).status_code == 422
    assert admin.post("/api/simulador/llegar", json={"placa": "ABC123"}).status_code == 200
