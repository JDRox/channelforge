"""Image providers. Each produces one still per scene at the video's size.

- comfyui:     your own GPU (Stable Diffusion / Flux) through ComfyUI's API.
               Point `workflow` at an API-format workflow JSON containing the
               placeholders {{prompt}}, {{negative}}, {{seed}}, {{width}}, {{height}}.
- openai:      OpenAI-compatible /images/generations (OPENAI_API_KEY)
- placeholder: pretty gradient cards, no AI needed (demo/tests)
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import random
import time
from pathlib import Path
from typing import Any

import requests
from PIL import Image, ImageDraw, ImageFilter

from ..text import fit_cover


class ImageError(RuntimeError):
    pass


PALETTES = [
    ((255, 94, 98), (255, 195, 113)),
    ((67, 206, 162), (24, 90, 157)),
    ((142, 45, 226), (74, 0, 224)),
    ((255, 175, 189), (255, 195, 160)),
    ((17, 153, 142), (56, 239, 125)),
    ((252, 70, 107), (63, 94, 251)),
    ((247, 151, 30), (255, 210, 0)),
    ((0, 4, 40), (0, 78, 146)),
]


class BaseImages:
    def generate(self, prompt: str, size: tuple[int, int], out: Path, seed: int = 0) -> Path:
        raise NotImplementedError


class PlaceholderImages(BaseImages):
    def __init__(self, **_: Any):
        pass

    def generate(self, prompt: str, size: tuple[int, int], out: Path, seed: int = 0) -> Path:
        h = int(hashlib.md5(prompt.encode()).hexdigest(), 16)
        rng = random.Random(h + seed)
        top, bottom = PALETTES[h % len(PALETTES)]
        w, hgt = size
        img = Image.new("RGB", size, top)
        draw = ImageDraw.Draw(img)
        for y in range(hgt):
            t = y / hgt
            draw.line([(0, y), (w, y)], fill=tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))
        blobs = Image.new("RGBA", size, (0, 0, 0, 0))
        bd = ImageDraw.Draw(blobs)
        for _ in range(7):
            r = rng.randint(w // 8, w // 3)
            x, y = rng.randint(0, w), rng.randint(0, hgt)
            bd.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, rng.randint(25, 60)))
        blobs = blobs.filter(ImageFilter.GaussianBlur(w // 30))
        img = Image.alpha_composite(img.convert("RGBA"), blobs).convert("RGB")
        img.save(out, quality=92)
        return out


class ComfyUIImages(BaseImages):
    def __init__(self, workflow: str = "", url: str | None = None, negative: str = "blurry, text, watermark, deformed", timeout: int = 600, **_: Any):
        self.url = (url or os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")).rstrip("/")
        if not workflow or not Path(workflow).exists():
            raise ImageError("comfyui needs `workflow:` pointing to an API-format workflow JSON")
        self.template = Path(workflow).read_text(encoding="utf-8")
        self.negative, self.timeout = negative, timeout

    def generate(self, prompt: str, size: tuple[int, int], out: Path, seed: int = 0) -> Path:
        # Render at a GPU-friendly size with the same aspect, then fit to the video size.
        w, h = size
        scale = 1024 / max(w, h)
        gw, gh = (int(w * scale) // 64 * 64, int(h * scale) // 64 * 64)
        workflow = self.template
        for key, value in {
            "{{prompt}}": json.dumps(prompt)[1:-1],
            "{{negative}}": json.dumps(self.negative)[1:-1],
            "{{seed}}": str(seed or random.randint(1, 2**31)),
            "{{width}}": str(gw),
            "{{height}}": str(gh),
        }.items():
            workflow = workflow.replace(key, value)
        resp = requests.post(f"{self.url}/prompt", json={"prompt": json.loads(workflow)}, timeout=30)
        if resp.status_code >= 400:
            raise ImageError(f"ComfyUI {resp.status_code}: {resp.text[:300]}")
        prompt_id = resp.json()["prompt_id"]
        deadline = time.time() + self.timeout
        while time.time() < deadline:
            hist = requests.get(f"{self.url}/history/{prompt_id}", timeout=30).json()
            if prompt_id in hist:
                for node in hist[prompt_id].get("outputs", {}).values():
                    for image in node.get("images", []):
                        data = requests.get(f"{self.url}/view", params=image, timeout=60).content
                        fit_cover(Image.open(io.BytesIO(data)), size).save(out, quality=92)
                        return out
                raise ImageError("ComfyUI finished without an image output")
            time.sleep(2)
        raise ImageError("ComfyUI timed out")


class OpenAIImages(BaseImages):
    def __init__(self, model: str = "gpt-image-1", base_url: str | None = None, **_: Any):
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.key = os.environ.get("OPENAI_API_KEY", "")
        self.model = model

    def generate(self, prompt: str, size: tuple[int, int], out: Path, seed: int = 0) -> Path:
        api_size = "1024x1536" if size[1] > size[0] else "1536x1024"
        resp = requests.post(
            f"{self.base_url}/images/generations",
            headers={"Authorization": f"Bearer {self.key}"},
            json={"model": self.model, "prompt": prompt, "size": api_size},
            timeout=300,
        )
        if resp.status_code >= 400:
            raise ImageError(f"Image API {resp.status_code}: {resp.text[:300]}")
        item = resp.json()["data"][0]
        raw = base64.b64decode(item["b64_json"]) if "b64_json" in item else requests.get(item["url"], timeout=60).content
        fit_cover(Image.open(io.BytesIO(raw)), size).save(out, quality=92)
        return out


PROVIDERS = {"placeholder": PlaceholderImages, "comfyui": ComfyUIImages, "openai": OpenAIImages}


def get_images(config: dict[str, Any]) -> BaseImages:
    kind = (config or {}).get("type", "placeholder")
    if kind not in PROVIDERS:
        raise ImageError(f"Unknown image provider '{kind}'. Options: {', '.join(PROVIDERS)}")
    return PROVIDERS[kind](**{k: v for k, v in (config or {}).items() if k not in ("type", "style")})
