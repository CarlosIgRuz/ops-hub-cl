"""Parámetros del simulador.

Cada valor viene de estadísticas agregadas medidas en el negocio real que inspira el proyecto
(planillas 2012–2018, ~150 cotizaciones y ~400 facturas 2023–2026), o es un supuesto explícito.
Aquí no hay ningún dato individual del negocio real: solo tasas, medianas y rangos.

Etiquetas de origen:
  [medido]   estadística calculada sobre los datos reales.
  [aprox]    medido de forma indirecta o con pocos datos; se redondeó.
  [supuesto] no se pudo medir; elección razonable a revisar.
"""
from __future__ import annotations

from datetime import date

INICIO = date(2023, 1, 1)
HOY = date(2026, 11, 26)          # "hoy" de la simulación: define qué está en curso, pendiente o por cobrar.
PRIMER_FOLIO = 893                # [medido] folio de la primera factura de 2023.

# ---------- Infraestructura (ficticia) ----------
# [supuesto] Tres casas y 16 piezas; la capacidad real no está registrada en los datos disponibles.
PROPIEDADES = [
    ("Casa Norte", "Pasaje Los Aromos 101, Quilicura (ficticia)", [("N1", 3), ("N2", 2), ("N3", 2), ("N4", 1), ("N5", 1), ("N6", 2)]),
    ("Casa Sur", "Pasaje Los Aromos 115, Quilicura (ficticia)", [("S1", 3), ("S2", 2), ("S3", 1), ("S4", 1), ("S5", 2)]),
    ("Casa Patio", "Calle Ficticia 2040, Quilicura (ficticia)", [("P1", 2), ("P2", 2), ("P3", 1), ("P4", 1), ("P5", 2)]),
]
PIEZAS_CON_BANO = {"N4", "S3", "P3"}

# ---------- Demanda ----------
CONSULTAS_POR_ANIO = 135          # [aprox] ajustado para dar ~100–150 facturas/año con ~60% de conversión; incluye teléfono.
# [medido] índice de cada mes frente al promedio (ingresos 2013–2017): estacionalidad débil.
FACTOR_MES = [0.92, 1.17, 1.01, 1.02, 0.79, 0.90, 0.87, 1.01, 1.30, 0.92, 1.11, 0.98]
# [supuesto] las consultas llegan sobre todo en días hábiles.
FACTOR_DIA_SEMANA = [1.25, 1.25, 1.2, 1.2, 1.1, 0.6, 0.4]   # lunes..domingo
CANALES = {"correo": 0.55, "whatsapp": 0.35, "telefono": 0.10}   # [supuesto]

P_CLIENTE_RECURRENTE = 0.55      # [medido] 57% de las cotizaciones fueron a empresas que ya habían cotizado.
P_PARTICULAR = 0.10              # [aprox] consultas de personas sin empresa, entre los clientes nuevos.

# [medido] tamaño de grupo de las cotizaciones (mediana 3; cola larga hasta ~30).
TAMANO_GRUPO = {1: 28, 2: 14, 3: 13, 4: 12, 5: 7, 6: 5, 7: 4, 8: 3, 10: 3, 12: 2, 14: 2, 18: 2, 25: 2, 30: 1}

# [aprox] noches por estadía: muchas estadías cortas y algunas de meses.
NOCHES = [  # (probabilidad, mínimo, máximo)
    (0.45, 1, 4),
    (0.30, 5, 14),
    (0.18, 15, 45),
    (0.07, 46, 150),
]
P_LLEGA_MISMO_DIA = 0.20         # [aprox] muchas consultas son para esa misma noche.
ANTICIPACION_MEDIA_DIAS = 7      # [supuesto] el resto llega en promedio una semana después.

# ---------- Servicio ----------
# [medido] la mezcla pasó de mayoría con desayuno y cena (2023) a casi todo solo alojamiento (2026).
P_MEDIA_PENSION_INICIO = 0.75    # enero 2023
P_MEDIA_PENSION_FIN = 0.08       # noviembre 2026
P_DESAYUNO = 0.07                # [aprox] alojamiento con desayuno, poco frecuente.
MES_SIN_COMIDAS = 2              # [medido] en febrero no se ofrecen comidas.

# ---------- Precios (CLP neto por persona/noche: compartida, individual) ----------
# [medido] casi sin reajuste 2023–2026.
PRECIOS = {
    2023: {"solo_alojamiento": (24500, 34500), "alojamiento_desayuno": (27500, 37500), "media_pension": (34500, 44500)},
    2024: {"solo_alojamiento": (24500, 34500), "alojamiento_desayuno": (27500, 37500), "media_pension": (32500, 42500)},
    2025: {"solo_alojamiento": (24500, 34500), "alojamiento_desayuno": (27500, 37500), "media_pension": (34500, 44500)},
    2026: {"solo_alojamiento": (24500, 35000), "alojamiento_desayuno": (28500, 38500), "media_pension": (34500, 44500)},
}
# [medido] descuentos por estadías largas: 15–25% en estadías de un mes o más.
DESCUENTO_30_NOCHES = [15, 20, 25]
DESCUENTO_15_NOCHES = [0, 5, 10]
DESCUENTO_GRUPO_GRANDE = 5       # [medido] 5% a grupos de 8+ por una semana o más.

# ---------- Conversión ----------
P_ACEPTA_NUEVA = 0.58            # [medido] ~45% observado, que ya incluye las pérdidas por falta de cupo.
P_ACEPTA_RECURRENTE = 0.95       # [medido] ~82% observado, que ya incluye las pérdidas por falta de cupo.
FACTOR_TAMANO = [(2, 1.0), (5, 0.92), (10, 0.70), (999, 0.80)]   # [medido] los grupos de 6–10 cierran menos.
P_ACEPTA_PARCIAL = 0.6           # [medido] grupos grandes que aceptan los cupos que hay cuando no caben todos.
MIN_FRACCION_PARCIAL = 0.5
MOTIVOS_PERDIDA = {"sin_respuesta": 0.75, "precio": 0.15, "otro": 0.10}   # [aprox] casi nadie dice que no.

# ---------- Facturación y pagos ----------
P_PREPAGO = 0.30                 # [aprox] estadías cortas pagadas por adelantado (transferencia y factura al llegar).
DIAS_PERIODO_LARGO = 15          # [medido] contratos largos se facturan por quincena.
DIAS_PAGO_MEDIA = 12             # [supuesto] días entre factura y pago, en promedio.
P_NO_PAGA_A_TIEMPO = 0.05        # [supuesto] facturas que quedan sin pagar mucho tiempo.
