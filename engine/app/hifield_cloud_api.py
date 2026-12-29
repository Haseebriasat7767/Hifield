"""Authenticated Hifield Cloud control-plane API.

This API intentionally creates metadata and queued deployment requests only.
It does not execute customer code or provision billable infrastructure.
"""
from __future__ import annotations

import base64
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from .supabase_storage import get_supabase_client

router = APIRouter(prefix="/api/v1/cloud", tags=["hifield-cloud"])

SERVICE_TYPES = {"static_site", "worker", "web_service", "private_service", "background_worker", "cron_job"}
RUNTIMES = {"cloudflare_worker", "static_assets", "container"}
ENV_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    service_type: Literal["static_site", "worker", "web_service", "private_service", "background_worker", "cron_job"]
    runtime: Literal["cloudflare_worker", "static_assets", "container"]
    repository_url: str | None = Field(default=None, max_length=500)
    repository_branch: str = Field(default="main", min_length=1, max_length=120)
    root_directory: str = Field(default=".", min_length=1, max_length=240)
    build_command: str | None = Field(default=None, max_length=500)
    start_command: str | None = Field(default=None, max_length=500)
    region: str = Field(default="auto", max_length=80)


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    repository_branch: str | None = Field(default=None, min_length=1, max_length=120)
    root_directory: str | None = Field(default=None, min_length=1, max_length=240)
    build_command: str | None = Field(default=None, max_length=500)
    start_command: str | None = Field(default=None, max_length=500)
    region: str | None = Field(default=None, max_length=80)


class EnvVarInput(BaseModel):
    key: str = Field(min_length=1, max_length=128)
    value: str = Field(max_length=16384)
    is_secret: bool = True


class DeploymentCreate(BaseModel):
    commit_sha: str | None = Field(default=None, max_length=40)
    commit_message: str | None = Field(default=None, max_length=500)
    trigger_type: Literal["manual", "api"] = "manual"


def _client():
    try:
        return get_supabase_client()
    except Exception as exc:
        raise HTTPException(503, "Hifield Cloud database is not configured.") from exc




