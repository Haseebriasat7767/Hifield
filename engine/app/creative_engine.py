import json
from .providers import get_provider

SYSTEM_PROMPT = """You are Hifield, an original film-development and screenwriting engine.
Create distinctive, coherent, production-aware stories. Avoid generic filler and familiar
plot templates unless deliberately subverted. Respect the user's premise and constraints.
Return only a valid JSON object matching the requested keys. Do not claim that fictional
facts are real. Keep character motivations, chronology and cause-and-effect consistent."""

def build_story_package(data: dict) -> dict:
    provider = get_provider()
    output_contract = {
        "working_title": "string",
        "logline": "one compelling sentence",
        "theme": "central dramatic question or theme",
        "creative_identity": {"genre": "string", "tone": "string", "visual_language": "string"},
        "world_bible": {"rules": ["string"], "locations": [{"name": "string", "description": "string"}]},
        "characters": [{
            "name": "string", "role": "string", "want": "string", "need": "string",
            "flaw": "string", "backstory": "string", "arc": "string", "relationships": ["string"]
        }],
        "story_structure": {
            "act_one": [{"beat": "string", "description": "string"}],
            "act_two": [{"beat": "string", "description": "string"}],
            "act_three": [{"beat": "string", "description": "string"}]
        },
        "scene_outline": [{
            "scene_number": 1, "slugline": "INT./EXT. LOCATION - TIME",
            "purpose": "string", "action": "string", "characters": ["string"],
            "emotional_turn": "string", "continuity_notes": ["string"]
        }],
        "screenplay_sample": [{
            "slugline": "string", "action": "string",
            "dialogue": [{"character": "string", "line": "string"}]
        }],
        "continuity_ledger": ["facts that must remain consistent"],
        "production_notes": {"visual_challenges": ["string"], "sound_motifs": ["string"], "estimated_scope": "string"}
    }
    user_prompt = (
        "Develop a complete first-pass story package from this brief. Create a meaningful "
        "three-act progression, motivated character arcs, a scene-by-scene outline, and "
        "a short screenplay sample when requested. Make scenes filmable and give each a "
        "dramatic purpose. Do not silently change the premise. Clearly label assumptions.\n\n"
        f"CREATIVE BRIEF:\n{json.dumps(data, ensure_ascii=False, indent=2)}\n\n"
        f"REQUIRED JSON SHAPE (all keys required):\n{json.dumps(output_contract, ensure_ascii=False, indent=2)}"
    )
    return provider.generate_json(SYSTEM_PROMPT, user_prompt)
