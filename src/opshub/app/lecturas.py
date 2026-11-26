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
        select r.id, {CLIENTE} as cliente, r.personas, r.llegada, r.salida, r.estado::text as estado,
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


# ---------- Consultas ----------
ESTADOS_CONSULTA = ["nueva", "cotizada", "confirmada", "perdida"]


def consultas(conn: psycopg.Connection, hoy: date, estado: str | None = None, limite: int = 60) -> dict:
    """Bandeja de consultas (las más recientes primero) y cuántas hay en cada estado."""
    conteo = {r["estado"]: r["n"] for r in _filas(conn, """
        select estado::text, count(*) as n from consulta where recibida_en < %(manana)s group by estado
    """, {"manana": hoy + timedelta(days=1)})}
    filas = _filas(conn, f"""
        select c.id, c.canal::text, c.recibida_en, c.personas, c.llegada, c.noches, c.servicio::text,
               c.estado::text, c.motivo_perdida::text, {CLIENTE} as cliente, ct.nombre as contacto,
               q.total_neto
        from consulta c
        join contacto ct on ct.id = c.contacto_id left join empresa e on e.id = c.empresa_id
        left join cotizacion q on q.consulta_id = c.id
        where c.recibida_en < %(manana)s and (%(estado)s::text is null or c.estado::text = %(estado)s)
        order by c.recibida_en desc
        limit %(limite)s
    """, {"manana": hoy + timedelta(days=1), "estado": estado, "limite": limite})
    return {"conteo": {e: conteo.get(e, 0) for e in ESTADOS_CONSULTA}, "filas": filas, "estado": estado}


def consulta_detalle(conn: psycopg.Connection, consulta_id: int) -> dict | None:
    c = _uno(conn, f"""
        select c.id, c.canal::text, c.recibida_en, c.personas, c.llegada, c.noches, c.servicio::text,
               c.estado::text, c.motivo_perdida::text, {CLIENTE} as cliente, ct.nombre as contacto,
               ct.email, ct.telefono, e.rut,
               q.precio_compartida, q.precio_individual, q.descuento_pct, q.total_neto, q.enviada_en,
               r.id as reserva_id
        from consulta c
        join contacto ct on ct.id = c.contacto_id left join empresa e on e.id = c.empresa_id
        left join cotizacion q on q.consulta_id = c.id
        left join reserva r on r.consulta_id = c.id
        where c.id = %(id)s
    """, {"id": consulta_id})
    if c is None:
        return None
    c["mensajes"] = _filas(conn, """
        select canal::text, entrante, enviado_en, asunto, cuerpo from mensaje where hilo = %(hilo)s order by enviado_en
    """, {"hilo": f"c{consulta_id}"})
    return c


# ---------- Plata ----------
def plata(conn: psycopg.Connection, hoy: date, meses: int = 12) -> dict:
    inicio = date(hoy.year, hoy.month, 1)
    for _ in range(meses - 1):
        inicio = date(inicio.year - (inicio.month == 1), 12 if inicio.month == 1 else inicio.month - 1, 1)
    por_mes = _filas(conn, """
        select m::date as mes, coalesce(sum(f.neto), 0)::bigint as neto, count(f.numero)::int as facturas
        from generate_series(%(inicio)s::date, %(hoy)s::date, interval '1 month') m
        left join factura f on date_trunc('month', f.emitida_en) = m and f.emitida_en <= %(hoy)s
        group by m order by m
    """, {"inicio": inicio, "hoy": hoy})
    por_cobrar = _filas(conn, """
        select f.numero, f.emitida_en, f.total, (%(hoy)s::date - f.emitida_en) as dias,
               coalesce(e.razon_social, ct.nombre) as cliente
        from factura f
        left join empresa e on e.id = f.empresa_id
        left join reserva r on r.id = f.reserva_id left join contacto ct on ct.id = r.contacto_id
        where f.estado = 'emitida' and f.emitida_en <= %(hoy)s
        order by f.emitida_en
    """, {"hoy": hoy})
    return {"por_mes": por_mes, "por_cobrar": por_cobrar, "total_por_cobrar": sum(f["total"] for f in por_cobrar)}


