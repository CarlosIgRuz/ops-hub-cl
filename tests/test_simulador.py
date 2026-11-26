"""El mundo sintético debe reproducir los rasgos medidos en el negocio real (ver calibracion.py).

Las tolerancias son amplias a propósito: el objetivo es que el simulador conserve la forma del negocio,
no que clave cada decimal. Se promedian tres semillas para no depender de una sola corrida.
"""
from collections import defaultdict
from datetime import date
from statistics import mean

from opshub.sintetico import calibracion as cal
from opshub.sintetico import generar
from opshub.sintetico.nombres import rut_valido
from opshub.sintetico.validacion import metricas


def promedio(mundos, clave, sub=None):
    vals = [metricas(m)[clave] for m in mundos]
    return mean(v[sub] for v in vals) if sub is not None else mean(vals)


def test_es_determinista():
    a, b = generar(5), generar(5)
    assert a.filas == b.filas


def test_conversion_nuevos_vs_recurrentes(mundos):
    nueva = promedio(mundos, "conversion_nueva")
    recurrente = promedio(mundos, "conversion_recurrente")
    assert 0.35 <= nueva <= 0.55          # real: ~45%
    assert 0.65 <= recurrente <= 0.90     # real: ~82%
    assert recurrente - nueva >= 0.15


def test_grupos_chicos_cierran_mas(mundos):
    assert promedio(mundos, "conversion_por_tamano", "1-2") > promedio(mundos, "conversion_por_tamano", "6-10")


def test_tamano_tipico_es_tres(mundo):
    assert metricas(mundo)["mediana_personas"] == 3


def test_facturas_por_anio(mundos):
    for anio in (2023, 2024, 2025):
        assert 90 <= promedio(mundos, "facturas_por_anio", anio) <= 190   # real: ~100–150


def test_mezcla_pasa_a_solo_alojamiento(mundos):
    assert promedio(mundos, "share_media_pension", 2023) > 0.45
    assert promedio(mundos, "share_media_pension", 2026) < 0.20


def test_ocupacion_plausible(mundos):
    for anio in (2023, 2024, 2025):
        assert 0.25 <= promedio(mundos, "ocupacion_camas", anio) <= 0.80


def test_folios_correlativos(mundo):
    assert metricas(mundo)["folios_correlativos"]


def test_ninguna_pieza_ocupada_dos_veces(mundo):
    noches = defaultdict(set)
    for rp in mundo.tabla("reserva_pieza"):
        ini, fin = (date.fromisoformat(x) for x in rp["noches"].strip("[)").split(","))
        dias = {ini.toordinal() + k for k in range((fin - ini).days)}
        assert not (noches[rp["pieza_id"]] & dias)
        noches[rp["pieza_id"]] |= dias


def test_personas_caben_en_las_camas(mundo):
    camas = {p["id"]: p["camas"] for p in mundo.tabla("pieza")}
    for rp in mundo.tabla("reserva_pieza"):
        assert rp["personas"] <= camas[rp["pieza_id"]]


def test_nada_despues_de_hoy_salvo_reservas_futuras(mundo):
    assert all(c["recibida_en"].date() <= cal.HOY for c in mundo.tabla("consulta"))
    assert all(f["emitida_en"] <= cal.HOY for f in mundo.tabla("factura"))
    assert all(p["pagado_en"] <= cal.HOY for p in mundo.tabla("pago"))


def test_datos_ficticios(mundo):
    assert all(rut_valido(e["rut"]) for e in mundo.tabla("empresa"))
    assert all(c["email"] is None or c["email"].endswith(".example") for c in mundo.tabla("contacto"))
    assert all(c["telefono"].startswith("+56 9 0") for c in mundo.tabla("contacto"))
