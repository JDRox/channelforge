import json
import shutil
import threading
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from channelforge import store
from channelforge.config import load_channel, load_channels
from channelforge.models import Episode
from channelforge.providers.llm import extract_json
from channelforge.publish import postiz, youtube
from channelforge.scheduler import due_slots

ROOT = Path(__file__).resolve().parents[1]
HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CHANNELFORGE_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("CHANNELFORGE_CHANNELS", str(ROOT / "channels"))
    monkeypatch.delenv("CHANNELFORGE_TOKEN", raising=False)


def test_channels_load_and_skip_examples():
    channels = load_channels()
    assert "demo" in channels
    assert all(".example." not in str(c.path) for c in channels.values())
    demo = channels["demo"]
    assert demo.size == (1080, 1920)
    assert demo["publish"]["youtube"]["privacy"] == "private"  # default merged in


def test_example_configs_are_valid_yaml():
    for f in (ROOT / "channels").glob("*.example.yml"):
        ch = load_channel(f)
        assert ch["providers"]["llm"]["type"]


def test_extract_json_variants():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! {"a": [1,2]} hope that helps') == {"a": [1, 2]}
    assert extract_json('["x", "y"]') == ["x", "y"]


def test_youtube_metadata():
    ep = Episode(id="1", channel="c", topic="t", title="T" * 150, description="Hi", tags=[str(i) for i in range(30)])
    meta = youtube.build_metadata(ep, {"privacy": "unlisted", "made_for_kids": True})
    assert len(meta["snippet"]["title"]) == 100
    assert "#Shorts" in meta["snippet"]["description"]
    assert len(meta["snippet"]["tags"]) == 15
    assert meta["status"] == {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": True, "containsSyntheticMedia": True}


def test_postiz_body():
    ep = Episode(id="1", channel="c", topic="t", title="Cats", tags=["cute cats"])
    cfg = {"integrations": [{"id": "abc", "type": "instagram", "post_type": "post"}, "xyz"], "message": "{title} {url} {tags}"}
    body = postiz.build_body(ep, cfg, "https://youtu.be/1", [{"id": "m", "path": "p"}])
    assert body["type"] == "now"
    assert body["posts"][0]["settings"] == {"post_type": "post", "__type": "instagram"}
    assert body["posts"][0]["value"][0]["content"] == "Cats https://youtu.be/1 #cutecats"
    assert body["posts"][1]["integration"] == {"id": "xyz"}


def test_scheduler_slots():
    ch = load_channels()["demo"]
    ch.data["schedule"] = {"times": ["09:00", "18:30"], "timezone": "Europe/London"}
    morning = datetime(2026, 12, 3, 10, 0, tzinfo=ZoneInfo("Europe/London"))
    state: dict = {}
    slots = due_slots(ch, state, morning)
    assert slots == ["demo|2026-12-03|09:00"]
    state[slots[0]] = "done"
    assert due_slots(ch, state, morning) == []


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_offline_pipeline_end_to_end():
    from channelforge.pipeline import approve, make_episode

    ch = load_channels()["demo"]
    ch.data["scenes"] = 3
    ep = make_episode(ch, "glow worms")
    assert ep.status == "awaiting_approval", ep.error
    assert Path(ep.video_path).stat().st_size > 10_000
    assert Path(ep.thumbnail_path).exists()
    assert len(ep.scenes) == 3 and all(s.duration > 1 for s in ep.scenes)
    approve(ch, ep, publish=True)  # nothing enabled -> published locally
    assert store.find(ep.id).status == "published"


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg not installed")
def test_dashboard_api(monkeypatch):
    from channelforge.dashboard.server import Handler
    from channelforge.pipeline import make_episode

    ch = load_channels()["demo"]
    ch.data["scenes"] = 2
    ep = make_episode(ch, "comets")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"
    try:
        channels = json.load(urllib.request.urlopen(base + "/api/channels"))
        assert channels[0]["slug"] == "demo"
        eps = json.load(urllib.request.urlopen(base + "/api/episodes"))
        assert eps[0]["id"] == ep.id
        req = urllib.request.Request(base + eps[0]["video_url"], headers={"Range": "bytes=0-99"})
        resp = urllib.request.urlopen(req)
        assert resp.status == 206 and len(resp.read()) == 100
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + f"/media/{ep.id}/..%2Fepisode.json")
        monkeypatch.setenv("CHANNELFORGE_TOKEN", "secret")
        with pytest.raises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(base + "/api/channels")
        assert err.value.code == 401
        assert urllib.request.urlopen(base + "/api/channels?token=secret").status == 200
    finally:
        httpd.shutdown()
