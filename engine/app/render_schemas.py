from typing import Literal
from pydantic import BaseModel, Field, field_validator

class RenderClip(BaseModel):
    order: int = Field(default=0, ge=0, le=10000)
    id: str = Field(min_length=1, max_length=120)
    label: str = Field(default="Clip", max_length=300)
    kind: Literal["video", "image", "voice"]
    url: str = Field(min_length=1, max_length=2048)
    track: Literal["V1", "A1"] = "V1"
    start: float = Field(default=0, ge=0, le=3600)
    duration: float = Field(default=5, gt=0, le=1800)
    trimIn: float = Field(default=0, ge=0, le=1800)
    trimOut: float = Field(default=0, ge=0, le=1800)
    volume: float = Field(default=100, ge=0, le=150)
    audio_role: Literal["dialogue", "music", "sfx", "ambience"] = "dialogue"
    dialogue_ducking: bool = False
    color_brightness: float = Field(default=0, ge=-0.2, le=0.2)
    color_contrast: float = Field(default=1, ge=0.5, le=2)
    color_saturation: float = Field(default=1, ge=0, le=2)
    color_gamma: float = Field(default=1, ge=0.5, le=2)
    sharpen: float = Field(default=0, ge=0, le=1)
    subtitle: str = Field(default="", max_length=2000)
    transition: Literal["cut", "cross-dissolve", "fade-through-black", "dip-to-white"] = "cut"
    fadeIn: float = Field(default=0, ge=0, le=30)
    fadeOut: float = Field(default=0, ge=0, le=30)

    @field_validator("trimIn", "trimOut")
    @classmethod
    def trim_is_not_negative(cls, value):
        return value

class RenderRequest(BaseModel):
    format: str = "HIFIELD_EDL_V1"
    title: str = Field(default="Hifield Film", max_length=160)
    width: Literal[1280, 1920] = 1920
    height: Literal[720, 1080] = 1080
    fps: Literal[24, 25, 30] = 24
    clips: list[RenderClip] = Field(min_length=1, max_length=80)

    @field_validator("format")
    @classmethod
    def supported_format(cls, value):
        if value != "HIFIELD_EDL_V1":
            raise ValueError("Unsupported Hifield EDL format.")
        return value
