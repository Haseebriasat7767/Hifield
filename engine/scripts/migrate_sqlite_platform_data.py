#!/usr/bin/env python3
"""Operator-controlled, resumable SQLite -> Supabase backfill.

Default mode is a read-only dry run. Use --apply only after the cutover
runbook's account reconciliation and backup steps are complete. This tool
never deletes or rewrites SQLite source data and never changes backend flags.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any

# SQLite source tables and their JSON payload columns. Non-payload columns are
# retained under payload. The source row's owner/plan/id/timestamps stay in the
# canonical Supabase envelope.
ARTIFACT_TABLES = {
    "plan_identity_refs": ("identity_reference", "profile_json"),
    "plan_continuity_reviews": ("continuity_review", "report_json"),
    "plan_quality_reviews": ("quality_review", "report_json"),
    "plan_director_reviews": ("director_review", "report_json"),
    "plan_semantic_reviews": ("semantic_review", "report_json"),
    "plan_story_intelligence": ("story_intelligence", "report_json"),
    "plan_script_verifications": ("script_verification", "report_json"),
    "plan_reactive_choreography": ("reactive_choreography", "report_json"),
    "plan_audio_assets": ("audio_asset", "asset_json"),
    "plan_dialogue_animations": ("dialogue_animation", "animation_json"),
    "plan_dialogue_acting": ("dialogue_acting", "acting_json"),
    "plan_audio_visual_sync": ("audio_visual_sync", "report_json"),
    "plan_visual_lip_sync_reports": ("visual_lip_sync_report", "report_json"),
    "plan_visual_lip_sync_corrections": ("visual_lip_sync_correction", "correction_json"),
    "plan_repair_tasks": ("repair_task", "task_json"),
    "plan_director_cuts": ("director_cut_version", "cut_json"),
    "plan_final_cut_reviews": ("final_cut_review", "report_json"),
    "plan_actor_animation_exports": ("actor_animation_export", "package_json"),
    "character_reconstruction_briefs": ("character_reconstruction_brief", "brief_json"),
    "character_reconstruction_generations": ("character_reconstruction_generation", "generation_json"),
    "character_rig_generations": ("character_rig_generation", "generation_json"),
}

CHARACTER_TABLES = {
    "character_reconstruction_briefs",
    "character_reconstruction_generations",
    "character_rig_generations",
}
CHARACTER_PLAN = "__character_reconstruction__"


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (dict, list, int, float, bool)):
        return value
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return value


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _rows(conn: sqlite3.Connection, table: str) -> list[dict[str, Any]]:
    conn.row_factory = sqlite3.Row
    return [dict(r) for r in conn.execute(f'SELECT * FROM "{table}" ORDER BY rowid')]


def _artifact_record(table: str, row: dict[str, Any]) -> dict[str, Any]:
    artifact_type, json_column = ARTIFACT_TABLES[table]
    if not all(row.get(k) is not None for k in ("id", "user_id", "created_at")):
        raise ValueError(f"{table} contains a row missing id, user_id or created_at")
    if table not in CHARACTER_TABLES and not row.get("plan_id"):
        raise ValueError(f"{table} contains a row missing plan_id")
    payload: dict[str, Any] = {}
    for key, value in row.items():
        if key in {"id", "user_id", "plan_id", "created_at", "updated_at", "status"}:
            continue
        payload[key] = _json_value(value)
    record = {
        "id": str(row["id"]),
        "user_id": str(row["user_id"]),
        "plan_id": CHARACTER_PLAN if table in CHARACTER_TABLES else str(row["plan_id"]),
        "artifact_type": artifact_type,
        "payload": payload,
        "status": str(row.get("status") or "active"),
        "created_at": float(row["created_at"]),
        "updated_at": float(row.get("updated_at") or row["created_at"]),
    }
    # Ensure the primary JSON payload is represented as structured JSON, while
    # retaining the original sibling columns (approval, manifests, kind, etc.).
    if json_column in payload:
        payload[json_column] = _json_value(payload[json_column])
    return record


def _platform_record(table: str, row: dict[str, Any]) -> dict[str, Any]:
    if table == "usage":
        return {
            "id": str(row["id"]), "user_id": row.get("user_id"),
            "project_id": row.get("project_id"), "task": row["task"],
            "provider": row["provider"], "model": row["model"],
            "units": float(row["units"]), "unit_type": row["unit_type"],
            "cost_usd": float(row.get("cost_usd") or 0),
            "credits": float(row.get("credits") or 0),
            "created_at": float(row["created_at"]),
            "metadata": _json_value(row.get("metadata") or "{}") or {},
        }
    record = {
        "id": str(row["id"]), "user_id": str(row["user_id"]),
        "kind": row["kind"], "payload": _json_value(row.get("payload") or "{}") or {},
        "status": row["status"], "attempts": int(row.get("attempts") or 0),
        "created_at": float(row["created_at"]),
        "updated_at": float(row.get("updated_at") or row["created_at"]),
        "lease_until": row.get("lease_until"),
        "result": _json_value(row.get("result")) if row.get("result") else None,
        "error": row.get("error"), "lease_token": None,
    }
    if record["status"] == "running":
        raise ValueError(
            f"Job {record['id']} is running. Reconcile its provider task and stop "
            "workers before migrating queues; no automatic requeue is safe."
        )
    return record


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqlite", type=Path, default=Path("engine/generated/platform.sqlite3"))
    parser.add_argument("--include-jobs", action="store_true", help="also backfill jobs after worker shutdown")
    parser.add_argument("--include-usage", action="store_true", help="also backfill usage metering")
    parser.add_argument("--apply", action="store_true", help="write to Supabase; default is dry-run")
    parser.add_argument("--batch-size", type=int, default=100)
    args = parser.parse_args()
    if args.batch_size < 1 or args.batch_size > 500:
        parser.error("--batch-size must be between 1 and 500")
    if not args.sqlite.is_file():
        parser.error(f"SQLite database not found: {args.sqlite}")

    conn = sqlite3.connect(f"file:{args.sqlite.resolve()}?mode=ro", uri=True)
    try:
        available = _tables(conn)
        report: dict[str, int] = {}
        artifact_rows: list[dict[str, Any]] = []
        for table in ARTIFACT_TABLES:
            if table not in available:
                continue
            rows = _rows(conn, table)
            artifact_rows.extend(_artifact_record(table, row) for row in rows)
            report[table] = len(rows)

        usage_rows = _rows(conn, "usage") if args.include_usage and "usage" in available else []
        job_rows = _rows(conn, "jobs") if args.include_jobs and "jobs" in available else []
        usage_records = [_platform_record("usage", row) for row in usage_rows]
        job_records = [_platform_record("jobs", row) for row in job_rows]
        report["usage"] = len(usage_records)
        report["jobs"] = len(job_records)
    finally:
        conn.close()

    print(json.dumps({
        "mode": "apply" if args.apply else "dry-run",
        "source": str(args.sqlite.resolve()),
        "source_sha256": _sha256(args.sqlite),
        "tables": report,
        "artifact_records": len(artifact_rows),
        "usage_records": len(usage_records),
        "job_records": len(job_records),
        "target": "Supabase hifield_plan_artifacts / hifield_platform_usage / hifield_platform_jobs",
        "notes": [
            "No SQLite rows or media files are deleted or modified.",
            "Signed URLs are not promoted to permanent object references.",
            "Media object transfer and reference rewriting are intentionally a separate verified phase.",
            "Account IDs must be reconciled with hifield_users before --apply.",
            "Running jobs abort queue backfill; reconcile provider tasks and stop workers first.",
            "This tool does not set HIFIELD_SQLITE_MIGRATION_VERIFIED or change backend flags."
        ],
    }, indent=2))

    if not args.apply:
        return 0

    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from app.supabase_storage import get_supabase_client
        client = get_supabase_client()
        if client is None:
            raise RuntimeError("Supabase is not configured; set server-side credentials in the environment.")
        owners = sorted({r["user_id"] for r in artifact_rows + job_records if r.get("user_id")})
        owners += sorted({r["user_id"] for r in usage_records if r.get("user_id")})
        for offset in range(0, len(owners), args.batch_size):
            batch = owners[offset:offset + args.batch_size]
            found = client.table("hifield_users").select("id").in_("id", batch).execute()
            known = {str(row["id"]) for row in (found.data or [])}
            missing = sorted(set(batch) - known)
            if missing:
                raise RuntimeError(f"Unreconciled owner IDs; refusing migration: {missing[:20]}")

        def upsert(table: str, rows: list[dict[str, Any]], conflict: str) -> int:
            count = 0
            for offset in range(0, len(rows), args.batch_size):
                batch = rows[offset:offset + args.batch_size]
                if batch:
                    client.table(table).upsert(batch, on_conflict=conflict).execute()
                    count += len(batch)
            return count

        migrated = {
            "artifacts": upsert("hifield_plan_artifacts", artifact_rows,
                                "user_id,plan_id,artifact_type,id"),
            "usage": upsert("hifield_platform_usage", usage_records, "id"),
            "jobs": upsert("hifield_platform_jobs", job_records, "id"),
        }
        print(json.dumps({"applied": migrated, "completed_at": time.time()}, indent=2))
    except Exception as exc:
        print(f"Migration stopped safely: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
