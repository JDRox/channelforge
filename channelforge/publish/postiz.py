"""Cross-post each new video with Postiz (self-hosted or cloud).

Env: POSTIZ_API_URL (default https://api.postiz.com/public/v1;
     self-hosted is usually https://your-postiz-domain/api/public/v1)
     POSTIZ_API_KEY (Postiz -> Settings -> Public API)

Channel config:
  postiz:
    enabled: true
    integrations:
      - { id: "clx...", type: instagram, post_type: post }
      - { id: "cly...", type: x }
    message: "{title}\n\n{url}"
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from ..models import Episode


class PostizError(RuntimeError):
    pass


def _base() -> tuple[str, dict[str, str]]:
    key = os.environ.get("POSTIZ_API_KEY", "")
    if not key:
        raise PostizError("POSTIZ_API_KEY is not set")
    base = os.environ.get("POSTIZ_API_URL", "https://api.postiz.com/public/v1").rstrip("/")
    return base, {"Authorization": key}


def upload_media(path: Path) -> dict[str, str]:
    base, headers = _base()
    with path.open("rb") as fh:
        resp = requests.post(f"{base}/upload", headers=headers, files={"file": (path.name, fh)}, timeout=600)
    if resp.status_code >= 400:
        raise PostizError(f"Upload failed {resp.status_code}: {resp.text[:300]}")
    data = resp.json()
    return {"id": data["id"], "path": data["path"]}


def build_body(episode: Episode, cfg: dict[str, Any], url: str, media: list[dict[str, str]]) -> dict[str, Any]:
    template = cfg.get("message", "{title}\n\n{url}")
    content = template.format(title=episode.title, url=url, description=episode.description,
                              tags=" ".join(f"#{t.replace(' ', '')}" for t in episode.tags[:5])).strip()
    posts = []
    for integration in cfg.get("integrations", []):
        if isinstance(integration, str):
            integration = {"id": integration}
        settings = {k: v for k, v in integration.items() if k not in ("id", "type")}
        if integration.get("type"):
            settings["__type"] = integration["type"]
        posts.append({
            "integration": {"id": integration["id"]},
            "value": [{"content": content, "image": media}],
            "settings": settings,
        })
    return {
        "type": cfg.get("when", "now"),
        "date": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "shortLink": False,
        "tags": [],
        "posts": posts,
    }


def post(episode: Episode, cfg: dict[str, Any], url: str = "") -> dict[str, Any]:
    if not cfg.get("integrations"):
        raise PostizError("No Postiz integrations configured for this channel")
    base, headers = _base()
    media = [upload_media(Path(episode.video_path))] if cfg.get("attach_video", True) else []
    body = build_body(episode, cfg, url, media)
    resp = requests.post(f"{base}/posts", headers=headers, json=body, timeout=120)
    if resp.status_code >= 400:
        raise PostizError(f"Post failed {resp.status_code}: {resp.text[:300]}")
    return resp.json() if resp.content else {}
