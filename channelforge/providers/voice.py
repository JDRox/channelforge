"""Text-to-speech providers. Each writes one audio file per scene.

- piper:      free, local, fast (https://github.com/rhasspy/piper) - set `model`
- edge:       free Microsoft neural voices via the `edge-tts` CLI - set `voice`
- elevenlabs: premium voices (ELEVENLABS_API_KEY) - set `voice` to a voice id
- openai:     OpenAI-compatible /audio/speech (OPENAI_API_KEY) - set `voice`
- espeak:     robotic but available everywhere
- silent:     no voice, timed by word count (music/caption-only videos, tests)
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import requests

from ..media import MediaError, require, run, silence


class VoiceError(RuntimeError):
    pass


def estimate_seconds(text: str, wpm: int = 155) -> float:
    words = max(1, len(text.split()))
    return max(2.0, words / wpm * 60 + 0.6)


class BaseVoice:
    ext = "wav"

    def speak(self, text: str, out: Path) -> Path:
        raise NotImplementedError


class SilentVoice(BaseVoice):
    def speak(self, text: str, out: Path) -> Path:
        silence(out, estimate_seconds(text))
        return out


class EspeakVoice(BaseVoice):
    def __init__(self, voice: str = "en", speed: int = 160, **_: Any):
        self.voice, self.speed = voice, speed

    def speak(self, text: str, out: Path) -> Path:
        binary = shutil.which("espeak-ng") or shutil.which("espeak")
        if not binary:
            raise VoiceError("espeak-ng is not installed")
        run([binary, "-v", self.voice, "-s", str(self.speed), "-w", str(out), text])
        return out


class PiperVoice(BaseVoice):
    def __init__(self, model: str = "", **_: Any):
        self.model = model or os.environ.get("PIPER_MODEL", "")
        if not self.model:
            raise VoiceError("piper needs `model:` (path to a .onnx voice) or PIPER_MODEL")

    def speak(self, text: str, out: Path) -> Path:
        require("piper")
        proc = subprocess.run(
            ["piper", "--model", self.model, "--output_file", str(out)],
            input=text, capture_output=True, text=True,
        )
        if proc.returncode != 0:
            raise VoiceError(proc.stderr[-400:])
        return out


class EdgeVoice(BaseVoice):
    ext = "mp3"

    def __init__(self, voice: str = "en-GB-SoniaNeural", rate: str = "+0%", **_: Any):
        self.voice, self.rate = voice, rate

    def speak(self, text: str, out: Path) -> Path:
        require("edge-tts")
        run(["edge-tts", "--voice", self.voice, f"--rate={self.rate}", "--text", text, "--write-media", str(out)])
        return out


class ElevenLabsVoice(BaseVoice):
    ext = "mp3"

    def __init__(self, voice: str = "21m00Tcm4TlvDq8ikWAM", model: str = "eleven_multilingual_v2", **_: Any):
        self.key = os.environ.get("ELEVENLABS_API_KEY", "")
        if not self.key:
            raise VoiceError("ELEVENLABS_API_KEY is not set")
        self.voice, self.model = voice, model

    def speak(self, text: str, out: Path) -> Path:
        resp = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice}",
            headers={"xi-api-key": self.key, "accept": "audio/mpeg"},
            json={"text": text, "model_id": self.model},
            timeout=120,
        )
        if resp.status_code >= 400:
            raise VoiceError(f"ElevenLabs {resp.status_code}: {resp.text[:200]}")
        out.write_bytes(resp.content)
        return out


class OpenAIVoice(BaseVoice):
    ext = "mp3"

    def __init__(self, voice: str = "alloy", model: str = "tts-1", base_url: str | None = None, **_: Any):
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.key = os.environ.get("OPENAI_API_KEY", "")
        self.voice, self.model = voice, model

    def speak(self, text: str, out: Path) -> Path:
        resp = requests.post(
            f"{self.base_url}/audio/speech",
            headers={"Authorization": f"Bearer {self.key}"},
            json={"model": self.model, "voice": self.voice, "input": text},
            timeout=120,
        )
        if resp.status_code >= 400:
            raise VoiceError(f"TTS {resp.status_code}: {resp.text[:200]}")
        out.write_bytes(resp.content)
        return out


PROVIDERS = {
    "silent": SilentVoice,
    "espeak": EspeakVoice,
    "piper": PiperVoice,
    "edge": EdgeVoice,
    "elevenlabs": ElevenLabsVoice,
    "openai": OpenAIVoice,
}


def get_voice(config: dict[str, Any]) -> BaseVoice:
    kind = (config or {}).get("type", "silent")
    if kind not in PROVIDERS:
        raise VoiceError(f"Unknown voice provider '{kind}'. Options: {', '.join(PROVIDERS)}")
    return PROVIDERS[kind](**{k: v for k, v in (config or {}).items() if k != "type"})


__all__ = ["get_voice", "VoiceError", "MediaError", "estimate_seconds"]
