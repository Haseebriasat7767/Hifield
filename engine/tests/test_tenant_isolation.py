import pytest

from app import projects


def test_project_records_are_account_scoped(tmp_path, monkeypatch):
    monkeypatch.setattr(projects, "DB_PATH", tmp_path / "projects.sqlite3")
    projects.initialize_projects()

    alice = projects.create_project({"title": "Alice film"}, user_id="alice")
    bob = projects.create_project({"title": "Bob film"}, user_id="bob")

    assert projects.project_owned_by(alice["project_id"], "alice")
    assert not projects.project_owned_by(alice["project_id"], "bob")
    assert projects.project_owned_by(bob["project_id"], "bob")
    assert [p["title"] for p in projects.list_projects("alice")] == ["Alice film"]
    assert [p["title"] for p in projects.list_projects("bob")] == ["Bob film"]


def test_legacy_unowned_projects_are_not_claimed_by_any_account(tmp_path, monkeypatch):
    monkeypatch.setattr(projects, "DB_PATH", tmp_path / "projects.sqlite3")
    projects.initialize_projects()
    with projects._db() as db:
        db.execute(
            """INSERT INTO projects
            (project_id,title,description,genre,format,status,data,created_at,updated_at)
            VALUES('legacy','Legacy','','Drama','Feature film','development','{}',1,1)"""
        )

    assert not projects.project_owned_by("legacy", "alice")
    assert projects.list_projects("alice") == []
