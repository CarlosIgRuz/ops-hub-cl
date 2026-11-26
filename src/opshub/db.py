"""Conexión a PostgreSQL, migraciones y carga masiva.

Uso:
    python -m opshub.db migrar     # aplica las migraciones pendientes
    python -m opshub.db reiniciar  # borra todo y vuelve a migrar (solo desarrollo)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Iterable, Sequence

import psycopg

RAIZ = Path(__file__).resolve().parents[2]
MIGRACIONES = RAIZ / "db" / "migrations"
URL_POR_DEFECTO = "postgresql://postgres:postgres@localhost:5432/opshub"


def url() -> str:
    return os.environ.get("DATABASE_URL", URL_POR_DEFECTO)


def conectar(dsn: str | None = None) -> psycopg.Connection:
    return psycopg.connect(dsn or url())


def migrar(conn: psycopg.Connection) -> list[str]:
    """Aplica en orden las migraciones que aún no están registradas. Devuelve las aplicadas."""
    conn.execute(
        "create table if not exists migracion (nombre text primary key, aplicada_en timestamptz default now())"
    )
    hechas = {r[0] for r in conn.execute("select nombre from migracion")}
    aplicadas = []
    for archivo in sorted(MIGRACIONES.glob("*.sql")):
        if archivo.name in hechas:
            continue
        with conn.transaction():
            conn.execute(archivo.read_text(encoding="utf-8"))
            conn.execute("insert into migracion (nombre) values (%s)", (archivo.name,))
        aplicadas.append(archivo.name)
    conn.commit()
    return aplicadas


def reiniciar(conn: psycopg.Connection) -> list[str]:
    """Borra el esquema public completo y vuelve a migrar. Solo para desarrollo y tests."""
    conn.execute("drop schema public cascade")
    conn.execute("create schema public")
    conn.commit()
    return migrar(conn)


def copiar(conn: psycopg.Connection, tabla: str, columnas: Sequence[str], filas: Iterable[Sequence]) -> int:
    """Carga filas con COPY (rápido). Devuelve cuántas se cargaron."""
    n = 0
    with conn.cursor().copy(f"copy {tabla} ({', '.join(columnas)}) from stdin") as cp:
        for fila in filas:
            cp.write_row(fila)
            n += 1
    return n


def main(argv: list[str]) -> None:
    orden = argv[1] if len(argv) > 1 else "migrar"
    with conectar() as conn:
        if orden == "migrar":
            hechas = migrar(conn)
        elif orden == "reiniciar":
            hechas = reiniciar(conn)
        else:
            sys.exit(f"Orden desconocida: {orden}. Usa 'migrar' o 'reiniciar'.")
    print("Migraciones aplicadas:", ", ".join(hechas) or "ninguna (al día)")


if __name__ == "__main__":
    main(sys.argv)
