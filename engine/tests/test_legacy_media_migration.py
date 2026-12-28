import importlib.util
import sqlite3
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "migrate_legacy_media.py"
spec = importlib.util.spec_from_file_location("migrate_legacy_media", SCRIPT)
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)


def test_collect_references_finds_owner_scoped_json_media_urls(tmp_path):
    database = tmp_path / "platform.sqlite3"
    with sqlite3.connect(database) as conn:
        conn.execute("CREATE TABLE plans (id TEXT, user_id TEXT, payload TEXT)")
        conn.execute(
            "INSERT INTO plans VALUES (?, ?, ?)",
            ("p1", "alice", '{"image":"/media/characters/alice/images/a.png","audio":"/media/characters/alice/audio/b.mp3"}'),
        )
        conn.execute(
            "INSERT INTO plans VALUES (?, ?, ?)",
            ("p2", "alice", '{"image":"/media/characters/alice/images/a.png"}'),
        )
    refs = migration.collect_references(database)
    assert len(refs) == 2
    image = next(item for item in refs if item["media_path"].endswith("a.png"))
    assert image["owner_id"] == "alice"
    assert image["source_tables"] == ["plans"]


def test_inventory_hashes_files_and_builds_owner_scoped_content_address(tmp_path):
    media = tmp_path / "media"
    asset = media / "characters" / "alice" / "images" / "cover.png"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"image-bytes")
    item = migration.inventory(
        [{"owner_id": "alice", "media_path": "characters/alice/images/cover.png", "source_tables": ["plans"]}],
        media,
    )[0]
    assert item["status"] == "ready"
    assert item["namespace"] == "images"
    assert item["size_bytes"] == len(b"image-bytes")
    assert item["object_key"].startswith("alice/images/legacy/sha256/")
    assert item["content_type"] == "image/png"


def test_inventory_marks_missing_files(tmp_path):
    item = migration.inventory(
        [{"owner_id": "alice", "media_path": "missing.mp4", "source_tables": ["jobs"]}],
        tmp_path,
    )[0]
    assert item["status"] == "missing_file"


def test_inventory_rejects_owner_mismatch_and_path_escape(tmp_path):
    media = tmp_path / "media"
    wrong = media / "characters" / "bob" / "images" / "secret.png"
    wrong.parent.mkdir(parents=True)
    wrong.write_bytes(b"private")
    items = migration.inventory([
        {"owner_id": "alice", "media_path": "characters/bob/images/secret.png", "source_tables": ["plans"]},
        {"owner_id": "alice", "media_path": "../outside.png", "source_tables": ["plans"]},
    ], media)
    assert items[0]["status"] == "owner_path_mismatch"
    assert items[1]["status"] == "path_escape"


def test_content_address_is_stable_for_idempotent_retries(tmp_path):
    media = tmp_path / "media"
    asset = media / "clip.mp4"
    media.mkdir()
    asset.write_bytes(b"same-content")
    reference = {"owner_id": "alice", "media_path": "clip.mp4", "source_tables": ["jobs"]}
    first = migration.inventory([reference], media)[0]
    second = migration.inventory([reference], media)[0]
    assert first["object_key"] == second["object_key"]
    assert first["sha256"] == second["sha256"]


def test_apply_uploads_verifies_remote_bytes_and_is_retry_safe(monkeypatch, tmp_path):
    import sys
    import types

    media = tmp_path / "media"
    media.mkdir()
    source = media / "clip.mp4"
    source.write_bytes(b"verified-media")
    item = migration.inventory(
        [{"owner_id": "alice", "media_path": "clip.mp4", "source_tables": ["jobs"]}],
        media,
    )[0]
    calls = []
    class Query:
        def select(self, *_args):
            return self
        def in_(self, *_args):
            return self
        def execute(self):
            return types.SimpleNamespace(data=[{"id": "alice"}])
    class Client:
        def table(self, _name):
            return Query()
    def upload(owner, namespace, filename, path, content_type):
        calls.append((owner, namespace, filename))
        return {"key": f"{owner}/{namespace}/{filename}"}
    def download(key, destination, max_bytes):
        destination = Path(destination)
        destination.write_bytes(source.read_bytes())
        return destination
    fake = types.ModuleType("app.supabase_storage")
    fake.get_supabase_client = lambda: Client()
    fake.upload_file = upload
    fake.download_object_to_file = download
    monkeypatch.setitem(sys.modules, "app.supabase_storage", fake)
    report = {}
    migration.apply_uploads([item], report)
    assert item["status"] == "uploaded_verified"
    assert report["uploaded_verified"] == 1
    assert calls == [("alice", "render-artifacts", f"legacy/sha256/{item['sha256']}.mp4")]


def test_apply_uploads_fails_closed_on_remote_hash_mismatch(monkeypatch, tmp_path):
    import sys
    import types

    source = tmp_path / "clip.mp4"
    source.write_bytes(b"original")
    item = migration.inventory(
        [{"owner_id": "alice", "media_path": "clip.mp4", "source_tables": ["jobs"]}],
        tmp_path,
    )[0]
    class Query:
        def select(self, *_args):
            return self
        def in_(self, *_args):
            return self
        def execute(self):
            return types.SimpleNamespace(data=[{"id": "alice"}])
    class Client:
        def table(self, _name):
            return Query()
    fake = types.ModuleType("app.supabase_storage")
    fake.get_supabase_client = lambda: Client()
    fake.upload_file = lambda owner, namespace, filename, path, content_type: {
        "key": f"{owner}/{namespace}/{filename}"
    }
    def corrupted_download(key, destination, max_bytes):
        destination = Path(destination)
        destination.write_bytes(b"corrupted")
        return destination
    fake.download_object_to_file = corrupted_download
    monkeypatch.setitem(sys.modules, "app.supabase_storage", fake)
    report = {}
    migration.apply_uploads([item], report)
    assert item["status"] == "upload_or_verify_failed"
    assert "SHA-256" in item["error"]
    assert report["uploaded_verified"] == 0


def test_inventory_reports_duplicate_content_and_orphan_files(tmp_path):
    media = tmp_path / "media"
    media.mkdir()
    first = media / "one.mp4"
    second = media / "two.mp4"
    orphan = media / "not-in-db.png"
    first.write_bytes(b"same-bytes")
    second.write_bytes(b"same-bytes")
    orphan.write_bytes(b"orphan")
    refs = [
        {"owner_id": "alice", "media_path": "one.mp4", "source_tables": ["jobs"]},
        {"owner_id": "alice", "media_path": "two.mp4", "source_tables": ["jobs"]},
    ]
    items = migration.inventory(refs, media)
    duplicates = [item for item in items if item["status"] == "duplicate_content"]
    assert len(duplicates) == 1
    assert duplicates[0]["duplicate_of"] == "one.mp4"
    orphan_items = migration.find_orphan_files(media, refs)
    assert len(orphan_items) == 1
    assert orphan_items[0]["status"] == "orphan_file"
    assert orphan_items[0]["media_path"] == "not-in-db.png"
