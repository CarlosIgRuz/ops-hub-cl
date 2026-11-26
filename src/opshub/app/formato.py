"""Filtros de Jinja para mostrar montos y fechas a la chilena."""
from __future__ import annotations

from datetime import date, timedelta

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
DIAS_CORTOS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def clp(n) -> str:
    """$1.234.567"""
    return "$" + f"{int(round(n or 0)):,}".replace(",", ".")


def millones(n) -> str:
    """$12,3 M"""
    return "$" + f"{(n or 0) / 1e6:.1f}".replace(".", ",") + " M"


def fecha_larga(d: date) -> str:
    """jueves 26 de noviembre"""
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def fecha_corta(d: date) -> str:
    """26 nov"""
    return f"{d.day} {MESES[d.month - 1][:3]}"


def dia_corto(d: date) -> str:
    return DIAS_CORTOS[d.weekday()]


def pct(x) -> str:
    return f"{round((x or 0) * 100)}%"


def sumar_dias(d: date, n: int) -> date:
    return d + timedelta(days=n)


SERVICIOS = {"solo_alojamiento": "Solo alojamiento", "alojamiento_desayuno": "Con desayuno",
             "media_pension": "Desayuno y cena"}
CANALES = {"correo": "Correo", "whatsapp": "WhatsApp", "telefono": "Teléfono"}
MOTIVOS = {"sin_cupo": "Sin cupo", "precio": "Precio", "sin_respuesta": "No respondió", "otro": "Otro"}


def etiqueta(valor: str | None, tabla: str) -> str:
    return {"servicio": SERVICIOS, "canal": CANALES, "motivo": MOTIVOS}[tabla].get(valor or "", valor or "")


def registrar_filtros(env) -> None:
    env.filters.update(clp=clp, millones=millones, fecha_larga=fecha_larga, fecha_corta=fecha_corta,
                       dia_corto=dia_corto, pct=pct, sumar_dias=sumar_dias, etiqueta=etiqueta)
