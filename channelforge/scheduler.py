"""Autopilot: makes videos at each channel's scheduled times, one job at a time
(so a single GPU is never asked to do two renders at once)."""

from __future__ import annotations

import json
import logging
import queue
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from .config import Channel, data_dir, load_channels
from .pipeline import make_episode

log = logging.getLogger("channelforge")

_jobs: "queue.Queue[tuple[Channel, str | None, bool]]" = queue.Queue()
_current: dict[str, str] = {}
_worker_started = False
_start_lock = threading.Lock()


def _worker() -> None:
    while True:
        channel, topic, publish = _jobs.get()
        _current["channel"] = channel.slug
        try:
            make_episode(channel, topic, publish=publish)
        except Exception:  # never let the worker die
            log.exception("Job crashed")
        finally:
            _current.clear()
            _jobs.task_done()


def ensure_worker() -> None:
    global _worker_started
    with _start_lock:
        if not _worker_started:
            threading.Thread(target=_worker, daemon=True, name="channelforge-worker").start()
            _worker_started = True


def enqueue(channel: Channel, topic: str | None = None, publish: bool = True) -> int:
    ensure_worker()
    _jobs.put((channel, topic or None, publish))
    return _jobs.qsize()


def queue_status() -> dict:
    return {"queued": _jobs.qsize(), "working_on": _current.get("channel", "")}


def _state_path():
    return data_dir() / "scheduler.json"


def _load_state() -> dict:
    try:
        return json.loads(_state_path().read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def due_slots(channel: Channel, state: dict, now: datetime | None = None) -> list[str]:
    sched = channel.get("schedule") or {}
    tz = ZoneInfo(sched.get("timezone", "UTC"))
    local = (now or datetime.now(tz)).astimezone(tz)
    today = local.strftime("%Y-%m-%d")
    slots = []
    for t in sched.get("times", []):
        hh, mm = (int(x) for x in str(t).split(":"))
        key = f"{channel.slug}|{today}|{hh:02d}:{mm:02d}"
        if key not in state and (local.hour, local.minute) >= (hh, mm):
            slots.append(key)
    return slots


def tick(state: dict, now: datetime | None = None) -> list[str]:
    fired = []
    for channel in load_channels().values():
        if channel.get("paused"):
            continue
        for key in due_slots(channel, state, now):
            state[key] = datetime.now().isoformat(timespec="seconds")
            enqueue(channel, None, publish=True)
            fired.append(key)
    return fired


def run_forever(interval: int = 30) -> None:
    ensure_worker()
    state = _load_state()
    # Don't back-fill slots that already passed before the first start today.
    if not state:
        for channel in load_channels().values():
            for key in due_slots(channel, state):
                state[key] = "skipped-on-first-start"
        _state_path().write_text(json.dumps(state, indent=1))
    log.info("Autopilot running for: %s", ", ".join(load_channels()) or "no channels")
    while True:
        if tick(state):
            _state_path().write_text(json.dumps(state, indent=1))
        time.sleep(interval)
