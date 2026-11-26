"""Carga en PostgreSQL y reglas del negocio aseguradas por la base."""
import psycopg
import pytest

from opshub.sintetico.simulador import TABLAS

pytestmark = pytest.mark.db


def test_carga_completa(conn, mundo):
    for tabla in TABLAS:
        n = conn.execute(f"select count(*) from {tabla}").fetchone()[0]
        assert n == len(mundo.filas[tabla]), tabla


def test_base_impide_ocupar_una_pieza_dos_veces(conn):
    pieza, noches = conn.execute("select pieza_id, noches from reserva_pieza limit 1").fetchone()
    otra = conn.execute("select id from reserva where id <> (select reserva_id from reserva_pieza limit 1) limit 1").fetchone()[0]
    with pytest.raises(psycopg.errors.ExclusionViolation):
        with conn.transaction():
            conn.execute(
                "insert into reserva_pieza (reserva_id, pieza_id, personas, noches, tarifa) values (%s, %s, 1, %s, 20000)",
                (otra, pieza, noches),
            )


def test_facturas_pagadas_sin_saldo(conn):
    malas = conn.execute("select count(*) from factura_saldo where estado = 'pagada' and saldo <> 0").fetchone()[0]
    assert malas == 0


def test_ocupacion_noche_cuadra_con_reservas(conn):
    a = conn.execute("select count(*) from ocupacion_noche").fetchone()[0]
    b = conn.execute("select sum(upper(noches) - lower(noches)) from reserva_pieza").fetchone()[0]
    assert a == b


def test_consulta_perdida_tiene_motivo(conn):
    with pytest.raises(psycopg.errors.CheckViolation):
        with conn.transaction():
            conn.execute("update consulta set estado = 'perdida', motivo_perdida = null where id = 1")
