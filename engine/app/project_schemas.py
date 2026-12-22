"""Request contracts for persistent project records."""
from typing import Literal
from pydantic import BaseModel, Field


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)
    genre: str = Field(default="Drama", max_length=80)
    format: str = Field(default="Feature film", max_length=80)
    data: dict = Field(default_factory=dict)


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    genre: str | None = Field(default=None, max_length=80)
    format: str | None = Field(default=None, max_length=80)
    status: Literal["development", "pre-production", "production", "post-production", "completed", "archived"] | None = None
    data: dict | None = None


class ProjectAssetCreate(BaseModel):
    asset_type: Literal["character", "world", "scene", "shot", "storyboard", "image", "video", "audio", "document", "render", "other"]
    name: str = Field(min_length=1, max_length=200)
    media_url: str = Field(default="", max_length=2000)
    metadata: dict = Field(default_factory=dict)


class ContinuityFactCreate(BaseModel):
    entity_type: Literal["character", "location", "prop", "costume", "vehicle", "creature", "world_rule", "relationship", "other"]
    name: str = Field(min_length=1, max_length=160)
    canonical_description: str = Field(min_length=1, max_length=5000)
    attributes: dict = Field(default_factory=dict)
    status: Literal["canon", "proposed", "retired"] = "canon"
    source: str = Field(default="manual", max_length=120)


class ContinuityFactUpdate(BaseModel):
    entity_type: Literal["character", "location", "prop", "costume", "vehicle", "creature", "world_rule", "relationship", "other"] | None = None
    name: str | None = Field(default=None, min_length=1, max_length=160)
    canonical_description: str | None = Field(default=None, min_length=1, max_length=5000)
    attributes: dict | None = None
    status: Literal["canon", "proposed", "retired"] | None = None
    source: str | None = Field(default=None, max_length=120)


class VisualCompareRequest(BaseModel):
    reference_url: str = Field(min_length=8, max_length=2000)
    candidate_url: str = Field(min_length=8, max_length=2000)
    entity_name: str = Field(default="Visual asset", max_length=160)


class VisualIdentityProfileCreate(BaseModel):
    entity_type: Literal["character", "costume", "prop", "location", "vehicle", "creature", "other"]
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=3000)
    reference_image_url: str = Field(min_length=8, max_length=2000)
    visual_attributes: dict = Field(default_factory=dict)

class VisualIdentityProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=3000)
    reference_image_url: str | None = Field(default=None, min_length=8, max_length=2000)
    visual_attributes: dict | None = None
    status: Literal["active", "archived"] | None = None

class VisualIdentityCheckRequest(BaseModel):
    candidate_image_url: str = Field(min_length=8, max_length=2000)


class VideoContinuityScanRequest(BaseModel):
    video_url: str = Field(min_length=8, max_length=2000)
    sample_interval_seconds: int = Field(default=2, ge=1, le=30)
    similarity_threshold: int = Field(default=65, ge=1, le=99)


class ShotRepairRequest(BaseModel):
    profile_id: str = Field(min_length=1, max_length=100)
    scan_id: str = Field(min_length=1, max_length=100)
    frame_index: int = Field(ge=0, le=29)
    timestamp_seconds: float = Field(ge=0, le=900)
    prompt: str = Field(min_length=8, max_length=3900)
    duration_seconds: int = Field(default=5, ge=3, le=15)
    aspect_ratio: Literal["16:9", "9:16", "1:1"] = "16:9"


class ShotRepairEvaluationRequest(BaseModel):
    scan_id: str = Field(min_length=1, max_length=100)
    profile_id: str = Field(min_length=1, max_length=100)
    replacement_video_url: str = Field(min_length=8, max_length=2000)
    neighbor_reference_urls: list[str] = Field(default_factory=list, max_length=2)


class TemporalContinuityRequest(BaseModel):
    video_url: str = Field(min_length=8, max_length=2000)


class MotionTrackingRequest(BaseModel):
    video_url: str = Field(min_length=8, max_length=2000)
    sample_fps: float = Field(default=2.0, ge=0.25, le=5.0)
    confidence: float = Field(default=0.35, ge=0.05, le=0.95)
    max_frames: int = Field(default=300, ge=10, le=1200)


class CharacterPerformanceRequest(BaseModel):
    video_url: str = Field(min_length=8, max_length=2000)
    sample_fps: float = Field(default=2.0, ge=0.25, le=5.0)
    max_frames: int = Field(default=120, ge=10, le=600)
    analyze_expressions: bool = True


