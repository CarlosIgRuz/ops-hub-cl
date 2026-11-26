"""Genera el mundo sintético y lo carga en PostgreSQL (o lo exporta a CSV).

    python -m opshub.sintetico --semilla 42             # reinicia la base y carga
    python -m opshub.sintetico --csv data/sintetico     # solo exporta CSV, sin base
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
from pathlib import Path

from .. import db
from . import calibracion as cal
from .simulador import TABLAS, Mundo, generar


def cargar(mundo: Mundo, conn) -> dict[str, int]:
    """Reinicia el esquema y carga todas las tablas en una transacción."""
    db.reiniciar(conn)
    conteo = {}
    with conn.transaction():
        for tabla, columnas in TABLAS.items():
            conteo[tabla] = db.copiar(conn, tabla, columnas, mundo.filas[tabla])
    conn.commit()
    return conteo


def exportar_csv(mundo: Mundo, carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    for tabla, columnas in TABLAS.items():
        with open(carpeta / f"{tabla}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(columnas)
            w.writerows(mundo.filas[tabla])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--semilla", type=int, default=42)
    ap.add_argument("--hoy", type=date.fromisoformat, default=cal.HOY, help="fecha de corte (AAAA-MM-DD)")
    ap.add_argument("--csv", type=Path, help="exportar a esta carpeta en vez de cargar en la base")
    a = ap.parse_args()
    mundo = generar(a.semilla, cal.INICIO, a.hoy)
    if a.csv:
        exportar_csv(mundo, a.csv)
        print(f"CSV escritos en {a.csv}")
        return
    with db.conectar() as conn:
        conteo = cargar(mundo, conn)
    print("Filas cargadas:", ", ".join(f"{t} {n}" for t, n in conteo.items()))


if __name__ == "__main__":
    main()
