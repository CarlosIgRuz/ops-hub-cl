"""App web (FastAPI): pantallas para el celular y el computador, y una API JSON con los mismos datos.

    uvicorn opshub.app.main:app --reload
"""
from __future__ import annotations

import os
from datetime import date, timedelta
from pathlib import Path
from typing import Iterator

import psycopg
from fastapi import Depends, FastAPI, Query, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .. import db
from ..sintetico import calibracion
from . import lecturas
from .formato import registrar_filtros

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


# ---------- API JSON ----------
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
