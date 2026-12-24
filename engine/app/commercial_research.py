"""Commercial, security and model-research foundations for Hifield.

Payment settlement and model training are deliberately adapter boundaries: this
module never represents an unverified payment or an unexecuted training run as done.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from .platform_services import DB, db, current_user

router = APIRouter(prefix="/api/v1/platform", tags=["commercial-research"])

PLANS = {
    "free": {"name": "Free", "monthly_usd": 0, "monthly_credits": 0,
             "features": ["story_development", "project_workspace", "manual_export"]},
    "creator": {"name": "Creator", "monthly_usd": 19, "monthly_credits": 1000,
                "features": ["all_free", "image_generation", "voice_generation", "standard_video_jobs"]},
    "studio": {"name": "Studio", "monthly_usd": 79, "monthly_credits": 5000,
               "features": ["all_creator", "team_workflows", "priority_queue", "advanced_review"]},
    "enterprise": {"name": "Enterprise", "monthly_usd": None, "monthly_credits": None,
                   "features": ["all_studio", "custom_limits", "private_deployment", "support_sla"]},
}


def init_commercial():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS billing_subscriptions(
          id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,status TEXT NOT NULL,
          provider TEXT NOT NULL DEFAULT 'manual_pending',provider_subscription_id TEXT,
          period_start REAL,period_end REAL,created_at REAL NOT NULL,updated_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_billing_sub_user ON billing_subscriptions(user_id,created_at);
        CREATE TABLE IF NOT EXISTS credit_wallets(
          user_id TEXT PRIMARY KEY,balance REAL NOT NULL DEFAULT 0,updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS credit_ledger(
          id TEXT PRIMARY KEY,user_id TEXT NOT NULL,delta REAL NOT NULL,kind TEXT NOT NULL,
          reference_id TEXT NOT NULL,idempotency_key TEXT NOT NULL,description TEXT NOT NULL,
          created_at REAL NOT NULL,UNIQUE(user_id,idempotency_key));
        CREATE INDEX IF NOT EXISTS idx_credit_ledger_user ON credit_ledger(user_id,created_at);
        CREATE TABLE IF NOT EXISTS credit_reservations(
          id TEXT PRIMARY KEY,user_id TEXT NOT NULL,amount REAL NOT NULL,status TEXT NOT NULL,
          idempotency_key TEXT NOT NULL,job_id TEXT,created_at REAL NOT NULL,updated_at REAL NOT NULL,
          UNIQUE(user_id,idempotency_key));
        CREATE TABLE IF NOT EXISTS billing_webhook_events(
          provider TEXT NOT NULL,event_id TEXT NOT NULL,payload_hash TEXT NOT NULL,
          received_at REAL NOT NULL,PRIMARY KEY(provider,event_id));
        CREATE TABLE IF NOT EXISTS model_research_experiments(
          id TEXT PRIMARY KEY,owner_id TEXT NOT NULL,name TEXT NOT NULL,objective TEXT NOT NULL,
          base_model TEXT NOT NULL,method TEXT NOT NULL,status TEXT NOT NULL,
          config_json TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS model_research_evaluations(
          id TEXT PRIMARY KEY,experiment_id TEXT NOT NULL,owner_id TEXT NOT NULL,
          dataset_version TEXT NOT NULL,metrics_json TEXT NOT NULL,limitations TEXT NOT NULL,
          created_at REAL NOT NULL);
        """)


class PlanSelection(BaseModel):
    plan_id: str = Field(pattern="^(free|creator|studio|enterprise)$")


class CreditReservation(BaseModel):
    amount: float = Field(gt=0, le=1_000_000)
    idempotency_key: str = Field(min_length=8, max_length=128)
    job_id: str | None = Field(default=None, max_length=128)


