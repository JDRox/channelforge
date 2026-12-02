"""File-based episode store: data/episodes/<channel>/<episode-id>/episode.json.

No database to run - everything is plain files you can inspect, back up or sync.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from .config import data_dir
from .models import Episode

_lock = threading.Lock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def episodes_root() -> Path:
    root = data_dir() / "episodes"
    root.mkdir(parents=True, exist_ok=True)
    return root


def episode_dir(episode: Episode) -> Path:
    path = episodes_root() / episode.channel / episode.id
    path.mkdir(parents=True, exist_ok=True)
    return path


def save(episode: Episode) -> Episode:
    episode.updated_at = now()
    if not episode.created_at:
        episode.created_at = episode.updated_at
    path = episode_dir(episode) / "episode.json"
    tmp = path.with_suffix(".tmp")
    with _lock:
        tmp.write_text(json.dumps(episode.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    return episode


def load(path: Path) -> Episode:
    return Episode.from_dict(json.loads(path.read_text(encoding="utf-8")))


def all_episodes(channel: str | None = None) -> list[Episode]:
    pattern = f"{channel}/*/episode.json" if channel else "*/*/episode.json"
    items = []
    for path in episodes_root().glob(pattern):
        try:
            items.append(load(path))
        except (json.JSONDecodeError, TypeError):
            continue
    return sorted(items, key=lambda e: e.created_at, reverse=True)


def find(episode_id: str) -> Episode | None:
    for path in episodes_root().glob(f"*/{episode_id}/episode.json"):
        return load(path)
    return None
