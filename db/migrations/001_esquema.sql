-- 001 · Esquema base: propiedades, piezas, clientes, consultas, cotizaciones, reservas, facturas y pagos.
-- Las reglas del negocio que no pueden romperse viven aquí como restricciones (no solo en Python).

create extension if not exists btree_gist;

-- ---------- Infraestructura ----------
create table propiedad (
    id          smallint primary key,
    nombre      text not null unique,
    direccion   text not null
);

create table pieza (
    id            smallint primary key,
    propiedad_id  smallint not null references propiedad(id),
    codigo        text not null unique,            -- p. ej. 'N3', 'P5'
    camas         smallint not null check (camas between 1 and 4),
    bano_privado  boolean not null default false
);

-- ---------- Clientes ----------
create table empresa (
    id            integer primary key,
    razon_social  text not null,
    rut           text not null unique check (rut ~ '^[0-9]{7,8}-[0-9K]$'),
    rubro         text not null,
    comuna        text not null
);

create table contacto (
    id          integer primary key,
    empresa_id  integer references empresa(id),     -- null = particular
    nombre      text not null,
    email       text,
    telefono    text,
    check (email is not null or telefono is not null)
);

-- ---------- Canales ----------
create type canal as enum ('correo', 'whatsapp', 'telefono');
create type servicio as enum ('solo_alojamiento', 'alojamiento_desayuno', 'media_pension');

create table mensaje (
    id           bigint primary key,
    canal        canal not null,
    entrante     boolean not null,                  -- true: del cliente; false: del negocio
    contacto_id  integer not null references contacto(id),
    hilo         text not null,                     -- agrupa una conversación
    enviado_en   timestamptz not null,
    asunto       text,
    cuerpo       text not null
);
create index on mensaje (hilo, enviado_en);

-- ---------- Embudo comercial ----------
create type estado_consulta as enum ('nueva', 'cotizada', 'confirmada', 'perdida');
create type motivo_perdida as enum ('sin_cupo', 'precio', 'sin_respuesta', 'otro');

create table consulta (
    id                  integer primary key,
    contacto_id         integer not null references contacto(id),
    empresa_id          integer references empresa(id),
    canal               canal not null,
    recibida_en         timestamptz not null,
    personas            smallint not null check (personas between 1 and 60),
    llegada             date not null,
    noches              smallint not null check (noches between 1 and 366),
    servicio            servicio not null,
    estado              estado_consulta not null,
    motivo_perdida      motivo_perdida,
    check ((estado = 'perdida') = (motivo_perdida is not null)),
    check (llegada >= (recibida_en at time zone 'America/Santiago')::date)
);

create table cotizacion (
    id                     integer primary key,
    consulta_id            integer not null references consulta(id),
    enviada_en             timestamptz not null,
    servicio               servicio not null,
    precio_compartida      integer not null check (precio_compartida > 0),   -- CLP neto por persona/noche
    precio_individual      integer not null check (precio_individual >= precio_compartida),
    descuento_pct          smallint not null default 0 check (descuento_pct between 0 and 40),
    total_neto             bigint not null check (total_neto > 0)
);

-- ---------- Reservas y ocupación ----------
create type estado_reserva as enum ('confirmada', 'en_curso', 'finalizada', 'cancelada');

create table reserva (
    id            integer primary key,
    consulta_id   integer unique references consulta(id),
    cotizacion_id integer references cotizacion(id),
    empresa_id    integer references empresa(id),
    contacto_id   integer not null references contacto(id),
    llegada       date not null,
    salida        date not null check (salida > llegada),
    personas      smallint not null check (personas > 0),
    servicio      servicio not null,
    estado        estado_reserva not null
);

-- Qué pieza ocupa cada reserva y en qué noches. Una pieza no puede estar en dos reservas la misma noche.
create table reserva_pieza (
    reserva_id  integer not null references reserva(id),
    pieza_id    smallint not null references pieza(id),
    personas    smallint not null check (personas > 0),
    noches      daterange not null check (not isempty(noches)),
    tarifa      integer not null check (tarifa > 0),          -- CLP neto por persona/noche
    primary key (reserva_id, pieza_id),
    exclude using gist (pieza_id with =, noches with &&)
);

-- Una fila por pieza y noche ocupada. Se suman días enteros a la fecha (no intervalos sobre timestamps):
-- con intervalos, los días de cambio de horario de Chile hacen que se pierdan o repitan noches.
create view ocupacion_noche as
select rp.pieza_id,
       lower(rp.noches) + g  as noche,
       rp.reserva_id,
       rp.personas,
       rp.tarifa
from reserva_pieza rp
cross join lateral generate_series(0, upper(rp.noches) - lower(rp.noches) - 1) g;

-- ---------- Facturación ----------
create type estado_factura as enum ('emitida', 'pagada', 'anulada');

create table factura (
    numero      integer primary key,                  -- folio correlativo (DTE tipo 33)
    emitida_en  date not null,
    empresa_id  integer references empresa(id),
    reserva_id  integer references reserva(id),
    periodo     daterange,                            -- noches que cubre
    neto        bigint not null check (neto > 0),
    iva         bigint not null,
    total       bigint not null,
    estado      estado_factura not null,
    check (iva = round(neto * 0.19)),
    check (total = neto + iva)
);

create table pago (
    id          integer primary key,
    factura     integer not null references factura(numero),
    pagado_en   date not null,
    monto       bigint not null check (monto > 0),
    medio       text not null check (medio in ('transferencia', 'cheque', 'efectivo'))
);

-- Una factura pagada debe tener pagos que sumen su total (se verifica al final de la carga).
create view factura_saldo as
select f.numero, f.total, coalesce(sum(p.monto), 0) as pagado, f.total - coalesce(sum(p.monto), 0) as saldo, f.estado
from factura f left join pago p on p.factura = f.numero
group by f.numero;