class ResearchExperiment(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    objective: str = Field(min_length=10, max_length=2000)
    base_model: str = Field(min_length=2, max_length=160)
    method: str = Field(default="adapter_evaluation", pattern="^(adapter_evaluation|prompt_optimization|lora_finetuning|full_finetuning|pretraining)$")
    config: dict = Field(default_factory=dict)


class ResearchEvaluation(BaseModel):
    dataset_version: str = Field(min_length=2, max_length=120)
    metrics: dict = Field(default_factory=dict)
    limitations: str = Field(min_length=10, max_length=2000)


def _wallet(c: sqlite3.Connection, user_id: str):
    c.execute("INSERT OR IGNORE INTO credit_wallets(user_id,balance,updated_at) VALUES(?,0,?)",
              (user_id, time.time()))
    return c.execute("SELECT balance FROM credit_wallets WHERE user_id=?", (user_id,)).fetchone()


@router.get("/billing/plans")
def billing_plans():
    return {"plans": PLANS, "currency": "USD", "payment_processing": "not_configured",
            "note": "Plan prices are proposed catalog values, not an active offer or charge."}


@router.get("/billing/account")
def billing_account(user=Depends(current_user)):
    with db() as c:
        wallet = _wallet(c, user["id"])
        sub = c.execute("SELECT plan_id,status,provider,period_start,period_end,created_at "
                        "FROM billing_subscriptions WHERE user_id=? ORDER BY created_at DESC LIMIT 1",
                        (user["id"],)).fetchone()
        ledger = c.execute("SELECT id,delta,kind,reference_id,description,created_at "
                           "FROM credit_ledger WHERE user_id=? ORDER BY created_at DESC LIMIT 25",
                           (user["id"],)).fetchall()
    active = dict(sub) if sub else {"plan_id": "free", "status": "active", "provider": "system"}
    return {"subscription": active, "plan": PLANS.get(active["plan_id"], PLANS["free"]),
            "wallet": {"balance": wallet["balance"], "unit": "Hifield credits"},
            "ledger": [dict(x) for x in ledger],
            "payment_ready": bool(os.getenv("HIFIELD_BILLING_PROVIDER") and os.getenv("HIFIELD_BILLING_SECRET")),
            "note": "Credits are Hifield internal units, not vendor credits or cash."}


@router.post("/billing/subscribe", status_code=202)
def select_plan(data: PlanSelection, user=Depends(current_user)):
    now = time.time()
    if data.plan_id == "enterprise":
        raise HTTPException(409, "Enterprise requires a separately reviewed contract.")
    if data.plan_id != "free":
        raise HTTPException(503, "Checkout is not enabled. No payment was taken and no paid subscription was activated.")
    sid = uuid.uuid4().hex
    with db() as c:
        c.execute("INSERT INTO billing_subscriptions(id,user_id,plan_id,status,provider,created_at,updated_at) "
                  "VALUES(?,?,?,'active','system',?,?)", (sid, user["id"], "free", now, now))
    return {"subscription_id": sid, "plan_id": "free", "status": "active"}


@router.post("/billing/credits/reservations", status_code=201)
def reserve_credits(data: CreditReservation, user=Depends(current_user)):
    now = time.time()
    with db() as c:
        existing = c.execute("SELECT * FROM credit_reservations WHERE user_id=? AND idempotency_key=?",
                             (user["id"], data.idempotency_key)).fetchone()
        if existing:
            if abs(existing["amount"] - data.amount) > 1e-9:
                raise HTTPException(409, "Idempotency key was already used with a different amount.")
            return dict(existing)
        wallet = _wallet(c, user["id"])
        if wallet["balance"] < data.amount:
            raise HTTPException(402, "Insufficient Hifield credits. Add credits through an enabled payment provider.")
        rid = uuid.uuid4().hex
        c.execute("UPDATE credit_wallets SET balance=balance-?,updated_at=? WHERE user_id=?",
                  (data.amount, now, user["id"]))
        c.execute("INSERT INTO credit_ledger VALUES(?,?,?,?,?,?,?,?)",
                  (uuid.uuid4().hex,user["id"],-data.amount,"reservation",rid,
                   "reserve:"+data.idempotency_key,"Credits reserved for billable work",now))
        c.execute("INSERT INTO credit_reservations VALUES(?,?,?,'reserved',?,?,?,?)",
                  (rid,user["id"],data.amount,data.idempotency_key,data.job_id,now,now))
        return dict(c.execute("SELECT * FROM credit_reservations WHERE id=?", (rid,)).fetchone())


@router.post("/billing/credits/reservations/{reservation_id}/settle")
def settle_reservation(reservation_id: str, user=Depends(current_user)):
    now = time.time()
    with db() as c:
        row = c.execute("SELECT * FROM credit_reservations WHERE id=? AND user_id=?",
                        (reservation_id,user["id"])).fetchone()
        if not row:
            raise HTTPException(404, "Reservation not found.")
        if row["status"] == "reserved":
            c.execute("UPDATE credit_reservations SET status='captured',updated_at=? WHERE id=? AND user_id=?", (now,reservation_id,user["id"]))
            c.execute("INSERT OR IGNORE INTO credit_ledger VALUES(?,?,?,?,?,?,?,?)",
                      (uuid.uuid4().hex,user["id"],0,"capture",reservation_id,
                       "capture:"+reservation_id,"Reserved credits captured after work completion",now))
        return {"reservation_id":reservation_id,"status":"captured","captured_credits":row["amount"]}


@router.post("/billing/credits/reservations/{reservation_id}/release")
def release_reservation(reservation_id: str, user=Depends(current_user)):
    now = time.time()
    with db() as c:
        row = c.execute("SELECT * FROM credit_reservations WHERE id=? AND user_id=?",
                        (reservation_id,user["id"])).fetchone()
        if not row:
            raise HTTPException(404, "Reservation not found.")
        if row["status"] == "reserved":
            _wallet(c,user["id"])
            c.execute("UPDATE credit_wallets SET balance=balance+?,updated_at=? WHERE user_id=?",
                      (row["amount"],now,user["id"]))
            c.execute("UPDATE credit_reservations SET status='released',updated_at=? WHERE id=? AND user_id=?",
                      (now,reservation_id,user["id"]))
            c.execute("INSERT OR IGNORE INTO credit_ledger VALUES(?,?,?,?,?,?,?,?)",
                      (uuid.uuid4().hex,user["id"],row["amount"],"release",reservation_id,
                       "release:"+reservation_id,"Unused reservation returned to wallet",now))
        return {"reservation_id":reservation_id,"status":"released"}


@router.post("/billing/webhooks/{provider}")
async def billing_webhook(provider: str, request: Request,
                          signature: str | None = Header(default=None, alias="X-Hifield-Signature")):
    secret = os.getenv("HIFIELD_BILLING_WEBHOOK_SECRET", "")
    if not secret:
        raise HTTPException(503, "Billing webhook secret is not configured.")
    raw = await request.body()
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(signature, expected):
        raise HTTPException(401, "Invalid webhook signature.")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(400, "Webhook body must be valid JSON.")
    event_id = str(payload.get("id", ""))
    if not event_id:
        raise HTTPException(400, "Webhook event id is required.")
    digest = hashlib.sha256(raw).hexdigest()
    with db() as c:
        cur = c.execute("INSERT OR IGNORE INTO billing_webhook_events VALUES(?,?,?,?)",
                        (provider,event_id,digest,time.time()))
        if cur.rowcount == 0:
            old = c.execute("SELECT payload_hash FROM billing_webhook_events WHERE provider=? AND event_id=?",
                            (provider,event_id)).fetchone()
            if old["payload_hash"] != digest:
                raise HTTPException(409, "Webhook event id was reused with a different payload.")
            return {"accepted": True, "duplicate": True, "processed": False}
    return {"accepted": True, "duplicate": False, "processed": False,
            "note": "Signature verified and event deduplicated; provider-specific settlement mapping is not configured."}


@router.get("/security/posture")
def security_posture(user=Depends(current_user)):
    """Conservative, evidence-based launch gate; never equates authentication with authorization."""
    return {
        "status": "pre_production",
        "checks": {
            "password_hashing": "scrypt",
            "signed_access_tokens": "HMAC; 24-hour expiry; persisted session revocation; hashed 30-day refresh tokens rotate on use and replay revokes the family; device metadata not implemented",
            "api_authentication": "middleware protects /api/v1 except documented public and internal callback routes",
            "project_tenant_isolation": "project routes are owner-checked; legacy unowned projects fail closed",
            "tenant_isolation_all_legacy_routes": "partial; project and selected generation resources are owner-checked, but every legacy route and asset still requires endpoint-by-endpoint verification",
            "render_tenant_isolation": "render status, retry and output are owner-scoped",
            "static_media_authorization": "render, project artifacts and account character-media namespaces are owner-checked; unknown/root media paths fail closed",
            "generation_asset_ownership": "partial; authenticated image/audio outputs use account namespaces, video jobs are owner-checked, and S3 uploads have an owner-scoped pending-scan registry; provider tasks, legacy assets and downloads still need coverage",
            "platform_resource_authorization": "plan records, usage, jobs, research experiments/evaluations and billing reservations use account-scoped predicates; cross-tenant tests cover research and reservation actions; remaining provider/analysis resources still require a complete endpoint audit",
            "rate_limiting": "shared atomic Redis sliding-window limiter when HIFIELD_REDIS_URL is configured (fails closed on outage); process-local fallback otherwise; 50 MB declared-body cap enabled; proxy streaming limits required",
            "security_response_headers": "baseline headers enabled",
            "mfa_and_account_recovery": "not_implemented; refresh rotation and session revocation are implemented",
            "secret_management": "deployment_required",
            "private_object_storage_and_scanning": "upload intents and owner registry implemented; bucket policy, malware scanning and file-signature validation not completed",
            "distributed_queue_and_worker_identity": "deployment_required",
            "audit_logging": "partial; session, refresh-token and upload events stored in append-only local table; tamper-evident central forwarding and alerting not implemented",
            "backup_restore_and_monitoring": "deployment_required",
            "external_security_assessment": "not_completed"
        },
        "remote_reference_policy": "HTTPS reconstruction references restricted to explicitly configured hosts; provider redirect behavior requires verification",
        "request_size_policy": "50 MB declared Content-Length cap; proxy-level streamed-body cap required",
        "public_launch_allowed": False,
        "blockers": [
            "complete and test ownership for every generation job, provider task, uploaded/generated asset, and project-linked platform resource",
            "add MFA, verified email/account recovery and device metadata; refresh rotation and session revocation/listing are implemented",
            "configure shared Redis throttling in production; enforce streamed-body limits and abuse monitoring",
            "enforce private object-storage bucket policy, integrate malware/signature scanning, managed secrets, TLS, and authenticated distributed workers",
            "deploy durable queueing, tamper-evident centralized audit logs, monitoring, backups, and verified restore procedures",
            "complete dependency/secret/container scanning, external penetration testing, and incident-response procedures"
        ]
    }


@router.get("/research/models")
def research_models(user=Depends(current_user)):
    return {"registry": [{"family":"text","provider_adapter":"openai_compatible"},
                         {"family":"image","provider_adapter":"openai_compatible"},
                         {"family":"speech","provider_adapter":"openai_compatible"},
                         {"family":"video","provider_adapter":"replicate"}],
            "proprietary_training": "not_started",
            "note": "This is an adapter registry, not a claim that Hifield owns or has trained foundation models."}


@router.post("/research/experiments", status_code=201)
def create_research_experiment(data: ResearchExperiment, user=Depends(current_user)):
    eid = uuid.uuid4().hex
    now = time.time()
    with db() as c:
        c.execute("INSERT INTO model_research_experiments VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (eid,user["id"],data.name,data.objective,data.base_model,data.method,
                   "draft",json.dumps(data.config)[:12000],now,now))
    return {"experiment_id":eid,"status":"draft","training_executed":False,
            "message":"Experiment registered. Execution requires an explicitly configured training/evaluation runner."}


