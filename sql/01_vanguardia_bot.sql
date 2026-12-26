-- VANGUARDIA BOT · Supabase schema
-- Ejecutar una sola vez en Supabase > SQL Editor.
-- No introducir nunca la service_role key en el navegador ni en el repositorio.

create extension if not exists pgcrypto;

create table if not exists public.guild_settings (
    guild_id text primary key,
    stats_channel_id text,
    announcement_channel_id text,
    welcome_enabled boolean not null default true,
    welcome_channel_id text,
    welcome_message text not null default
      'Bienvenido a la vanguardia, por favor, para ser incorporado correctamente, vaya al canal de tickets/soporte y solicite la formación básica, atentamente Comando Viper, gracias.',
    support_channel_id text,
    announcement_role_ids jsonb not null default '[]'::jsonb,
    admin_role_ids jsonb not null default '[]'::jsonb,
    brand_color bigint not null default 13019210,
    timezone text not null default 'Europe/Madrid',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.member_events (
    id uuid primary key default gen_random_uuid(),
    guild_id text not null,
    user_id text not null,
    event_type text not null check (event_type in ('join', 'leave')),
    created_at timestamptz not null default now()
);

create index if not exists member_events_guild_created_idx
    on public.member_events (guild_id, created_at desc);

create index if not exists member_events_guild_type_created_idx
    on public.member_events (guild_id, event_type, created_at desc);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists guild_settings_updated_at on public.guild_settings;
create trigger guild_settings_updated_at
before update on public.guild_settings
for each row execute function public.set_updated_at();

alter table public.guild_settings enable row level security;
alter table public.member_events enable row level security;

-- El bot usa exclusivamente la clave service_role desde Railway.
-- Se deniega acceso directo a anon/authenticated. service_role omite RLS.
drop policy if exists "No direct client access to guild settings" on public.guild_settings;
create policy "No direct client access to guild settings"
on public.guild_settings for all to anon, authenticated
using (false) with check (false);

drop policy if exists "No direct client access to member events" on public.member_events;
create policy "No direct client access to member events"
on public.member_events for all to anon, authenticated
using (false) with check (false);

grant all on public.guild_settings to service_role;
grant all on public.member_events to service_role;

comment on table public.guild_settings is 'Configuración por servidor de Discord para Vanguardia Bot.';
comment on table public.member_events is 'Registro histórico de entradas y salidas detectadas por Vanguardia Bot.';
