# ops-hub-cl · Centro de operaciones para un negocio de arriendo de piezas

Sistema que junta en un solo lugar la operación de un negocio chileno que arrienda piezas a trabajadores de
empresas: consultas que llegan por correo y WhatsApp, cotizaciones, reservas, ocupación de cada pieza,
facturación y pagos. Encima van agentes de IA (triage de consultas, registro de ocupación por audio de WhatsApp,
informe semanal) y dashboards.

**Pregunta de negocio:** ¿qué tan llena está cada pieza, cuánto entra cada mes, y qué consultas se están
perdiendo y por qué?

> 🚧 En construcción. Estado y plan en [`docs/ROADMAP.md`](docs/ROADMAP.md); decisiones en [`DECISIONS.md`](DECISIONS.md).

## Datos: sintéticos, calibrados con un negocio real
El caso está inspirado en un negocio familiar real, pero **este repositorio no contiene ningún dato real**:
ni nombres, ni RUT, ni montos. Todo se genera con [`opshub.sintetico`](src/opshub/sintetico), un simulador
calibrado con las distribuciones medidas en el negocio real (2023–2026), por ejemplo:

| Rasgo | Valor usado en la simulación |
|---|---|
| Conversión de consulta a reserva | ~45% con empresas nuevas, ~80% con empresas que ya fueron clientes |
| Tamaño típico de grupo | 3 personas (los grupos de 11+ se pierden seguido por falta de cupo) |
| Precio por persona/noche, pieza compartida | ~$24.500 solo alojamiento; ~$34.500 con desayuno y cena (neto) |
| Mezcla de servicio | de mayoría con comidas (2023) a mayoría solo alojamiento (2026) |
| Facturas | numeración correlativa, ~100–150 al año |

El detalle de cada parámetro y de dónde sale está en [`src/opshub/sintetico/calibracion.py`](src/opshub/sintetico/calibracion.py).

## Arquitectura (objetivo)
```
Correo (Microsoft Graph) ─┐
WhatsApp (Cloud API) ─────┼─► ingesta ─► PostgreSQL ─► agentes (triage, bot de voz, informe)
CSV del SII ──────────────┘                  │
                                             └─► app web (celular + computador) y dashboards
```
Los conectores son reales, pero apuntan a fuentes de prueba (cuenta de correo de prueba, número de prueba de
WhatsApp, CSV sintéticos con el formato del SII).

## Cómo correrlo
Requiere Python 3.11+ y PostgreSQL 16 (o Docker).

```bash
pip install -r requirements.txt && pip install -e .
docker compose up -d db                       # o un Postgres propio
export DATABASE_URL=postgresql://postgres:postgres@localhost:5432/opshub
python -m opshub.db migrar                    # crea el esquema
python -m opshub.sintetico --semilla 42       # genera y carga 2023-01 a 2026-11
python -m opshub.sintetico.validacion         # compara el mundo generado con lo observado
uvicorn opshub.app.main:app --reload            # app en http://localhost:8000
pytest -q
```

## Estructura
| Carpeta | Contenido |
|---|---|
| `db/migrations/` | esquema SQL versionado |
| `src/opshub/sintetico/` | simulador del negocio y su calibración |
| `src/opshub/app/` | app web (FastAPI + plantillas, PWA): Hoy, Piezas, Consultas, Plata, Calendario, Panel, acciones con confirmación y API JSON |
| `src/opshub/db.py` | conexión, migraciones y carga |
| `tests/` | tests de integridad y de calibración |
| `docs/` | roadmap y diseño |

Proyecto desarrollado con agentes de IA bajo criterio y revisión propios (ver `AGENTS.md`).
