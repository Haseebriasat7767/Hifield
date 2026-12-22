from typing import Literal
from pydantic import BaseModel, Field

class CreativeBrief(BaseModel):
    premise: str = Field(min_length=10, max_length=8000)
    genre: str = Field(default="Drama", max_length=80)
    format: Literal["Feature film", "Short film", "Series pilot", "Mini-series"] = "Feature film"
    tone: str = Field(default="Cinematic", max_length=120)
    target_audience: str = Field(default="General audience", max_length=160)
    language: str = Field(default="English", max_length=80)
    duration_minutes: int = Field(default=100, ge=1, le=300)
    creative_constraints: list[str] = Field(default_factory=list, max_length=30)

class CharacterSpec(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    role: str = Field(default="Protagonist", max_length=100)
    goal: str = Field(default="", max_length=1000)
    flaw: str = Field(default="", max_length=1000)
    backstory: str = Field(default="", max_length=3000)

class StoryPackageRequest(CreativeBrief):
    characters: list[CharacterSpec] = Field(default_factory=list, max_length=30)
    include_screenplay_sample: bool = True

class GenerationResult(BaseModel):
    provider: str
    model: str
    generation_type: str
    content: dict
    warnings: list[str] = Field(default_factory=list)

class StudioTaskRequest(BaseModel):
    task: Literal[
        "character_bible", "world_bible", "scene_breakdown", "shot_design",
        "storyboard_prompts", "voice_script", "sound_plan", "video_prompts",
        "edit_decision_list", "production_plan"
    ]
    brief: CreativeBrief
    context: dict = Field(default_factory=dict)


class ImageGenerationRequest(BaseModel):
    prompt: str = Field(min_length=8, max_length=4000)
    size: Literal["1024x1024", "1536x1024", "1024x1536"] = "1536x1024"
    quality: Literal["low", "medium", "high"] = "medium"


class VideoGenerationRequest(BaseModel):
    prompt: str = Field(min_length=8, max_length=4000)
    duration_seconds: int = Field(default=5, ge=3, le=15)
    aspect_ratio: Literal["16:9", "9:16", "1:1"] = "16:9"
    image_url: str | None = Field(default=None, max_length=2000)

class VideoJobStatusRequest(BaseModel):
    job_id: str = Field(min_length=1, max_length=100)


class SpeechGenerationRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4096)
    voice: Literal["alloy", "ash", "ballad", "coral", "echo", "fable", "onyx", "nova", "sage", "shimmer", "verse", "marin", "cedar"] = "coral"
    instructions: str = Field(default="Speak naturally with clear diction and cinematic emotional restraint.", max_length=1000)
