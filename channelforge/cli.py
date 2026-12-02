"""Command line: `channelforge <command>`."""

from __future__ import annotations

import argparse
import logging
import os
import shutil
import sys
import threading

from . import __version__, store
from .config import get_channel, load_channels, load_dotenv


def cmd_make(args) -> int:
    from .pipeline import make_episode

    channel = get_channel(args.channel)
    for _ in range(args.count):
        ep = make_episode(channel, args.topic, publish=args.publish)
        print(f"{ep.status:>18}  {ep.id}  {ep.title or ep.topic}")
        if ep.video_path:
            print(f"{'':>18}  {ep.video_path}")
        if ep.error:
            print(f"{'':>18}  ERROR: {ep.error}")
    return 0


def cmd_list(args) -> int:
    for ep in store.all_episodes(args.channel)[: args.limit]:
        print(f"{ep.status:>18}  {ep.id}  [{ep.channel}] {ep.title or ep.topic}")
    return 0


def cmd_approve(args) -> int:
    from .pipeline import approve

    ep = store.find(args.episode)
    if not ep:
        print("Episode not found")
        return 1
    approve(get_channel(ep.channel), ep, publish=not args.no_publish)
    print(f"{ep.status}: {ep.title} {ep.youtube_id}")
    return 0


def cmd_publish(args) -> int:
    from .pipeline import publish_episode

    ep = store.find(args.episode)
    if not ep:
        print("Episode not found")
        return 1
    publish_episode(get_channel(ep.channel), ep)
    print(f"{ep.status}: {ep.title} {ep.youtube_id} {ep.error}")
    return 0 if ep.status == "published" else 1


def cmd_channels(args) -> int:
    channels = load_channels()
    if not channels:
        print("No channels. Copy channels/*.example.yml to a .yaml file to get started.")
    for slug, ch in channels.items():
        p = ch["providers"]
        times = ", ".join(ch["schedule"].get("times", []))
        print(f"{slug:<16} {ch.name:<28} llm={p['llm']['type']} voice={p['voice']['type']} images={p['images']['type']} at {times}")
    return 0


def cmd_dashboard(args) -> int:
    from .dashboard.server import serve
    from .scheduler import run_forever

    if args.autopilot:
        threading.Thread(target=run_forever, daemon=True).start()
    serve(args.host, args.port)
    return 0


def cmd_run(args) -> int:
    from .scheduler import run_forever

    run_forever()
    return 0


def cmd_auth_youtube(args) -> int:
    from .publish.youtube import authorize

    prefix = args.prefix
    cid = os.environ.get(f"{prefix}_CLIENT_ID") or input("Google OAuth client ID: ").strip()
    secret = os.environ.get(f"{prefix}_CLIENT_SECRET") or input("Google OAuth client secret: ").strip()
    token = authorize(cid, secret)
    print("\nAdd these lines to your .env:\n")
    print(f"{prefix}_CLIENT_ID={cid}\n{prefix}_CLIENT_SECRET={secret}\n{prefix}_REFRESH_TOKEN={token}")
    return 0


def cmd_doctor(args) -> int:
    ok = True
    print(f"ChannelForge {__version__}  Python {sys.version.split()[0]}")
    for tool, required in (("ffmpeg", True), ("ffprobe", True), ("piper", False), ("edge-tts", False), ("espeak-ng", False)):
        found = shutil.which(tool)
        mark = "OK " if found else ("MISSING" if required else "-  ")
        ok &= bool(found) or not required
        print(f"  [{mark}] {tool}{'' if found else ('  (required)' if required else '  (optional)')}")
    for var in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "ELEVENLABS_API_KEY", "COMFYUI_URL", "YOUTUBE_REFRESH_TOKEN", "POSTIZ_API_KEY"):
        print(f"  [{'set' if os.environ.get(var) else ' - '}] {var}")
    print(f"  channels: {', '.join(load_channels()) or 'none'}")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="channelforge", description="Your AI YouTube channel in a box.")
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("make", help="make video(s) now")
    s.add_argument("channel")
    s.add_argument("--topic")
    s.add_argument("--count", type=int, default=1)
    s.add_argument("--publish", action="store_true", help="publish straight away if approval is off")
    s.set_defaults(func=cmd_make)

    s = sub.add_parser("list", help="list episodes")
    s.add_argument("--channel")
    s.add_argument("--limit", type=int, default=30)
    s.set_defaults(func=cmd_list)

    s = sub.add_parser("approve", help="approve (and publish) an episode")
    s.add_argument("episode")
    s.add_argument("--no-publish", action="store_true")
    s.set_defaults(func=cmd_approve)

    s = sub.add_parser("publish", help="(re)publish an episode")
    s.add_argument("episode")
    s.set_defaults(func=cmd_publish)

    sub.add_parser("channels", help="show configured channels").set_defaults(func=cmd_channels)
    sub.add_parser("doctor", help="check your setup").set_defaults(func=cmd_doctor)
    sub.add_parser("run", help="autopilot without dashboard").set_defaults(func=cmd_run)

    s = sub.add_parser("dashboard", help="web dashboard (+ autopilot)")
    s.add_argument("--host", default=os.environ.get("CHANNELFORGE_HOST", "127.0.0.1"))
    s.add_argument("--port", type=int, default=int(os.environ.get("CHANNELFORGE_PORT", "8420")))
    s.add_argument("--no-autopilot", dest="autopilot", action="store_false")
    s.set_defaults(func=cmd_dashboard)

    s = sub.add_parser("auth-youtube", help="get a YouTube refresh token")
    s.add_argument("--prefix", default="YOUTUBE", help="env var prefix, e.g. YOUTUBE_KIDS for a second channel")
    s.set_defaults(func=cmd_auth_youtube)
    return p


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
