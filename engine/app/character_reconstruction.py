"""Reference-guided 3D character reconstruction planning.

This module prepares a validated, provider-neutral reconstruction brief. It does
not claim to infer or generate a neural 3D asset; a compatible 3D model adapter
must consume the brief in a later integration.
"""
from __future__ import annotations

from typing import Any
import re

FORMAT = "hifield_character_reconstruction_v1"
VIEW_TYPES = {"front", "three_quarter", "left", "right", "back", "closeup", "full_body"}
VIEW_VALUE = {"front": 1.0, "three_quarter": 0.85, "left": 0.75, "right": 0.75, "back": 0.7, "closeup": 0.55, "full_body": 0.8}


def build_reconstruction_brief(
    character_name: str,
    references: list[dict[str, Any]],
    identity_profile: dict[str, Any] | None = None,
    target: str = "rigged_glb",
    style: str = "cinematic_stylized",
) -> dict[str, Any]:
    """Validate reference metadata and produce a traceable 3D reconstruction plan."""
    name = str(character_name or "").strip()
    if not name or len(name) > 120:
        raise ValueError("Character name must contain 1–120 characters.")
    if not 1 <= len(references) <= 12:
        raise ValueError("Provide between 1 and 12 character reference images.")
    if target not in {"rigged_glb", "blend", "static_glb"}:
        raise ValueError("Unsupported reconstruction target.")
    if style not in {"cinematic_stylized", "realistic", "toon", "photorealistic"}:
        raise ValueError("Unsupported reconstruction style.")

    normalized = []
    seen = set()
    for index, item in enumerate(references):
        url = str(item.get("image_url") or item.get("url") or "").strip()
        if not (url.startswith("/media/") or url.startswith("https://")):
            raise ValueError("Reference images must use a local /media/ path or HTTPS URL.")
        view = str(item.get("view") or "unspecified").strip().lower().replace("-", "_")
        if view not in VIEW_TYPES and view != "unspecified":
            raise ValueError(f"Unsupported reference view: {view}")
        key = (url, view)
        if key in seen:
            continue
        seen.add(key)
        normalized.append({
            "reference_id": str(item.get("id") or f"ref-{index+1}")[:80],
            "image_url": url,
            "view": view,
            "description": str(item.get("description") or "")[:500],
            "is_primary": bool(item.get("is_primary", index == 0)),
        })
    if not normalized:
        raise ValueError("At least one unique reference image is required.")

    views = {r["view"] for r in normalized}
    known = views & VIEW_TYPES
    coverage = round(min(1.0, sum(VIEW_VALUE[v] for v in known) / 3.0), 3)
    profile = identity_profile or {}
    stable_traits = profile.get("stable_traits", profile.get("visual_attributes", {}))
    if not isinstance(stable_traits, dict):
        stable_traits = {"description": str(stable_traits)[:1200]}
    stable_traits = {str(k)[:80]: str(v)[:500] for k, v in list(stable_traits.items())[:30]}
    missing = []
    if "front" not in views: missing.append("front")
    if not ({"left", "right", "three_quarter"} & views): missing.append("side_or_three_quarter")
    if "back" not in views: missing.append("back")
    if not any(v in views for v in ("full_body", "front")): missing.append("full_body")
    confidence = "low" if len(known) < 2 else "moderate" if coverage < 0.85 or missing else "higher_reference_coverage"
    return {
        "format": FORMAT,
        "character_name": name,
        "target": target,
        "style": style,
        "status": "brief_ready_not_reconstructed",
        "generation": {
            "mode": "provider_neutral_reference_guided",
            "geometry_backend": "not_configured",
            "requires_neural_3d_adapter": True,
            "requires_human_review": True,
        },
        "references": normalized,
        "reference_count": len(normalized),
        "view_coverage": {
            "known_views": sorted(known),
            "coverage_score": coverage,
            "missing_recommended_views": missing,
            "confidence": confidence,
        },
        "identity_locks": stable_traits,
        "reconstruction_requirements": {
            "preserve_face_identity": True,
            "preserve_costume_and_accessories": True,
            "preserve_body_proportions": True,
            "generate_uvs": True,
            "generate_pbr_materials": True,
            "generate_humanoid_rig": target == "rigged_glb",
            "smooth_skin_weights": target == "rigged_glb",
            "facial_expression_controls": target == "rigged_glb",
            "deliverables": ["source_mesh", "texture_maps", "material_manifest", "quality_report", target],
        },
        "quality_gates": [
            {"id": "identity_match", "check": "face shape, hairline, skin tone and stable identity traits"},
            {"id": "multi_view_consistency", "check": "silhouette and proportions agree across supplied views"},
            {"id": "topology", "check": "manifold mesh, usable edge flow and no severe self intersections"},
            {"id": "materials", "check": "UV coverage and PBR texture completeness"},
            {"id": "rig_deformation", "check": "joint coverage, normalized weights and deformation tests"},
            {"id": "facial_controls", "check": "jaw, blink, gaze and expression controls deform intended regions"},
        ],
        "recommended_additional_views": missing,
        "limitations": [
            "This output is a reconstruction brief, not generated geometry or a neural reconstruction.",
            "A compatible external 3D generation adapter and its credentials are not configured by this milestone.",
            "Single-view references cannot reliably establish unseen anatomy, costume details or back-side geometry.",
            "Automatic identity, topology and deformation scores must be validated against rendered turntables and human review.",
        ],
    }


def reconstruction_capabilities() -> dict[str, Any]:
    return {
        "brief_builder": True,
        "meshy_image_to_3d_adapter": True,
        "meshy_multi_image_to_3d_adapter": True,
        "meshy_humanoid_rigging_adapter": True,
        "reference_validation": True,
        "multi_view_coverage": True,
        "identity_locks": True,
        "neural_geometry_generation": True,
        "texture_generation": True,
        "production_skinning": False,
        "supported_targets": ["rigged_glb", "blend", "static_glb"],
    }
