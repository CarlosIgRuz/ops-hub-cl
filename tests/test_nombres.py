from opshub.sintetico.nombres import digito_verificador, rut_valido, slug


def test_digito_verificador_conocidos():
    assert digito_verificador(12345678) == "5"
    assert digito_verificador(11111111) == "1"
    assert digito_verificador(6) == "K"


def test_rut_valido():
    assert rut_valido("12345678-5")
    assert not rut_valido("12345678-4")
    assert not rut_valido("12.345.678-5")


def test_slug():
    assert slug("Ingeniería Peñuelas") == "ingenieriapenuelas"
