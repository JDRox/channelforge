"""YouTube upload with plain HTTP (no Google SDK needed).

Credentials come from env vars, by prefix (default YOUTUBE):
  YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN
Get a refresh token once with:  channelforge auth-youtube
"""

from __future__ import annotations

import http.server
import os
import secrets
import threading
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any

import requests

from ..models import Episode

TOKEN_URL = "https://oauth2.googleapis.com/token"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
THUMB_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"


class YouTubeError(RuntimeError):
    pass


def _creds(prefix: str) -> tuple[str, str, str]:
    values = [os.environ.get(f"{prefix}_{k}", "") for k in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN")]
    if not all(values):
        raise YouTubeError(f"Set {prefix}_CLIENT_ID, {prefix}_CLIENT_SECRET and {prefix}_REFRESH_TOKEN (run `channelforge auth-youtube`)")
    return values[0], values[1], values[2]


def access_token(prefix: str = "YOUTUBE") -> str:
    client_id, secret, refresh = _creds(prefix)
    resp = requests.post(TOKEN_URL, data={
        "client_id": client_id, "client_secret": secret,
        "refresh_token": refresh, "grant_type": "refresh_token",
    }, timeout=30)
    if resp.status_code >= 400:
        raise YouTubeError(f"Token refresh failed: {resp.text[:300]}")
    return resp.json()["access_token"]


def build_metadata(episode: Episode, cfg: dict[str, Any]) -> dict[str, Any]:
    description = episode.description
    if cfg.get("shorts", True) and "#shorts" not in description.lower():
        description = f"{description}\n\n#Shorts"
    return {
        "snippet": {
            "title": episode.title[:100],
            "description": description[:5000],
            "tags": episode.tags[:15],
            "categoryId": str(cfg.get("category_id", "22")),
            "defaultLanguage": cfg.get("language", "en"),
        },
        "status": {
            "privacyStatus": cfg.get("privacy", "private"),
            "selfDeclaredMadeForKids": bool(cfg.get("made_for_kids", False)),
            # YouTube requires disclosure of realistic AI-generated content.
            "containsSyntheticMedia": bool(cfg.get("synthetic_media", True)),
        },
    }


def upload(episode: Episode, cfg: dict[str, Any]) -> str:
    token = access_token(cfg.get("credentials_env_prefix", "YOUTUBE"))
    video = Path(episode.video_path)
    size = video.stat().st_size
    start = requests.post(
        UPLOAD_URL,
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Type": "video/mp4",
            "X-Upload-Content-Length": str(size),
        },
        json=build_metadata(episode, cfg),
        timeout=60,
    )
    if start.status_code >= 400 or "Location" not in start.headers:
        raise YouTubeError(f"Upload start failed {start.status_code}: {start.text[:300]}")
    with video.open("rb") as fh:
        done = requests.put(start.headers["Location"], data=fh,
                            headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4"}, timeout=3600)
    if done.status_code >= 400:
        raise YouTubeError(f"Upload failed {done.status_code}: {done.text[:300]}")
    video_id = done.json()["id"]
    if episode.thumbnail_path and Path(episode.thumbnail_path).exists():
        # Custom thumbnails need a verified channel; ignore failures.
        requests.post(THUMB_URL, params={"videoId": video_id},
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "image/jpeg"},
                      data=Path(episode.thumbnail_path).read_bytes(), timeout=120)
    return video_id


def authorize(client_id: str, client_secret: str, port: int = 8765) -> str:
    """One-time browser login; returns a refresh token to put in .env."""
    redirect = f"http://localhost:{port}"
    state = secrets.token_urlsafe(16)
    result: dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            if query.get("state") == state and "code" in query:
                result["code"] = query["code"]
                body = b"ChannelForge is connected to YouTube. You can close this tab."
            else:
                body = b"Login failed - please try again."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state,
    })
    print(f"\nOpen this link and sign in with the channel's Google account:\n\n{url}\n")
    webbrowser.open(url)
    thread.join(timeout=600)
    server.server_close()
    if "code" not in result:
        raise YouTubeError("No authorization code received")
    resp = requests.post(TOKEN_URL, data={
        "code": result["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect, "grant_type": "authorization_code",
    }, timeout=30)
    if resp.status_code >= 400 or "refresh_token" not in resp.json():
        raise YouTubeError(f"Token exchange failed: {resp.text[:300]}")
    return resp.json()["refresh_token"]