def cloud_current_user(authorization: str | None = Header(default=None)) -> dict:
    """Validate the Supabase Auth JWT used by the Hifield Studio frontend."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Authentication required.")
    token = authorization[7:].strip()
    if not token or len(token) > 8192:
        raise HTTPException(401, "Invalid access token.")
    client = _client()
    try:
        response = client.auth.get_user(token)
        auth_user = getattr(response, "user", None)
        if auth_user is None and isinstance(response, dict):
            auth_user = response.get("user")
        user_id = getattr(auth_user, "id", None)
        if user_id is None and isinstance(auth_user, dict):
            user_id = auth_user.get("id")
        email = getattr(auth_user, "email", None)
        if email is None and isinstance(auth_user, dict):
            email = auth_user.get("email")
        if not user_id:
            raise ValueError("Supabase Auth returned no user.")
        return {"id": str(user_id), "email": email or ""}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(401, "Invalid or expired Supabase access token.") from exc


def _owner(user: dict) -> str:
    owner_id = str(user.get("id") or "").strip()
    if not owner_id:
        raise HTTPException(401, "Authenticated account identity is missing.")
    return owner_id


def _service(client, owner_id: str, service_id: str) -> dict:
    result = (
        client.table("hifield_cloud_services")
        .select("*").eq("owner_id", owner_id).eq("service_id", service_id)
        .limit(1).execute()
    )
    rows = result.data or []
    if not rows:
        raise HTTPException(404, "Service not found.")
    return rows[0]


def _audit(client, owner_id: str, action: str, resource_type: str, resource_id: str | None, metadata: dict | None = None):
    # Never include submitted values, tokens, ciphertext or secret names in audit metadata.
    payload = {
        "id": uuid.uuid4().hex,
        "owner_id": owner_id,
        "actor_user_id": owner_id,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "metadata": metadata or {},
    }
    try:
        client.table("hifield_cloud_audit_events").insert(payload).execute()
    except Exception as exc:
        # Do not silently claim an audit record exists. The primary mutation has
        # already completed; surface an explicit operational warning in response.
        return False
    return True


def _validate_repository_url(value: str | None):
    if value is None or value == "":
        return None
    parsed = urlsplit(value)
    if parsed.scheme != "https" or parsed.hostname not in {"github.com", "www.github.com"}:
        raise HTTPException(422, "Repository must be an HTTPS GitHub URL.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(422, "Repository URL must not contain credentials or query parameters.")
    if len([part for part in parsed.path.strip("/").split("/") if part]) < 2:
        raise HTTPException(422, "Repository URL must include an owner and repository name.")
    return value.rstrip("/")


def _encryption_key() -> bytes:
    encoded = os.getenv("HIFIELD_CLOUD_ENCRYPTION_KEY", "").strip()
    if not encoded:
        raise HTTPException(503, "Environment-variable encryption is not configured; set HIFIELD_CLOUD_ENCRYPTION_KEY in the backend secret store.")
    try:
        key = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    except Exception as exc:
        raise HTTPException(503, "Environment-variable encryption key is invalid.") from exc
    if len(key) != 32:
        raise HTTPException(503, "Environment-variable encryption key must decode to exactly 32 bytes.")
    return key


def _encrypt_env_value(value: str, owner_id: str, service_id: str, key_name: str) -> str:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise HTTPException(503, "Secure environment-variable encryption dependency is unavailable.") from exc
    nonce = os.urandom(12)
    aad = f"{owner_id}:{service_id}:{key_name}".encode()
    ciphertext = AESGCM(_encryption_key()).encrypt(nonce, value.encode(), aad)
    return "\\x" + (nonce + ciphertext).hex()


@router.post("/services", status_code=201)
def create_service(body: ServiceCreate, user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    client = _client()
    repository_url = _validate_repository_url(body.repository_url)
    if body.service_type == "static_site" and body.runtime != "static_assets":
        raise HTTPException(422, "Static sites must use the static_assets runtime.")
    if body.service_type == "worker" and body.runtime != "cloudflare_worker":
        raise HTTPException(422, "Worker services must use the cloudflare_worker runtime.")
    service_id = uuid.uuid4().hex
    payload = {
        "service_id": service_id, "owner_id": owner_id, "name": body.name.strip(),
        "service_type": body.service_type, "runtime": body.runtime,
        "repository_url": repository_url, "repository_branch": body.repository_branch,
        "root_directory": body.root_directory, "build_command": body.build_command,
        "start_command": body.start_command, "region": body.region,
        "plan": "free", "status": "draft", "configuration": {},
    }
    try:
        result = client.table("hifield_cloud_services").insert(payload).execute()
    except Exception as exc:
        raise HTTPException(502, "Could not create the Hifield Cloud service record.") from exc
    row = (result.data or [payload])[0]
    audit_ok = _audit(client, owner_id, "service.created", "service", service_id)
    return {"service": row, "audit_recorded": audit_ok, "runtime_state": "not_deployed"}


@router.get("/services")
def list_services(user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    client = _client()
    try:
        result = (client.table("hifield_cloud_services").select("*")
                  .eq("owner_id", owner_id).order("created_at", desc=True).limit(100).execute())
        return {"services": result.data or []}
    except Exception as exc:
        raise HTTPException(502, "Could not list Hifield Cloud services.") from exc


@router.get("/services/{service_id}")
def get_service(service_id: str, user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    client = _client()
    service = _service(client, owner_id, service_id)
    return {"service": service}


@router.patch("/services/{service_id}")
def update_service(service_id: str, body: ServiceUpdate, user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    client = _client()
    _service(client, owner_id, service_id)
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "No service settings were supplied.")
    if "name" in changes and changes["name"] is not None:
        changes["name"] = changes["name"].strip()
    changes["updated_at"] = datetime.now(timezone.utc).isoformat()
    try:
        result = (client.table("hifield_cloud_services").update(changes)
                  .eq("owner_id", owner_id).eq("service_id", service_id).execute())
        rows = result.data or []
        if not rows:
            raise HTTPException(404, "Service not found.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "Could not update Hifield Cloud service.") from exc
    audit_ok = _audit(client, owner_id, "service.updated", "service", service_id, {"fields": sorted(k for k in changes if k != "updated_at")})
    return {"service": rows[0], "audit_recorded": audit_ok}


@router.post("/services/{service_id}/deployments", status_code=202)
def request_deployment(service_id: str, body: DeploymentCreate, user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    client = _client()
    service = _service(client, owner_id, service_id)
    if not service.get("repository_url"):
        raise HTTPException(409, "Connect a GitHub repository before requesting a deployment.")
    deployment_id = uuid.uuid4().hex
    payload = {
        "deployment_id": deployment_id, "service_id": service_id, "owner_id": owner_id,
        "commit_sha": body.commit_sha, "commit_message": body.commit_message,
        "trigger_type": body.trigger_type, "status": "queued", "build_log": "",
    }
    try:
        result = client.table("hifield_cloud_deployments").insert(payload).execute()
        client.table("hifield_cloud_services").update({
            "latest_deployment_id": deployment_id, "updated_at": datetime.now(timezone.utc).isoformat()
        }).eq("owner_id", owner_id).eq("service_id", service_id).execute()
    except Exception as exc:
        raise HTTPException(502, "Could not record deployment request.") from exc
    row = (result.data or [payload])[0]
    audit_ok = _audit(client, owner_id, "deployment.requested", "deployment", deployment_id, {"status": "queued"})
    return {
        "deployment": row, "audit_recorded": audit_ok,
        "execution": "queued_only",
        "message": "Request recorded. A build runner and runtime adapter are not connected yet; no customer code has been executed.",
    }


@router.get("/services/{service_id}/deployments")
def list_deployments(service_id: str, user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    client = _client()
    _service(client, owner_id, service_id)
    try:
        result = (client.table("hifield_cloud_deployments").select("*")
                  .eq("owner_id", owner_id).eq("service_id", service_id)
                  .order("created_at", desc=True).limit(100).execute())
        return {"deployments": result.data or []}
    except Exception as exc:
        raise HTTPException(502, "Could not list deployment history.") from exc


@router.get("/services/{service_id}/logs")
def list_logs(service_id: str, limit: int = 100, user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    client = _client()
    _service(client, owner_id, service_id)
    limit = max(1, min(limit, 500))
    try:
        result = (client.table("hifield_cloud_logs").select("id,service_id,deployment_id,level,source,message,created_at")
                  .eq("owner_id", owner_id).eq("service_id", service_id)
                  .order("created_at", desc=True).limit(limit).execute())
        return {"logs": result.data or []}
    except Exception as exc:
        raise HTTPException(502, "Could not retrieve service logs.") from exc


@router.get("/services/{service_id}/env")
def list_environment_keys(service_id: str, user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    client = _client()
    _service(client, owner_id, service_id)
    try:
        result = (client.table("hifield_cloud_env_vars").select("id,service_id,key,is_secret,created_at,updated_at")
                  .eq("owner_id", owner_id).eq("service_id", service_id).order("key").execute())
        return {"environment": result.data or [], "values_returned": False}
    except Exception as exc:
        raise HTTPException(502, "Could not list environment-variable names.") from exc


@router.put("/services/{service_id}/env")
def put_environment_variable(service_id: str, body: EnvVarInput, user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    if not ENV_KEY.fullmatch(body.key):
        raise HTTPException(422, "Environment-variable name is invalid.")
    client = _client()
    _service(client, owner_id, service_id)
    ciphertext = _encrypt_env_value(body.value, owner_id, service_id, body.key)
    payload = {
        "id": uuid.uuid4().hex, "service_id": service_id, "owner_id": owner_id,
        "key": body.key, "value_ciphertext": ciphertext, "is_secret": body.is_secret,
    }
    try:
        result = client.table("hifield_cloud_env_vars").upsert(payload, on_conflict="service_id,key").execute()
    except Exception as exc:
        raise HTTPException(502, "Could not save the encrypted environment variable.") from exc
    audit_ok = _audit(client, owner_id, "environment.updated", "service", service_id, {"key_name": body.key})
    saved = (result.data or [{}])[0]
    safe_environment = {key: saved.get(key) for key in ("id", "service_id", "key", "is_secret", "created_at", "updated_at") if key in saved}
    return {"environment": safe_environment, "audit_recorded": audit_ok, "value_returned": False}


@router.delete("/services/{service_id}/env/{key_name}")
def delete_environment_variable(service_id: str, key_name: str, user=Depends(cloud_current_user)):
    owner_id = _owner(user)
    if not ENV_KEY.fullmatch(key_name):
        raise HTTPException(422, "Environment-variable name is invalid.")
    client = _client()
    _service(client, owner_id, service_id)
    try:
        result = (client.table("hifield_cloud_env_vars").delete()
                  .eq("owner_id", owner_id).eq("service_id", service_id).eq("key", key_name).execute())
        if not result.data:
            raise HTTPException(404, "Environment variable not found.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(502, "Could not delete environment variable.") from exc
    audit_ok = _audit(client, owner_id, "environment.deleted", "service", service_id, {"key_name": key_name})
    return {"status": "deleted", "audit_recorded": audit_ok}
