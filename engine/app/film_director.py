"""Film-level editorial supervision and revision planning.

The deterministic pass is always available. Optional model notes are an enhancement,
not a prerequisite for producing a useful, auditable director report.
"""
from __future__ import annotations

from statistics import median
from typing import Any


def _text(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().split())


def build_director_report(
    plan_id: str,
    rows: list[dict[str, Any]],
    quality_report: dict | None = None,
    continuity_report: dict | None = None,
    audio_assets: list[dict] | None = None,
) -> dict:
    plan_rows = [row for row in rows if (row.get("payload") or {}).get("plan_id") == plan_id]
    expected = {}
    results = {}
    sequence = []
    for row in plan_rows:
        payload = row.get("payload") or {}
        shot = payload.get("shot") or {}
        sid = str(shot.get("shot_id") or "")
        if sid:
            expected[sid] = shot
            if not sequence:
                sequence = payload.get("assembly_sequence") or []
        result = row.get("result") or {}
        result_id = str(result.get("shot_id") or sid)
        if row.get("status") == "succeeded" and result.get("video_url"):
            results[result_id] = result
    order = [str(item.get("shot_id")) for item in sequence
             if isinstance(item, dict) and str(item.get("shot_id")) in results]
    order += [sid for sid in expected if sid in results and sid not in order]
    if not expected:
        raise ValueError("No production shots were found for this plan.")
    if len(order) != len(expected):
        raise ValueError("All planned shots must be generated before the director review.")

    shots = []
    durations = []
    for index, sid in enumerate(order):
        shot = expected[sid]
        result = results[sid]
        try:
            duration = max(0.1, float(result.get("duration_seconds") or shot.get("duration_seconds") or 5))
        except (TypeError, ValueError):
            duration = 5.0
        durations.append(duration)
        shots.append({
            "shot_id": sid, "order": index, "duration_seconds": round(duration, 3),
            "scene_id": str(shot.get("scene_id") or ""),
            "shot_size": str(shot.get("shot_size") or shot.get("shot_type") or ""),
            "camera_angle": str(shot.get("camera_angle") or ""),
            "camera_movement": str(shot.get("camera_movement") or ""),
            "action": str(shot.get("action") or shot.get("description") or ""),
            "dialogue_sync": str(shot.get("dialogue_sync") or ""),
            "transition_out": str(shot.get("transition_out") or ""),
            "video_url": result.get("video_url"),
        })

    typical = median(durations) if durations else 0
    findings = []
    def add(severity, category, title, detail, recommendation, shot_ids=None):
        findings.append({
            "id": f"director-{len(findings)+1:03d}", "severity": severity,
            "category": category, "title": title, "detail": detail,
            "recommendation": recommendation, "shot_ids": shot_ids or [],
        })

    for i, shot in enumerate(shots):
        sid, duration = shot["shot_id"], shot["duration_seconds"]
        if typical and duration > max(12, typical * 1.8):
            add("warning", "pacing", "Potentially overlong shot",
                f"{sid} runs {duration:.1f}s versus a {typical:.1f}s median shot.",
                "Check whether the shot sustains a meaningful action or emotional beat; trim or split if it stalls.", [sid])
        if typical and duration < min(1.0, typical * 0.28):
            add("warning", "pacing", "Very short shot",
                f"{sid} lasts {duration:.1f}s and may be difficult to read.",
                "Confirm the cut is intentional and the visual information lands before the next shot.", [sid])
        if shot["dialogue_sync"] and not (audio_assets or []):
            add("warning", "audio", "Dialogue cue has no attached voice asset",
                f"{sid} contains dialogue-sync direction but this plan has no saved dialogue asset.",
                "Generate or attach the intended dialogue take and verify its timeline position.", [sid])
        if i:
            prev = shots[i-1]
            if shot["shot_size"] and shot["shot_size"] == prev["shot_size"] and shot["camera_angle"] == prev["camera_angle"]:
                add("info", "visual_rhythm", "Repeated framing across adjacent shots",
                    f"{prev['shot_id']} and {sid} use the same shot size and camera angle.",
                    "Consider varying shot scale, angle or motivated camera movement unless the repetition is a deliberate visual motif.",
                    [prev["shot_id"], sid])
            if shot["scene_id"] and prev["scene_id"] and shot["scene_id"] != prev["scene_id"]:
                transition = _text(prev["transition_out"])
                if transition in {"", "cut", "hard cut"}:
                    add("info", "transitions", "Scene boundary uses a hard cut",
                        f"The edit moves from {prev['scene_id']} to {shot['scene_id']} without a specified transition.",
                        "Confirm the cut is intentional; consider a sound bridge, match cut or restrained dissolve when it improves story flow.",
                        [prev["shot_id"], sid])
    if not (audio_assets or []):
        add("warning", "soundtrack", "No soundtrack or effects assets attached",
            "The current production plan contains no saved dialogue, music or effects assets.",
            "Review the soundtrack plan and add only cues that support the story; silence can remain intentional.")
    if quality_report:
        for shot_report in quality_report.get("shots", []):
            for item in shot_report.get("findings", []):
                if item.get("severity") in {"critical", "warning"}:
                    add(item.get("severity"), "picture_quality",
                        f"Picture QA: {item.get('code', 'finding')}",
                        str(item.get("message") or "Visual QA raised a concern."),
                        str(item.get("recommendation") or "Review this shot in the visual quality report."),
                        [str(shot_report.get("shot_id") or "")])
    if continuity_report:
        for shot_report in continuity_report.get("shots", []):
            if shot_report.get("status") in {"warning", "flagged", "needs_review"}:
                add("warning", "continuity", "Continuity review needs attention",
                    str(shot_report.get("summary") or shot_report.get("status")),
                    "Inspect the continuity comparison and resolve or explicitly accept the finding.",
                    [str(shot_report.get("shot_id") or "")])

    severity_rank = {"critical": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda item: (severity_rank.get(item["severity"], 3), item["category"], item["id"]))
    critical = sum(item["severity"] == "critical" for item in findings)
    warnings = sum(item["severity"] == "warning" for item in findings)
    info = sum(item["severity"] == "info" for item in findings)
    total = sum(durations)
    return {
        "plan_id": plan_id, "status": "awaiting_human_approval",
        "review_type": "deterministic_film_level_director_pass",
        "film_runtime_seconds": round(total, 3), "shots_reviewed": len(shots),
        "median_shot_seconds": round(typical, 3), "critical_findings": critical,
        "warnings": warnings, "notes": info, "findings": findings,
        "shot_sequence": shots,
        "revision_plan": [
            {"priority": "P0" if item["severity"] == "critical" else "P1" if item["severity"] == "warning" else "P2",
             "category": item["category"], "action": item["recommendation"], "shot_ids": item["shot_ids"]}
            for item in findings
        ],
        "director_summary": (
            f"Reviewed {len(shots)} shots across {total:.1f} seconds. "
            f"Found {critical} critical items, {warnings} warnings and {info} editorial notes. "
            "This is an advisory cut review; it does not modify footage or replace human editorial judgement."
        ),
        "limitations": [
            "Pacing and repeated-framing checks are heuristic signals, not semantic understanding of the complete moving film.",
            "This pass reads shot-plan metadata and existing QA reports; it does not watch the assembled MP4 continuously.",
            "No shot is trimmed, reordered, regenerated or regraded automatically. Apply approved changes in the editor, then rerun release reviews.",
        ],
    }
