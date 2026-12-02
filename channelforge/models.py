"""Plain data models shared across the pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Scene:
    narration: str
    visual_prompt: str
    caption: str = ""
    image_path: str = ""
    audio_path: str = ""
    duration: float = 0.0


@dataclass
class Episode:
    id: str
    channel: str
    topic: str
    title: str = ""
    description: str = ""
    tags: list[str] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)
    status: str = "queued"  # queued, scripting, voicing, visuals, rendering, ready, published, failed
    video_path: str = ""
    thumbnail_path: str = ""
    youtube_id: str = ""
    error: str = ""
    created_at: str = ""
    updated_at: str = ""
    log: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Episode":
        data = dict(data)
        data["scenes"] = [Scene(**s) for s in data.get("scenes", [])]
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})
