import json
from .providers import get_provider
from .creative_engine import SYSTEM_PROMPT

TASKS = {
    "character_bible": (
        "Create a cast bible with distinct, psychologically coherent characters, motivations, "
        "contradictions, relationships, voice qualities, physical design notes and evolving arcs.",
        {"characters": [{"name": "string", "story_role": "string", "age_range": "string", "personality": ["string"], "external_goal": "string", "internal_need": "string", "fear": "string", "contradiction": "string", "backstory": "string", "arc": "string", "relationships": ["string"], "voice_profile": "string", "visual_identity": {"silhouette": "string", "face_and_hair": "string", "costume": "string", "signature_details": ["string"]}}], "continuity_rules": ["string"]}
    ),
    "world_bible": (
        "Design a coherent film world with geography, culture, history, technology or magic rules, "
        "social systems, visual motifs, locations and continuity constraints.",
        {"world_name": "string", "world_logline": "string", "rules": ["string"], "history": ["string"], "cultures": [{"name": "string", "values": ["string"], "conflicts": ["string"]}], "locations": [{"name": "string", "purpose": "string", "visual_description": "string", "sensory_details": ["string"], "story_function": "string"}], "props_and_symbols": ["string"], "visual_motifs": ["string"], "continuity_rules": ["string"]}
    ),
    "scene_breakdown": (
        "Break the story into a coherent, causally connected sequence of filmable scenes. "
        "Every scene must change information, emotion, conflict or action.",
        {"scenes": [{"scene_number": 1, "slugline": "INT./EXT. PLACE - TIME", "story_beat": "string", "purpose": "string", "characters": ["string"], "action_summary": "string", "conflict": "string", "emotional_turn": "string", "entry_state": "string", "exit_state": "string", "props": ["string"], "location": "string", "continuity_notes": ["string"]}]}
    ),
    "shot_design": (
        "Direct the supplied scenes into a practical shot list. Specify framing, lens intent, "
        "camera movement, composition, lighting, performance and transition logic.",
        {"shots": [{"shot_id": "string", "scene_number": 1, "shot_size": "string", "angle": "string", "camera_movement": "string", "lens_intent": "string", "composition": "string", "lighting": "string", "action_and_performance": "string", "duration_seconds": 5, "transition": "string", "continuity_constraints": ["string"]}]}
    ),
    "storyboard_prompts": (
        "Write precise, visually consistent storyboard frame prompts. Maintain character identity, "
        "costume, geography, screen direction and lighting continuity.",
        {"frames": [{"frame_id": "string", "scene_number": 1, "shot_id": "string", "image_prompt": "string", "composition": "string", "character_reference_notes": ["string"], "continuity_lock": ["string"], "negative_constraints": ["string"]}]}
    ),
    "voice_script": (
        "Prepare a voice and dialogue production script with speaker intent, emotional direction, "
        "pace, pauses, pronunciation notes and timing estimates. Do not imitate a real person's voice.",
        {"takes": [{"scene_number": 1, "speaker": "string", "dialogue": "string", "delivery": "string", "emotion": "string", "pace": "string", "pause_and_breath_notes": "string", "pronunciation": ["string"], "estimated_seconds": 4}], "narration": [{"text": "string", "delivery": "string"}]}
    ),
    "sound_plan": (
        "Create an original sound plan including ambience, foley, sound effects, music cues, "
        "silence and mix priorities. Describe rather than reproduce existing copyrighted music.",
        {"sound_cues": [{"scene_number": 1, "cue_type": "ambience|foley|sfx|music|silence", "description": "string", "in_point": "string", "out_point": "string", "intensity": "string", "mix_notes": "string"}], "recurring_motifs": ["string"], "mix_strategy": ["string"]}
    ),
    "video_prompts": (
        "Convert approved shot designs into model-agnostic video prompts. Describe subject, "
        "action, camera, environment, temporal progression and continuity. Avoid model-specific flags.",
        {"clips": [{"clip_id": "string", "scene_number": 1, "shot_id": "string", "duration_seconds": 5, "prompt": "string", "start_frame_description": "string", "motion_description": "string", "end_frame_description": "string", "camera_behavior": "string", "character_consistency": ["string"], "environment_consistency": ["string"], "avoid": ["string"]}]}
    ),
    "edit_decision_list": (
        "Create an editorial assembly plan from the supplied scene and clip information. "
        "Use only supplied asset identifiers; if absent, mark the asset as pending instead of inventing an ID.",
        {"sequence": [{"order": 1, "scene_number": 1, "clip_id": "PENDING", "track": "V1", "edit_type": "cut|dissolve|fade|hold", "duration_seconds": 5, "audio_cue": "string", "dialogue_sync_note": "string", "editorial_intent": "string"}], "transitions": ["string"], "subtitles_notes": ["string"], "final_mix_notes": ["string"], "missing_assets": ["string"]}
    ),
    "production_plan": (
        "Create a practical production plan with dependencies, asset requirements, risks, "
        "generation order and review gates. Do not claim any media has already been generated.",
        {"phases": [{"name": "string", "tasks": ["string"], "dependencies": ["string"], "required_assets": ["string"], "review_gate": "string"}], "risks": [{"risk": "string", "mitigation": "string"}], "asset_manifest": [{"asset_type": "string", "description": "string", "status": "not_started"}]}
    )
}

def run_studio_task(task: str, brief: dict, context: dict) -> dict:
    if task not in TASKS:
        raise ValueError(f"Unknown studio task: {task}")
    instruction, shape = TASKS[task]
    prompt = (
        f"WORKFLOW: {task}\nTASK: {instruction}\n\n"
        f"CREATIVE BRIEF:\n{json.dumps(brief, ensure_ascii=False, indent=2)}\n\n"
        f"PROJECT CONTEXT AND APPROVED INPUTS:\n{json.dumps(context, ensure_ascii=False, indent=2)}\n\n"
        "Return a complete, internally consistent first draft using this JSON structure. "
        "Do not fabricate supplied asset IDs, claim completed work, or silently contradict the brief. "
        "Use explicit pending markers for unknown production facts.\n"
        f"REQUIRED JSON SHAPE:\n{json.dumps(shape, ensure_ascii=False, indent=2)}"
    )
    return get_provider().generate_json(SYSTEM_PROMPT, prompt)
