"""Métricas del mundo generado, para comparar contra lo observado en el negocio real.

    python -m opshub.sintetico.validacion --semilla 42
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
from statistics import median

from . import calibracion as cal
from .simulador import Mundo, generar


def metricas(m: Mundo, hoy: date = cal.HOY) -> dict:
    consultas = sorted(m.tabla("consulta"), key=lambda c: c["recibida_en"])
    reservas = m.tabla("reserva")
    facturas = m.tabla("factura")

    # ¿La empresa ya tenía una reserva cuando llegó la consulta?
    primera_reserva = {}
    reserva_de = {r["consulta_id"]: r for r in reservas}
    for c in consultas:
        if c["id"] in reserva_de and c["empresa_id"] and c["empresa_id"] not in primera_reserva:
            primera_reserva[c["empresa_id"]] = c["recibida_en"]
    decididas = [c for c in consultas if c["estado"] in ("confirmada", "perdida")]

    def tasa(grupo):
        return sum(c["estado"] == "confirmada" for c in grupo) / max(1, len(grupo))

    recurrente = [c for c in decididas if c["empresa_id"] in primera_reserva and primera_reserva[c["empresa_id"]] < c["recibida_en"]]
    ids_rec = {c["id"] for c in recurrente}
    nueva = [c for c in decididas if c["id"] not in ids_rec]
    por_tamano = {}
    for nombre, lo, hi in [("1-2", 1, 2), ("3-5", 3, 5), ("6-10", 6, 10), ("11+", 11, 999)]:
        por_tamano[nombre] = round(tasa([c for c in decididas if lo <= c["personas"] <= hi]), 3)

    facturas_anio = Counter(f["emitida_en"].year for f in facturas)
    mp = defaultdict(lambda: [0, 0])
    for r in reservas:
        mp[r["llegada"].year][0] += r["servicio"] == "media_pension"
        mp[r["llegada"].year][1] += 1

    camas = sum(p["camas"] for p in m.tabla("pieza"))
    noches_ocupadas = defaultdict(int)
    for rp in m.tabla("reserva_pieza"):
        ini, fin = (date.fromisoformat(x) for x in rp["noches"].strip("[)").split(","))
        for anio in range(ini.year, fin.year + 1):
            a = max(ini, date(anio, 1, 1))
            b = min(fin, date(anio + 1, 1, 1), hoy)
            if b > a:
                noches_ocupadas[anio] += rp["personas"] * (b - a).days
    ocupacion = {}
    for anio, n in noches_ocupadas.items():
        dias = (min(date(anio + 1, 1, 1), hoy) - max(date(anio, 1, 1), cal.INICIO)).days
        if dias > 0:
            ocupacion[anio] = round(n / (camas * dias), 3)

    folios = [f["numero"] for f in facturas]
    return {
        "consultas": len(consultas),
        "conversion_nueva": round(tasa(nueva), 3),
        "conversion_recurrente": round(tasa(recurrente), 3),
        "conversion_por_tamano": por_tamano,
        "mediana_personas": median(c["personas"] for c in consultas),
        "facturas_por_anio": dict(sorted(facturas_anio.items())),
        "share_media_pension": {a: round(v[0] / v[1], 2) for a, v in sorted(mp.items()) if v[1]},
        "ocupacion_camas": dict(sorted(ocupacion.items())),
        "folios_correlativos": folios == list(range(cal.PRIMER_FOLIO, cal.PRIMER_FOLIO + len(folios))),
        "empresas_con_reserva": len(primera_reserva),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--semilla", type=int, default=42)
    a = ap.parse_args()
    for k, v in metricas(generar(a.semilla)).items():
        print(f"{k:24s} {v}")


if __name__ == "__main__":
    main()
