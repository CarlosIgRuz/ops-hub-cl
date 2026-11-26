"""Consultas de solo lectura que alimentan las pantallas. Cada función recibe una conexión y devuelve datos simples."""
from __future__ import annotations

from datetime import date, timedelta

import psycopg
from psycopg.rows import dict_row

# Nombre a mostrar de quien ocupa: la empresa o, si es particular, el contacto.
CLIENTE = "coalesce(e.razon_social, ct.nombre)"


def _filas(conn: psycopg.Connection, sql: str, params: dict) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def _uno(conn: psycopg.Connection, sql: str, params: dict) -> dict:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchone()


def resumen_hoy(conn: psycopg.Connection, hoy: date) -> dict:
    """Lo que se mira cada mañana: camas, llegadas, salidas, lo que se libera, consultas y plata del mes."""
    camas = _uno(conn, """
        select (select sum(camas) from pieza)::int as total,
               coalesce((select sum(personas) from ocupacion_noche where noche = %(hoy)s), 0)::int as ocupadas
    """, {"hoy": hoy})
    movimiento = f"""
        select r.id, {CLIENTE} as cliente, r.personas, r.llegada, r.salida,
               string_agg(p.codigo, ', ' order by p.codigo) as piezas
        from reserva r
        join contacto ct on ct.id = r.contacto_id
        left join empresa e on e.id = r.empresa_id
        join reserva_pieza rp on rp.reserva_id = r.id
        join pieza p on p.id = rp.pieza_id
        where r.estado <> 'cancelada' and {{cond}}
        group by r.id, cliente
        order by {{orden}}, cliente
    """
    llegadas = _filas(conn, movimiento.format(cond="r.llegada = %(hoy)s", orden="r.llegada"), {"hoy": hoy})
    salidas = _filas(conn, movimiento.format(cond="r.salida = %(hoy)s", orden="r.salida"), {"hoy": hoy})
    se_liberan = _filas(conn, movimiento.format(
        cond="r.salida > %(hoy)s and r.salida <= %(hasta)s and r.llegada <= %(hoy)s", orden="r.salida"),
        {"hoy": hoy, "hasta": hoy + timedelta(days=7)})
    consultas = _uno(conn, """
        select count(*) filter (where estado = 'nueva')    as nuevas,
               count(*) filter (where estado = 'cotizada') as cotizadas
        from consulta where recibida_en < %(manana)s
    """, {"manana": hoy + timedelta(days=1)})
    plata = _uno(conn, """
        select coalesce(sum(neto) filter (where date_trunc('month', emitida_en) = date_trunc('month', %(hoy)s::date)), 0)::bigint as facturado_mes,
               coalesce(sum(neto) filter (where date_trunc('month', emitida_en) = date_trunc('month', %(hoy)s::date - interval '1 month')), 0)::bigint as facturado_mes_anterior,
               coalesce(sum(total) filter (where estado = 'emitida'), 0)::bigint as por_cobrar,
               count(*) filter (where estado = 'emitida' and emitida_en < %(hoy)s::date - 30) as vencidas
        from factura where emitida_en <= %(hoy)s
    """, {"hoy": hoy})
    return {"fecha": hoy, "camas": camas, "llegadas": llegadas, "salidas": salidas, "se_liberan": se_liberan,
            "consultas": consultas, "plata": plata}


def piezas_en(conn: psycopg.Connection, dia: date) -> list[dict]:
    """Cada casa con sus piezas y quién las ocupa esa noche (o la próxima reserva si está libre)."""
    filas = _filas(conn, f"""
        select pr.id as propiedad_id, pr.nombre as propiedad, p.id, p.codigo, p.camas, p.bano_privado,
               oc.cliente, oc.personas, oc.salida, prox.llegada as proxima_llegada, prox.cliente as proximo_cliente
        from pieza p
        join propiedad pr on pr.id = p.propiedad_id
        left join lateral (
            select {CLIENTE} as cliente, rp.personas, r.salida
            from reserva_pieza rp join reserva r on r.id = rp.reserva_id
            join contacto ct on ct.id = r.contacto_id left join empresa e on e.id = r.empresa_id
            where rp.pieza_id = p.id and rp.noches @> %(dia)s::date
        ) oc on true
        left join lateral (
            select r.llegada, {CLIENTE} as cliente
            from reserva_pieza rp join reserva r on r.id = rp.reserva_id
            join contacto ct on ct.id = r.contacto_id left join empresa e on e.id = r.empresa_id
            where rp.pieza_id = p.id and lower(rp.noches) > %(dia)s::date
            order by lower(rp.noches) limit 1
        ) prox on true
        order by pr.id, p.codigo
    """, {"dia": dia})
    casas: dict[int, dict] = {}
    for f in filas:
        casa = casas.setdefault(f["propiedad_id"], {"nombre": f["propiedad"], "piezas": [], "camas": 0, "ocupadas": 0})
        if f["cliente"] is None:
            estado = "libre"
        elif (f["salida"] - dia).days <= 1:
            estado = "sale"
        else:
            estado = "ocupada"
        f["estado"] = estado
        casa["piezas"].append(f)
        casa["camas"] += f["camas"]
        casa["ocupadas"] += f["personas"] or 0
    return list(casas.values())


def calendario(conn: psycopg.Connection, desde: date, dias: int, hoy: date) -> dict:
    """Grilla pieza × noche. Cada celda: libre, ocupada (noche ya iniciada) o reservada (futura)."""
    hasta = desde + timedelta(days=dias)
    piezas = _filas(conn, """
        select p.id, p.codigo, p.camas, pr.nombre as propiedad
        from pieza p join propiedad pr on pr.id = p.propiedad_id order by pr.id, p.codigo
    """, {})
    noches = _filas(conn, f"""
        select o.pieza_id, o.noche, o.personas, o.reserva_id, {CLIENTE} as cliente
        from ocupacion_noche o
        join reserva r on r.id = o.reserva_id
        join contacto ct on ct.id = r.contacto_id left join empresa e on e.id = r.empresa_id
        where o.noche >= %(desde)s and o.noche < %(hasta)s
    """, {"desde": desde, "hasta": hasta})
    celdas = {(n["pieza_id"], n["noche"]): n for n in noches}
    fechas = [desde + timedelta(days=k) for k in range(dias)]
    filas = []
    for p in piezas:
        fila = []
        for d in fechas:
            n = celdas.get((p["id"], d))
            if n is None:
                fila.append({"estado": "libre"})
            else:
                fila.append({"estado": "ocupada" if d <= hoy else "reservada", "cliente": n["cliente"],
                             "personas": n["personas"], "reserva_id": n["reserva_id"]})
        filas.append({**p, "noches": fila})
    camas = sum(p["camas"] for p in piezas)
    ocupacion = [round(sum(c["personas"] for (pid, d), c in celdas.items() if d == f) / camas, 3) for f in fechas]
    return {"desde": desde, "fechas": fechas, "piezas": filas, "ocupacion": ocupacion}
