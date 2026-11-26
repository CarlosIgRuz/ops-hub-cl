"""Acciones que cambian datos: llegada, salida y extensión. Al terminar se recarga la base para no afectar otros tests."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from opshub.app import acciones
from opshub.app.acciones import AccionInvalida
from opshub.app.main import app
from opshub.sintetico.__main__ import cargar

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def base(conn, mundo):
    yield conn
    conn.rollback()
    cargar(mundo, conn)


def una(conn, sql, *params):
    return conn.execute(sql, params).fetchone()


def test_llegada(base):
    rid, llegada = una(base, "select id, llegada from reserva where estado = 'confirmada' order by llegada limit 1")
    acciones.registrar_llegada(base, rid, llegada)
    assert una(base, "select estado from reserva where id = %s", rid)[0] == "en_curso"
    assert una(base, "select accion from registro where reserva_id = %s", rid)[0] == "llegada"
    with pytest.raises(AccionInvalida, match="en curso"):
        acciones.registrar_llegada(base, rid, llegada)


def test_salida_anticipada_libera_noches(base):
    rid, llegada, salida = una(base, """
        select id, llegada, salida from reserva where estado = 'en_curso' and salida - llegada >= 3 order by id limit 1""")
    antes = una(base, "select count(*) from ocupacion_noche where reserva_id = %s", rid)[0]
    dia = llegada + timedelta(days=1)
    r = acciones.registrar_salida(base, rid, dia)
    assert r["noches_liberadas"] == (salida - dia).days
    despues = una(base, "select count(*) from ocupacion_noche where reserva_id = %s", rid)[0]
    piezas = una(base, "select count(*) from reserva_pieza where reserva_id = %s", rid)[0]
    assert antes - despues == r["noches_liberadas"] * piezas
    assert una(base, "select estado, salida from reserva where id = %s", rid) == ("finalizada", dia)


def test_salida_fuera_de_rango(base):
    rid, salida = una(base, "select id, salida from reserva where estado = 'en_curso' order by id desc limit 1")
    with pytest.raises(AccionInvalida):
        acciones.registrar_salida(base, rid, salida + timedelta(days=5))


def test_extender_choca_con_otra_reserva(base):
    # Dos reservas seguidas en la misma pieza: extender la primera hasta pisar la segunda debe fallar.
    a, b_inicio, codigo, salida_a = una(base, """
        select a.reserva_id, lower(b.noches), p.codigo, ra.salida
        from reserva_pieza a
        join reserva_pieza b on b.pieza_id = a.pieza_id and lower(b.noches) >= upper(a.noches) and b.reserva_id <> a.reserva_id
        join reserva ra on ra.id = a.reserva_id and ra.estado in ('confirmada', 'en_curso')
        join pieza p on p.id = a.pieza_id
        order by lower(b.noches) - upper(a.noches), a.reserva_id limit 1""")
    with pytest.raises(AccionInvalida, match=codigo):
        acciones.extender(base, a, b_inicio + timedelta(days=1))
    assert una(base, "select salida from reserva where id = %s", a)[0] == salida_a   # no quedó a medias


def test_extender_con_piezas_libres(base):
    rid, salida = una(base, """
        select r.id, r.salida from reserva r
        where r.estado in ('confirmada', 'en_curso') and not exists (
            select 1 from reserva_pieza mia join reserva_pieza otra on otra.pieza_id = mia.pieza_id and otra.reserva_id <> mia.reserva_id
            where mia.reserva_id = r.id and otra.noches && daterange(r.salida, r.salida + 3))
        order by r.id limit 1""")
    acciones.extender(base, rid, salida + timedelta(days=3))
    assert una(base, "select salida from reserva where id = %s", rid)[0] == salida + timedelta(days=3)


def test_flujo_web_con_confirmacion(base):
    c = TestClient(app)
    rid, llegada = una(base, "select id, llegada from reserva where estado = 'confirmada' order by llegada limit 1")
    pagina = c.get(f"/reservas/{rid}/llegada")
    assert pagina.status_code == 200 and "Registrar llegada" in pagina.text
    malo = c.post(f"/reservas/{rid}/llegada", data={"dia": (llegada - timedelta(days=10)).isoformat()})
    assert malo.status_code == 409 and "no se puede registrar la llegada" in malo.text
    ok = c.post(f"/reservas/{rid}/llegada", data={"dia": llegada.isoformat()}, follow_redirects=False)
    assert ok.status_code == 303 and ok.headers["location"] == "/?aviso=llegada"
    assert c.get("/?aviso=llegada").text.count("Llegada registrada") == 1
    api = c.post(f"/api/reservas/{rid}/llegada", json={"dia": llegada.isoformat()})
    assert api.status_code == 409 and "detalle" in api.json()


def test_aviso_no_refleja_texto_libre(base):
    texto = TestClient(app).get("/?aviso=<script>alert(1)</script>").text
    assert "alert(1)" not in texto and 'class="hecho"' not in texto
