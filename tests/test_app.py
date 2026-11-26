"""La app web contra la base cargada con la semilla 42."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from opshub.app.formato import clp, fecha_larga, millones
from opshub.app.main import app, fecha_hoy

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def cliente(conn):
    return TestClient(app)


def test_pantallas_responden(cliente):
    for ruta, texto in [("/", "camas ocupadas"), ("/piezas", "Casa Norte"), ("/calendario", "Ocupación")]:
        r = cliente.get(ruta)
        assert r.status_code == 200, ruta
        assert texto in r.text


def test_hoy_cuadra_con_la_base(cliente, conn):
    dia = date(2025, 9, 15)
    d = cliente.get("/api/hoy", params={"fecha": dia.isoformat()}).json()
    assert d["camas"]["total"] == 28
    ocupadas = conn.execute("select coalesce(sum(personas), 0) from ocupacion_noche where noche = %s", (dia,)).fetchone()[0]
    assert d["camas"]["ocupadas"] == ocupadas
    llegan = conn.execute("select count(*) from reserva where llegada = %s", (dia,)).fetchone()[0]
    assert len(d["llegadas"]) == llegan


def test_piezas(cliente):
    casas = cliente.get("/api/piezas").json()
    piezas = [p for c in casas for p in c["piezas"]]
    assert len(piezas) == 16
    assert {p["estado"] for p in piezas} <= {"libre", "ocupada", "sale"}
    for p in piezas:
        if p["estado"] != "libre":
            assert p["personas"] <= p["camas"]


def test_calendario(cliente):
    c = cliente.get("/api/calendario", params={"dias": 14}).json()
    assert len(c["fechas"]) == 14
    assert all(0 <= o <= 1 for o in c["ocupacion"])
    hoy = fecha_hoy().isoformat()
    for p in c["piezas"]:
        for f, n in zip(c["fechas"], p["noches"]):
            if n["estado"] == "reservada":
                assert f > hoy


def test_parametros_invalidos(cliente):
    assert cliente.get("/api/calendario", params={"dias": 500}).status_code == 422
    assert cliente.get("/api/hoy", params={"fecha": "ayer"}).status_code == 422


def test_pwa(cliente):
    assert "javascript" in cliente.get("/sw.js").headers["content-type"]
    assert cliente.get("/manifest.webmanifest").json()["display"] == "standalone"


def test_formato():
    assert clp(1234567) == "$1.234.567"
    assert millones(4825800) == "$4,8 M"
    assert fecha_larga(date(2026, 11, 26)) == "jueves 26 de noviembre"


def test_consultas(cliente, conn):
    todas = cliente.get("/api/consultas").json()
    assert sum(todas["conteo"].values()) == conn.execute("select count(*) from consulta").fetchone()[0]
    perdidas = cliente.get("/api/consultas", params={"estado": "perdida"}).json()
    assert perdidas["filas"] and all(f["estado"] == "perdida" and f["motivo_perdida"] for f in perdidas["filas"])
    assert cliente.get("/consultas", params={"estado": "otra"}).status_code == 422


def test_detalle_consulta_muestra_conversacion(cliente, conn):
    cid = conn.execute("select c.id from consulta c where c.canal = 'correo' and c.estado = 'confirmada' limit 1").fetchone()[0]
    r = cliente.get(f"/consultas/{cid}")
    assert r.status_code == 200 and "Conversación" in r.text and "Confirmamos la reserva" in r.text
    assert cliente.get("/consultas/999999").status_code == 404


def test_plata_y_panel(cliente):
    assert "Por cobrar" in cliente.get("/plata").text
    assert "De consulta a factura" in cliente.get("/panel").text
    p = cliente.get("/api/panel").json()
    tasas = {g["grupo"]: g["tasa"] for g in p["conversion"]}
    assert tasas["Ya fueron clientes"] > tasas["Clientes nuevos"]
    e = p["embudo"]
    assert e["consultas"] >= e["cotizadas"] >= e["confirmadas"] >= e["facturadas"]
    assert len(p["ingresos"]) == 12
