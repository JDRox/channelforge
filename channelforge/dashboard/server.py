"""Zero-dependency web dashboard (Python standard library only).

Bind to 127.0.0.1 by default. If you expose it, set CHANNELFORGE_TOKEN so every
request needs ?token=... (stored in a cookie after the first visit).
"""

from __future__ import annotations

import hmac
import json
import mimetypes
import os
import re
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import __version__, store
from ..config import get_channel, load_channels
from ..pipeline import approve, reject
from ..scheduler import enqueue, queue_status

STATIC = Path(__file__).parent / "static"
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")


def channel_summary() -> list[dict]:
    out = []
    for slug, ch in load_channels().items():
        eps = store.all_episodes(slug)
        counts: dict[str, int] = {}
        for e in eps:
            counts[e.status] = counts.get(e.status, 0) + 1
        out.append({
            "slug": slug, "name": ch.name, "niche": ch["niche"], "format": ch["format"],
            "schedule": ch.get("schedule"), "paused": bool(ch.get("paused")),
            "providers": {k: v.get("type") for k, v in ch["providers"].items()},
            "youtube": bool(ch["publish"]["youtube"].get("enabled")),
            "postiz": bool(ch["publish"]["postiz"].get("enabled")),
            "approval": bool(ch["review"].get("require_approval")),
            "counts": counts, "total": len(eps),
        })
    return out


def episode_json(e) -> dict:
    d = e.to_dict()
    base = f"/media/{e.id}/"
    d["video_url"] = base + Path(e.video_path).name if e.video_path else ""
    d["thumb_url"] = base + Path(e.thumbnail_path).name if e.thumbnail_path else (
        base + Path(e.scenes[0].image_path).name if e.scenes and e.scenes[0].image_path else "")
    return d


class Handler(BaseHTTPRequestHandler):
    server_version = f"ChannelForge/{__version__}"

    # --- helpers -----------------------------------------------------------
    def _authorized(self) -> bool:
        token = os.environ.get("CHANNELFORGE_TOKEN", "")
        if not token:
            return True
        query = parse_qs(urlparse(self.path).query)
        supplied = (query.get("token") or [""])[0] or self.headers.get("X-Token", "")
        if not supplied:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
            supplied = cookie["cf_token"].value if "cf_token" in cookie else ""
        return hmac.compare_digest(supplied, token)

    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, data, status: int = 200) -> None:
        self._send(status, json.dumps(data).encode(), "application/json")

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(min(length, 1_000_000)))
        except json.JSONDecodeError:
            return {}

    def log_message(self, *args):
        pass

    # --- routes ------------------------------------------------------------
    def do_GET(self):  # noqa: N802
        if not self._authorized():
            return self._send(401, b"Unauthorized - add ?token=YOUR_TOKEN", "text/plain")
        url = urlparse(self.path)
        path = url.path
        extra = {}
        if os.environ.get("CHANNELFORGE_TOKEN") and "token=" in (url.query or ""):
            extra["Set-Cookie"] = f"cf_token={os.environ['CHANNELFORGE_TOKEN']}; HttpOnly; SameSite=Strict; Path=/"
        if path in ("/", "/index.html"):
            return self._send(200, (STATIC / "index.html").read_bytes(), "text/html; charset=utf-8", extra)
        if path == "/api/channels":
            return self._json(channel_summary())
        if path == "/api/episodes":
            channel = (parse_qs(url.query).get("channel") or [None])[0]
            return self._json([episode_json(e) for e in store.all_episodes(channel)[:200]])
        if path == "/api/status":
            return self._json({"version": __version__, **queue_status()})
        if path.startswith("/media/"):
            return self._media(path)
        self._send(404, b"Not found", "text/plain")

    do_HEAD = do_GET

    def do_POST(self):  # noqa: N802
        if not self._authorized():
            return self._json({"error": "unauthorized"}, 401)
        path = urlparse(self.path).path
        body = self._body()
        try:
            if path == "/api/make":
                channel = get_channel(str(body.get("channel", "")))
                position = enqueue(channel, (body.get("topic") or "").strip() or None, publish=True)
                return self._json({"ok": True, "queued": position})
            m = re.fullmatch(r"/api/episodes/([A-Za-z0-9-]+)/(approve|reject)", path)
            if m:
                episode = store.find(m.group(1))
                if not episode:
                    return self._json({"error": "not found"}, 404)
                if m.group(2) == "approve":
                    approve(get_channel(episode.channel), episode, publish=True)
                else:
                    reject(episode, body.get("reason", ""))
                return self._json(episode_json(episode))
        except SystemExit as exc:
            return self._json({"error": str(exc)}, 400)
        except Exception as exc:
            return self._json({"error": f"{type(exc).__name__}: {exc}"}, 400)
        self._json({"error": "not found"}, 404)

    def _media(self, path: str) -> None:
        parts = path.split("/")
        if len(parts) != 4 or not SAFE_NAME.match(parts[2]) or not SAFE_NAME.match(parts[3]):
            return self._send(400, b"Bad path", "text/plain")
        episode = store.find(parts[2])
        if not episode:
            return self._send(404, b"Not found", "text/plain")
        file = store.episode_dir(episode) / parts[3]
        if not file.is_file():
            return self._send(404, b"Not found", "text/plain")
        ctype = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        size = file.stat().st_size
        rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if rng:
            start = int(rng.group(1) or 0)
            end = min(int(rng.group(2) or size - 1), size - 1)
            if start > end:
                return self._send(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
            with file.open("rb") as fh:
                fh.seek(start)
                data = fh.read(end - start + 1)
            return self._send(206, data, ctype, {"Content-Range": f"bytes {start}-{end}/{size}", "Accept-Ranges": "bytes"})
        self._send(200, file.read_bytes(), ctype, {"Accept-Ranges": "bytes"})


def serve(host: str = "127.0.0.1", port: int = 8420) -> None:
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"ChannelForge dashboard: http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
