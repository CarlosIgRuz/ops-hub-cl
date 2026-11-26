"""Acciones que cambian datos: registrar llegada, registrar salida y extender una estadía.

Las mismas funciones las usan la app (con una pantalla de confirmación) y, más adelante, el bot de WhatsApp.
Cada acción corre en una transacción y queda en la tabla `registro`. Las reglas que no se pueden romper
(una pieza no se ocupa dos veces la misma noche) las asegura la base: aquí solo se traducen sus errores.
"""
from __future__ import annotations

import json
from datetime import date

import psycopg
from psycopg.rows import dict_row


class AccionInvalida(Exception):
    """La acción no se puede hacer; el mensaje se muestra tal cual a quien la pidió."""


def _reserva(conn: psycopg.Connection, reserva_id: int) -> dict:
    with conn.cursor(row_factory=dict_row) as cur:
        r = cur.execute("select * from reserva where id = %s for update", (reserva_id,)).fetchone()
    if r is None:
        raise AccionInvalida(f"No existe la reserva {reserva_id}.")
    return r


def _registrar(conn, origen: str, accion: str, reserva_id: int, detalle: dict) -> None:
    conn.execute("insert into registro (origen, accion, reserva_id, detalle) values (%s, %s, %s, %s)",
                 (origen, accion, reserva_id, json.dumps(detalle, default=str)))


def registrar_llegada(conn: psycopg.Connection, reserva_id: int, dia: date, origen: str = "app") -> dict:
    with conn.transaction():
        r = _reserva(conn, reserva_id)
        if r["estado"] != "confirmada":
            raise AccionInvalida(f"La reserva {reserva_id} está {r['estado'].replace('_', ' ')}; solo se registra la llegada de una reserva confirmada.")
        if not r["llegada"] <= dia < r["salida"]:
            raise AccionInvalida(f"La reserva {reserva_id} es del {r['llegada']} al {r['salida']}; no se puede registrar la llegada el {dia}.")
        conn.execute("update reserva set estado = 'en_curso' where id = %s", (reserva_id,))
        _registrar(conn, origen, "llegada", reserva_id, {"dia": dia})
    return {"reserva_id": reserva_id, "estado": "en_curso"}


def registrar_salida(conn: psycopg.Connection, reserva_id: int, dia: date, origen: str = "app") -> dict:
    """Cierra la estadía. Si salen antes de lo previsto, libera las noches que no se usaron."""
    with conn.transaction():
        r = _reserva(conn, reserva_id)
        if r["estado"] != "en_curso":
            raise AccionInvalida(f"La reserva {reserva_id} está {r['estado'].replace('_', ' ')}; solo se registra la salida de una estadía en curso.")
        if not r["llegada"] < dia <= r["salida"]:
            raise AccionInvalida(f"La salida tiene que ser entre el {r['llegada']} y el {r['salida']}.")
        noches_liberadas = (r["salida"] - dia).days
        if noches_liberadas:
            conn.execute("update reserva_pieza set noches = daterange(lower(noches), %s) where reserva_id = %s", (dia, reserva_id))
            conn.execute("update reserva set salida = %s where id = %s", (dia, reserva_id))
        conn.execute("update reserva set estado = 'finalizada' where id = %s", (reserva_id,))
        _registrar(conn, origen, "salida", reserva_id, {"dia": dia, "noches_liberadas": noches_liberadas})
    return {"reserva_id": reserva_id, "estado": "finalizada", "noches_liberadas": noches_liberadas}


def extender(conn: psycopg.Connection, reserva_id: int, nueva_salida: date, origen: str = "app") -> dict:
    """Alarga la estadía en las mismas piezas. Si alguna está tomada esas noches, la base lo rechaza."""
    try:
        with conn.transaction():
            r = _reserva(conn, reserva_id)
            if r["estado"] not in ("confirmada", "en_curso"):
                raise AccionInvalida(f"La reserva {reserva_id} está {r['estado']}; no se puede extender.")
            if nueva_salida <= r["salida"]:
                raise AccionInvalida(f"La nueva salida tiene que ser después del {r['salida']}.")
            conn.execute("update reserva_pieza set noches = daterange(lower(noches), %s) where reserva_id = %s", (nueva_salida, reserva_id))
            conn.execute("update reserva set salida = %s where id = %s", (nueva_salida, reserva_id))
            _registrar(conn, origen, "extension", reserva_id, {"antes": r["salida"], "despues": nueva_salida})
    except psycopg.errors.ExclusionViolation:
        with conn.cursor() as cur:
            ocupadas = cur.execute("""
                select string_agg(distinct p.codigo, ', ')
                from reserva_pieza mia
                join reserva_pieza otra on otra.pieza_id = mia.pieza_id and otra.reserva_id <> mia.reserva_id
                join pieza p on p.id = mia.pieza_id
                where mia.reserva_id = %s and otra.noches && daterange(upper(mia.noches), %s)
            """, (reserva_id, nueva_salida)).fetchone()[0]
        raise AccionInvalida(f"No se puede extender hasta el {nueva_salida}: la pieza {ocupadas} ya está reservada esas noches.") from None
    return {"reserva_id": reserva_id, "salida": nueva_salida}
