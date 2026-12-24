-- Atomically switch a pending dialogue take into the active slot.
create or replace function public.hifield_approve_dialogue_candidate(
  p_user_id text,p_plan_id text,p_candidate_id text,p_candidate_payload jsonb,
  p_old_id text,p_old_payload jsonb,p_now double precision
) returns boolean
language plpgsql security definer set search_path=public as $$
declare changed integer;
begin
 if p_old_id is not null then
   update public.hifield_plan_artifacts
      set payload=p_old_payload,status='backup',updated_at=p_now
    where user_id=p_user_id and plan_id=p_plan_id and artifact_type='audio_asset'
      and id=p_old_id and payload->>'kind'='dialogue';
   get diagnostics changed=row_count;
   if changed <> 1 then raise exception 'original dialogue take is no longer active'; end if;
 end if;
 update public.hifield_plan_artifacts
    set payload=p_candidate_payload,status='active',updated_at=p_now
  where user_id=p_user_id and plan_id=p_plan_id and artifact_type='audio_asset'
    and id=p_candidate_id and payload->>'kind'='dialogue_candidate';
 get diagnostics changed=row_count;
 if changed <> 1 then raise exception 'pending dialogue candidate changed'; end if;
 return true;
end; $$;
revoke all on function public.hifield_approve_dialogue_candidate(text,text,text,jsonb,text,jsonb,double precision) from public,anon,authenticated;
grant execute on function public.hifield_approve_dialogue_candidate(text,text,text,jsonb,text,jsonb,double precision) to service_role;