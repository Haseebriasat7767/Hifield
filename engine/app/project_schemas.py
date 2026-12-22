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
