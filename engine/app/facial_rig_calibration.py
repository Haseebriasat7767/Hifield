"""Character-specific facial morph discovery and calibration manifests.

GLB morph names are structural evidence only: this cannot prove that a target
deforms the intended vertices or that its expression looks correct.
"""
from __future__ import annotations
import re
from typing import Any

ALIASES = {
 "jaw_open": ("jawopen","jaw_open","viseme_aa"),
 "mouth_wide": ("mouthwide","mouth_wide","viseme_ih"),
 "mouth_round": ("mouthround","mouth_round","viseme_ou"),
 "mouth_closed": ("mouthclosed","mouth_closed","viseme_mbp"),
 "mouth_pucker": ("mouthpucker","mouth_pucker"),
 "mouth_funnel": ("mouthfunnel","mouth_funnel"),
 "lip_press": ("mouthpress","lip_press","lipPress"),
 "teeth_show": ("teethshow","teeth_show"),
 "tongue_out": ("tongueout","tongue_out"),
 "lower_lip_down": ("mouthlowerdownleft","mouthlowerdownright","lower_lip_down"),
 "smile": ("smile","mouthsmileleft","mouthsmileright"),
 "frown": ("frown","mouthfrownleft","mouthfrownright"),
 "smirk": ("smirk",),
 "brow_raise": ("browraise","browinnerup"),
 "brow_furrow": ("browfurrow","browdownleft","browdownright"),
 "cheek_raise": ("cheekraise","cheeksquintleft","cheeksquintright"),
 "eye_squint": ("eyesquint","eyesquintleft","eyesquintright"),
 "eye_wide": ("eyewide","eyewideleft","eyewideright"),
 "nose_wrinkle": ("nosewrinkle","nosesneerleft","nosesneerright"),
 "upper_lip_raise": ("upperlipraise","mouthupperupleft","mouthupperupright"),
 "jaw_tension": ("jawtension",),
 "blink.L": ("blinkl","eyeblinkleft"),
 "blink.R": ("blinkr","eyeblinkright"),
}
CORE = ("jaw_open","mouth_wide","mouth_round","mouth_closed","smile","brow_raise","blink.L","blink.R")

def normalize(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name or "").casefold())

def calibrate_facial_rig(morph_names: list[str], profile: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(morph_names, list) or len(morph_names) > 4096:
        raise ValueError("Morph target names must be a list of at most 4096 entries.")
    names = []
    for value in morph_names:
        if not isinstance(value, str) or len(value) > 160:
            raise ValueError("Each morph target name must be a string of at most 160 characters.")
        if value.strip() and value not in names:
            names.append(value)
    profile = profile or {}
    if not isinstance(profile, dict) or len(profile) > 80:
        raise ValueError("Facial calibration profile must be a bounded object.")
    try:
        gain = float(profile.get("expression_gain", 1.0))
        left = float(profile.get("left_gain", 1.0))
        right = float(profile.get("right_gain", 1.0))
    except (TypeError, ValueError) as exc:
        raise ValueError("Calibration gains must be numeric.") from exc
    import math
    if any(not math.isfinite(v) or not 0 <= v <= 2 for v in (gain,left,right)):
        raise ValueError("Calibration gains must be between 0 and 2.")
    normalized = {}
    for name in names:
        normalized.setdefault(normalize(name), []).append(name)
    mappings, missing, ambiguous = {}, [], []
    for channel, aliases in ALIASES.items():
        matches = []
        for alias in aliases:
            matches.extend(normalized.get(normalize(alias), []))
        matches = list(dict.fromkeys(matches))
        if not matches:
            missing.append(channel)
            continue
        mappings[channel] = {"targets": matches, "gain": round(gain * (left if channel.endswith(".L") else right if channel.endswith(".R") else 1), 4)}
        if len(matches) > 1:
            ambiguous.append({"channel":channel,"candidates":matches})
    supported = len(mappings)
    core_missing = [channel for channel in CORE if channel not in mappings]
    return {
      "format":"hifield_facial_rig_calibration_v1",
      "status":"ready_for_preview" if not core_missing else "partial",
      "morph_target_count":len(names),
      "mapped_channel_count":supported,
      "coverage_percent":round(supported/len(ALIASES)*100,1),
      "core_coverage_percent":round((len(CORE)-len(core_missing))/len(CORE)*100,1),
      "mappings":mappings,"missing_channels":missing,"ambiguous_mappings":ambiguous,
      "core_missing_channels":core_missing,
      "profile":{"profile_id":str(profile.get("profile_id") or "")[:120] or None,
                 "expression_gain":gain,"left_gain":left,"right_gain":right},
      "limitations":["Name matching is heuristic; inspect actual deformations before approval.",
                     "Morph target ranges and vertex deformation are not encoded by this name-only report.",
                     "No source GLB or character asset is modified."]
    }
