# Roadmap

## Fases
| Fase | Contenido | Estado |
|---|---|---|
| F1 | Esquema PostgreSQL + generador de datos sintéticos calibrado | ✅ hecho |
| F2 | App web (PWA): piezas y reservas, vista celular y computador, dashboards básicos | en curso |
| F3 | Webhook de WhatsApp (número de prueba de Meta) + bot de registro por voz con confirmación | |
| F4 | Ingesta de correo con Microsoft Graph desde una cuenta Outlook de prueba | |
| F5 | Agente de triage de consultas + evaluaciones (incluye audios de prueba del bot) | |
| F6 | Modelo analítico (dbt) + KPIs completos + informe semanal automático | |
| F7 | Monitor normativo, checklist Ley 21.719, servidor MCP, demo y video | |

El diseño visual de referencia (vista celular, computador y bot de WhatsApp) está en el prototipo HTML del
proyecto; se llevará a la app en F2.

## Siguiente tarea
Cerrar F2: desplegar una demo pública (app + PostgreSQL) para poder enlazarla desde el README. Después, F3:
webhook de WhatsApp con el número de prueba de Meta, reutilizando `app/acciones.py` para que el bot registre
llegadas, salidas y extensiones con confirmación.

## Bitácora
- **2026-11-26** · Repo creado. Esquema 001 (propiedades, piezas, empresas, contactos, mensajes, consultas,
  cotizaciones, reservas, ocupación por noche, facturas, pagos). Simulador por eventos 2023-01-01 → 2026-11-26
  con semilla: ~560 consultas, ~320 reservas, ~500 facturas por corrida. Tests de calibración (3 semillas) y de
  reglas en la base: 20 pasan. Dos bugs atrapados por la base y los tests (redondeo del IVA y noches perdidas
  por el cambio de horario).
- **2026-11-26** · F2 (primera parte): app FastAPI con plantillas Jinja, sin framework de frontend. Pantallas
  Hoy, Piezas y Calendario (pieza × noche), API JSON equivalente (`/api/hoy`, `/api/piezas`,
  `/api/calendario`) e instalable como PWA (manifest + service worker red-primero). Diseño móvil primero con
  barra inferior; en pantallas anchas pasa a barra lateral. 7 tests nuevos de la app contra la base (27 en total).
- **2026-11-26** · F2 (segunda parte): pantallas Consultas (bandeja por estado y detalle con la conversación),
  Plata (facturado por mes y por cobrar) y Panel de KPIs para computador (facturado, ocupación y tarifa vs. el
  mes anterior al mismo día, cierre de consultas de clientes nuevos y recurrentes, embudo de 90 días, motivos
  de pérdida, clientes principales). Primeras acciones con escritura: registrar llegada, registrar salida
  (libera las noches no usadas) y extender estadía, con pantalla de confirmación, API JSON y tabla `registro`
  (migración 002). Gráfico de barras en SVG generado en el servidor. 37 tests.
