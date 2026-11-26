# Roadmap

## Fases
| Fase | Contenido | Estado |
|---|---|---|
| F1 | Esquema PostgreSQL + generador de datos sintéticos calibrado | ✅ hecho |
| F2 | App web (PWA): piezas y reservas, vista celular y computador, dashboards básicos | siguiente |
| F3 | Webhook de WhatsApp (número de prueba de Meta) + bot de registro por voz con confirmación | |
| F4 | Ingesta de correo con Microsoft Graph desde una cuenta Outlook de prueba | |
| F5 | Agente de triage de consultas + evaluaciones (incluye audios de prueba del bot) | |
| F6 | Modelo analítico (dbt) + KPIs completos + informe semanal automático | |
| F7 | Monitor normativo, checklist Ley 21.719, servidor MCP, demo y video | |

El diseño visual de referencia (vista celular, computador y bot de WhatsApp) está en el prototipo HTML del
proyecto; se llevará a la app en F2.

## Siguiente tarea
F2: elegir stack de la app (propuesta: FastAPI + plantillas/HTMX o React, servida como PWA) y construir la
vista "Hoy" y "Piezas" sobre la base sintética.

## Bitácora
- **2026-11-26** · Repo creado. Esquema 001 (propiedades, piezas, empresas, contactos, mensajes, consultas,
  cotizaciones, reservas, ocupación por noche, facturas, pagos). Simulador por eventos 2023-01-01 → 2026-11-26
  con semilla: ~560 consultas, ~320 reservas, ~500 facturas por corrida. Tests de calibración (3 semillas) y de
  reglas en la base: 20 pasan. Dos bugs atrapados por la base y los tests (redondeo del IVA y noches perdidas
  por el cambio de horario).
