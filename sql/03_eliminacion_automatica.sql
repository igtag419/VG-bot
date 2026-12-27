-- VANGUARDIA BOT · Eliminación automática y persistente de mensajes de eventos
-- Ejecutar UNA SOLA VEZ después de 01_vanguardia_bot.sql y 02_eventos.sql.
-- No modifica ni elimina las tablas ni los datos existentes.

create table if not exists public.event_message_deletions (
    message_id text primary key,
    guild_id text not null,
    channel_id text not null,
    delete_at timestamptz not null,
    created_at timestamptz not null default now()
);

create index if not exists event_message_deletions_due_idx
    on public.event_message_deletions (delete_at);

alter table public.event_message_deletions enable row level security;
drop policy if exists "No direct client access to event message deletions" on public.event_message_deletions;
create policy "No direct client access to event message deletions"
    on public.event_message_deletions for all to anon, authenticated
    using (false) with check (false);
grant all on public.event_message_deletions to service_role;

comment on table public.event_message_deletions is 'Cola persistente para borrar mensajes de eventos cuando vence su plazo.';