# ---------- Panel ----------
def _mes(d: date, delta: int = 0) -> tuple[date, date]:
    """Primer día del mes de d desplazado `delta` meses, y primer día del mes siguiente."""
    m = d.year * 12 + d.month - 1 + delta
    ini = date(m // 12, m % 12 + 1, 1)
    sig = date((m + 1) // 12, (m + 1) % 12 + 1, 1)
    return ini, sig


def _mes_kpi(conn, ini: date, fin: date) -> dict:
    """KPIs de un período [ini, fin): facturado, ocupación de camas-noche y tarifa promedio."""
    return _uno(conn, """
        select (select coalesce(sum(neto), 0)::bigint from factura where emitida_en >= %(ini)s and emitida_en < %(fin)s) as facturado,
               coalesce((select sum(personas)::numeric from ocupacion_noche where noche >= %(ini)s and noche < %(fin)s)
                 / nullif((select sum(camas) from pieza) * (%(fin)s::date - %(ini)s::date), 0), 0)::float as ocupacion,
               (select round(sum(personas * tarifa)::numeric / nullif(sum(personas), 0))::int
                  from ocupacion_noche where noche >= %(ini)s and noche < %(fin)s) as tarifa
    """, {"ini": ini, "fin": fin})


def panel(conn: psycopg.Connection, hoy: date) -> dict:
    ini, _ = _mes(hoy)
    actual = _mes_kpi(conn, ini, hoy + timedelta(days=1))
    ini_ant, fin_ant = _mes(hoy, -1)
    # Mes anterior hasta el mismo día, para comparar lo comparable.
    dia_eq = min(hoy.day, (fin_ant - timedelta(days=1)).day)
    anterior = _mes_kpi(conn, ini_ant, date(ini_ant.year, ini_ant.month, dia_eq) + timedelta(days=1))
    desde = hoy - timedelta(days=365)
    conversion = _filas(conn, """
        with c as (
            select c.estado, c.personas,
                   exists (select 1 from consulta c2 join reserva r on r.consulta_id = c2.id
                           where c2.empresa_id = c.empresa_id and c2.recibida_en < c.recibida_en) as recurrente
            from consulta c
            where c.recibida_en >= %(desde)s and c.recibida_en < %(manana)s and c.estado in ('confirmada', 'perdida')
        )
        select case when recurrente then 'Ya fueron clientes' else 'Clientes nuevos' end as grupo,
               count(*)::int as consultas, round(avg((estado = 'confirmada')::int), 3)::float as tasa
        from c group by recurrente order by recurrente desc
    """, {"desde": desde, "manana": hoy + timedelta(days=1)})
    embudo = _uno(conn, """
        select count(*)::int as consultas,
               count(q.id)::int as cotizadas,
               count(r.id)::int as confirmadas,
               count(r.id) filter (where exists (select 1 from factura f where f.reserva_id = r.id))::int as facturadas
        from consulta c
        left join cotizacion q on q.consulta_id = c.id
        left join reserva r on r.consulta_id = c.id
        where c.recibida_en >= %(desde)s and c.recibida_en < %(manana)s
    """, {"desde": hoy - timedelta(days=90), "manana": hoy + timedelta(days=1)})
    perdidas = _filas(conn, """
        select motivo_perdida::text as motivo, count(*)::int as n from consulta
        where estado = 'perdida' and recibida_en >= %(desde)s and recibida_en < %(manana)s
        group by 1 order by 2 desc
    """, {"desde": desde, "manana": hoy + timedelta(days=1)})
    clientes = _filas(conn, """
        select coalesce(e.razon_social, 'Particulares') as cliente, sum(f.neto)::bigint as neto, count(*)::int as facturas
        from factura f left join empresa e on e.id = f.empresa_id
        where f.emitida_en > %(desde)s and f.emitida_en <= %(hoy)s
        group by 1 order by 2 desc limit 8
    """, {"desde": desde, "hoy": hoy})
    return {"fecha": hoy, "actual": actual, "anterior": anterior, "conversion": conversion, "embudo": embudo,
            "perdidas": perdidas, "clientes": clientes, "ingresos": plata(conn, hoy)["por_mes"]}
