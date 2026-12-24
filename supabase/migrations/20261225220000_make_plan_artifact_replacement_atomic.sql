-- Replace a canonical artifact set atomically; never expose a delete/insert gap.
create or replace function public.hifield_replace_plan_artifacts(
    p_user_id text,
    p_plan_id text,
    p_artifact_type text,
    p_artifacts jsonb,
    p_now double precision
) returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
    inserted_count integer := 0;
begin
    if p_user_id is null or p_plan_id is null or p_artifact_type is null
       or jsonb_typeof(coalesce(p_artifacts, '[]'::jsonb)) <> 'array' then
        raise exception 'invalid plan artifact replacement arguments';
    end if;

    delete from public.hifield_plan_artifacts
     where user_id = p_user_id
       and plan_id = p_plan_id
       and artifact_type = p_artifact_type;

    insert into public.hifield_plan_artifacts
        (id, user_id, plan_id, artifact_type, payload, status, created_at, updated_at)
    select
        coalesce(nullif(item->>'profile_id', ''), nullif(item->>'id', ''), gen_random_uuid()::text),
        p_user_id,
        p_plan_id,
        p_artifact_type,
        item,
        coalesce(nullif(item->>'status', ''), 'active'),
        p_now,
        p_now
    from jsonb_array_elements(coalesce(p_artifacts, '[]'::jsonb)) as item;

    get diagnostics inserted_count = row_count;
    return inserted_count;
end;
$$;

revoke all on function public.hifield_replace_plan_artifacts(text,text,text,jsonb,double precision) from public, anon, authenticated;
grant execute on function public.hifield_replace_plan_artifacts(text,text,text,jsonb,double precision) to service_role;
