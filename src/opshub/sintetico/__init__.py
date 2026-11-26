"""Generador de datos sintéticos calibrado con el negocio real (ver `calibracion.py`)."""
from .simulador import TABLAS, Mundo, generar

__all__ = ["TABLAS", "Mundo", "generar"]
