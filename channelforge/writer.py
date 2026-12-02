"""Turns a channel brief + topic into a structured script with an LLM."""

from __future__ import annotations

from typing import Any

from .config import Channel
from .models import Scene
from .providers.llm import BaseLLM, LLMError

SYSTEM = """You are the head writer of a successful YouTube channel.
You write scripts that hook viewers in the first two seconds, keep every sentence
short and visual, and end with a reason to subscribe. You never invent harmful,
misleading or copyrighted material (no real song lyrics, no famous characters)."""


def channel_brief(channel: Channel) -> str:
    c = channel.data
    lines = [
        f"CHANNEL: {channel.name}",
        f"NICHE: {c['niche']}",
        f"AUDIENCE: {c['audience']}",
        f"STYLE: {c['style']}",
        f"LANGUAGE: {c['language']}",
        f"FORMAT: {'vertical YouTube Short, 30-60 seconds' if c['format'] == 'short' else 'horizontal video, 3-8 minutes'}",
    ]
    if c.get("characters"):
        lines.append(f"RECURRING CHARACTERS: {c['characters']}")
    if c["publish"]["youtube"].get("made_for_kids"):
        lines.append("SAFETY: this is for young children - gentle, positive, nothing scary or unsafe to copy.")
    return "\n".join(lines)


def brainstorm(llm: BaseLLM, channel: Channel, count: int, avoid: list[str]) -> list[str]:
    prompt = (
        f"{channel_brief(channel)}\nTOPIC: {channel['niche']}\nIDEAS: {count}\n\n"
        f"Suggest {count} fresh video topics likely to get clicks and watch time for this channel. "
        "Return a JSON array of short topic strings."
    )
    if avoid:
        prompt += "\nDo NOT repeat these already-made topics:\n- " + "\n- ".join(avoid[-50:])
    ideas = llm.complete_json(SYSTEM, prompt)
    if not isinstance(ideas, list):
        raise LLMError("Expected a list of ideas")
    return [str(i).strip() for i in ideas if str(i).strip()][:count]


def write_script(llm: BaseLLM, channel: Channel, topic: str) -> dict[str, Any]:
    scenes = int(channel["scenes"])
    style = channel["providers"]["images"].get("style", "")
    prompt = f"""{channel_brief(channel)}
TOPIC: {topic}
SCENES: {scenes}

Write the video as JSON with this shape:
{{
  "title": "curiosity-driven title under 70 characters",
  "description": "2-3 sentence YouTube description with a call to action",
  "tags": ["5-10", "search", "tags"],
  "scenes": [
    {{"narration": "what the voice says (1-3 short sentences)",
      "visual_prompt": "detailed image-generation prompt for this moment{', in this style: ' + style if style else ''}",
      "caption": "on-screen text, max 8 words"}}
  ]
}}
Exactly {scenes} scenes. Scene 1 must be a scroll-stopping hook."""
    data = llm.complete_json(SYSTEM, prompt)
    if not isinstance(data, dict) or not data.get("scenes"):
        raise LLMError("Script JSON is missing scenes")
    return data


def to_scenes(data: dict[str, Any], channel: Channel) -> list[Scene]:
    style = channel["providers"]["images"].get("style", "")
    characters = channel.get("characters", "")
    scenes = []
    for raw in data["scenes"]:
        visual = str(raw.get("visual_prompt", "")).strip()
        if characters and characters.split(",")[0].strip().lower() not in visual.lower():
            visual = f"{visual}. Characters: {characters}"
        if style and style.lower() not in visual.lower():
            visual = f"{visual}. Style: {style}"
        scenes.append(
            Scene(
                narration=str(raw.get("narration", "")).strip(),
                visual_prompt=visual,
                caption=str(raw.get("caption") or raw.get("narration", "")).strip(),
            )
        )
    return scenes
