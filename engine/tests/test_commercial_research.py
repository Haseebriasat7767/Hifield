import sqlite3
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException

from app import commercial_research as billing


class CommercialResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = Path(self.temp.name) / "commercial.sqlite3"

        @contextmanager
        def connect():
            conn = sqlite3.connect(path)
            conn.row_factory = sqlite3.Row
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

        self.db_patch = patch.object(billing, "db", connect)
        self.db_patch.start()
        billing.init_commercial()

    def tearDown(self):
        self.db_patch.stop()
        self.temp.cleanup()

    def test_plan_catalog_is_explicitly_non_transactional(self):
        result = billing.billing_plans()
        self.assertEqual(set(result["plans"]), {"free", "creator", "studio", "enterprise"})
        self.assertEqual(result["payment_processing"], "not_configured")

    def test_free_subscription_and_account_wallet(self):
        user = {"id": "user-1"}
        selected = billing.select_plan(billing.PlanSelection(plan_id="free"), user)
        account = billing.billing_account(user)
        self.assertEqual(selected["status"], "active")
        self.assertEqual(account["subscription"]["plan_id"], "free")
        self.assertEqual(account["wallet"]["balance"], 0)

    def test_paid_subscription_is_not_falsely_activated(self):
        with self.assertRaises(HTTPException) as exc:
            billing.select_plan(billing.PlanSelection(plan_id="creator"), {"id": "user-2"})
        self.assertIn("Checkout is not enabled", exc.exception.detail)

    def test_insufficient_credits_cannot_reserve(self):
        request = billing.CreditReservation(amount=5, idempotency_key="reserve-test-0001")
        with self.assertRaises(HTTPException) as exc:
            billing.reserve_credits(request, {"id": "user-3"})
        self.assertIn("Insufficient Hifield credits", exc.exception.detail)

    def test_research_experiment_is_draft_not_claimed_as_training(self):
        request = billing.ResearchExperiment(name="Adapter baseline",
            objective="Measure consistency across a fixed validation prompt set.",
            base_model="provider/model", method="adapter_evaluation")
        created = billing.create_research_experiment(request, {"id": "researcher"})
        self.assertEqual(created["status"], "draft")
        self.assertFalse(created["training_executed"])
        self.assertEqual(billing.list_research_experiments({"id": "researcher"})["experiments"][0]["id"], created["experiment_id"])

    def test_research_experiments_and_evaluations_are_tenant_scoped(self):
        request = billing.ResearchExperiment(
            name="Private experiment",
            objective="Measure model stability on a fixed held-out prompt set.",
            base_model="provider/model",
            method="adapter_evaluation",
        )
        created = billing.create_research_experiment(request, {"id": "tenant-a"})
        self.assertEqual(billing.list_research_experiments({"id": "tenant-b"})["experiments"], [])
        evaluation = billing.ResearchEvaluation(
            dataset_version="v1",
            metrics={"accuracy": 0.9},
            limitations="Small internal validation set.",
        )
        with self.assertRaises(HTTPException) as denied:
            billing.record_research_evaluation(created["experiment_id"], evaluation, {"id": "tenant-b"})
        self.assertEqual(denied.exception.status_code, 404)

    def test_credit_reservations_cannot_be_settled_or_released_by_other_tenant(self):
        with billing.db() as conn:
            conn.execute(
                "INSERT INTO credit_wallets(user_id,balance,updated_at) VALUES(?,?,?)",
                ("tenant-a", 25, 1),
            )
        reservation = billing.reserve_credits(
            billing.CreditReservation(amount=10, idempotency_key="tenant-a-reserve-001"),
            {"id": "tenant-a"},
        )
        for operation in (billing.settle_reservation, billing.release_reservation):
            with self.subTest(operation=operation.__name__):
                with self.assertRaises(HTTPException) as denied:
                    operation(reservation["id"], {"id": "tenant-b"})
                self.assertEqual(denied.exception.status_code, 404)

    def test_reservation_state_mutations_include_owner_predicate(self):
        source = Path(billing.__file__).read_text()
        self.assertIn(
            "UPDATE credit_reservations SET status='captured',updated_at=? WHERE id=? AND user_id=?",
            source,
        )
        self.assertIn(
            "UPDATE credit_reservations SET status='released',updated_at=? WHERE id=? AND user_id=?",
            source,
        )

    def test_security_posture_blocks_public_launch(self):
        posture = billing.security_posture({"id": "user"})
        self.assertFalse(posture["public_launch_allowed"])
        self.assertIn("partial", posture["checks"]["tenant_isolation_all_legacy_routes"])


if __name__ == "__main__":
    unittest.main()
