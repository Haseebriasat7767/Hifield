"""Supabase-backed platform usage metering and API worker jobs."""
from __future__ import annotations

import json
import secrets
import uuid
from typing import Any

from .config import settings


class SupabasePlatformStoreError(RuntimeError):
    """Durable platform data store is unavailable or returned invalid data."""


def configured() -> bool:
    return bool(settings.supabase_url and settings.supabase_service_role_key)


def _client(client=None):
    if client is None:
        from .supabase_storage import get_supabase_client
        client = get_supabase_client()
    if client is None:
        raise SupabasePlatformStoreError("Supabase platform data store is not configured.")
    return client


def _rows(response) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if data is None:
        return []
    if isinstance(data, dict):
        return [data]
    if not isinstance(data, list):
        raise SupabasePlatformStoreError("Supabase returned an unexpected platform data payload.")
    return data


def _one(response):
    rows = _rows(response)
    return rows[0] if rows else None


def record_usage(record: dict, *, client=None):
    return _one(_client(client).table("hifield_platform_usage").insert(record).select("*").execute())


def usage_summary(user_id: str, *, client=None):
    response = _client(client).rpc("hifield_usage_summary", {"p_user_id": user_id}).execute()
    data = getattr(response, "data", None)
    if isinstance(data, list) and data:
        data = data[0]
    if not isinstance(data, dict):
        raise SupabasePlatformStoreError("Supabase returned an invalid usage summary.")
    return {"totals": data.get("totals") or {"cost": 0, "credits": 0, "events": 0},
            "by_model": data.get("by_model") or [], "currency": "USD",
            "note": "Costs are estimates unless provider-reported cost is supplied; credits are internal metering units, not provider credits."}


def enqueue_job(job_id: str, user_id: str, kind: str, payload: dict, now: float, *, client=None):
    row = _one(_client(client).table("hifield_platform_jobs").insert({
        "id": job_id, "user_id": user_id, "kind": kind, "payload": payload,
        "status": "queued", "attempts": 0, "created_at": now, "updated_at": now,
    }).select("id,status").execute())
    if not row:
        raise SupabasePlatformStoreError("Job insert did not return a record.")
    return row


def get_job(job_id: str, user_id: str, *, client=None):
    return _one(_client(client).table("hifield_platform_jobs").select(
        "id,user_id,kind,payload,status,attempts,created_at,updated_at,lease_until,result,error"
    ).eq("id", job_id).eq("user_id", user_id).limit(1).execute())


def queue_summary(user_id: str, *, client=None):
    rows = _rows(_client(client).table("hifield_platform_jobs").select("kind,status")
                 .eq("user_id", user_id).execute())
    counts: dict[tuple[str, str], int] = {}
    for row in rows:
        key = (row["kind"], row["status"])
        counts[key] = counts.get(key, 0) + 1
    return [{"kind": kind, "status": status, "count": count}
            for (kind, status), count in sorted(counts.items())]

def list_jobs(user_id: str, kind: str, *, client=None):
    return _rows(_client(client).table("hifield_platform_jobs").select(
        "id,user_id,kind,payload,status,attempts,created_at,updated_at,lease_until,result,error"
    ).eq("user_id", user_id).eq("kind", kind).order("created_at").execute())


def update_job_result(job_id: str, user_id: str, result: dict, now: float, *, client=None) -> bool:
    response = _client(client).table("hifield_platform_jobs").update({
        "result": result, "updated_at": now,
    }).eq("id", job_id).eq("user_id", user_id).eq("kind", "orchestrator_shot").select("id").execute()
    return bool(_rows(response))


def claim_orchestrator_job(now: float, lease_seconds: int = 900, *, client=None):
    token = secrets.token_urlsafe(32)
    response = _client(client).rpc("hifield_claim_orchestrator_job", {
        "p_lease_token": token, "p_now": now, "p_lease_seconds": lease_seconds,
    }).execute()
    row = _one(response)
    if not row:
        return None
    return {"id": row["id"], "user_id": row["user_id"], "kind": row["kind"],
            "payload": row["payload"], "attempts": row["attempts"],
            "lease_until": row["lease_until"], "lease_token": row["lease_token"]}


