"""Plan-aware film assembly from completed autonomous shot jobs."""
from __future__ import annotations

from collections import defaultdict
from typing import Any
from urllib.parse import urlsplit


def _renderable_media_reference(value: Any) -> bool:
    """Accept local assets and private Supabase references resolved by the render worker."""
    if not isinstance(value, str) or not value:
        return False
    if value.startswith(("/media/", "supabase-object://")):
        return True
    parsed = urlsplit(value)
    return (parsed.scheme == "https" and bool(parsed.hostname)
            and parsed.hostname.endswith(".supabase.co")
            and parsed.path.startswith("/storage/v1/object/sign/")
            and bool(parsed.query))

_ALLOWED_TRANSITIONS = {"cut", "cross-dissolve", "fade-through-black", "dip-to-white"}


def inspect_plan_jobs(plan_id: str, rows: list[dict[str, Any]]) -> dict:
    jobs = []
    expected = {}
    statuses = defaultdict(int)
    sequence = []
    for row in rows:
        payload = row.get("payload") or {}
        if payload.get("plan_id") != plan_id:
            continue
        shot = payload.get("shot") or {}
        shot_id = str(shot.get("shot_id") or "")
        if not shot_id:
            continue
        expected[shot_id] = shot
        statuses[str(row.get("status") or "unknown")] += 1
        jobs.append(row)
        if not sequence:
            sequence = payload.get("assembly_sequence") or []
    completed = {}
    for row in jobs:
        result = row.get("result") or {}
        shot_id = str(result.get("shot_id") or (row.get("payload") or {}).get("shot", {}).get("shot_id") or "")
        if row.get("status") == "succeeded" and result.get("video_url"):
            completed[shot_id] = result
    missing = sorted(set(expected) - set(completed))
    failed = sorted(
        str((row.get("payload") or {}).get("shot", {}).get("shot_id"))
        for row in jobs if row.get("status") == "failed"
    )
    ordered_ids = [str(x.get("shot_id")) for x in sequence if isinstance(x, dict) and x.get("shot_id") in expected]
    ordered_ids += [sid for sid in expected if sid not in ordered_ids]
    return {
        "plan_id": plan_id,
        "expected_shots": len(expected),
        "completed_shots": len(completed),
        "missing_shots": missing,
        "failed_shots": failed,
        "job_counts": dict(statuses),
        "ordered_shot_ids": ordered_ids,
        "ready": bool(expected) and not missing,
        "audio_assets": {"dialogue": "not_generated", "music": "not_generated"},
        "continuity_review": "not_run",
    }


def build_plan_edl(
    plan_id: str,
    rows: list[dict[str, Any]],
    title: str = "Hifield Film",
    voice_assets: list[dict] | None = None,
    music_assets: list[dict] | None = None,
    width: int = 1920,
    height: int = 1080,
    fps: int = 24,
) -> dict:
    report = inspect_plan_jobs(plan_id, rows)
    if not report["expected_shots"]:
        raise ValueError("No shot jobs were found for this production plan.")
    if report["missing_shots"]:
        raise ValueError(
            "Film assembly is blocked until every shot succeeds. Missing: "
            + ", ".join(report["missing_shots"][:20])
        )
    result_by_id = {}
    shot_by_id = {}
    for row in rows:
        payload = row.get("payload") or {}
        result = row.get("result") or {}
        shot_id = str(result.get("shot_id") or (payload.get("shot") or {}).get("shot_id") or "")
        if row.get("status") == "succeeded" and result.get("video_url"):
            result_by_id[shot_id] = result
            shot_by_id[shot_id] = payload.get("shot") or {}
    sequence = []
    for row in rows:
        payload = row.get("payload") or {}
        if payload.get("plan_id") == plan_id and payload.get("assembly_sequence"):
            sequence = payload["assembly_sequence"]
            break
    order_by_id = {
        str(item.get("shot_id")): item
        for item in sequence if isinstance(item, dict) and item.get("shot_id")
    }
    clips = []
    cursor = 0.0
    for index, shot_id in enumerate(report["ordered_shot_ids"]):
        result = result_by_id[shot_id]
        shot = shot_by_id[shot_id]
        url = result.get("video_url")
        if not _renderable_media_reference(url):
            raise ValueError(f"Shot {shot_id} has no supported local or private Supabase video asset.")
        try:
            duration = max(0.1, min(float(result.get("duration_seconds") or shot.get("duration_seconds") or 5), 1800))
        except (TypeError, ValueError):
            duration = 5.0
        # The renderer interprets a clip's transition as the transition INTO
        # that clip, while the screenplay plan records transition_out on the
        # preceding shot. Shift the previous shot's editorial choice forward.
        previous_id = report["ordered_shot_ids"][index - 1] if index else None
        previous_shot = shot_by_id.get(previous_id, {}) if previous_id else {}
        previous_edit = order_by_id.get(previous_id, {}) if previous_id else {}
        transition = str(previous_edit.get("transition") or previous_shot.get("transition_out") or "cut")
        if transition not in _ALLOWED_TRANSITIONS:
            transition = "cut"
        clips.append({
            "id": shot_id, "order": index, "label": shot_id, "kind": "video",
            "url": url, "track": "V1", "start": round(cursor, 3),
            "duration": round(duration, 3), "trimIn": 0, "trimOut": 0,
            "volume": 0, "subtitle": "", "transition": transition,
        })
        cursor += duration
    audio_count = 0
    for kind, assets in (("dialogue", voice_assets or []), ("music", music_assets or [])):
        for index, asset in enumerate(assets):
            url = asset.get("url")
            if not _renderable_media_reference(url):
                raise ValueError(f"{kind.title()} asset {index + 1} must use a local or private Supabase media reference.")
            start = max(0.0, float(asset.get("start", 0)))
            duration = max(0.1, min(float(asset.get("duration", cursor)), 3600))
            audio_role = kind if kind == "dialogue" else str(asset.get("kind") or "music")
            if audio_role not in {"dialogue", "music", "sfx", "ambience"}:
                audio_role = kind
            clips.append({
                "id": str(asset.get("id") or f"{kind}-{index + 1}"),
                "order": len(clips), "label": str(asset.get("label") or audio_role.title()),
                "kind": "voice", "audio_role": audio_role, "url": url, "track": "A1",
                "start": start, "duration": duration, "trimIn": 0, "trimOut": 0,
                "volume": max(0, min(150, float(asset.get("volume", 100)))),
                "fadeIn": max(0, min(30, float(asset.get("fade_in", 0)))),
                "fadeOut": max(0, min(30, float(asset.get("fade_out", 0)))),
                "dialogue_ducking": bool(asset.get("dialogue_ducking", False)),
            })
            audio_count += 1
    return {
        "format": "HIFIELD_EDL_V1", "title": title[:160],
        "width": width, "height": height, "fps": fps,
        "clips": clips, "duration_seconds": round(cursor, 3),
        "tracks": {"video": 1, "audio": audio_count},
        "plan_id": plan_id,
        "assembly_report": {
            "shots": len(report["ordered_shot_ids"]),
            "audio_assets": audio_count,
            "dialogue_generated": bool(voice_assets),
            "music_generated": any(str(asset.get("kind") or "music") == "music" for asset in (music_assets or [])),
            "sfx_generated": any(str(asset.get("kind")) in {"sfx","ambience"} for asset in (music_assets or [])),
            "continuity_review": "not_run",
        },
    }
