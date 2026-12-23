"""Unified production and release readiness evaluation for Hifield plans.

The evaluator is deterministic and deliberately separates hard release gates
from advisory intelligence reports. It never approves a review or changes media.
"""
from __future__ import annotations

from typing import Any


REQUIRED_GATES = (
    ("continuity", "Continuity review"),
    ("technical_quality", "Technical visual quality review"),
    ("director", "Film director review"),
    ("audio_visual_sync", "Audio-visual synchronization review"),
)
ADVISORY_REVIEWS = (
    ("semantic_film", "Semantic film understanding"),
    ("story_intelligence", "Film-level story intelligence"),
    ("script_verification", "Script-to-film verification"),
    ("final_cut", "Dialogue-aware final-cut review"),
)


def _review_state(review: dict[str, Any] | None, current_manifest: Any) -> dict[str, Any]:
    if not review:
        return {"status": "not_run", "current": False, "approved": False}
    status = str(review.get("status") or "unknown")
    manifest = review.get("source_manifest")
    current = manifest is None or (current_manifest is not None and manifest == current_manifest)
    if not current and status == "approved":
        status = "stale"
    return {"status": status, "current": current,
            "approved": status == "approved" and current}


def build_release_readiness(
    plan_id: str,
    production: dict[str, Any],
    reviews: dict[str, dict[str, Any] | None],
    current_manifest: Any = None,
) -> dict[str, Any]:
    """Build an explainable release checklist from current production state."""
    expected = int(production.get("expected_shots") or 0)
    completed = int(production.get("completed_shots") or 0)
    shots_ready = bool(production.get("ready")) and expected > 0 and completed == expected
    blockers: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    gates: dict[str, dict[str, Any]] = {
        "shots": {"status": "complete" if shots_ready else "incomplete",
                  "current": True, "approved": shots_ready}
    }
    if not shots_ready:
        blockers.append({"code": "shots_incomplete",
                         "detail": f"{completed} of {expected} planned shots are complete."})
    for key, label in REQUIRED_GATES:
        state = _review_state(reviews.get(key), current_manifest)
        gates[key] = state
        if not state["approved"]:
            blockers.append({"code": key + "_" + state["status"],
                             "detail": label + " must be current and explicitly approved."})
    for key, label in ADVISORY_REVIEWS:
        review = reviews.get(key)
        state = _review_state(review, current_manifest)
        if review and not state["current"]:
            state["status"] = "stale"
        gates[key] = state
        if review and state["status"] not in {"approved", "complete", "passed"}:
            warnings.append({"code": key + "_" + state["status"],
                             "detail": label + " is advisory and does not independently block export."})
    for field, label in (("identity_references", "canonical character identity references"),
                         ("dialogue_assets", "dialogue assets")):
        count = int(production.get(field) or 0)
        if field == "identity_references" and count == 0:
            blockers.append({"code": "identity_references_missing",
                             "detail": "Add canonical identity references before continuity approval."})
        if field == "dialogue_assets" and count == 0:
            warnings.append({"code": "dialogue_assets_missing",
                             "detail": "No saved dialogue assets were found; confirm this is intentional."})
    ready = shots_ready and all(gates[key]["approved"] for key, _ in REQUIRED_GATES) and not any(
        item["code"] == "identity_references_missing" for item in blockers
    )
    ordered_stages = [
        {"id": "plan", "status": "complete" if expected else "not_started"},
        {"id": "shot_generation", "status": "complete" if shots_ready else "in_progress" if completed else "queued"},
        {"id": "audio", "status": "complete" if int(production.get("dialogue_assets") or 0) else "optional"},
        {"id": "continuity", "status": gates["continuity"]["status"]},
        {"id": "technical_qa", "status": gates["technical_quality"]["status"]},
        {"id": "director", "status": gates["director"]["status"]},
        {"id": "audio_visual_sync", "status": gates["audio_visual_sync"]["status"]},
        {"id": "export", "status": "ready" if ready else "blocked"},
    ]
    return {
        "format": "hifield_release_readiness_v1",
        "plan_id": plan_id,
        "status": "ready_for_export" if ready else "blocked",
        "ready_for_export": ready,
        "production": {"expected_shots": expected, "completed_shots": completed,
                       "missing_shots": production.get("missing_shots") or [],
                       "failed_shots": production.get("failed_shots") or []},
        "gates": gates,
        "stages": ordered_stages,
        "blockers": blockers,
        "warnings": warnings,
        "blocker_count": len(blockers),
        "warning_count": len(warnings),
        "source_manifest": current_manifest,
        "human_approval_required": True,
        "limitations": [
            "A ready result means required review records are current and approved; it does not certify artistic quality or guarantee a successful render.",
            "Semantic, story, script and final-cut reports are advisory and do not replace the mandatory continuity, technical quality, director and audio-visual synchronization approvals.",
            "The report does not modify footage, dialogue, edit decisions or review approvals."
        ]
    }