def checkpoint_orchestrator_job(job_id: str, lease_token: str, now: float,
                                payload: dict, lease_seconds: int = 900, *, client=None) -> bool:
    response = _client(client).rpc("hifield_checkpoint_orchestrator_job", {
        "p_job_id": job_id, "p_lease_token": lease_token, "p_now": now,
        "p_payload": payload, "p_lease_seconds": lease_seconds,
    }).execute()
    data = getattr(response, "data", None)
    return data is True or data == [True]


def complete_orchestrator_job(job_id: str, lease_token: str, now: float,
                              result: dict, *, client=None) -> bool:
    response = _client(client).rpc("hifield_complete_orchestrator_job", {
        "p_job_id": job_id, "p_lease_token": lease_token, "p_now": now,
        "p_result": result,
    }).execute()
    data = getattr(response, "data", None)
    return data is True or data == [True]


def fail_orchestrator_job(job_id: str, lease_token: str, now: float,
                          error: str, retry: bool, max_attempts: int = 3, *, client=None):
    response = _client(client).rpc("hifield_fail_orchestrator_job", {
        "p_job_id": job_id, "p_lease_token": lease_token, "p_now": now,
        "p_error": error[:2000], "p_retry": bool(retry),
        "p_max_attempts": int(max_attempts),
    }).execute()
    data = getattr(response, "data", None)
    if isinstance(data, list):
        data = data[0] if data else None
    return data if data in {"queued", "failed"} else None


def claim_job(now: float, lease_seconds: int = 300, *, client=None):
    token = secrets.token_urlsafe(32)
    response = _client(client).rpc("hifield_claim_platform_job", {
        "p_lease_token": token, "p_now": now, "p_lease_seconds": lease_seconds,
    }).execute()
    row = _one(response)
    if not row:
        return None
    return {"id": row["id"], "user_id": row["user_id"], "kind": row["kind"],
            "payload": row["payload"], "lease_until": row["lease_until"],
            "lease_token": row["lease_token"]}


def complete_job(job_id: str, lease_token: str, now: float, result: dict, *, client=None) -> bool:
    response = _client(client).rpc("hifield_complete_platform_job", {
        "p_job_id": job_id, "p_lease_token": lease_token, "p_now": now,
        "p_result": result,
    }).execute()
    data = getattr(response, "data", None)
    return data is True or data == [True]


def fail_job(job_id: str, lease_token: str, now: float, error: str, retry: bool, *, client=None):
    response = _client(client).rpc("hifield_fail_platform_job", {
        "p_job_id": job_id, "p_lease_token": lease_token, "p_now": now,
        "p_error": error[:2000], "p_retry": bool(retry),
    }).execute()
    data = getattr(response, "data", None)
    if isinstance(data, list):
        data = data[0] if data else None
    return data if data in {"queued", "failed"} else None


def upsert_provider_task(record: dict, *, client=None):
    """Persist provider lifecycle metadata using the server-only service role."""
    row = _one(_client(client).table("hifield_provider_tasks").upsert(
        record, on_conflict="id"
    ).select("*").execute())
    if not row:
        raise SupabasePlatformStoreError("Provider task persistence returned no record.")
    return row


def get_provider_task(task_id: str, user_id: str, *, client=None):
    return _one(_client(client).table("hifield_provider_tasks").select("*")
                .eq("id", task_id).eq("user_id", user_id).limit(1).execute())


def replace_plan_artifacts(user_id: str, plan_id: str, artifact_type: str,
                           artifacts: list[dict], now: float, *, client=None):
    """Atomically replace one account's canonical artifact set for a plan."""
    response = _client(client).rpc("hifield_replace_plan_artifacts", {
        "p_user_id": user_id, "p_plan_id": plan_id,
        "p_artifact_type": artifact_type, "p_artifacts": artifacts,
        "p_now": now,
    }).execute()
    data = getattr(response, "data", None)
    if isinstance(data, list):
        data = data[0] if data else None
    if isinstance(data, dict):
        data = data.get("hifield_replace_plan_artifacts")
    if not isinstance(data, int) or data != len(artifacts):
        raise SupabasePlatformStoreError("Atomic production artifact replacement returned an unexpected count.")
    return data


