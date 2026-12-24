import pytest

from acceso.dominio.placas import interpretar, parecida, separar


@pytest.mark.parametrize(
    ("leido", "esperada"),
    [
        ("ABC123", "ABC123"),
        ("abc 123", "ABC123"),
        ("ABC-12D", "ABC12D"),
        ("123ABC", "123ABC"),
        ("R12345", "R12345"),
        # Letras y números que el lector confunde, corregidos según su posición.
        ("A8C123", "ABC123"),
        ("ABCI23", "ABC123"),
        # Placa de motocicleta válida: se respeta la letra final en vez de adivinar un cero.
        ("ABC12O", "ABC12O"),
    ],
)
def test_lee_formatos_colombianos_y_corrige_confusiones(leido, esperada):
    assert interpretar(leido).texto == esperada


@pytest.mark.parametrize("basura", ["", "A", "ABC12", "ABCDEFG", "12345678", "COLOMBIA", "···"])
def test_una_lectura_parcial_nunca_es_una_placa_que_abre(basura):
    placa = interpretar(basura)
    assert placa is None or placa.ambigua


def test_avisa_de_la_placa_parecida_sin_confundirla():
    assert parecida("ABC128", {"ABC123", "XYZ789"}) == "ABC123"
    assert parecida("ABC12O", {"ABC120", "XYZ789"}) == "ABC120"
    assert parecida("QWE456", {"ABC123", "XYZ789"}) is None


def test_separa_para_mostrar():
    assert separar("ABC123") == "ABC·123"
