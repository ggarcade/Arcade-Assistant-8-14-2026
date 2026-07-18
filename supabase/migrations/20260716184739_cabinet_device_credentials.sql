create table if not exists public.cabinet_credentials (
    id uuid primary key default gen_random_uuid(),
    cabinet_id uuid not null references public.cabinet(id) on delete cascade,
    token_hash text not null unique check (token_hash ~ '^[0-9a-f]{64}$'),
    scopes text[] not null default array['ai', 'heartbeat', 'telemetry']::text[],
    label text not null default 'cabinet',
    expires_at timestamptz,
    revoked_at timestamptz,
    last_used_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists cabinet_credentials_cabinet_id_idx
    on public.cabinet_credentials(cabinet_id);

alter table public.cabinet_credentials enable row level security;
revoke all on table public.cabinet_credentials from anon, authenticated;
grant select, insert, update, delete on table public.cabinet_credentials to service_role;

comment on table public.cabinet_credentials is
    'Hashed, revocable credentials for Arcade Assistant cabinet Edge Function calls.';

create table if not exists public.cabinet_enrollment_tokens (
    id uuid primary key default gen_random_uuid(),
    token_hash text not null unique check (token_hash ~ '^[0-9a-f]{64}$'),
    label text not null default 'cabinet enrollment',
    expires_at timestamptz not null,
    used_at timestamptz,
    created_at timestamptz not null default now()
);

alter table public.cabinet_enrollment_tokens enable row level security;
revoke all on table public.cabinet_enrollment_tokens from anon, authenticated;
grant select, insert, update, delete on table public.cabinet_enrollment_tokens to service_role;

comment on table public.cabinet_enrollment_tokens is
    'One-time enrollment token hashes; plaintext tokens are never stored.';
