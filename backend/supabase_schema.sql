-- ============================================================================
-- SENTINEL — Supabase Schema v2.1
-- Run this in your Supabase SQL Editor (Dashboard → SQL Editor → New Query)
-- ============================================================================

-- Enable required extensions
create extension if not exists vector;
create extension if not exists "pgcrypto";

-- ─── 1. Responders Table ────────────────────────────────────────────────────

create table if not exists public.responders (
    id           text primary key,
    name         text not null,
    type         text not null check(type in ('ambulance', 'fire', 'police')),
    lat          double precision not null,
    lng          double precision not null,
    available    boolean not null default true,
    last_updated timestamp with time zone default timezone('utc'::text, now()) not null
);

-- ─── 2. Incidents Table ─────────────────────────────────────────────────────

create table if not exists public.incidents (
    id                text primary key,
    lat               double precision not null,
    lng               double precision not null,
    severity          integer not null check(severity between 1 and 5),
    description       text not null,
    location_name     text not null,
    status            text not null default 'ACTIVE',
    created_at        timestamp with time zone default timezone('utc'::text, now()) not null,
    dispatch_json     jsonb,
    qml_json          jsonb,
    crypto_json       jsonb,
    -- Agent Memory: Vector embedding for semantic similarity search
    context_embedding vector(1536)
);

-- ─── 3. Unified Audit Log Table ─────────────────────────────────────────────
-- All agent decisions, PQC signatures, and orchestration events in one place.

create table if not exists public.audit_log (
    id          text primary key default gen_random_uuid()::text,
    timestamp   timestamp with time zone default timezone('utc'::text, now()) not null,
    event_type  text not null,
    agent_name  text not null,
    decision    text not null,
    reasoning   text,
    signature   text,
    public_key  text,
    digest      text,
    incident_id text references public.incidents(id) on delete cascade
);

-- ─── 4. Seed Initial Responder Fleet ────────────────────────────────────────

insert into public.responders (id, name, type, lat, lng, available)
values
  ('amb-1', 'Ambulance Alpha',   'ambulance', 12.9279, 77.6271, true),
  ('amb-2', 'Ambulance Bravo',   'ambulance', 12.9698, 77.7499, true),
  ('amb-3', 'Ambulance Charlie', 'ambulance', 12.8399, 77.6770, true),
  ('fire-1','Fire Unit Delta',   'fire',      13.0352, 77.5970, true),
  ('fire-2','Fire Unit Echo',    'fire',      12.9591, 77.6974, true),
  ('pol-1', 'Police Foxtrot',    'police',    12.9716, 77.5946, true),
  ('pol-2', 'Police Golf',       'police',    12.9279, 77.6271, true),
  ('pol-3', 'Police Hotel',      'police',    12.9698, 77.7499, false)
on conflict (id) do nothing;

-- ─── 5. Semantic Similarity Search Function ─────────────────────────────────

create or replace function match_incidents(
  query_embedding vector(1536),
  match_threshold float,
  match_count int
)
returns table (
  id            text,
  description   text,
  severity      integer,
  dispatch_json jsonb,
  similarity    float
)
language sql stable
as $$
  select
    i.id,
    i.description,
    i.severity,
    i.dispatch_json,
    1 - (i.context_embedding <=> query_embedding) as similarity
  from incidents i
  where i.context_embedding is not null
    and 1 - (i.context_embedding <=> query_embedding) > match_threshold
  order by similarity desc
  limit match_count;
$$;

-- ─── 6. Indexes for Performance ─────────────────────────────────────────────

create index if not exists idx_incidents_status     on public.incidents (status);
create index if not exists idx_incidents_created_at on public.incidents (created_at desc);
create index if not exists idx_audit_log_incident   on public.audit_log (incident_id);
create index if not exists idx_audit_log_timestamp  on public.audit_log (timestamp desc);
create index if not exists idx_responders_available  on public.responders (available) where available = true;

-- ─── 7. Row-Level Security (RLS) ────────────────────────────────────────────
-- Backend uses service_role key, so these policies allow full access for
-- the service role while restricting the anon key to read-only.

-- Responders: anon can read, service_role can do everything
alter table public.responders enable row level security;

create policy "Allow public read on responders"
  on public.responders for select
  to anon, authenticated
  using (true);

create policy "Allow service role full access on responders"
  on public.responders for all
  to service_role
  using (true)
  with check (true);

-- Incidents: anon can read, service_role can do everything
alter table public.incidents enable row level security;

create policy "Allow public read on incidents"
  on public.incidents for select
  to anon, authenticated
  using (true);

create policy "Allow service role full access on incidents"
  on public.incidents for all
  to service_role
  using (true)
  with check (true);

-- Audit Log: anon can read (transparency), service_role can do everything
alter table public.audit_log enable row level security;

create policy "Allow public read on audit_log"
  on public.audit_log for select
  to anon, authenticated
  using (true);

create policy "Allow service role full access on audit_log"
  on public.audit_log for all
  to service_role
  using (true)
  with check (true);
