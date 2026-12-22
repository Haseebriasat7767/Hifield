"""Cross-shot character re-identification using canonical visual profiles.

This is conservative visual matching, not biometric identification. It only
links clip-local object tracks to user-approved project character profiles.
"""
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import settings
from .motion_tracking import list_motion_tracking_reports
from .semantic_consistency import compare_semantic_identity, SemanticEvaluationError
from .visual_profiles import list_visual_profiles


def reidentify_project_tracks(project_id: str, max_comparisons: int = 80) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", str(project_id)):
        raise ValueError("Invalid project identifier.")
    profiles = [p for p in list_visual_profiles(project_id)
                if p.get("status") == "active" and p.get("entity_type") == "character"][:8]
    if not profiles:
        raise ValueError("Create at least one active character identity profile first.")
    reports = list_motion_tracking_reports(project_id)
    if not reports:
        raise ValueError("Run motion tracking on at least one clip first.")

    candidates = []
    for report in reports:
        for track in report.get("tracks", []):
            image_url = track.get("representative_image_url")
            if image_url:
                candidates.append({
                    "tracking_id": report.get("tracking_id"),
                    "video_url": report.get("video_url"),
                    "track_id": track.get("track_id"),
                    "class_name": track.get("class_name"),
                    "representative_image_url": image_url,
                    "first_seen_seconds": track.get("summary", {}).get("first_seen_seconds"),
                    "last_seen_seconds": track.get("summary", {}).get("last_seen_seconds"),
                    "observations": track.get("summary", {}).get("observations", 0),
                })
    candidates = candidates[:max_comparisons]
    assignments, uncertain, errors = [], [], []
    comparisons = 0
    for candidate in candidates:
        results = []
        for profile in profiles:
            try:
                result = compare_semantic_identity(
                    profile["reference_image_url"],
                    candidate["representative_image_url"],
                    profile["name"], profile.get("description", ""),
                    profile.get("visual_attributes", {})
                )
                comparisons += 1
                results.append({
                    "profile_id": profile["profile_id"],
                    "character_name": profile["name"],
                    "identity_match": result["identity_match"],
                    "confidence": result["confidence"],
                    "verdict": result["verdict"],
                    "rationale": result["rationale"],
                    "stable_traits_match": result["stable_traits_match"],
                    "differences": result["differences"],
                })
            except SemanticEvaluationError as exc:
                errors.append({"track": candidate, "message": str(exc)[:400]})
                break
        matched = [r for r in results if r["identity_match"] is True and r["confidence"] >= 75]
        matched.sort(key=lambda r: r["confidence"], reverse=True)
        row = {**candidate, "profile_comparisons": results}
        if len(matched) == 1:
            assignments.append({**row, "assigned_profile_id": matched[0]["profile_id"],
                                "assigned_character": matched[0]["character_name"],
                                "confidence": matched[0]["confidence"],
                                "status": "probable_match"})
        elif len(matched) > 1 and matched[0]["confidence"] - matched[1]["confidence"] >= 12:
            assignments.append({**row, "assigned_profile_id": matched[0]["profile_id"],
                                "assigned_character": matched[0]["character_name"],
                                "confidence": matched[0]["confidence"],
                                "status": "probable_match",
                                "note": "Top profile exceeded the next candidate by at least 12 confidence points."})
        else:
            uncertain.append({**row, "status": "needs_review",
                              "note": "No unique high-confidence canonical character match."})

    report = {
        "reidentification_id": uuid.uuid4().hex,
        "project_id": project_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "method": "vision-model comparison of representative track crops against canonical project character references",
        "profiles_considered": len(profiles),
        "reports_considered": len(reports),
        "tracks_considered": len(candidates),
        "comparisons": comparisons,
        "assignments": assignments,
        "needs_review": uncertain,
        "provider_errors": errors,
        "limitations": [
            "Matches are probabilistic visual suggestions and require human approval before being treated as canon.",
            "Only one best-confidence crop per clip-local track is compared; appearance changes, occlusion, low resolution and costumes can reduce reliability.",
            "This is not biometric face recognition and does not prove a person's identity.",
            "Only existing saved tracking reports are considered; reports beyond the comparison cap are deferred."
        ]
    }
    root = (Path(__file__).resolve().parent.parent / settings.media_dir / "reidentification_reports" / project_id).resolve()
    root.mkdir(parents=True, exist_ok=True)
    destination = root / (report["reidentification_id"] + ".json")
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["report_url"] = f"/media/reidentification_reports/{project_id}/{report['reidentification_id']}.json"
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
