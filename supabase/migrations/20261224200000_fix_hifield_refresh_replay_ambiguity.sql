create or replace function public.hifield_rotate_auth_refresh_token(
  p_token_hash text,
  p_new_token_hash text,
  p_new_token_id text,
  p_now double precision
) returns table(status text, user_id text, family_id text)
language plpgsql
security definer
set search_path = ''
as $$
declare
  token_row public.hifield_auth_refresh_tokens%rowtype;
begin
  select * into token_row
  from public.hifield_auth_refresh_tokens
  where token_hash = p_token_hash
  for update;

  if not found then
    return query select 'invalid'::text, null::text, null::text;
    return;
  end if;

  if token_row.revoked_at is not null
     or token_row.used_at is not null
     or token_row.expires_at < p_now then
    if token_row.used_at is not null then
      update public.hifield_auth_refresh_tokens as refresh_row
        set revoked_at = p_now
        where refresh_row.family_id = token_row.family_id
          and refresh_row.revoked_at is null;
      update public.hifield_auth_sessions as session_row
        set revoked_at = p_now
        where session_row.family_id = token_row.family_id
          and session_row.revoked_at is null;
      insert into public.hifield_security_audit_events
        (id, actor_user_id, action, resource_type, resource_id, created_at, metadata_json)
      values
        (md5(random()::text || clock_timestamp()::text), token_row.user_id,
         'refresh_token.replay_detected', 'auth_refresh_family',
         token_row.family_id, p_now, '{}'::jsonb);
      return query select 'replay'::text, token_row.user_id, token_row.family_id;
      return;
    end if;
    return query select 'invalid'::text, token_row.user_id, token_row.family_id;
    return;
  end if;

  update public.hifield_auth_refresh_tokens
    set used_at = p_now, replaced_by_id = p_new_token_id
    where id = token_row.id;
  insert into public.hifield_auth_refresh_tokens
    (id, user_id, family_id, token_hash, created_at, expires_at)
  values
    (p_new_token_id, token_row.user_id, token_row.family_id,
     p_new_token_hash, p_now, p_now + 30 * 86400);
  insert into public.hifield_security_audit_events
    (id, actor_user_id, action, resource_type, resource_id, created_at, metadata_json)
  values
    (md5(random()::text || clock_timestamp()::text), token_row.user_id,
     'refresh_token.rotated', 'auth_refresh_family',
     token_row.family_id, p_now, '{}'::jsonb);

  return query select 'rotated'::text, token_row.user_id, token_row.family_id;
end;
$$;
revoke all on function public.hifield_rotate_auth_refresh_token(text, text, text, double precision)
  from public, anon, authenticated;
grant execute on function public.hifield_rotate_auth_refresh_token(text, text, text, double precision)
  to service_role;
