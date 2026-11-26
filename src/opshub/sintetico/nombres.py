"""Nombres, RUT y textos ficticios.

Las empresas combinan palabras inventadas para no coincidir con clientes reales. Los correos usan el dominio
reservado `.example` y los teléfonos el prefijo +56 9 0, que no está asignado a móviles en Chile.
Los RUT tienen dígito verificador válido pero se generan al azar: cualquier coincidencia es casual.
"""
from __future__ import annotations

import re
import unicodedata

RUBROS = {
    "Constructora": "construcción",
    "Montajes": "montaje industrial",
    "Ingeniería": "ingeniería",
    "Electromontajes": "montaje eléctrico",
    "Maestranza": "metalmecánica",
    "Obras Civiles": "construcción",
    "Climatización": "climatización",
    "Grúas": "arriendo de maquinaria",
    "Pinturas Industriales": "pintura industrial",
    "Soldaduras": "metalmecánica",
    "Transportes": "transporte",
    "Hidráulica": "obras hidráulicas",
    "Mantenciones": "mantención industrial",
    "Perforaciones": "perforación",
}
LUGARES = [
    "Tralcán", "Lonquén", "Huelén", "Peñuelas", "Quillagua", "Rapel", "Tilama", "Caleu", "Colliguay", "Pangal",
    "Chacabuco", "Lampa Norte", "Batuco", "Esmeralda", "Llay Llay", "Catemu", "Pichidegua", "Licancheu", "Cahuil",
    "Molle Alto", "Totoral", "Puangue", "Melocotón", "Tinguiririca", "Codegua", "Coya", "Romeral", "Teno Sur",
    "Palmilla", "Loncomilla", "Achibueno", "Perquilauquén", "Quinchamalí", "Nahuelbuta", "Laraquete",
]
SUFIJOS = ["SpA", "Ltda.", "S.A.", "SpA", "Ltda."]
COMUNAS = ["Quilicura", "Concepción", "Talca", "Rancagua", "Los Ángeles", "Valparaíso", "Chillán", "Antofagasta",
           "San Bernardo", "Maipú", "Puente Alto", "Curicó", "Temuco", "La Serena", "Copiapó", "Quillota"]
NOMBRES = ["Andrea", "Carolina", "Daniela", "Fernanda", "Javiera", "Macarena", "Paula", "Valentina", "Camila",
           "Francisca", "Constanza", "Pía", "Alejandro", "Cristián", "Diego", "Felipe", "Gonzalo", "Ignacio",
           "Jorge", "Matías", "Nicolás", "Patricio", "Rodrigo", "Sebastián", "Tomás", "Víctor", "Mauricio", "Rubén"]
APELLIDOS = ["Araya", "Bustos", "Cáceres", "Contreras", "Espinoza", "Fuentes", "Gallardo", "Henríquez", "Jara",
             "Leiva", "Muñoz", "Navarro", "Orellana", "Pizarro", "Quiroz", "Rojas", "Salinas", "Tapia", "Valdés",
             "Vergara", "Yáñez", "Zúñiga", "Carrasco", "Figueroa", "Morales", "Sepúlveda", "Toro", "Vidal"]


def digito_verificador(cuerpo: int) -> str:
    """Dígito verificador de un RUT chileno (módulo 11)."""
    s, m = 0, 2
    for d in reversed(str(cuerpo)):
        s += int(d) * m
        m = 2 if m == 7 else m + 1
    r = 11 - s % 11
    return "0" if r == 11 else "K" if r == 10 else str(r)


def rut_valido(rut: str) -> bool:
    m = re.fullmatch(r"(\d{7,8})-([\dK])", rut)
    return bool(m) and digito_verificador(int(m.group(1))) == m.group(2)


def slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", t)
