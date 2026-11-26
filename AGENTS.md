# Instrucciones para agentes en este repo

Al iniciar una sesión, lee primero `docs/ROADMAP.md` (estado actual y siguiente tarea) y `DECISIONS.md`.

## Reglas
- **Cero datos reales.** Este repo es público. Nunca escribir nombres, RUT, correos, teléfonos, montos ni
  textos de mensajes del negocio real en código, tests, fixtures, commits o docs. Del negocio real solo entran
  **estadísticas agregadas** (tasas, medianas, rangos) en `src/opshub/sintetico/calibracion.py`, cada una con
  una nota de origen.
- **Secretos:** credenciales de Microsoft Graph, Meta (WhatsApp) o LLM viven solo en `.env` local o como
  secrets del repo. Nunca en código, logs o commits.
- **Conectores reales, fuentes de prueba:** cuenta de correo de prueba, número de prueba de WhatsApp, CSV
  sintéticos con formato SII. Nada de librerías no oficiales de WhatsApp.
- **Acciones con efecto requieren confirmación humana:** el agente propone (cotización, registro de
  ocupación), una persona aprueba.
- **Integridad en la base:** las reglas del negocio (una pieza no se ocupa dos veces la misma noche, montos
  coherentes) se aseguran con restricciones en PostgreSQL, no solo en Python.
- **Reproducible:** el simulador es determinista dada la semilla.
- Todo código nuevo lleva al menos un test en `tests/`; `pytest` debe pasar antes de commitear.
- Al terminar una sesión: actualizar la bitácora en `docs/ROADMAP.md` y registrar decisiones en `DECISIONS.md`.
- Commits pequeños, en español, formato `tipo: descripción` (feat, fix, data, docs, test, chore). Autor
  `CarlosIgRuz <carlosigruz@gmail.com>`, committer Claude.
