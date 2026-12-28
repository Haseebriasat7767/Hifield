"""Owner-scoped Supabase repositories for Hifield project data.

Kept separate from the SQLite application store until route integration and
deployment verification are complete. Never expose a service-role key to clients.
"""
from __future__ import annotations
from typing import Any
from .supabase_storage import get_supabase_client


class SupabaseRepositoryError(RuntimeError):
    """Cloud database unavailable or returned invalid data."""


def _client(client=None):
    resolved = client or get_supabase_client()
    if resolved is None:
        raise SupabaseRepositoryError("Supabase database is not configured.")
    return resolved


def _rows(response) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if data is None:
        return []
    if not isinstance(data, list):
        raise SupabaseRepositoryError("Supabase returned an unexpected row payload.")
    return data


def _one(response):
    rows = _rows(response)
    return rows[0] if rows else None


def _require_owner(owner_id: str) -> str:
    value = str(owner_id or "").strip()
    if not value:
        raise ValueError("An authenticated owner_id is required.")
    return value


def _owned_project(client, project_id: str, owner_id: str):
    row = _one(client.table("projects").select("*").eq("project_id", project_id)
                .eq("owner_id", owner_id).limit(1).execute())
    if row is None:
        raise FileNotFoundError("Project not found.")
    return row


def list_projects(owner_id: str, *, client=None):
    owner = _require_owner(owner_id)
    return _rows(_client(client).table("projects").select("*")
                 .eq("owner_id", owner).order("updated_at", desc=True).execute())


def get_project(project_id: str, owner_id: str, *, client=None):
    owner = _require_owner(owner_id)
    row = _one(_client(client).table("projects").select("*")
               .eq("project_id", project_id).eq("owner_id", owner).limit(1).execute())
    if row is None:
        raise FileNotFoundError("Project not found.")
    return row


def create_project(payload: dict, owner_id: str, *, client=None):
    import time
    import uuid
    owner, now = _require_owner(owner_id), time.time()
    record = {
        "project_id": uuid.uuid4().hex, "owner_id": owner, "title": payload["title"],
        "description": payload.get("description", ""), "genre": payload.get("genre", "Drama"),
        "format": payload.get("format", "Feature film"), "status": "development",
        "data": payload.get("data", {}), "created_at": now, "updated_at": now,
    }
    row = _one(_client(client).table("projects").insert(record).select("*").execute())
    if row is None:
        raise SupabaseRepositoryError("Project insert did not return a record.")
    return row


def update_project(project_id: str, owner_id: str, payload: dict, *, client=None):
    import time
    owner = _require_owner(owner_id)
    allowed = {"title", "description", "genre", "format", "status", "data"}
    fields = {k: v for k, v in payload.items() if k in allowed and v is not None}
    if not fields:
        return get_project(project_id, owner, client=client)
    fields["updated_at"] = time.time()
    row = _one(_client(client).table("projects").update(fields)
               .eq("project_id", project_id).eq("owner_id", owner).select("*").execute())
    if row is None:
        raise FileNotFoundError("Project not found.")
    return row


def delete_project(project_id: str, owner_id: str, *, client=None):
    owner = _require_owner(owner_id)
    rows = _rows(_client(client).table("projects").delete()
                 .eq("project_id", project_id).eq("owner_id", owner)
                 .select("project_id").execute())
    if not rows:
        raise FileNotFoundError("Project not found.")
    return {"project_id": project_id, "deleted": True}


def list_assets(project_id: str, owner_id: str, *, client=None):
    owner, db = _require_owner(owner_id), _client(client)
    _owned_project(db, project_id, owner)
    return _rows(db.table("project_assets").select("*").eq("project_id", project_id)
                 .eq("owner_id", owner).order("created_at", desc=True).execute())


def add_asset(project_id: str, payload: dict, owner_id: str, *, client=None):
    import time
    import uuid
    owner, db = _require_owner(owner_id), _client(client)
    _owned_project(db, project_id, owner)
    record = {
        "asset_id": uuid.uuid4().hex, "project_id": project_id, "owner_id": owner,
        "asset_type": payload["asset_type"], "name": payload["name"],
        "media_url": payload.get("media_url", ""), "metadata": payload.get("metadata", {}),
        "created_at": time.time(),
    }
    row = _one(db.table("project_assets").insert(record).select("*").execute())
    if row is None:
        raise SupabaseRepositoryError("Asset insert did not return a record.")
    return row


