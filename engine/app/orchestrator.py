"""Creative production orchestration: one model call turns a film brief into a linked plan."""
from __future__ import annotations

import json
import uuid
from .creative_engine import SYSTEM_PROMPT
from .providers import get_provider

ORCHESTRATOR_SYSTEM = SYSTEM_PROMPT + """
You are also the production director and assistant editor for Hifield.
Design shootable coverage, not a list of unrelated pretty images. Every shot must
advance action, reveal information, or capture a motivated reaction. Preserve
screen direction, geography, character appearance, costume, props, chronology,
and lighting continuity. Never invent media URLs or claim generation is complete.
Return only JSON matching the requested structure.
"""

PLAN_SHAPE = {
    "creative_direction": {"visual_thesis": "string", "directing_strategy": "string", "edit_rhythm": "string"},
    "scenes": [{
        "scene_id": "string", "dramatic_intent": "string", "continuity_summary": ["string"],
        "shots": [{
            "shot_id": "string", "order": 1, "shot_size": "string", "camera_angle": "string",
            "camera_movement": "string", "lens_intent": "string", "duration_seconds": 5,
            "action_and_performance": "string", "lighting": "string", "generation_prompt": "string",
            "start_frame": "string", "end_frame": "string", "dialogue_sync": "string",
            "audio_cues": ["string"], "continuity_locks": ["string"], "transition_out": "cut"
        }]
    }],
    "sound_and_sync": {"dialogue_strategy": "string", "music_strategy": "string", "sync_notes": ["string"]},
    "assembly": {"sequence": [{"shot_id": "string", "order": 1, "transition": "cut", "editorial_intent": "string"}]},
    "continuity_review": {"checks": ["string"], "risks": ["string"], "human_review_gates": ["string"]}
}


def build_orchestration_plan(data: dict) -> dict:
    prompt = (
        "Create an end-to-end production blueprint for the supplied project. "
        "Turn every supplied scene into coherent, varied coverage. Choose shot count "
        "based on dramatic complexity, while respecting the requested runtime. "
        "Prompts must be directly usable by a video-generation adapter and describe "
        "subject, setting, action over time, camera, lighting, style and stable identity. "
        "Use supplied character/world canon as hard constraints. Do not fabricate asset IDs. "
        "Dialogue and sound cues must be linked to scene/shot timing; do not write dialogue "
        "that is absent from the supplied material. Every assembly entry must reference a "
        "shot_id that exists in scenes. Use pending markers for assets not yet generated.\n\n"
        f"PRODUCTION INPUT:\n{json.dumps(data, ensure_ascii=False, indent=2)}\n\n"
        f"REQUIRED JSON SHAPE:\n{json.dumps(PLAN_SHAPE, ensure_ascii=False, indent=2)}"
    )
    result = get_provider().generate_json(ORCHESTRATOR_SYSTEM, prompt)
    if not isinstance(result, dict) or not isinstance(result.get("scenes"), list):
        raise ValueError("The production model returned an invalid scene plan.")
    valid_ids = set()
    total = 0.0
    for scene_index, scene in enumerate(result["scenes"]):
        if not isinstance(scene, dict):
            raise ValueError("A generated scene entry is invalid.")
        scene_id = str(scene.get("scene_id") or data["scenes"][min(scene_index, len(data["scenes"])-1)]["scene_id"])
        scene["scene_id"] = scene_id
        shots = scene.get("shots")
        if not isinstance(shots, list) or not shots:
            raise ValueError(f"Scene {scene_id} has no shots.")
        for shot_index, shot in enumerate(shots):
            if not isinstance(shot, dict) or not str(shot.get("generation_prompt", "")).strip():
                raise ValueError(f"Scene {scene_id} contains a shot without a generation prompt.")
            shot_id = str(shot.get("shot_id") or f"{scene_id}-SH{shot_index+1:02d}")
            if shot_id in valid_ids:
                shot_id = f"{shot_id}-{uuid.uuid4().hex[:6]}"
            valid_ids.add(shot_id)
            shot["shot_id"] = shot_id
            shot["scene_id"] = scene_id
            shot["order"] = shot_index + 1
            try:
                duration = float(shot.get("duration_seconds", 5))
            except (TypeError, ValueError):
                duration = 5.0
            shot["duration_seconds"] = max(1.0, min(duration, 30.0))
            total += shot["duration_seconds"]
    # Rebuild assembly references from the authoritative shot list if the model
    # omits an edit entry or invents IDs; never allow phantom media references.
    supplied_assembly = (result.get("assembly") or {}).get("sequence", [])
    assembly_by_id = {str(x.get("shot_id")): x for x in supplied_assembly if isinstance(x, dict)}
    sequence = []
    order = 1
    for scene in result["scenes"]:
        for shot in scene["shots"]:
            entry = assembly_by_id.get(shot["shot_id"], {})
            sequence.append({
                "shot_id": shot["shot_id"], "order": order,
                "transition": str(entry.get("transition") or shot.get("transition_out") or "cut"),
                "editorial_intent": str(entry.get("editorial_intent") or shot.get("action_and_performance") or "Advance the scene.")
            })
            order += 1
    result.setdefault("assembly", {})["sequence"] = sequence
    result["summary"] = {
        "scene_count": len(result["scenes"]),
        "shot_count": len(valid_ids),
        "planned_duration_seconds": round(total, 2),
        "media_generated": False,
    }
    return result


def build_shot_job_payloads(plan: dict, project_id: str | None, plan_id: str, video_route: dict | None = None) -> list[dict]:
    jobs = []
    for scene in plan.get("scenes", []):
        for shot in scene.get("shots", []):
            jobs.append({
                "kind": "orchestrator_shot",
                "payload": {
                    "action": "video_generation_request",
                    "plan_id": plan_id,
                    "project_id": project_id,
                    "assembly_sequence": plan.get("assembly", {}).get("sequence", []),
                    "scene_id": scene.get("scene_id"),
                    "shot": shot,
                    "provider_route": video_route or {"configured": False, "selection": "not_configured"},
                    "status": "awaiting_worker_execution",
                    "note": "This is a queued generation request, not a generated video asset."
                }
            })
    return jobs
