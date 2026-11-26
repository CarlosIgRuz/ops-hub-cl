"""Gráficos simples en SVG generados en el servidor (sin librerías de JavaScript)."""
from __future__ import annotations

from html import escape

from markupsafe import Markup

from .formato import MESES


def _eje(v: float) -> str:
    return "$0" if v == 0 else "$" + f"{v / 1e6:g}".replace(".", ",") + " M"


def _paso(maximo: float) -> float:
    """Separación 'redonda' de las líneas guía para unas 4 divisiones."""
    for p in (0.5e6, 1e6, 2e6, 2.5e6, 5e6, 10e6, 20e6, 25e6, 50e6):
        if maximo / p <= 5:
            return p
    return 100e6


def barras_mensuales(filas: list[dict], clave: str = "neto", alto: int = 220) -> Markup:
    """Barras por mes; la última (mes en curso) se marca distinta."""
    ancho, ml, mb, mt, mr = 640, 56, 26, 10, 8
    maximo = max([f[clave] for f in filas] + [1])
    paso = _paso(maximo)
    tope = paso * -(-maximo // paso)
    y = lambda v: mt + (alto - mt - mb) * (1 - v / tope)
    bw = (ancho - ml - mr) / max(1, len(filas))
    partes = [f'<svg viewBox="0 0 {ancho} {alto}" class="grafico" role="img" aria-label="Facturado neto por mes">']
    v = 0.0
    while v <= tope + 1:
        partes.append(f'<line x1="{ml}" x2="{ancho - mr}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="guia"/>'
                      f'<text x="{ml - 8}" y="{y(v) + 4:.1f}" text-anchor="end" class="eje">{_eje(v)}</text>')
        v += paso
    for i, f in enumerate(filas):
        x = ml + i * bw + bw * 0.18
        w = bw * 0.64
        clase = "columna actual" if i == len(filas) - 1 else "columna"
        etiqueta = f"{MESES[f['mes'].month - 1][:3]} {f['mes'].year}: ${f[clave]:,.0f}".replace(",", ".")
        partes.append(f'<rect x="{x:.1f}" y="{y(f[clave]):.1f}" width="{w:.1f}" height="{y(0) - y(f[clave]):.1f}" rx="3" class="{clase}">'
                      f'<title>{escape(etiqueta)}</title></rect>')
        partes.append(f'<text x="{x + w / 2:.1f}" y="{alto - 8}" text-anchor="middle" class="eje">{MESES[f["mes"].month - 1][:3]}</text>')
    partes.append("</svg>")
    return Markup("".join(partes))
