-- 002 · Registro de acciones que cambian datos (desde la app, el bot de WhatsApp o el sistema).
-- Sirve para auditar quién cambió qué, y para que el bot pueda contar lo que hizo.

create type origen_accion as enum ('app', 'bot', 'sistema');

create table registro (
    id          bigint generated always as identity primary key,
    creado_en   timestamptz not null default now(),
    origen      origen_accion not null,
    accion      text not null check (accion in ('llegada', 'salida', 'extension')),
    reserva_id  integer not null references reserva(id),
    detalle     jsonb not null default '{}'
);
create index on registro (reserva_id, creado_en);
