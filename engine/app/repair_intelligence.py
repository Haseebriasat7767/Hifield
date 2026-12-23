"""Turn quality findings into bounded, reviewable shot-repair briefs.

This layer prepares model-ready repair instructions; it never spends generation
credits or replaces source footage. A human explicitly chooses the repair path.
"""
from __future__ import annotations

import uuid
import json


def _prompt(shot: dict, finding: dict, timestamp: float, references: list[dict],
            previous_shot: dict | None, next_shot: dict | None) -> str:
    identity = ", ".join(str(item.get("name", "reference")) for item in references) or "the established shot identity"
    description = str(shot.get("description") or shot.get("action") or shot.get("prompt") or "the original shot")[:700]
    issue = str(finding.get("description") or finding.get("message") or finding.get("code") or "visual defect")[:500]
    recommendation = str(finding.get("recommendation") or "Correct only the identified defect.")[:500]
    boundaries = []
    if previous_shot:
        boundaries.append("Opening boundary should remain compatible with previous shot " + str(previous_shot.get("shot_id")))
    if next_shot:
        boundaries.append("Closing boundary should remain compatible with next shot " + str(next_shot.get("shot_id")))
    boundary_text = "; ".join(boundaries) if boundaries else "Preserve the original shot's composition and motion."
    return (
        "Repair this existing film shot, not redesign it. Preserve the original scene, camera framing, "
        "lens perspective, movement, lighting intent, performance, edit rhythm, and all unaffected details. "
        f"Canonical identity references: {identity}. Original shot context: {description}. "
        f"Target issue near {timestamp:.2f}s: {issue}. Repair direction: {recommendation}. "
        f"Continuity constraints: {boundary_text}. Do not introduce new objects, characters, costume changes, "
        "text, logos, or unrelated visual changes. Keep the original audio and timing where supported."
    )


def build_repair_tasks(plan_id: str, jobs: list[dict], quality_report: dict,
                       references: list[dict]) -> dict:
    ordered = sorted(jobs, key=lambda row: int((row.get("payload", {}).get("shot") or {}).get("order", 0)))
    by_id = {}
    for index, row in enumerate(ordered):
        shot = row.get("payload", {}).get("shot") or {}
        by_id[str(shot.get("shot_id") or row["id"])] = (index, row, shot)
    tasks = []
    for shot_report in quality_report.get("shots", []):
        shot_id = str(shot_report.get("shot_id") or "")
        match = by_id.get(shot_id)
        if not match:
            continue
        index, row, shot = match
        duration = float((row.get("result") or {}).get("duration_seconds") or
                         (shot_report.get("metadata") or {}).get("duration_seconds") or
                         shot.get("duration_seconds") or 5)
        findings = []
        for finding in shot_report.get("findings", []):
            if finding.get("severity") in ("critical", "warning"):
                findings.append({**finding, "source": finding.get("source", "technical")})
        semantic = shot_report.get("semantic_review") or {}
        for finding in semantic.get("findings", []):
            if finding.get("severity") == "warning":
                frame_index = max(0, min(2, int(finding.get("frame_index", 0) or 0)))
                findings.append({**finding, "source": finding.get("source", "semantic"),
                                 "timestamp_seconds": round(duration * (0.2, 0.5, 0.8)[frame_index], 2)})
        for finding in findings:
            if "timestamp_seconds" in finding:
                timestamp = max(0.0, min(duration, float(finding["timestamp_seconds"])))
            else:
                # Technical metrics are shot-wide; use the midpoint unless a sampled timestamp exists.
                timestamp = float(finding.get("timestamp", duration / 2))
            previous = None
            following = None
            if index > 0:
                prev = ordered[index - 1]
                prev_shot = prev.get("payload", {}).get("shot") or {}
                previous = {"shot_id": prev_shot.get("shot_id") or prev["id"],
                            "video_url": (prev.get("result") or {}).get("video_url")}
            if index + 1 < len(ordered):
                nxt = ordered[index + 1]
                next_shot = nxt.get("payload", {}).get("shot") or {}
                following = {"shot_id": next_shot.get("shot_id") or nxt["id"],
                             "video_url": (nxt.get("result") or {}).get("video_url")}
            tasks.append({
                "task_id": uuid.uuid4().hex,
                "plan_id": plan_id,
                "shot_id": shot_id,
                "source_job_id": row["id"],
                "source_video_url": (row.get("result") or {}).get("video_url"),
                "source_duration_seconds": duration,
                "target_timestamp_seconds": round(timestamp, 2),
                "target_window_seconds": [round(max(0, timestamp - 2), 2), round(min(duration, timestamp + 2), 2)],
                "finding": finding,
                "canonical_references": [{"name": item.get("name"), "reference_image_url": item.get("reference_image_url"),
                                          "entity_type": item.get("entity_type")} for item in references],
                "neighbor_context": {"previous": previous, "next": following},
                "repair_prompt": _prompt(shot, finding, timestamp, references, previous, following),
                "status": "prepared_for_human_review",
                "generation_submitted": False,
                "replacement_approved": False,
            })
    return {"plan_id": plan_id, "tasks_created": len(tasks), "tasks": tasks,
            "status": "prepared_for_human_review",
            "note": "Repair briefs are prepared only. No provider call, credit spend, or timeline replacement occurs until a future explicit generation action and human approval."}


