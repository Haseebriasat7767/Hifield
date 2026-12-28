#!/usr/bin/env python3
"""Inventory and optionally copy legacy /media files into private Supabase Storage.

Dry-run is the default. This tool never rewrites database references or deletes
local files. Object keys are content-addressed so interrupted runs are safe to
repeat. Run only against a frozen, backed-up SQLite database.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

MEDIA_REF = re.compile(r"/media/([^\s\"'<>]+)")
MEDIA_SUFFIXES = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".glb", ".gltf"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _tables(conn: sqlite3.Connection) -> list[str]:
    return [row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )]


def _walk_strings(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk_strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_strings(child)
    elif isinstance(value, str):
        yield value


def _row_media_refs(row: dict) -> set[str]:
    found: set[str] = set()
    for value in row.values():
        candidates = [value]
        if isinstance(value, str) and value[:1] in {"{", "["}:
            try:
                candidates.extend(_walk_strings(json.loads(value)))
            except (ValueError, TypeError):
                pass
        for candidate in candidates:
            if isinstance(candidate, str):
                found.update(unquote(match.group(1).split("?", 1)[0].split("#", 1)[0])
                             for match in MEDIA_REF.finditer(candidate))
    return found


def collect_references(sqlite_path: Path) -> list[dict]:
    """Collect media URLs and their row owner without assuming one artifact schema."""
    conn = sqlite3.connect(f"file:{sqlite_path.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    refs: dict[tuple[str, str], list[str]] = {}
    try:
        for table in _tables(conn):
            columns = [row["name"] for row in conn.execute(f'PRAGMA table_info("{table}")')]
            owner_col = next((name for name in ("user_id", "owner_id") if name in columns), None)
            if not owner_col:
                continue
            # Table/column names originate from SQLite metadata, not user input.
            for row in conn.execute(f'SELECT * FROM "{table}"'):
                record = dict(row)
                owner = str(record.get(owner_col) or "").strip()
                if not owner:
                    continue
                for ref in _row_media_refs(record):
                    refs.setdefault((owner, ref), []).append(table)
    finally:
        conn.close()
    return [
        {"owner_id": owner, "media_path": path, "source_tables": sorted(set(tables))}
        for (owner, path), tables in sorted(refs.items())
    ]


def resolve_local_file(media_root: Path, media_path: str) -> tuple[Path | None, str | None]:
    """Resolve /media-relative path and reject traversal or symlink escapes."""
    root = media_root.resolve()
    candidate = (root / media_path).resolve()
    if candidate == root or root not in candidate.parents:
        return None, "path_escape"
    if not candidate.is_file():
        return None, "missing_file"
    return candidate, None


def storage_namespace(media_path: str, owner_id: str) -> str:
    parts = Path(media_path).parts
    if len(parts) >= 3 and parts[0] == "characters" and parts[1] == owner_id:
        if parts[2] in {"images", "audio"}:
            return parts[2]
        return "character-library"
    if parts and parts[0] == "images":
        return "images"
    if parts and parts[0] == "audio":
        return "audio"
    # Generic legacy video, render and project media is stored in the namespace
    # already accepted by private render/worker download validators.
    return "render-artifacts"


def inventory(references: list[dict], media_root: Path) -> list[dict]:
    results = []
    seen_content: dict[tuple[str, str, str, str], str] = {}
    for ref in references:
        owner = ref["owner_id"]
        media_path = ref["media_path"].replace("\\", "/").lstrip("/")
        local_path, error = resolve_local_file(media_root, media_path)
        item = {**ref, "media_path": media_path, "status": error or "ready"}
        if local_path:
            # Owner-bearing legacy character paths must not cross account boundaries.
            parts = Path(media_path).parts
            if len(parts) >= 2 and parts[0] == "characters" and parts[1] != owner:
                item["status"] = "owner_path_mismatch"
            else:
                digest = sha256_file(local_path)
                suffix = local_path.suffix.lower()
                namespace = storage_namespace(media_path, owner)
                object_key = f"{owner}/{namespace}/legacy/sha256/{digest}{suffix}"
                item.update({
                    "local_path": str(local_path),
                    "size_bytes": local_path.stat().st_size,
                    "sha256": digest,
                    "content_type": mimetypes.guess_type(local_path.name)[0] or "application/octet-stream",
                    "namespace": namespace,
                    "object_key": object_key,
                })
                duplicate_key = (owner, namespace, digest, suffix)
                if duplicate_key in seen_content:
                    item["status"] = "duplicate_content"
                    item["duplicate_of"] = seen_content[duplicate_key]
                else:
                    seen_content[duplicate_key] = ref["media_path"]
        results.append(item)
    return results


def find_orphan_files(media_root: Path, references: list[dict]) -> list[dict]:
    """Report local files not referenced by owner-scoped SQLite rows; never upload."""
    referenced = {item["media_path"] for item in references}
    orphans = []
    for path in media_root.resolve().rglob("*"):
        if not path.is_file() or path.suffix.lower() not in MEDIA_SUFFIXES:
            continue
        relative = path.relative_to(media_root.resolve()).as_posix()
        if relative not in referenced:
            orphans.append({
                "owner_id": None,
                "media_path": relative,
                "status": "orphan_file",
                "local_path": str(path),
                "size_bytes": path.stat().st_size,
            })
    return orphans


def apply_uploads(items: list[dict], batch_report: dict) -> None:
    from app.supabase_storage import (
        get_supabase_client, upload_file, download_object_to_file,
    )
    client = get_supabase_client()
    if client is None:
        raise RuntimeError("Supabase Storage is not configured.")
    owners = sorted({item["owner_id"] for item in items if item["status"] == "ready"})
    for offset in range(0, len(owners), 100):
        batch = owners[offset:offset + 100]
        response = client.table("hifield_users").select("id").in_("id", batch).execute()
        known = {str(row["id"]) for row in (response.data or [])}
        missing = sorted(set(batch) - known)
        if missing:
            raise RuntimeError(f"Owner IDs are not reconciled in hifield_users: {missing[:20]}")

    verified = 0
    for item in items:
        if item["status"] != "ready":
            continue
        local_path = Path(item["local_path"])
        # Recheck immediately before transfer to detect source changes after inventory.
        if local_path.stat().st_size != item["size_bytes"] or sha256_file(local_path) != item["sha256"]:
            item["status"] = "source_changed"
            continue
        try:
            uploaded = upload_file(
                item["owner_id"], item["namespace"],
                f"legacy/sha256/{item['sha256']}{local_path.suffix.lower()}",
                local_path, item["content_type"],
            )
            if uploaded.get("key") != item["object_key"]:
                raise RuntimeError("Storage adapter returned an unexpected object key.")
            with tempfile.TemporaryDirectory(prefix="hifield-media-verify-") as temp:
                downloaded = download_object_to_file(
                    item["object_key"], Path(temp) / local_path.name,
                    max_bytes=max(item["size_bytes"], 1),
                )
                if downloaded.stat().st_size != item["size_bytes"] or sha256_file(downloaded) != item["sha256"]:
                    raise RuntimeError("Remote object failed size/SHA-256 verification.")
            item["status"] = "uploaded_verified"
            verified += 1
        except Exception as exc:
            item["status"] = "upload_or_verify_failed"
            item["error"] = str(exc)[:300]
    batch_report["uploaded_verified"] = verified


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", type=Path, default=Path("generated/platform.sqlite3"))
    parser.add_argument("--media-root", type=Path, default=Path(os.getenv("HIFIELD_MEDIA_DIR", "generated")))
    parser.add_argument("--apply", action="store_true", help="upload and verify; default is read-only inventory")
    parser.add_argument("--report", type=Path, help="optional JSON report output path")
    args = parser.parse_args()
    if not args.sqlite.is_file():
        parser.error(f"SQLite database not found: {args.sqlite}")
    if not args.media_root.is_dir():
        parser.error(f"Media directory not found: {args.media_root}")

    references = collect_references(args.sqlite)
    items = inventory(references, args.media_root)
    orphan_items = find_orphan_files(args.media_root, references)
    items.extend(orphan_items)
    report = {
        "mode": "apply" if args.apply else "dry-run",
        "source_sqlite": str(args.sqlite.resolve()),
        "media_root": str(args.media_root.resolve()),
        "reference_count": len(references),
        "orphan_file_count": len(orphan_items),
        "status_counts": {},
        "items": items,
        "notes": [
            "No database references are rewritten and no local files are deleted.",
            "Objects use owner-scoped content-addressed keys; reruns are idempotent.",
            "Only references found in SQLite rows with user_id/owner_id are eligible for transfer.",
            "Unreferenced local files are listed as orphan_file and are never uploaded automatically.",
            "A verified upload is not a cutover: update references only in a separately approved migration.",
        ],
    }
    if args.apply:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        apply_uploads(items, report)
    for item in items:
        report["status_counts"][item["status"]] = report["status_counts"].get(item["status"], 0) + 1
    rendered = json.dumps(report, indent=2)
    print(rendered)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    return 0 if all(item["status"] in {"ready", "uploaded_verified", "duplicate_content"} for item in items) else 2


if __name__ == "__main__":
    raise SystemExit(main())