def list_plan_artifacts(user_id: str, plan_id: str, artifact_type: str, *, client=None):
    rows = _rows(_client(client).table("hifield_plan_artifacts").select("payload")
                 .eq("user_id", user_id).eq("plan_id", plan_id)
                 .eq("artifact_type", artifact_type).order("created_at").execute())
    return [row.get("payload") or {} for row in rows]


def delete_plan_artifacts(user_id: str, plan_id: str, artifact_type: str, *, client=None):
    _client(client).table("hifield_plan_artifacts").delete().eq(
        "user_id", user_id).eq("plan_id", plan_id).eq("artifact_type", artifact_type).execute()

def list_plan_artifact_rows(user_id: str, plan_id: str, artifact_type: str, *, client=None):
    """Return owner-scoped artifact envelopes for workflows with versioned records."""
    return _rows(_client(client).table("hifield_plan_artifacts")
                 .select("id,payload,status,created_at,updated_at")
                 .eq("user_id", user_id).eq("plan_id", plan_id)
                 .eq("artifact_type", artifact_type).order("created_at").execute())


def get_plan_artifact(user_id: str, plan_id: str, artifact_type: str,
                      artifact_id: str, *, client=None):
    return _one(_client(client).table("hifield_plan_artifacts")
                .select("id,payload,status,created_at,updated_at")
                .eq("user_id", user_id).eq("plan_id", plan_id)
                .eq("artifact_type", artifact_type).eq("id", artifact_id)
                .limit(1).execute())


def delete_plan_artifact(user_id: str, plan_id: str, artifact_type: str,
                         artifact_id: str, *, client=None):
    response = _client(client).table("hifield_plan_artifacts").delete().eq(
        "user_id", user_id).eq("plan_id", plan_id).eq(
        "artifact_type", artifact_type).eq("id", artifact_id).select("id").execute()
    return bool(_rows(response))

def save_plan_artifact(user_id: str, plan_id: str, artifact_type: str, artifact_id: str,
                       payload: dict, status: str, now: float, *, client=None):
    row = _one(_client(client).table("hifield_plan_artifacts").insert({
        "id": artifact_id, "user_id": user_id, "plan_id": plan_id,
        "artifact_type": artifact_type, "payload": payload, "status": status,
        "created_at": now, "updated_at": now,
    }).select("*").execute())
    if not row:
        raise SupabasePlatformStoreError("Production artifact insert did not return a record.")
    return row


def latest_plan_artifact(user_id: str, plan_id: str, artifact_type: str, *, client=None):
    return _one(_client(client).table("hifield_plan_artifacts")
                .select("id,payload,status,created_at,updated_at")
                .eq("user_id", user_id).eq("plan_id", plan_id)
                .eq("artifact_type", artifact_type)
                .order("created_at", desc=True).limit(1).execute())


def update_plan_artifact(user_id: str, plan_id: str, artifact_type: str, artifact_id: str,
                         payload: dict, status: str, now: float, *, client=None):
    response = _client(client).table("hifield_plan_artifacts").update({
        "payload": payload, "status": status, "updated_at": now,
    }).eq("id", artifact_id).eq("user_id", user_id).eq("plan_id", plan_id).eq(
        "artifact_type", artifact_type).select("id").execute()
    return bool(_rows(response))


def approve_dialogue_candidate(user_id: str, plan_id: str, candidate_id: str,
                               candidate_payload: dict, old_id: str | None,
                               old_payload: dict | None, now: float, *, client=None) -> bool:
    response = _client(client).rpc("hifield_approve_dialogue_candidate", {
        "p_user_id": user_id, "p_plan_id": plan_id,
        "p_candidate_id": candidate_id, "p_candidate_payload": candidate_payload,
        "p_old_id": old_id, "p_old_payload": old_payload, "p_now": now,
    }).execute()
    data = getattr(response, "data", None)
    return data is True or data == [True]
