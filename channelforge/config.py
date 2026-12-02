"""Channel configuration: one YAML file per channel in ./channels."""

from __future__ import annotations

import copy
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "language": "en",
    "niche": "interesting facts",
    "audience": "general audience",
    "style": "friendly, clear, short sentences",
    "format": "short",  # short = 9:16 vertical, long = 16:9
    "scenes": 6,
    "topics": [],
    "providers": {
        "llm": {"type": "offline"},
        "voice": {"type": "silent"},
        "images": {"type": "placeholder", "style": ""},
    },
    "music": {"folder": "assets/music", "volume": 0.12},
    "captions": True,
    "schedule": {"times": ["09:00"], "timezone": "UTC"},
    "review": {"require_approval": True},
    "publish": {
        "youtube": {
            "enabled": False,
            "privacy": "private",
            "category_id": "22",
            "made_for_kids": False,
            "credentials_env_prefix": "YOUTUBE",
        },
        "postiz": {"enabled": False, "integrations": [], "message": "{title}\n\n{url}"},
    },
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


@dataclass
class Channel:
    slug: str
    name: str
    data: dict[str, Any]
    path: Path | None = None

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    @property
    def size(self) -> tuple[int, int]:
        return (1080, 1920) if self.data.get("format") == "short" else (1920, 1080)


def data_dir() -> Path:
    path = Path(os.environ.get("CHANNELFORGE_DATA", "data")).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def channels_dir() -> Path:
    return Path(os.environ.get("CHANNELFORGE_CHANNELS", "channels")).resolve()


def load_channel(path: str | Path) -> Channel:
    path = Path(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    data = _merge(DEFAULTS, raw)
    slug = str(data.get("slug") or path.stem)
    return Channel(slug=slug, name=str(data.get("name") or slug), data=data, path=path)


def load_channels(directory: str | Path | None = None) -> dict[str, Channel]:
    directory = Path(directory) if directory else channels_dir()
    channels: dict[str, Channel] = {}
    if directory.exists():
        for file in sorted(directory.glob("*.y*ml")):
            if ".example." in file.name:
                continue
            channel = load_channel(file)
            channels[channel.slug] = channel
    return channels


def get_channel(slug_or_path: str) -> Channel:
    if slug_or_path.endswith((".yml", ".yaml")) and Path(slug_or_path).exists():
        return load_channel(slug_or_path)
    channels = load_channels()
    if slug_or_path not in channels:
        known = ", ".join(channels) or "none"
        raise SystemExit(f"Unknown channel '{slug_or_path}'. Known channels: {known}")
    return channels[slug_or_path]


def load_dotenv(path: str | Path = ".env") -> None:
    """Tiny .env loader so we don't need python-dotenv."""
    path = Path(path)
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
