import unittest
from types import SimpleNamespace

from app import supabase_platform_store as store


class Query:
    def __init__(self, client, table):
        self.client, self.table = client, table
        self.filters, self.fields, self.ordering, self.limit_value = [], "*", [], None
        self.operation, self.payload = "select", None

    def select(self, fields="*"):
        self.fields = fields
        return self

    def insert(self, payload):
        self.operation, self.payload = "insert", payload
        return self

    def delete(self):
        self.operation = "delete"
        return self

    def update(self, payload):
        self.operation, self.payload = "update", payload
        return self

    def eq(self, key, value):
        self.filters.append((key, value))
        return self

    def order(self, key, desc=False):
        self.ordering.append((key, desc))
        return self

    def limit(self, value):
        self.limit_value = value
        return self

    def execute(self):
        rows = self.client.tables.setdefault(self.table, [])
        if self.operation == "insert":
            payloads = self.payload if isinstance(self.payload, list) else [self.payload]
            rows.extend(dict(item) for item in payloads)
            result = [dict(item) for item in payloads]
        elif self.operation == "delete":
            result = [dict(row) for row in rows if all(row.get(k) == v for k, v in self.filters)]
            self.client.tables[self.table] = [row for row in rows if not all(row.get(k) == v for k, v in self.filters)]
        elif self.operation == "update":
            result = []
            for row in rows:
                if all(row.get(k) == v for k, v in self.filters):
                    row.update(self.payload)
                    result.append(dict(row))
        else:
            result = [dict(row) for row in rows if all(row.get(k) == v for k, v in self.filters)]
        for key, desc in reversed(self.ordering):
            result.sort(key=lambda row: row.get(key) or 0, reverse=desc)
        if self.limit_value is not None:
            result = result[:self.limit_value]
        if self.fields != "*":
            fields = {field.strip() for field in self.fields.split(",")}
            result = [{key: value for key, value in row.items() if key in fields} for row in result]
        return SimpleNamespace(data=result)


class FakeClient:
    def __init__(self):
        self.tables = {}
        self.rpc_results = {}
        self.calls = []

    def table(self, name):
        return Query(self, name)

    def rpc(self, name, params):
        self.calls.append((name, params))
        value = self.rpc_results.get(name)
        def execute():
            if name == "hifield_replace_plan_artifacts":
                table = self.tables.setdefault("hifield_plan_artifacts", [])
                table[:] = [row for row in table if not (
                    row.get("user_id") == params["p_user_id"] and
                    row.get("plan_id") == params["p_plan_id"] and
                    row.get("artifact_type") == params["p_artifact_type"]
                )]
                rows = [{
                    "id": item.get("profile_id") or item.get("id") or f"artifact-{index}",
                    "user_id": params["p_user_id"], "plan_id": params["p_plan_id"],
                    "artifact_type": params["p_artifact_type"], "payload": item,
                    "status": item.get("status") or "active",
                    "created_at": params["p_now"], "updated_at": params["p_now"],
                } for index, item in enumerate(params["p_artifacts"])]
                table.extend(rows)
                return SimpleNamespace(data=len(rows))
            return SimpleNamespace(data=value)
        return SimpleNamespace(execute=execute)


class SupabasePlatformStoreTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()

    def test_usage_is_persisted_and_summary_is_user_scoped(self):
        record = {"id":"usage-1","user_id":"user-a","project_id":"p1","task":"image",
                  "provider":"provider","model":"model","units":2,"unit_type":"images",
                  "cost_usd":0.2,"credits":200,"created_at":10,"metadata":{"source":"test"}}
        store.record_usage(record, client=self.client)
        self.assertEqual(self.client.tables["hifield_platform_usage"][0]["user_id"], "user-a")
        self.client.rpc_results["hifield_usage_summary"] = {
            "totals":{"cost":0.2,"credits":200,"events":1},
            "by_model":[{"task":"image","provider":"provider","model":"model","unit_type":"images","units":2,"cost_usd":0.2,"credits":200,"events":1}]
        }
        result = store.usage_summary("user-a", client=self.client)
        self.assertEqual(result["totals"]["events"], 1)
        self.assertEqual(self.client.calls[-1][1]["p_user_id"], "user-a")

    def test_jobs_are_owner_scoped_and_public_reads_hide_lease_tokens(self):
        store.enqueue_job("job-a","user-a","transcode",{"source":"asset"},10,client=self.client)
        self.client.tables["hifield_platform_jobs"][0]["lease_token"] = "private-token"
        row = store.get_job("job-a","user-a",client=self.client)
        self.assertEqual(row["payload"], {"source":"asset"})
        self.assertNotIn("lease_token", row)
        self.assertIsNone(store.get_job("job-a","user-b",client=self.client))
        self.assertEqual(store.queue_summary("user-a",client=self.client),
                         [{"kind":"transcode","status":"queued","count":1}])

    def test_worker_claim_uses_postgres_rpc_and_returns_fenced_lease(self):
        self.client.rpc_results["hifield_claim_platform_job"] = {
            "id":"job-a","user_id":"user-a","kind":"transcode",
            "payload":{"source":"asset"},"lease_until":400,"lease_token":"opaque-token"
        }
        job = store.claim_job(100,300,client=self.client)
        self.assertEqual(job["lease_token"], "opaque-token")
        self.assertEqual(self.client.calls[-1][0], "hifield_claim_platform_job")

    def test_complete_and_fail_are_delegated_to_atomic_lease_rpcs(self):
        self.client.rpc_results["hifield_complete_platform_job"] = True
        self.assertTrue(store.complete_job("job-a","lease",100,{"ok":True},client=self.client))
        self.client.rpc_results["hifield_fail_platform_job"] = "queued"
        self.assertEqual(store.fail_job("job-a","lease",100,"temporary",True,client=self.client),"queued")
        self.assertEqual(self.client.calls[-1][0], "hifield_fail_platform_job")

    def test_orchestrator_queue_uses_dedicated_fenced_worker_rpcs(self):
        self.client.rpc_results["hifield_claim_orchestrator_job"] = {
            "id": "shot-1", "user_id": "user-a", "kind": "orchestrator_shot",
            "payload": {"plan_id": "plan-1"}, "attempts": 1,
            "lease_until": 500, "lease_token": "opaque-lease",
        }
        job = store.claim_orchestrator_job(100, 400, client=self.client)
        self.assertEqual(job["kind"], "orchestrator_shot")
        self.assertEqual(job["lease_token"], "opaque-lease")
        self.client.rpc_results["hifield_checkpoint_orchestrator_job"] = True
        self.assertTrue(store.checkpoint_orchestrator_job(
            "shot-1", "opaque-lease", 200, {"plan_id": "plan-1"}, 400, client=self.client))
        self.client.rpc_results["hifield_complete_orchestrator_job"] = True
        self.assertTrue(store.complete_orchestrator_job(
            "shot-1", "opaque-lease", 300, {"video_url": "/media/video.mp4"}, client=self.client))
        self.client.rpc_results["hifield_fail_orchestrator_job"] = "queued"
        self.assertEqual(store.fail_orchestrator_job(
            "shot-1", "opaque-lease", 300, "temporary", True, 3, client=self.client), "queued")
        self.assertEqual(
            [call[0] for call in self.client.calls[-4:]],
            ["hifield_claim_orchestrator_job", "hifield_checkpoint_orchestrator_job",
             "hifield_complete_orchestrator_job", "hifield_fail_orchestrator_job"],
        )

    def test_plan_artifacts_are_replaced_and_read_with_owner_scope(self):
        first = [{"profile_id":"ref-1","name":"Hero","status":"active"}]
        store.replace_plan_artifacts("user-a","plan-1","identity_reference",first,10,client=self.client)
        store.replace_plan_artifacts("user-b","plan-1","identity_reference",
                                     [{"profile_id":"ref-b","name":"Other"}],11,client=self.client)
        replacement = [{"profile_id":"ref-2","name":"Hero Updated","status":"active"}]
        store.replace_plan_artifacts("user-a","plan-1","identity_reference",replacement,12,client=self.client)
        self.assertEqual(store.list_plan_artifacts("user-a","plan-1","identity_reference",client=self.client),
                         replacement)
        self.assertEqual(store.list_plan_artifacts("user-b","plan-1","identity_reference",client=self.client)[0]["name"],
                         "Other")
        store.delete_plan_artifacts("user-a","plan-1","identity_reference",client=self.client)
        self.assertEqual(store.list_plan_artifacts("user-a","plan-1","identity_reference",client=self.client), [])
        self.assertEqual(len(self.client.tables["hifield_plan_artifacts"]), 1)
        self.assertEqual(self.client.calls[-1][0], "hifield_replace_plan_artifacts")

    def test_dialogue_candidate_approval_uses_atomic_rpc(self):
        self.client.rpc_results["hifield_approve_dialogue_candidate"] = True
        self.assertTrue(store.approve_dialogue_candidate(
            "user-a", "plan-1", "candidate-1", {"kind": "dialogue"},
            "old-1", {"kind": "dialogue_backup"}, 20, client=self.client))
        name, params = self.client.calls[-1]
        self.assertEqual(name, "hifield_approve_dialogue_candidate")
        self.assertEqual(params["p_candidate_id"], "candidate-1")
        self.assertEqual(params["p_old_id"], "old-1")

    def test_same_record_id_can_exist_in_distinct_artifact_types(self):
        store.save_plan_artifact("user-a", "plan-1", "audio_asset", "shared-id",
                                 {"kind": "dialogue_candidate"}, "pending", 10, client=self.client)
        store.save_plan_artifact("user-a", "plan-1", "dialogue_animation", "shared-id",
                                 {"animation_id": "shared-id"}, "aligned", 11, client=self.client)
        audio = store.get_plan_artifact("user-a", "plan-1", "audio_asset", "shared-id", client=self.client)
        animation = store.get_plan_artifact("user-a", "plan-1", "dialogue_animation", "shared-id", client=self.client)
        self.assertEqual(audio["payload"]["kind"], "dialogue_candidate")
        self.assertEqual(animation["payload"]["animation_id"], "shared-id")

    def test_plan_artifact_lifecycle_is_owner_scoped(self):
        store.save_plan_artifact("user-a","plan-1","quality_review","review-1",
                                 {"review_id":"review-1","score":90},"awaiting_human_approval",10,
                                 client=self.client)
        self.assertIsNone(store.latest_plan_artifact("user-b","plan-1","quality_review",client=self.client))
        latest=store.latest_plan_artifact("user-a","plan-1","quality_review",client=self.client)
        self.assertEqual(latest["payload"]["score"],90)
        self.assertTrue(store.update_plan_artifact("user-a","plan-1","quality_review","review-1",
                                                   {"review_id":"review-1","score":90,"approved":True},
                                                   "approved",11,client=self.client))
        self.assertEqual(store.latest_plan_artifact("user-a","plan-1","quality_review",client=self.client)["status"],"approved")
        self.assertFalse(store.update_plan_artifact("user-b","plan-1","quality_review","review-1",
                                                    {}, "approved",12,client=self.client))


if __name__ == "__main__":
    unittest.main()
