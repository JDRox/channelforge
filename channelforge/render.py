"""Assembles scenes into a finished MP4 with ffmpeg (Ken Burns motion, captions, music)."""

from __future__ import annotations

import random
from pathlib import Path

from .media import duration, require, run
from .models import Episode
from .text import captioned

FPS = 30


def scene_clip(image: Path, audio: Path, out: Path, size: tuple[int, int], seconds: float, index: int) -> Path:
    w, h = size
    frames = max(1, int(round(seconds * FPS)))
    sw, sh = int(w * 1.25) // 2 * 2, int(h * 1.25) // 2 * 2
    # Alternate gentle zoom-in / zoom-out so the video feels alive.
    if index % 2 == 0:
        z = f"min(1+0.12*on/{frames},1.12)"
    else:
        z = f"max(1.12-0.12*on/{frames},1.0)"
    vf = (
        f"scale={sw}:{sh},zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
        f":d={frames}:s={w}x{h}:fps={FPS},format=yuv420p"
    )
    run([
        "ffmpeg", "-y", "-i", str(image), "-i", str(audio),
        "-filter_complex", f"[0:v]{vf}[v];[1:a]aresample=44100,apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{seconds:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-ac", "2", str(out),
    ])
    return out


def pick_music(folder: str | Path, seed: str) -> Path | None:
    folder = Path(folder)
    if not folder.exists():
        return None
    tracks = sorted(p for p in folder.iterdir() if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"})
    return random.Random(seed).choice(tracks) if tracks else None


def render(episode: Episode, workdir: Path, size: tuple[int, int], captions: bool = True,
           music_folder: str | Path = "", music_volume: float = 0.12) -> Path:
    require("ffmpeg")
    clips = []
    for i, scene in enumerate(episode.scenes):
        image = Path(scene.image_path)
        if captions and scene.caption:
            image = captioned(image, scene.caption, workdir / f"scene_{i:02d}_cap.jpg")
        seconds = duration(scene.audio_path) + 0.35
        scene.duration = round(seconds, 2)
        clips.append(scene_clip(image, Path(scene.audio_path), workdir / f"clip_{i:02d}.mp4", size, seconds, i))

    listing = workdir / "clips.txt"
    listing.write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
    joined = workdir / "joined.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(joined)])

    final = workdir / "video.mp4"
    track = pick_music(music_folder, episode.id) if music_folder else None
    if track:
        run([
            "ffmpeg", "-y", "-i", str(joined), "-stream_loop", "-1", "-i", str(track),
            "-filter_complex",
            f"[1:a]volume={music_volume},afade=t=in:d=1[m];"
            "[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-14:TP=-1.5[a]",
            "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", str(final),
        ])
    else:
        run([
            "ffmpeg", "-y", "-i", str(joined), "-af", "loudnorm=I=-14:TP=-1.5",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final),
        ])
    joined.unlink(missing_ok=True)
    for clip in clips:
        clip.unlink(missing_ok=True)
    return final
