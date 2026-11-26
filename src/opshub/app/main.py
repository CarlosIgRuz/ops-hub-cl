"""App web (FastAPI): pantallas para el celular y el computador, y una API JSON con los mismos datos.

    uvicorn opshub.app.main:app --reload
"""
from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from typing import Iterator

import psycopg
import psycopg.rows
from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from .. import db
from ..sintetico import calibracion
from . import acciones, lecturas
from .formato import registrar_filtros
from .graficos import barras_mensuales

AQUI = Path(__file__).parent
app = FastAPI(title="Ops Hub", description="Centro de operaciones de un negocio de arriendo de piezas (datos sintéticos).")
app.mount("/static", StaticFiles(directory=AQUI / "static"), name="static")
plantillas = Jinja2Templates(directory=AQUI / "templates")
registrar_filtros(plantillas.env)


def fecha_hoy() -> date:
    """Fecha de trabajo. Por defecto el corte de los datos sintéticos; se puede fijar con OPSHUB_HOY."""
    valor = os.environ.get("OPSHUB_HOY")
    return date.fromisoformat(valor) if valor else calibracion.HOY


def conexion() -> Iterator[psycopg.Connection]:
    with db.conectar() as conn:
        yield conn


def _dia(fecha: date | None) -> date:
    return fecha or fecha_hoy()


# ---------- Pantallas ----------
@app.get("/", response_class=HTMLResponse)
def hoy(request: Request, fecha: date | None = None, conn: psycopg.Connection = Depends(conexion)):
    datos = lecturas.resumen_hoy(conn, _dia(fecha))
    return plantillas.TemplateResponse(request, "hoy.html", {"d": datos, "seccion": "hoy"})


@app.get("/piezas", response_class=HTMLResponse)
def piezas(request: Request, fecha: date | None = None, conn: psycopg.Connection = Depends(conexion)):
    dia = _dia(fecha)
    casas = lecturas.piezas_en(conn, dia)
    return plantillas.TemplateResponse(request, "piezas.html", {"casas": casas, "fecha": dia, "seccion": "piezas"})


@app.get("/calendario", response_class=HTMLResponse)
def ver_calendario(request: Request, desde: date | None = None, dias: int = Query(21, ge=7, le=62),
                   conn: psycopg.Connection = Depends(conexion)):
    hoy_ = fecha_hoy()
    inicio = desde or hoy_ - timedelta(days=3)
    datos = lecturas.calendario(conn, inicio, dias, hoy_)
    nav = {"antes": inicio - timedelta(days=dias), "despues": inicio + timedelta(days=dias), "dias": dias}
    return plantillas.TemplateResponse(request, "calendario.html",
                                       {"c": datos, "hoy": hoy_, "nav": nav, "seccion": "calendario"})


@app.get("/consultas", response_class=HTMLResponse)
def ver_consultas(request: Request, estado: str | None = Query(None, pattern="^(nueva|cotizada|confirmada|perdida)$"),
                  conn: psycopg.Connection = Depends(conexion)):
    datos = lecturas.consultas(conn, fecha_hoy(), estado)
    return plantillas.TemplateResponse(request, "consultas.html", {"c": datos, "seccion": "consultas"})


@app.get("/consultas/{consulta_id}", response_class=HTMLResponse)
def ver_consulta(request: Request, consulta_id: int, conn: psycopg.Connection = Depends(conexion)):
    c = lecturas.consulta_detalle(conn, consulta_id)
    if c is None:
        raise HTTPException(404, "No existe esa consulta")
    return plantillas.TemplateResponse(request, "consulta.html", {"c": c, "seccion": "consultas"})


@app.get("/plata", response_class=HTMLResponse)
def ver_plata(request: Request, conn: psycopg.Connection = Depends(conexion)):
    hoy_ = fecha_hoy()
    datos = lecturas.plata(conn, hoy_)
    return plantillas.TemplateResponse(request, "plata.html", {"p": datos, "hoy": hoy_, "seccion": "plata",
                                                               "grafico": barras_mensuales(datos["por_mes"])})


@app.get("/panel", response_class=HTMLResponse)
def ver_panel(request: Request, conn: psycopg.Connection = Depends(conexion)):
    datos = lecturas.panel(conn, fecha_hoy())
    return plantillas.TemplateResponse(request, "panel.html", {"d": datos, "seccion": "panel",
                                                               "grafico": barras_mensuales(datos["ingresos"])})


# ---------- Acciones (con confirmación) ----------
ACCIONES = {
    "llegada": ("Registrar llegada", acciones.registrar_llegada),
    "salida": ("Registrar salida", acciones.registrar_salida),
    "extension": ("Extender estadía", acciones.extender),
}