def get_asset(project_id: str, asset_id: str, owner_id: str, *, client=None):
    owner, db = _require_owner(owner_id), _client(client)
    _owned_project(db, project_id, owner)
    row = _one(db.table("project_assets").select("*").eq("project_id", project_id)
               .eq("asset_id", asset_id).eq("owner_id", owner).limit(1).execute())
    if row is None:
        raise FileNotFoundError("Project asset not found.")
    return row


def delete_asset(project_id: str, asset_id: str, owner_id: str, *, client=None):
    owner, db = _require_owner(owner_id), _client(client)
    row = get_asset(project_id, asset_id, owner, client=db)
    rows = _rows(db.table("project_assets").delete().eq("project_id", project_id)
                 .eq("asset_id", asset_id).eq("owner_id", owner).select("asset_id").execute())
    if not rows:
        raise FileNotFoundError("Project asset not found.")
    return row


def list_continuity_facts(project_id: str, owner_id: str, status: str | None = None, *, client=None):
    owner, db = _require_owner(owner_id), _client(client)
    _owned_project(db, project_id, owner)
    query = db.table("continuity_facts").select("*").eq("project_id", project_id).eq("owner_id", owner)
    if status:
        query = query.eq("status", status)
    return _rows(query.order("entity_type").order("name").execute())


def create_continuity_fact(project_id: str, payload: dict, owner_id: str, *, client=None):
    import time
    import uuid
    owner, db = _require_owner(owner_id), _client(client)
    _owned_project(db, project_id, owner)
    active = _rows(db.table("continuity_facts").select("fact_id")
                   .eq("project_id", project_id).eq("owner_id", owner)
                   .eq("entity_type", payload["entity_type"]).eq("name", payload["name"])
                   .neq("status", "retired").execute())
    if active:
        raise ValueError("An active continuity entry with this type and name already exists. Update the existing entry instead.")
    now = time.time()
    record = {
        "fact_id": uuid.uuid4().hex, "project_id": project_id, "owner_id": owner,
        "entity_type": payload["entity_type"], "name": payload["name"],
        "canonical_description": payload["canonical_description"],
        "attributes": payload.get("attributes", {}), "status": payload.get("status", "canon"),
        "source": payload.get("source", "manual"), "created_at": now, "updated_at": now,
    }
    row = _one(db.table("continuity_facts").insert(record).select("*").execute())
    if row is None:
        raise SupabaseRepositoryError("Continuity insert did not return a record.")
    return row


def update_continuity_fact(project_id: str, fact_id: str, owner_id: str, payload: dict, *, client=None):
    import time
    owner, db = _require_owner(owner_id), _client(client)
    _owned_project(db, project_id, owner)
    allowed = {"entity_type", "name", "canonical_description", "attributes", "status", "source"}
    fields = {k: v for k, v in payload.items() if k in allowed and v is not None}
    if not fields:
        row = _one(db.table("continuity_facts").select("*").eq("project_id", project_id)
                   .eq("fact_id", fact_id).eq("owner_id", owner).limit(1).execute())
        if row is None:
            raise FileNotFoundError("Continuity fact not found.")
        return row
    fields["updated_at"] = time.time()
    row = _one(db.table("continuity_facts").update(fields).eq("project_id", project_id)
               .eq("fact_id", fact_id).eq("owner_id", owner).select("*").execute())
    if row is None:
        raise FileNotFoundError("Continuity fact not found.")
    return row


def delete_continuity_fact(project_id: str, fact_id: str, owner_id: str, *, client=None):
    owner, db = _require_owner(owner_id), _client(client)
    _owned_project(db, project_id, owner)
    rows = _rows(db.table("continuity_facts").delete().eq("project_id", project_id)
                 .eq("fact_id", fact_id).eq("owner_id", owner).select("fact_id").execute())
    if not rows:
        raise FileNotFoundError("Continuity fact not found.")
    return {"fact_id": fact_id, "deleted": True}


def continuity_context(project_id: str, owner_id: str, *, client=None):
    facts = list_continuity_facts(project_id, owner_id, status="canon", client=client)
    return {
        "canonical_facts": facts,
        "continuity_instructions": [
            "Treat canonical continuity facts as authoritative unless a deliberate, explicitly approved story change overrides them.",
            "Do not silently change character identity, costume, prop ownership, location geography, chronology or established world rules.",
            "If a new request conflicts with canon, flag the conflict and propose a resolution instead of silently rewriting established facts.",
            "Distinguish confirmed canon from proposed or retired information."
        ]
    }
