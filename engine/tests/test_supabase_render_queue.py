from types import SimpleNamespace
import pytest

from app import supabase_render_queue as queue


class Query:
    def __init__(self, rows, table):
        self.rows, self.table = rows, table
        self.filters, self.operation, self.payload = [], "select", None
    def select(self, *_args): return self
    def insert(self, payload): self.operation, self.payload = "insert", payload; return self
    def update(self, payload): self.operation, self.payload = "update", payload; return self
    def eq(self, key, value): self.filters.append((key, "eq", value)); return self
    def lt(self, key, value): self.filters.append((key, "lt", value)); return self
    def limit(self, *_args): return self
    def execute(self):
        matches = list(self.rows.get(self.table, []))
        for key, op, value in self.filters:
            if op == "eq": matches = [r for r in matches if r.get(key) == value]
            else: matches = [r for r in matches if r.get(key, 0) < value]
        if self.operation == "insert":
            self.rows.setdefault(self.table, []).append(self.payload)
            matches = [self.payload]
        elif self.operation == "update":
            for row in matches: row.update(self.payload)
        return SimpleNamespace(data=matches)


class FakeClient:
    def __init__(self, rows=None, claim=None):
        self.rows = rows or {}
        self.claim = claim
        self.rpc_args = None
    def table(self, name): return Query(self.rows, name)
    def rpc(self, name, args):
        assert name == "claim_hifield_render_job"
        self.rpc_args = args
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=[self.claim] if self.claim else []))


def test_public_job_hides_worker_lease_and_payload():
    client = FakeClient({"render_jobs": [{
        "job_id": "j1", "owner_id": "alice", "payload": {"edl": {}},
        "attempts": 1, "lease_token": "secret", "lease_until": 123, "worker_id": "w1",
        "status": "processing",
    }]})
    result = queue.get_job("j1", "alice", client=client)
    assert result["job_id"] == "j1"
    assert "payload" not in result
    assert "lease_token" not in result
    assert "worker_id" not in result
    with pytest.raises(FileNotFoundError):
        queue.get_job("j1", "bob", client=client)


def test_claim_uses_atomic_database_rpc_and_returns_private_lease():
    client = FakeClient(claim={
        "job_id": "j1", "payload": {"edl": {"clips": []}},
        "attempts": 2, "lease_token": "lease-1",
    })
    result = queue.claim_next_job(client=client)
    assert result["job_id"] == "j1"
    assert result["lease_token"] == "lease-1"
    assert client.rpc_args["p_max_attempts"] >= 1
    assert client.rpc_args["p_lease_seconds"] >= 3601


def test_update_requires_current_lease_token():
    client = FakeClient({"render_jobs": [{
        "job_id": "j1", "lease_token": "current", "status": "processing",
    }]})
    with pytest.raises(queue.RenderQueueDatabaseError):
        queue.update_job({"job_id": "j1", "status": "succeeded"})
    queue.update_job({"job_id": "j1", "lease_token": "current", "status": "succeeded"})
    assert client.rows["render_jobs"][0]["lease_token"] is None
    with pytest.raises(queue.RenderQueueDatabaseError):
        queue.update_job({"job_id": "j1", "lease_token": "old", "status": "failed"})


def test_render_lease_heartbeat_extends_only_current_fencing_token(monkeypatch):
    client = FakeClient({"render_jobs": [{
        "job_id": "j1", "lease_token": "lease-1", "lease_until": 10,
    }]})
    monkeypatch.setattr(queue, "settings", SimpleNamespace(render_lease_seconds=3900))
    assert queue.renew_job_lease("j1", "lease-1", client=client) is True
    assert client.rows["render_jobs"][0]["lease_until"] > 10
    assert queue.renew_job_lease("j1", "stale-token", client=client) is False