def _detalle_reserva(conn, reserva_id: int) -> dict:
    with conn.cursor(row_factory=psycopg.rows.dict_row) as cur:
        r = cur.execute(f"""
            select r.id, r.llegada, r.salida, r.personas, r.estado::text as estado, {lecturas.CLIENTE} as cliente,
                   string_agg(p.codigo, ', ' order by p.codigo) as piezas
            from reserva r join contacto ct on ct.id = r.contacto_id left join empresa e on e.id = r.empresa_id
            join reserva_pieza rp on rp.reserva_id = r.id join pieza p on p.id = rp.pieza_id
            where r.id = %s group by r.id, cliente""", (reserva_id,)).fetchone()
    if r is None:
        raise HTTPException(404, "No existe esa reserva")
    return r


@app.get("/reservas/{reserva_id}/{accion}", response_class=HTMLResponse)
def confirmar(request: Request, reserva_id: int, accion: str, conn: psycopg.Connection = Depends(conexion)):
    if accion not in ACCIONES:
        raise HTTPException(404)
    r = _detalle_reserva(conn, reserva_id)
    return plantillas.TemplateResponse(request, "confirmar.html", {
        "r": r, "accion": accion, "titulo": ACCIONES[accion][0], "hoy": fecha_hoy(), "error": None,
        "seccion": "hoy"})


@app.post("/reservas/{reserva_id}/{accion}", response_class=HTMLResponse)
def ejecutar(request: Request, reserva_id: int, accion: str, dia: date = Form(...),
             conn: psycopg.Connection = Depends(conexion)):
    if accion not in ACCIONES:
        raise HTTPException(404)
    try:
        ACCIONES[accion][1](conn, reserva_id, dia, origen="app")
    except acciones.AccionInvalida as e:
        r = _detalle_reserva(conn, reserva_id)
        return plantillas.TemplateResponse(request, "confirmar.html", {
            "r": r, "accion": accion, "titulo": ACCIONES[accion][0], "hoy": fecha_hoy(), "error": str(e),
            "seccion": "hoy"}, status_code=409)
    return RedirectResponse(f"/?aviso={accion}", status_code=303)   # el texto lo pone la plantilla (no se refleja la URL)


class Dia(BaseModel):
    dia: date | None = None


class NuevaSalida(BaseModel):
    nueva_salida: date


def _api_accion(funcion, conn, reserva_id: int, dia: date):
    try:
        return funcion(conn, reserva_id, dia, origen="app")
    except acciones.AccionInvalida as e:
        return JSONResponse({"detalle": str(e)}, status_code=409)


# ---------- API JSON ----------
@app.post("/api/reservas/{reserva_id}/llegada")
def api_llegada(reserva_id: int, cuerpo: Dia, conn: psycopg.Connection = Depends(conexion)):
    return _api_accion(acciones.registrar_llegada, conn, reserva_id, cuerpo.dia or fecha_hoy())


@app.post("/api/reservas/{reserva_id}/salida")
def api_salida(reserva_id: int, cuerpo: Dia, conn: psycopg.Connection = Depends(conexion)):
    return _api_accion(acciones.registrar_salida, conn, reserva_id, cuerpo.dia or fecha_hoy())


@app.post("/api/reservas/{reserva_id}/extension")
def api_extension(reserva_id: int, cuerpo: NuevaSalida, conn: psycopg.Connection = Depends(conexion)):
    return _api_accion(acciones.extender, conn, reserva_id, cuerpo.nueva_salida)


@app.get("/api/consultas")
def api_consultas(estado: str | None = Query(None, pattern="^(nueva|cotizada|confirmada|perdida)$"),
                  conn: psycopg.Connection = Depends(conexion)):
    return lecturas.consultas(conn, fecha_hoy(), estado)


@app.get("/api/panel")
def api_panel(conn: psycopg.Connection = Depends(conexion)):
    return lecturas.panel(conn, fecha_hoy())


@app.get("/api/hoy")
def api_hoy(fecha: date | None = None, conn: psycopg.Connection = Depends(conexion)):
    return lecturas.resumen_hoy(conn, _dia(fecha))


@app.get("/api/piezas")
def api_piezas(fecha: date | None = None, conn: psycopg.Connection = Depends(conexion)):
    return lecturas.piezas_en(conn, _dia(fecha))


@app.get("/api/calendario")
def api_calendario(desde: date | None = None, dias: int = Query(21, ge=7, le=62),
                   conn: psycopg.Connection = Depends(conexion)):
    return lecturas.calendario(conn, desde or fecha_hoy(), dias, fecha_hoy())


# ---------- PWA ----------
@app.get("/sw.js", include_in_schema=False)
def service_worker():
    # Servido desde la raíz para que controle toda la app.
    return FileResponse(AQUI / "static" / "sw.js", media_type="application/javascript")


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(AQUI / "static" / "manifest.webmanifest", media_type="application/manifest+json")
