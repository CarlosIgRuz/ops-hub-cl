"""Simulador del negocio: genera consultas, cotizaciones, reservas, ocupación, facturas y pagos día a día.

Es determinista dada la semilla. Todo el estado que importa para decidir (qué piezas están libres, qué empresas
ya fueron clientes) se va actualizando a medida que avanza el calendario, así que las tasas que salen
(conversión, ocupación, facturas por año) son consecuencia de la simulación y no se fijan a mano.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np

from . import calibracion as cal
from .nombres import (APELLIDOS, COMUNAS, LUGARES, NOMBRES, RUBROS, SUFIJOS, digito_verificador, slug)

TZ = ZoneInfo("America/Santiago")
SERVICIO_TXT = {
    "solo_alojamiento": "solo alojamiento",
    "alojamiento_desayuno": "alojamiento con desayuno",
    "media_pension": "pensión con desayuno y cena",
}

# Columnas de cada tabla, en el orden en que se cargan.
TABLAS = {
    "propiedad": ["id", "nombre", "direccion"],
    "pieza": ["id", "propiedad_id", "codigo", "camas", "bano_privado"],
    "empresa": ["id", "razon_social", "rut", "rubro", "comuna"],
    "contacto": ["id", "empresa_id", "nombre", "email", "telefono"],
    "consulta": ["id", "contacto_id", "empresa_id", "canal", "recibida_en", "personas", "llegada", "noches",
                 "servicio", "estado", "motivo_perdida"],
    "mensaje": ["id", "canal", "entrante", "contacto_id", "hilo", "enviado_en", "asunto", "cuerpo"],
    "cotizacion": ["id", "consulta_id", "enviada_en", "servicio", "precio_compartida", "precio_individual",
                   "descuento_pct", "total_neto"],
    "reserva": ["id", "consulta_id", "cotizacion_id", "empresa_id", "contacto_id", "llegada", "salida", "personas",
                "servicio", "estado"],
    "reserva_pieza": ["reserva_id", "pieza_id", "personas", "noches", "tarifa"],
    "factura": ["numero", "emitida_en", "empresa_id", "reserva_id", "periodo", "neto", "iva", "total", "estado"],
    "pago": ["id", "factura", "pagado_en", "monto", "medio"],
}


@dataclass
class Mundo:
    filas: dict[str, list[tuple]] = field(default_factory=lambda: {t: [] for t in TABLAS})

    def agregar(self, tabla: str, **valores) -> None:
        self.filas[tabla].append(tuple(valores[c] for c in TABLAS[tabla]))

    def tabla(self, nombre: str) -> list[dict]:
        return [dict(zip(TABLAS[nombre], f)) for f in self.filas[nombre]]


def rango_pg(desde: date, hasta: date) -> str:
    """Rango de fechas en formato de texto de PostgreSQL: [desde, hasta)."""
    return f"[{desde.isoformat()},{hasta.isoformat()})"


class Simulador:
    def __init__(self, semilla: int = 42, desde: date = cal.INICIO, hoy: date = cal.HOY):
        self.rng = np.random.default_rng(semilla)
        self.desde, self.hoy = desde, hoy
        self.m = Mundo()
        self._ids = {t: 0 for t in ["empresa", "contacto", "consulta", "mensaje", "cotizacion", "reserva", "pago"]}
        self.ruts: set[int] = set()
        self.nombres_empresa: set[str] = set()
        self.empresas: list[dict] = []        # estado de cada cliente: contactos, fidelidad, si ya reservó
        self.particulares: list[int] = []
        self._crear_infraestructura()
        # Calendario de ocupación: ocupado[pieza, día] = id de reserva (0 = libre). Margen de 400 días al final.
        self.n_dias = (hoy - desde).days + 400
        self.ocupado = np.zeros((len(self.piezas), self.n_dias), dtype=np.int32)
        self.facturas: list[dict] = []        # se numeran al final, por fecha de emisión

    # ---------- utilidades ----------
    def _id(self, t: str) -> int:
        self._ids[t] += 1
        return self._ids[t]

    def _dia(self, d: date) -> int:
        return (d - self.desde).days

    def _elegir(self, opciones: dict):
        claves = list(opciones)
        p = np.array([opciones[k] for k in claves], dtype=float)
        return claves[self.rng.choice(len(claves), p=p / p.sum())]

    def _instante(self, d: date, h_min: int = 8, h_max: int = 22) -> datetime:
        minutos = int(self.rng.integers(h_min * 60, h_max * 60))
        return datetime.combine(d, time(minutos // 60, minutos % 60), TZ)

    # ---------- infraestructura y clientes ----------
    def _crear_infraestructura(self) -> None:
        self.piezas = []
        pid = 0
        for i, (nombre, direccion, piezas) in enumerate(cal.PROPIEDADES, start=1):
            self.m.agregar("propiedad", id=i, nombre=nombre, direccion=direccion)
            for codigo, camas in piezas:
                pid += 1
                bano = codigo in cal.PIEZAS_CON_BANO
                self.m.agregar("pieza", id=pid, propiedad_id=i, codigo=codigo, camas=camas, bano_privado=bano)
                self.piezas.append({"id": pid, "codigo": codigo, "camas": camas})
        self.camas = np.array([p["camas"] for p in self.piezas])

    def _persona(self) -> str:
        return f"{self.rng.choice(NOMBRES)} {self.rng.choice(APELLIDOS)}"

    def _telefono(self) -> str:
        return f"+56 9 0{self.rng.integers(100, 999)} {self.rng.integers(1000, 9999)}"

    def _nueva_empresa(self) -> dict:
        while True:
            prefijo = self.rng.choice(list(RUBROS))
            nombre = f"{prefijo} {self.rng.choice(LUGARES)} {self.rng.choice(SUFIJOS)}"
            if nombre not in self.nombres_empresa:
                break
        while True:
            cuerpo = int(self.rng.integers(76_000_000, 78_000_000))
            if cuerpo not in self.ruts:
                break
        self.nombres_empresa.add(nombre)
        self.ruts.add(cuerpo)
        eid = self._id("empresa")
        self.m.agregar("empresa", id=eid, razon_social=nombre, rut=f"{cuerpo}-{digito_verificador(cuerpo)}",
                       rubro=RUBROS[prefijo], comuna=str(self.rng.choice(COMUNAS)))
        dominio = slug(nombre.rsplit(" ", 1)[0]) + ".example"
        contactos = [self._nuevo_contacto(eid, dominio) for _ in range(int(self.rng.integers(1, 3)))]
        e = {"id": eid, "nombre": nombre, "contactos": contactos,
             "fidelidad": float(self.rng.beta(1.2, 3.0)), "reservo": False}
        self.empresas.append(e)
        return e

    def _nuevo_contacto(self, empresa_id: int | None, dominio: str | None) -> dict:
        cid = self._id("contacto")
        nombre = self._persona()
        email = f"{slug(nombre.split()[0])}.{slug(nombre.split()[1])}@{dominio}" if dominio else None
        tel = self._telefono()
        self.m.agregar("contacto", id=cid, empresa_id=empresa_id, nombre=nombre, email=email, telefono=tel)
        return {"id": cid, "nombre": nombre}

    def _cliente(self) -> tuple[dict | None, dict, bool]:
        """Devuelve (empresa o None si es particular, contacto, es_recurrente)."""
        conocidas = [e for e in self.empresas if e["reservo"]]
        if conocidas and self.rng.random() < cal.P_CLIENTE_RECURRENTE:
            pesos = np.array([e["fidelidad"] for e in conocidas])
            e = conocidas[self.rng.choice(len(conocidas), p=pesos / pesos.sum())]
            return e, e["contactos"][self.rng.integers(len(e["contactos"]))], True
        if self.rng.random() < cal.P_PARTICULAR:
            c = self._nuevo_contacto(None, None)
            return None, c, False
        e = self._nueva_empresa()
        return e, e["contactos"][0], False

    # ---------- demanda ----------
    def _tamano(self) -> int:
        return int(self._elegir(cal.TAMANO_GRUPO))

    def _noches(self) -> int:
        p = np.array([t[0] for t in cal.NOCHES])
        _, lo, hi = cal.NOCHES[self.rng.choice(len(cal.NOCHES), p=p / p.sum())]
        return int(self.rng.integers(lo, hi + 1))

    def _servicio(self, d: date) -> str:
        if d.month == cal.MES_SIN_COMIDAS:
            return "solo_alojamiento"
        avance = (d - cal.INICIO).days / max(1, (cal.HOY - cal.INICIO).days)
        p_mp = cal.P_MEDIA_PENSION_INICIO + (cal.P_MEDIA_PENSION_FIN - cal.P_MEDIA_PENSION_INICIO) * min(1, avance)
        r = self.rng.random()
        if r < p_mp:
            return "media_pension"
        if r < p_mp + cal.P_DESAYUNO:
            return "alojamiento_desayuno"
        return "solo_alojamiento"

    def _descuento(self, personas: int, noches: int) -> int:
        if noches >= 30:
            return int(self.rng.choice(cal.DESCUENTO_30_NOCHES))
        if noches >= 15:
            return int(self.rng.choice(cal.DESCUENTO_15_NOCHES))
        if personas >= 8 and noches >= 7:
            return cal.DESCUENTO_GRUPO_GRANDE
        return 0

    # ---------- capacidad ----------
    def _asignar(self, personas: int, llegada: date, noches: int) -> list[tuple[int, int]] | None:
        """Elige piezas libres todas las noches. Devuelve [(índice de pieza, personas)] o None si no caben."""
        d0 = self._dia(llegada)
        libres = np.where((self.ocupado[:, d0:d0 + noches] == 0).all(axis=1))[0]
        if self.camas[libres].sum() < personas:
            return None
        if personas == 1:
            orden = sorted(libres, key=lambda i: (self.camas[i], i))
            return [(orden[0], 1)]
        asignacion, faltan = [], personas
        for i in sorted(libres, key=lambda i: (-self.camas[i], i)):
            n = min(faltan, int(self.camas[i]))
            asignacion.append((i, n))
            faltan -= n
            if faltan == 0:
                return asignacion
        return None

    def _camas_libres(self, llegada: date, noches: int) -> int:
        d0 = self._dia(llegada)
        libres = (self.ocupado[:, d0:d0 + noches] == 0).all(axis=1)
        return int(self.camas[libres].sum())

    # ---------- mensajes ----------
    def _mensaje(self, canal: str, entrante: bool, contacto: dict, hilo: str, cuando: datetime,
                 asunto: str | None, cuerpo: str) -> None:
        if canal == "telefono":
            return  # las llamadas no dejan mensajes escritos
        self.m.agregar("mensaje", id=self._id("mensaje"), canal=canal, entrante=entrante,
                       contacto_id=contacto["id"], hilo=hilo, enviado_en=cuando,
                       asunto=asunto if canal == "correo" else None, cuerpo=cuerpo)

    def _texto_consulta(self, canal: str, empresa: dict | None, contacto: dict, personas: int, llegada: date,
                        noches: int, servicio: str) -> tuple[str, str]:
        quienes = "1 persona" if personas == 1 else f"{personas} personas"
        fecha = f"{llegada.day:02d}-{llegada.month:02d}"
        firma = contacto["nombre"].split()[0] + (f"\n{empresa['nombre']}" if empresa else "")
        if canal == "correo":
            asunto = str(self.rng.choice(["Cotización alojamiento", "Solicitud de cotización",
                                          f"Alojamiento {quienes}", "Cotización pensión trabajadores",
                                          "Consulta disponibilidad"]))
            cuerpo = (f"Estimado, junto con saludar, solicito cotización de {SERVICIO_TXT[servicio]} para {quienes} "
                      f"desde el {fecha} por {noches} noche{'s' if noches > 1 else ''}.\nQuedo atento.\nSaludos,\n{firma}")
            return asunto, cuerpo
        cuerpo = str(self.rng.choice([
            f"Hola, ¿tiene disponibilidad para {quienes} desde el {fecha}? Serían {noches} noches, {SERVICIO_TXT[servicio]}.",
            f"Buenas, necesito alojamiento para {quienes}, llegamos el {fecha} y nos quedamos {noches} noches. ¿Cuánto sale?",
            f"Hola don Guillermo, ¿tendrá cupo para {quienes} el {fecha}? {noches} noches.",
        ]))
        return "", cuerpo

    # ---------- una consulta ----------
    def _consulta(self, d: date) -> None:
        empresa, contacto, recurrente = self._cliente()
        canal = self._elegir(cal.CANALES)
        personas = self._tamano()
        noches = self._noches()
        espera = 0 if self.rng.random() < cal.P_LLEGA_MISMO_DIA else int(min(45, self.rng.geometric(1 / cal.ANTICIPACION_MEDIA_DIAS)))
        llegada = d + timedelta(days=espera)
        servicio = self._servicio(llegada)
        recibida = self._instante(d)
        cid, hilo = self._id("consulta"), f"c{self._ids['consulta']}"
        asunto, cuerpo = self._texto_consulta(canal, empresa, contacto, personas, llegada, noches, servicio)
        self._mensaje(canal, True, contacto, hilo, recibida, asunto, cuerpo)
        fila = dict(id=cid, contacto_id=contacto["id"], empresa_id=empresa["id"] if empresa else None, canal=canal,
                    recibida_en=recibida, personas=personas, llegada=llegada, noches=noches, servicio=servicio,
                    estado="nueva", motivo_perdida=None)

        # Respuesta del negocio: unas horas después. Si eso ya es después de "hoy", queda como nueva.
        cotizada_en = recibida + timedelta(hours=float(self.rng.uniform(0.5, 20)))
        if cotizada_en.date() > self.hoy:
            self.m.agregar("consulta", **fila)
            return

        asignacion = self._asignar(personas, llegada, noches)
        personas_res = personas
        if asignacion is None and personas >= 8:
            caben = self._camas_libres(llegada, noches)
            if caben >= personas * cal.MIN_FRACCION_PARCIAL and self.rng.random() < cal.P_ACEPTA_PARCIAL:
                personas_res = caben
                asignacion = self._asignar(caben, llegada, noches)
        if asignacion is None:
            fila.update(estado="perdida", motivo_perdida="sin_cupo")
            self._mensaje(canal, False, contacto, hilo, cotizada_en, f"RE: {asunto}" if asunto else None,
                          "Lamentablemente para esas fechas no tenemos cupo para todo el grupo. Quedo atento si cambian las fechas.")
            self.m.agregar("consulta", **fila)
            return

        precios = cal.PRECIOS[min(max(llegada.year, 2023), 2026)][servicio]
        descuento = self._descuento(personas_res, noches)
        tarifas = [(i, n, precios[1] if n == 1 else precios[0]) for i, n in asignacion]
        total = round(sum(n * t * noches for _, n, t in tarifas) * (1 - descuento / 100))
        qid = self._id("cotizacion")
        self.m.agregar("cotizacion", id=qid, consulta_id=cid, enviada_en=cotizada_en, servicio=servicio,
                       precio_compartida=precios[0], precio_individual=precios[1], descuento_pct=descuento,
                       total_neto=total)
        self._mensaje(canal, False, contacto, hilo, cotizada_en, f"RE: {asunto}" if asunto else None,
                      f"Estimado/a {contacto['nombre'].split()[0]}: el valor es ${precios[0]:,} por persona/noche en pieza "
                      f"compartida y ${precios[1]:,} en individual, más IVA ({SERVICIO_TXT[servicio]}). "
                      f"Total neto: ${total:,}.".replace(",", "."))
        fila["estado"] = "cotizada"

        # Decisión del cliente: entre 0 y 4 días, nunca después de la llegada.
        decide = min(cotizada_en + timedelta(days=float(self.rng.uniform(0, 4))),
                     datetime.combine(llegada, time(12), TZ))
        if decide.date() > self.hoy:
            self.m.agregar("consulta", **fila)
            return
        p = cal.P_ACEPTA_RECURRENTE if recurrente else cal.P_ACEPTA_NUEVA
        p *= next(f for tope, f in cal.FACTOR_TAMANO if personas <= tope)
        if self.rng.random() >= p:
            fila.update(estado="perdida", motivo_perdida=self._elegir(cal.MOTIVOS_PERDIDA))
            self.m.agregar("consulta", **fila)
            return

        # Confirmada: puede que mientras tanto otra reserva haya tomado las piezas.
        asignacion = self._asignar(personas_res, llegada, noches)
        if asignacion is None:
            fila.update(estado="perdida", motivo_perdida="sin_cupo")
            self.m.agregar("consulta", **fila)
            return
        fila["estado"] = "confirmada"
        self.m.agregar("consulta", **fila)
        self._mensaje(canal, True, contacto, hilo, decide, f"RE: {asunto}" if asunto else None,
                      "Confirmamos la reserva. Favor enviar factura a este correo." if canal == "correo"
                      else "Ok, confirmamos. Llegamos ese día en la tarde.")
        self._reservar(cid, qid, empresa, contacto, llegada, noches, personas_res, servicio, asignacion, precios,
                       descuento, decide.date())

    def _reservar(self, consulta_id, cotizacion_id, empresa, contacto, llegada, noches, personas, servicio,
                  asignacion, precios, descuento, confirmada_en) -> None:
        rid = self._id("reserva")
        salida = llegada + timedelta(days=noches)
        # Al corte, quien llega hoy todavía no registra su llegada y quien sale hoy todavía no registra su salida.
        estado = "confirmada" if llegada >= self.hoy else ("finalizada" if salida < self.hoy else "en_curso")
        self.m.agregar("reserva", id=rid, consulta_id=consulta_id, cotizacion_id=cotizacion_id,
                       empresa_id=empresa["id"] if empresa else None, contacto_id=contacto["id"], llegada=llegada,
                       salida=salida, personas=personas, servicio=servicio, estado=estado)
        d0 = self._dia(llegada)
        tarifa_dia = 0.0
        for i, n in asignacion:
            tarifa = precios[1] if n == 1 else precios[0]
            self.ocupado[i, d0:d0 + noches] = rid
            self.m.agregar("reserva_pieza", reserva_id=rid, pieza_id=self.piezas[i]["id"], personas=n,
                           noches=rango_pg(llegada, salida), tarifa=tarifa)
            tarifa_dia += n * tarifa
        tarifa_dia *= 1 - descuento / 100
        if empresa:
            empresa["reservo"] = True
        self._facturar(rid, empresa, llegada, salida, tarifa_dia, confirmada_en)

    # ---------- facturación ----------
    def _facturar(self, rid, empresa, llegada, salida, tarifa_dia, confirmada_en) -> None:
        noches = (salida - llegada).days
        if noches <= 14:
            prepago = self.rng.random() < cal.P_PREPAGO
            periodos = [(llegada, salida, max(confirmada_en, llegada - timedelta(days=1)) if prepago else salida, prepago)]
        else:
            periodos, ini = [], llegada
            while ini < salida:
                fin = min(ini + timedelta(days=cal.DIAS_PERIODO_LARGO), salida)
                periodos.append((ini, fin, fin, False))
                ini = fin
        for ini, fin, emision, prepago in periodos:
            if emision > self.hoy:
                continue
            neto = int(round(tarifa_dia * (fin - ini).days))
            if prepago:
                pagado = emision
            elif self.rng.random() < cal.P_NO_PAGA_A_TIEMPO:
                pagado = emision + timedelta(days=int(self.rng.integers(60, 120)))
            else:
                pagado = emision + timedelta(days=int(self.rng.geometric(1 / cal.DIAS_PAGO_MEDIA)) - 1)
            self.facturas.append(dict(emitida_en=emision, empresa_id=empresa["id"] if empresa else None,
                                      reserva_id=rid, periodo=rango_pg(ini, fin), neto=neto, pagado_en=pagado))

    def _cerrar_facturas(self) -> None:
        """Numera las facturas por fecha de emisión y registra los pagos ocurridos hasta hoy."""
        self.facturas.sort(key=lambda f: (f["emitida_en"], f["reserva_id"], f["periodo"]))
        for k, f in enumerate(self.facturas):
            numero = cal.PRIMER_FOLIO + k
            iva = (f["neto"] * 19 + 50) // 100   # 19% redondeado hacia arriba en .5, igual que round() de PostgreSQL
            pagada = f["pagado_en"] <= self.hoy
            self.m.agregar("factura", numero=numero, emitida_en=f["emitida_en"], empresa_id=f["empresa_id"],
                           reserva_id=f["reserva_id"], periodo=f["periodo"], neto=f["neto"], iva=iva,
                           total=f["neto"] + iva, estado="pagada" if pagada else "emitida")
            if pagada:
                self.m.agregar("pago", id=self._id("pago"), factura=numero, pagado_en=f["pagado_en"],
                               monto=f["neto"] + iva, medio=str(self._elegir({"transferencia": 0.92, "cheque": 0.05, "efectivo": 0.03})))

    # ---------- bucle principal ----------
    def correr(self) -> Mundo:
        tasa_dia = cal.CONSULTAS_POR_ANIO / 365 / np.mean(cal.FACTOR_DIA_SEMANA)
        d = self.desde
        while d <= self.hoy:
            lam = tasa_dia * cal.FACTOR_MES[d.month - 1] * cal.FACTOR_DIA_SEMANA[d.weekday()]
            for _ in range(int(self.rng.poisson(lam))):
                self._consulta(d)
            d += timedelta(days=1)
        self._cerrar_facturas()
        return self.m


def generar(semilla: int = 42, desde: date = cal.INICIO, hoy: date = cal.HOY) -> Mundo:
    return Simulador(semilla, desde, hoy).correr()
