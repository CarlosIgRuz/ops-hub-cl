import psycopg
import pytest

from opshub import db
from opshub.sintetico import generar


@pytest.fixture(scope="session")
def mundo():
    return generar(42)


@pytest.fixture(scope="session")
def mundos():
    return [generar(s) for s in (42, 7, 123)]


@pytest.fixture(scope="session")
def conn(mundo):
    """Base cargada con la semilla 42. Se omite si no hay PostgreSQL disponible."""
    try:
        c = db.conectar()
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL no disponible (define DATABASE_URL)")
    from opshub.sintetico.__main__ import cargar
    cargar(mundo, c)
    yield c
    c.close()
