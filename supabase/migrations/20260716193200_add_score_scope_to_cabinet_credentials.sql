alter table public.cabinet_credentials
    alter column scopes set default array['ai', 'heartbeat', 'telemetry', 'scores']::text[];

update public.cabinet_credentials
set scopes = array_append(scopes, 'scores'),
    updated_at = now()
where not ('scores' = any(scopes));
