"""Durable Supabase/Postgres store for Hifield's first-party account sessions.

Only the backend service-role client may use this adapter. No auth tables or
functions are exposed to browser roles; tenant filters are always explicit.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from .config import settings


class SupabaseAuthStoreError(RuntimeError):
    """The durable authentication store is unavailable or returned invalid data."""


def configured() -> bool:
    return bool(settings.supabase_url and settings.supabase_service_role_key)


def _client(client=None):
    resolved = client
    if resolved is None:
        from .supabase_storage import get_supabase_client
        resolved = get_supabase_client()
    if resolved is None:
        raise SupabaseAuthStoreError("Supabase account storage is not configured.")
    return resolved


def _rows(response) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if data is None:
        return []
    if isinstance(data, dict):
        return [data]
    if not isinstance(data, list):
        raise SupabaseAuthStoreError("Supabase returned an unexpected account record.")
    return data


def _one(response):
    rows = _rows(response)
    return rows[0] if rows else None


def create_user(user_id: str, email: str, password_hash: str, created_at: float, role: str = "user", *, client=None):
    record = {"id": user_id, "email": email, "password_hash": password_hash,
              "created_at": created_at, "role": role}
    return _one(_client(client).table("hifield_users").insert(record).select("id,email,role,created_at").execute())


def get_user_by_email(email: str, *, client=None):
    return _one(_client(client).table("hifield_users").select("*").eq("email", email).limit(1).execute())


def get_user_by_id(user_id: str, *, client=None):
    return _one(_client(client).table("hifield_users").select("id,email,role,created_at")
                .eq("id", user_id).limit(1).execute())


def create_session(session_id: str, user_id: str, family_id: str, created_at: float, expires_at: float, *, client=None):
    _client(client).table("hifield_auth_sessions").insert({
        "id": session_id, "user_id": user_id, "family_id": family_id,
        "created_at": created_at, "expires_at": expires_at, "revoked_at": None,
    }).execute()


def create_refresh_token(token_id: str, user_id: str, family_id: str, token_hash: str,
                         created_at: float, expires_at: float, *, client=None):
    _client(client).table("hifield_auth_refresh_tokens").insert({
        "id": token_id, "user_id": user_id, "family_id": family_id,
        "token_hash": token_hash, "created_at": created_at, "expires_at": expires_at,
        "used_at": None, "revoked_at": None, "replaced_by_id": None,
    }).execute()


def audit(user_id: str | None, action: str, resource_type: str, resource_id: str | None,
          created_at: float, metadata: dict | None = None, *, client=None):
    _client(client).table("hifield_security_audit_events").insert({
        "id": uuid.uuid4().hex, "actor_user_id": user_id, "action": action,
        "resource_type": resource_type, "resource_id": resource_id,
        "created_at": created_at, "metadata_json": metadata or {},
    }).execute()


def current_user(user_id: str, session_id: str, now: float, *, client=None):
    db = _client(client)
    user = get_user_by_id(user_id, client=db)
    session = _one(db.table("hifield_auth_sessions").select("id,family_id")
                   .eq("id", session_id).eq("user_id", user_id)
                   .is_("revoked_at", "null").gte("expires_at", now).limit(1).execute())
    if not user or not session:
        return None
    revoked = _rows(db.table("hifield_auth_refresh_tokens").select("id")
                    .eq("family_id", session["family_id"]).not_.is_("revoked_at", "null").limit(1).execute())
    if revoked:
        return None
    result = dict(user)
    result["_session_id"] = session_id
    result["_refresh_family_id"] = session["family_id"]
    return result


def rotate_refresh_token(token_hash: str, new_token_hash: str, new_token_id: str, now: float, *, client=None):
    response = _client(client).rpc("hifield_rotate_auth_refresh_token", {
        "p_token_hash": token_hash,
        "p_new_token_hash": new_token_hash,
        "p_new_token_id": new_token_id,
        "p_now": now,
    }).execute()
    row = _one(response)
    return row or {"status": "invalid", "user_id": None, "family_id": None}


def revoke_family(user_id: str, family_id: str, now: float, action: str = "session.family_revoked", *, client=None):
    db = _client(client)
    db.table("hifield_auth_refresh_tokens").update({"revoked_at": now}).eq(
        "user_id", user_id).eq("family_id", family_id).is_("revoked_at", "null").execute()
    db.table("hifield_auth_sessions").update({"revoked_at": now}).eq(
        "user_id", user_id).eq("family_id", family_id).is_("revoked_at", "null").execute()
    audit(user_id, action, "auth_refresh_family", family_id, now, client=db)


def revoke_all(user_id: str, now: float, *, client=None):
    db = _client(client)
    db.table("hifield_auth_refresh_tokens").update({"revoked_at": now}).eq(
        "user_id", user_id).is_("revoked_at", "null").execute()
    db.table("hifield_auth_sessions").update({"revoked_at": now}).eq(
        "user_id", user_id).is_("revoked_at", "null").execute()
    audit(user_id, "sessions.revoked_all", "account", user_id, now, client=db)


def list_sessions(user_id: str, now: float, current_session_id: str, *, client=None):
    rows = _rows(_client(client).table("hifield_auth_sessions").select("id,created_at,expires_at")
                 .eq("user_id", user_id).is_("revoked_at", "null")
                 .gte("expires_at", now).order("created_at", desc=True).execute())
    return [{**row, "current": row["id"] == current_session_id} for row in rows]


def revoke_session(user_id: str, session_id: str, now: float, *, client=None):
    db = _client(client)
    row = _one(db.table("hifield_auth_sessions").select("family_id")
               .eq("id", session_id).eq("user_id", user_id)
               .is_("revoked_at", "null").limit(1).execute())
    if not row:
        return False
    revoke_family(user_id, row["family_id"], now, client=db)
    return True


def list_audit_events(user_id: str, limit: int, before: float | None = None, *, client=None):
    query = _client(client).table("hifield_security_audit_events").select(
        "id,action,resource_type,resource_id,created_at,metadata_json"
    ).eq("actor_user_id", user_id)
    if before is not None:
        query = query.lt("created_at", float(before))
    rows = _rows(query.order("created_at", desc=True).order("id", desc=True).limit(limit).execute())
    events = []
    for row in rows:
        metadata = row.get("metadata_json") or {}
        if isinstance(metadata, str):
            try:
                metadata = json.loads(metadata)
            except (TypeError, json.JSONDecodeError):
                metadata = {}
        events.append({"id": row["id"], "action": row["action"],
                       "resource_type": row["resource_type"], "resource_id": row.get("resource_id"),
                       "created_at": row["created_at"], "metadata": metadata})
    return {"events": events, "limit": limit,
            "next_before": events[-1]["created_at"] if len(events) == limit else None}