def build_script_repair_tasks(plan_id: str, jobs: list[dict], script_report: dict,
                              references: list[dict]) -> dict:
    """Convert visual screenplay-fidelity gaps into existing human-gated repair tasks.

    Dialogue-only mismatches are intentionally excluded: the current Kling repair
    path preserves source audio, so it cannot correct spoken words.
    """
    if script_report.get("status") == "stale":
        raise ValueError("The screenplay verification report is stale.")
    shots_by_id = {
        str(item.get("shot_id")): item
        for item in (script_report.get("shot_verifications") or [])
        if item.get("shot_id")
    }
    replacements = script_report.get("targeted_replacement_shots") or []
    if not replacements:
        return {
            "plan_id": plan_id, "tasks_created": 0, "tasks": [],
            "excluded_dialogue_findings": [
                item for item in script_report.get("findings", [])
                if item.get("code") == "dialogue_deviation"
            ],
            "status": "no_visual_replacement_briefs",
            "note": "No visual replacement direction was supplied. Dialogue-only mismatches need audio replacement, not video repair.",
        }
    synthetic = {"shots": []}
    for item in replacements[:80]:
        shot_id = str(item.get("shot_id") or "")
        if not shot_id:
            continue
        reason = str(item.get("reason") or "Screenplay action or story deviation needs review.")[:700]
        direction = str(item.get("replacement_direction") or "").strip()[:1200]
        if not direction:
            continue
        severity = "critical" if str(item.get("priority", "")).lower() == "high" else "warning"
        finding = {
            "severity": severity, "source": "script_fidelity",
            "code": "script_fidelity_replacement",
            "description": reason,
            "recommendation": direction,
            "replacement_direction": direction,
        }
        synthetic["shots"].append({"shot_id": shot_id, "findings": [finding]})
    prepared = build_repair_tasks(plan_id, jobs, synthetic, references)
    for task in prepared["tasks"]:
        task["finding"]["source"] = "script_fidelity"
        task["finding"]["replacement_direction"] = task["finding"].get("recommendation", "")
        verification = shots_by_id.get(task["shot_id"], {})
        requirements = verification.get("script_requirements") or {}
        visual = verification.get("visual_verification") or {}
        task["script_verification_id"] = script_report.get("review_id")
        task["repair_prompt"] += (
            " Screenplay fidelity correction: "
            + str(task["finding"].get("replacement_direction", ""))[:1200]
            + " Required actions: "
            + "; ".join(str(x) for x in requirements.get("required_actions", [])[:10])
            + ". Required visible characters: "
            + "; ".join(str(x) for x in requirements.get("required_characters", [])[:10])
            + ". Character intentions: "
            + json.dumps(requirements.get("character_intentions", {}), ensure_ascii=False)[:700]
            + ". Verification uncertainty/evidence: "
            + str(visual.get("uncertainty") or visual.get("action_evidence") or "")[:500]
            + ". Preserve all unrelated story content and continuity."
        )
    return {
        "plan_id": plan_id, "tasks_created": len(prepared["tasks"]),
        "tasks": prepared["tasks"],
        "excluded_dialogue_findings": [
            item for item in script_report.get("findings", [])
            if item.get("code") == "dialogue_deviation"
        ],
        "status": "prepared_for_human_review" if prepared["tasks"] else "no_tasks",
        "note": "Script-fidelity repair tasks are prepared only. No provider call or credit spend occurs until you explicitly submit an individual task. Dialogue-only mismatches are excluded because this video repair path retains original audio.",
    }
