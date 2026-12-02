"""The production line: topic -> script -> voice -> visuals -> video -> (approval) -> publish."""

from __future__ import annotations

import logging
import traceback
import uuid
from datetime import datetime
from pathlib import Path

from . import store
from .config import Channel
from .models import Episode
from .providers import get_images, get_llm, get_voice
from .render import render
from .text import thumbnail
from .writer import brainstorm, to_scenes, write_script

log = logging.getLogger("channelforge")


def _step(episode: Episode, status: str, message: str) -> None:
    episode.status = status
    stamp = datetime.now().strftime("%H:%M:%S")
    episode.log.append(f"{stamp} {message}")
    log.info("[%s/%s] %s", episode.channel, episode.id, message)
    store.save(episode)


def next_topic(channel: Channel) -> str:
    done = {e.topic.lower() for e in store.all_episodes(channel.slug)}
    for topic in channel.get("topics") or []:
        if str(topic).lower() not in done:
            return str(topic)
    llm = get_llm(channel["providers"]["llm"])
    titles = [e.title or e.topic for e in store.all_episodes(channel.slug)]
    ideas = brainstorm(llm, channel, 5, titles)
    for idea in ideas:
        if idea.lower() not in done:
            return idea
    return ideas[0]


def make_episode(channel: Channel, topic: str | None = None, publish: bool = False) -> Episode:
    episode = Episode(
        id=datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4],
        channel=channel.slug,
        topic=topic or "",
    )
    store.save(episode)
    try:
        if not episode.topic:
            _step(episode, "scripting", "Choosing a topic")
            episode.topic = next_topic(channel)
        _step(episode, "scripting", f"Writing script: {episode.topic}")
        llm = get_llm(channel["providers"]["llm"])
        data = write_script(llm, channel, episode.topic)
        episode.title = str(data.get("title", episode.topic))[:100]
        episode.description = str(data.get("description", ""))
        episode.tags = [str(t) for t in data.get("tags", [])][:15]
        episode.scenes = to_scenes(data, channel)
        workdir = store.episode_dir(episode)

        _step(episode, "voicing", f"Recording voice for {len(episode.scenes)} scenes")
        voice = get_voice(channel["providers"]["voice"])
        for i, scene in enumerate(episode.scenes):
            scene.audio_path = str(voice.speak(scene.narration, workdir / f"scene_{i:02d}.{voice.ext}"))

        _step(episode, "visuals", "Generating visuals")
        images = get_images(channel["providers"]["images"])
        for i, scene in enumerate(episode.scenes):
            scene.image_path = str(images.generate(scene.visual_prompt, channel.size, workdir / f"scene_{i:02d}.jpg", seed=i + 1))
            store.save(episode)

        _step(episode, "rendering", "Rendering video")
        music = channel.get("music") or {}
        video = render(
            episode, workdir, channel.size,
            captions=bool(channel.get("captions", True)),
            music_folder=music.get("folder", ""),
            music_volume=float(music.get("volume", 0.12)),
        )
        episode.video_path = str(video)
        episode.thumbnail_path = str(thumbnail(episode.scenes[0].image_path, episode.title, workdir / "thumbnail.jpg"))

        if channel["review"].get("require_approval", True):
            _step(episode, "awaiting_approval", "Ready - waiting for your approval in the dashboard")
        else:
            _step(episode, "ready", "Ready to publish")
            if publish:
                publish_episode(channel, episode)
    except Exception as exc:  # keep the episode record so it shows up in the dashboard
        episode.error = f"{type(exc).__name__}: {exc}"
        _step(episode, "failed", episode.error)
        log.debug(traceback.format_exc())
    return episode


def approve(channel: Channel, episode: Episode, publish: bool = True) -> Episode:
    if episode.status not in ("awaiting_approval", "ready"):
        raise ValueError(f"Episode is '{episode.status}', not awaiting approval")
    _step(episode, "ready", "Approved")
    if publish:
        publish_episode(channel, episode)
    return episode


def reject(episode: Episode, reason: str = "") -> Episode:
    _step(episode, "rejected", f"Rejected {reason}".strip())
    return episode


def publish_episode(channel: Channel, episode: Episode) -> Episode:
    from .publish import postiz, youtube

    cfg = channel["publish"]
    if not Path(episode.video_path).exists():
        raise FileNotFoundError("Video file is missing")
    try:
        url = ""
        if cfg["youtube"].get("enabled"):
            _step(episode, "publishing", "Uploading to YouTube")
            episode.youtube_id = youtube.upload(episode, cfg["youtube"])
            url = f"https://youtu.be/{episode.youtube_id}"
        if cfg["postiz"].get("enabled"):
            _step(episode, "publishing", "Scheduling social posts in Postiz")
            postiz.post(episode, cfg["postiz"], url)
        _step(episode, "published", f"Published {url}".strip())
    except Exception as exc:
        episode.error = f"{type(exc).__name__}: {exc}"
        _step(episode, "failed", f"Publish failed: {episode.error}")
    return episode
