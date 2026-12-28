from types import SimpleNamespace
import pytest
from app import supabase_database as repository


class Query:
    def __init__(self, table, rows):
        self.table_name, self.rows = table, rows
        self.filters, self.operation, self.payload = [], "select", None
    def select(self, *_args): return self
    def insert(self, payload): self.operation, self.payload = "insert", payload; return self
    def update(self, payload): self.operation, self.payload = "update", payload; return self
    def delete(self): self.operation = "delete"; return self
    def eq(self, key, value): self.filters.append((key, value)); return self
    def neq(self, key, value): self.filters.append((key, ("neq", value))); return self
    def limit(self, *_args): return self
    def order(self, *_args, **_kwargs): return self
    def execute(self):
        matches = [r for r in self.rows.get(self.table_name, [])
                   if all((r.get(k) != v[1] if isinstance(v, tuple) else r.get(k) == v)
                          for k, v in self.filters)]
        if self.operation == "insert":
            self.rows.setdefault(self.table_name, []).append(self.payload); matches = [self.payload]
        elif self.operation == "update":
            for row in matches: row.update(self.payload)
        elif self.operation == "delete":
            for row in matches: self.rows[self.table_name].remove(row)
        return SimpleNamespace(data=matches)


class FakeClient:
    def __init__(self, rows): self.rows = rows
    def table(self, name): return Query(name, self.rows)


def test_get_project_is_owner_scoped():
    client = FakeClient({"projects": [
        {"project_id": "p1", "owner_id": "alice", "title": "A"},
        {"project_id": "p1", "owner_id": "bob", "title": "B"},
    ]})
    assert repository.get_project("p1", "bob", client=client)["title"] == "B"
    with pytest.raises(FileNotFoundError):
        repository.get_project("p1", "mallory", client=client)


def test_project_list_is_owner_scoped():
    client = FakeClient({"projects": [
        {"project_id": "p1", "owner_id": "alice"}, {"project_id": "p2", "owner_id": "bob"}]})
    assert [p["project_id"] for p in repository.list_projects("alice", client=client)] == ["p1"]


def test_missing_owner_is_rejected():
    with pytest.raises(ValueError):
        repository.list_projects("", client=FakeClient({}))


def test_asset_insert_requires_owned_project():
    client = FakeClient({"projects": [{"project_id": "p1", "owner_id": "alice"}]})
    with pytest.raises(FileNotFoundError):
        repository.add_asset("p1", {"asset_type": "image", "name": "secret"}, "bob", client=client)
    assert client.rows.get("project_assets", []) == []


def test_continuity_update_and_delete_are_owner_scoped():
    client = FakeClient({
        "projects": [{"project_id": "p1", "owner_id": "alice"}],
        "continuity_facts": [{"project_id": "p1", "fact_id": "f1", "owner_id": "alice", "name": "Hero"}],
    })
    updated = repository.update_continuity_fact("p1", "f1", "alice", {"name": "Lead"}, client=client)
    assert updated["name"] == "Lead"
    with pytest.raises(FileNotFoundError):
        repository.update_continuity_fact("p1", "f1", "bob", {"name": "Intruder"}, client=client)
    assert repository.delete_continuity_fact("p1", "f1", "alice", client=client)["deleted"] is True
    with pytest.raises(FileNotFoundError):
        repository.delete_continuity_fact("p1", "f1", "alice", client=client)


def test_continuity_context_reads_only_canonical_facts_for_owner():
    client = FakeClient({
        "projects": [{"project_id": "p1", "owner_id": "alice"}],
        "continuity_facts": [
            {"project_id": "p1", "owner_id": "alice", "fact_id": "a", "status": "canon", "name": "A"},
            {"project_id": "p1", "owner_id": "alice", "fact_id": "b", "status": "proposed", "name": "B"},
            {"project_id": "p1", "owner_id": "bob", "fact_id": "c", "status": "canon", "name": "C"},
        ],
    })
    result = repository.continuity_context("p1", "alice", client=client)
    assert [fact["name"] for fact in result["canonical_facts"]] == ["A"]



def test_project_asset_get_and_delete_are_owner_scoped():
    client = FakeClient({
        "projects": [{"project_id": "p1", "owner_id": "alice"}],
        "project_assets": [
            {"project_id": "p1", "asset_id": "a1", "owner_id": "alice", "media_url": "alice/p1/a.png"},
            {"project_id": "p1", "asset_id": "a2", "owner_id": "bob", "media_url": "bob/p1/b.png"},
        ],
    })
    asset = repository.get_asset("p1", "a1", "alice", client=client)
    assert asset["media_url"] == "alice/p1/a.png"
    with pytest.raises(FileNotFoundError):
        repository.get_asset("p1", "a2", "alice", client=client)
    deleted = repository.delete_asset("p1", "a1", "alice", client=client)
    assert deleted["asset_id"] == "a1"
    assert [row["asset_id"] for row in client.rows["project_assets"]] == ["a2"]
    with pytest.raises(FileNotFoundError):
        repository.delete_asset("p1", "a2", "alice", client=client)
