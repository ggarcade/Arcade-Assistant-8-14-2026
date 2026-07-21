create or replace function public.factory_issue_cabinet_credential(
    p_cabinet_id uuid,
    p_name text,
    p_serial text,
    p_version text,
    p_token_hash text,
    p_scopes text[]
)
returns table(cabinet_id uuid, credential_id uuid, scopes text[])
language plpgsql
security invoker
set search_path = ''
as $$
declare
    issued_credential_id uuid;
    allowed_scopes constant text[] := array['ai', 'heartbeat', 'telemetry', 'scores']::text[];
begin
    if p_token_hash is null or p_token_hash !~ '^[0-9a-f]{64}$' then
        raise exception 'token hash must be 64 lowercase hexadecimal characters';
    end if;
    if coalesce(array_length(p_scopes, 1), 0) <> 4
       or not (p_scopes @> allowed_scopes and p_scopes <@ allowed_scopes) then
        raise exception 'factory cabinet credentials require exactly ai, heartbeat, telemetry, and scores scopes';
    end if;
    if length(trim(coalesce(p_name, ''))) not between 1 and 120 then
        raise exception 'cabinet name is required and must be at most 120 characters';
    end if;
    if length(trim(coalesce(p_serial, ''))) not between 1 and 120 then
        raise exception 'cabinet serial is required and must be at most 120 characters';
    end if;

    insert into public.cabinet (
        id,
        cabinet_id,
        name,
        serial,
        status,
        version_arcade_assistant,
        last_seen,
        last_seen_at
    ) values (
        p_cabinet_id,
        p_cabinet_id::text,
        trim(p_name),
        trim(p_serial),
        'provisioned',
        nullif(trim(coalesce(p_version, '')), ''),
        now(),
        now()
    )
    on conflict (id) do update set
        cabinet_id = excluded.cabinet_id,
        name = excluded.name,
        serial = excluded.serial,
        status = excluded.status,
        version_arcade_assistant = excluded.version_arcade_assistant,
        last_seen = excluded.last_seen,
        last_seen_at = excluded.last_seen_at;

    update public.cabinet_credentials as credentials
       set revoked_at = now(), updated_at = now()
     where credentials.cabinet_id = p_cabinet_id
       and credentials.revoked_at is null;

    insert into public.cabinet_credentials (cabinet_id, token_hash, scopes, label)
    values (p_cabinet_id, p_token_hash, allowed_scopes, 'factory-bench')
    returning id into issued_credential_id;

    return query select p_cabinet_id, issued_credential_id, allowed_scopes;
end;
$$;

revoke all on function public.factory_issue_cabinet_credential(uuid, text, text, text, text, text[])
    from public, anon, authenticated;
grant execute on function public.factory_issue_cabinet_credential(uuid, text, text, text, text, text[])
    to service_role;

comment on function public.factory_issue_cabinet_credential(uuid, text, text, text, text, text[])
    is 'Factory-station-only atomic cabinet upsert and scoped credential rotation; accepts a hash and never returns plaintext.';
