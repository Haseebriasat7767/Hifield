import sqlite3
from contextlib import contextmanager

import pytest
from fastapi import HTTPException

from app import commercial_research as billing


@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    path = tmp_path / "commercial.sqlite3"

    @contextmanager
    def connect():
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    monkeypatch.setattr(billing, "db", connect)
    billing.init_commercial()


def test_plan_catalog_is_explicitly_non_transactional():
    result = billing.billing_plans()
    assert set(result["plans"]) == {"free", "creator", "studio", "enterprise"}
    assert result["payment_processing"] == "not_configured"


def test_free_subscription_and_account_wallet(isolated_db):
    user = {"id": "user-1"}
    selected = billing.select_plan(billing.PlanSelection(plan_id="free"), user)
    account = billing.billing_account(user)
    assert selected["status"] == "active"
    assert account["subscription"]["plan_id"] == "free"
    assert account["wallet"]["balance"] == 0


def test_paid_subscription_is_not_falsely_activated(isolated_db):
    with pytest.raises(HTTPException) as exc:
        billing.select_plan(billing.PlanSelection(plan_id="creator"), {"id": "user-2"})
    assert "Checkout is not enabled" in exc.value.detail


def test_insufficient_credits_cannot_reserve(isolated_db):
    request = billing.CreditReservation(amount=5, idempotency_key="reserve-test-0001")
    with pytest.raises(Exception) as exc:
        billing.reserve_credits(request, {"id": "user-3"})
    assert "Insufficient Hifield credits" in exc.value.detail


def test_research_experiment_is_draft_not_claimed_as_training(isolated_db):
    request = billing.ResearchExperiment(
        name="Adapter baseline",
        objective="Measure consistency across a fixed validation prompt set.",
        base_model="provider/model",
        method="adapter_evaluation",
    )
    created = billing.create_research_experiment(request, {"id": "researcher"})
    assert created["status"] == "draft"
    assert created["training_executed"] is False
    assert billing.list_research_experiments({"id": "researcher"})["experiments"][0]["id"] == created["experiment_id"]


def test_security_posture_blocks_public_launch():
    posture = billing.security_posture({"id": "user"})
    assert posture["public_launch_allowed"] is False
    assert posture["checks"]["tenant_isolation_all_legacy_routes"] == "not_verified"
