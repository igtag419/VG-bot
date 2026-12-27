-- VANGUARDIA BOT · Eventos y cronograma
-- Ejecutar UNA SOLA VEZ en Supabase SQL Editor, después del SQL inicial.

alter table public.guild_settings
    add column if not exists event_schedule_channel_id text,
    add column if not exists event_channel_id text,
    add column if not exists event_role_ids jsonb not null default '[]'::jsonb,
    add column if not exists event_officer_role_ids jsonb not null default '[]'::jsonb;

create table if not exists public.scheduled_events (
    id uuid primary key default gen_random_uuid(),
    guild_id text not null,
    creator_id text not null,
    title text not null,
    description text not null,
    event_at timestamptz not null,
    schedule_channel_id text not null,
    event_channel_id text not null,
    role_ids jsonb not null default '[]'::jsonb,
    schedule_sent boolean not null default false,
    reminder_sent boolean not null default false,
    completed boolean not null default false,
    created_at timestamptz not null default now()
);

create index if not exists scheduled_events_pending_idx
    on public.scheduled_events (completed, event_at);
create index if not exists scheduled_events_guild_event_idx
    on public.scheduled_events (guild_id, event_at desc);

alter table public.scheduled_events enable row level security;
drop policy if exists "No direct client access to scheduled events" on public.scheduled_events;
create policy "No direct client access to scheduled events"
    on public.scheduled_events for all to anon, authenticated
    using (false) with check (false);
grant all on public.scheduled_events to service_role;

comment on table public.scheduled_events is 'Eventos programados: publicación inicial y recordatorio automático cuatro horas antes.';
