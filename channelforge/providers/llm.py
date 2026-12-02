"""Text generation providers.

- anthropic: Claude via the Messages API (ANTHROPIC_API_KEY)
- openai:    any OpenAI-compatible endpoint - OpenAI, Ollama, LM Studio, OpenRouter
             (OPENAI_API_KEY, OPENAI_BASE_URL)
- offline:   no AI at all; template output so the pipeline runs anywhere (demo/tests)
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

import requests


class LLMError(RuntimeError):
    pass


class BaseLLM:
    def complete(self, system: str, prompt: str) -> str:
        raise NotImplementedError

    def complete_json(self, system: str, prompt: str) -> Any:
        text = self.complete(system, prompt + "\n\nReturn ONLY valid JSON, no commentary.")
        return extract_json(text)


def extract_json(text: str) -> Any:
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fenced:
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for opener, closer in (("{", "}"), ("[", "]")):
        start, end = text.find(opener), text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise LLMError(f"Model did not return JSON: {text[:200]}")


class AnthropicLLM(BaseLLM):
    def __init__(self, model: str | None = None, max_tokens: int = 4000, **_: Any):
        self.key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not self.key:
            raise LLMError("ANTHROPIC_API_KEY is not set")
        self.model = model or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        self.max_tokens = max_tokens

    def complete(self, system: str, prompt: str) -> str:
        resp = requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": self.model,
                "max_tokens": self.max_tokens,
                "system": system,
                "messages": [{"role": "user", "content": prompt}],
            },
            timeout=180,
        )
        if resp.status_code >= 400:
            raise LLMError(f"Anthropic API {resp.status_code}: {resp.text[:300]}")
        blocks = resp.json().get("content", [])
        return "".join(b.get("text", "") for b in blocks if b.get("type") == "text")


class OpenAICompatLLM(BaseLLM):
    def __init__(self, model: str | None = None, base_url: str | None = None, **_: Any):
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.key = os.environ.get("OPENAI_API_KEY", "ollama")
        self.model = model or os.environ.get("OPENAI_MODEL", "llama3.1")

    def complete(self, system: str, prompt: str) -> str:
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.key}"},
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.8,
            },
            timeout=300,
        )
        if resp.status_code >= 400:
            raise LLMError(f"LLM API {resp.status_code}: {resp.text[:300]}")
        return resp.json()["choices"][0]["message"]["content"]


class OfflineLLM(BaseLLM):
    """Deterministic, dependency-free stand-in used for demos and tests."""

    def complete(self, system: str, prompt: str) -> str:
        return "ChannelForge offline mode"

    def complete_json(self, system: str, prompt: str) -> Any:
        topic_match = re.search(r"TOPIC:\s*(.+)", prompt)
        topic = topic_match.group(1).strip() if topic_match else "Something amazing"
        scenes_match = re.search(r"SCENES:\s*(\d+)", prompt)
        n = int(scenes_match.group(1)) if scenes_match else 5
        if "IDEAS:" in prompt:
            count = int(re.search(r"IDEAS:\s*(\d+)", prompt).group(1))
            return [f"{topic} idea #{i + 1}" for i in range(count)]
        beats = [
            ("Here is something you probably did not know about {t}.", "a bold title card about {t}"),
            ("It starts with a simple question: why should we care about {t}?", "a curious character looking at {t}"),
            ("The answer is more surprising than you think.", "a dramatic reveal about {t}"),
            ("Scientists and storytellers have been fascinated by it for years.", "an old library full of books about {t}"),
            ("And once you see it, you can never unsee it.", "a glowing close-up of {t}"),
            ("Follow for more stories like this every day!", "a friendly wave goodbye"),
        ]
        scenes = []
        for i in range(n):
            narration, visual = beats[i % len(beats)]
            scenes.append(
                {
                    "narration": narration.format(t=topic),
                    "visual_prompt": visual.format(t=topic),
                    "caption": narration.format(t=topic),
                }
            )
        return {
            "title": f"The Truth About {topic.title()}",
            "description": f"A short story about {topic}. Made with ChannelForge.",
            "tags": [w.lower() for w in topic.split()][:5] + ["shorts", "channelforge"],
            "scenes": scenes,
        }


def get_llm(config: dict[str, Any]) -> BaseLLM:
    kind = (config or {}).get("type", "offline")
    options = {k: v for k, v in (config or {}).items() if k != "type"}
    if kind == "anthropic":
        return AnthropicLLM(**options)
    if kind in ("openai", "ollama", "openai_compat"):
        if kind == "ollama" and "base_url" not in options:
            options["base_url"] = os.environ.get("OLLAMA_URL", "http://localhost:11434") + "/v1"
        return OpenAICompatLLM(**options)
    if kind == "offline":
        return OfflineLLM()
    raise LLMError(f"Unknown llm provider '{kind}'")