@router.get("/research/experiments")
def list_research_experiments(user=Depends(current_user)):
    with db() as c:
        rows=c.execute("SELECT id,name,objective,base_model,method,status,created_at,updated_at "
                       "FROM model_research_experiments WHERE owner_id=? ORDER BY created_at DESC",
                       (user["id"],)).fetchall()
    return {"experiments":[dict(r) for r in rows]}


@router.post("/research/experiments/{experiment_id}/evaluations", status_code=201)
def record_research_evaluation(experiment_id: str, data: ResearchEvaluation, user=Depends(current_user)):
    rid=uuid.uuid4().hex
    with db() as c:
        exists=c.execute("SELECT id FROM model_research_experiments WHERE id=? AND owner_id=?",
                         (experiment_id,user["id"])).fetchone()
        if not exists:
            raise HTTPException(404,"Experiment not found.")
        c.execute("INSERT INTO model_research_evaluations VALUES(?,?,?,?,?,?,?)",
                  (rid,experiment_id,user["id"],data.dataset_version,json.dumps(data.metrics)[:12000],
                   data.limitations,time.time()))
    return {"evaluation_id":rid,"experiment_id":experiment_id,"status":"recorded",
            "reproducible":True,"dataset_version":data.dataset_version,
            "note":"Metrics are user-supplied records; Hifield has not independently run or verified this evaluation."}