class MotionRetargetRequest(BaseModel):
    performance_id: str = Field(min_length=32, max_length=32)
    subject_index: int = Field(default=0, ge=0, le=30)
    target_proportions: dict[str, float] = Field(default_factory=dict)
    smoothing_window: int = Field(default=1, ge=1, le=5)


class Rig3DCreateRequest(BaseModel):
    character_name: str = Field(default="Hifield Character", min_length=1, max_length=120)
    dimensions: dict[str, float] = Field(default_factory=dict)
    source_animation_id: str | None = Field(default=None, min_length=32, max_length=32)


class CharacterMeshCreateRequest(BaseModel):
    rig_manifest_id: str = Field(min_length=32, max_length=32)
    style: Literal["cinematic_stylized", "realistic_blockout", "toon"] = "cinematic_stylized"


class CharacterConceptRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=8, max_length=1800)
    visual_style: Literal["cinematic realism", "stylized animation", "anime", "graphic novel", "fantasy concept art"] = "cinematic realism"
    costume: str = Field(default="", max_length=600)
    color_palette: str = Field(default="", max_length=240)
    quality: Literal["low", "medium", "high"] = "high"


class FacialAnimationRequest(BaseModel):
    character_name: str = Field(min_length=1, max_length=120)
    dialogue: str = Field(min_length=1, max_length=4000)
    duration_seconds: float = Field(default=4.0, ge=0.5, le=120)
    fps: Literal[12, 24, 30] = 12
    emotion: Literal["neutral", "happy", "sad", "angry", "fearful", "surprised"] = "neutral"
    delivery: Literal["whisper", "natural", "projected", "shout", "singing"] = "natural"


class AudioAlignedFacialAnimationRequest(BaseModel):
    character_name: str = Field(min_length=1, max_length=120)
    audio_url: str = Field(min_length=8, max_length=500)
    fps: Literal[12, 24, 30] = 24
    emotion: Literal["neutral", "happy", "sad", "angry", "fearful", "surprised"] = "neutral"


class CharacterPerformanceDirectorRequest(BaseModel):
    character_name: str = Field(min_length=1, max_length=120)
    audio_url: str = Field(min_length=8, max_length=500)
    fps: Literal[12, 24, 30] = 24
    acting_intensity: float = Field(default=0.7, ge=0.25, le=1.5)
    performance_style: Literal["conversational", "confident", "restrained", "emphatic", "storytelling"] = "conversational"


class ActionSegment(BaseModel):
    action: Literal["idle", "walk", "run", "stop", "turn", "sit", "stand", "reach", "point", "wave"] = "idle"
    duration_seconds: float = Field(default=2.0, ge=0.25, le=30)
    intensity: float = Field(default=0.8, ge=0, le=1.5)
    angle_degrees: float = Field(default=90, ge=-180, le=180)
    distance_metres: float = Field(default=1.0, ge=-5, le=5)


class ActionBlockingRequest(BaseModel):
    character_name: str = Field(default="Hifield Character", min_length=1, max_length=120)
    fps: Literal[12, 24, 30] = 24
    segments: list[ActionSegment] = Field(min_length=1, max_length=12)



class ChoreographyActor(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    stage_x: float = Field(default=-1.0, ge=-10, le=10)
    stage_z: float = Field(default=0.0, ge=-10, le=10)
    facing_degrees: float = Field(default=0.0, ge=-180, le=180)
    segments: list[ActionSegment] = Field(default_factory=list, max_length=12)


class DialogueCue(BaseModel):
    speaker: str = Field(min_length=1, max_length=120)
    listener: str | None = Field(default=None, max_length=120)
    text: str = Field(default="", max_length=1000)
    start_seconds: float = Field(default=0, ge=0, le=600)
    duration_seconds: float = Field(default=2, ge=0.1, le=60)


class CameraStaging(BaseModel):
    shot_type: Literal["two_shot", "wide", "medium", "close_up", "over_shoulder"] = "two_shot"
    focal_length_mm: float = Field(default=50, ge=18, le=135)
    distance_metres: float = Field(default=6, ge=1, le=30)


class MultiCharacterChoreographyRequest(BaseModel):
    actors: list[ChoreographyActor] = Field(min_length=2, max_length=4)
    dialogue: list[DialogueCue] = Field(default_factory=list, max_length=40)
    camera: CameraStaging = Field(default_factory=CameraStaging)
    fps: Literal[12, 24, 30] = 24
