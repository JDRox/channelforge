<div align="center">

# ▶ ChannelForge

**Your AI YouTube channel in a box.**
Give it a channel idea. It writes, voices, illustrates, edits and uploads videos on a schedule. Self-hosted, free and open source.

[![CI](https://github.com/JDRox/channelforge/actions/workflows/ci.yml/badge.svg)](https://github.com/JDRox/channelforge/actions/workflows/ci.yml)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0-7c5cff.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.10%2B-00d4ff.svg)
![Self-hosted](https://img.shields.io/badge/self--hosted-yes-2fd47a.svg)
[![Stars](https://img.shields.io/github/stars/JDRox/channelforge?style=social)](https://github.com/JDRox/channelforge/stargazers)

`idea → script → voice → visuals → video → your approval → YouTube + socials`

<table><tr>
<td width="70%"><img src="docs/dashboard.png" alt="ChannelForge dashboard"></td>
<td width="30%"><img src="docs/demo.gif" alt="A Short made by ChannelForge"><br><sub>A Short rendered by the zero-key demo</sub></td>
</tr></table>

**⭐ If this saves you a subscription, star the repo. It helps other creators find it.**

</div>

---

## Why ChannelForge?

"Faceless channel" tools usually cost $30–$300 a month, lock you into their models, and keep your content on their servers.
ChannelForge runs on **your** machine: a laptop, a gaming PC with a GPU, or a cheap cloud server.

- 🧠 **Any brain:** Claude, OpenAI, or a free local model through Ollama
- 🎙 **Any voice:** free local Piper, free Edge neural voices, ElevenLabs, or OpenAI
- 🎨 **Any art:** your own GPU through ComfyUI (SDXL, Flux and others), or an image API
- 🎬 **Real editing:** Ken Burns motion, burned-in captions, background music, loudness levelled to YouTube's −14 LUFS, and auto thumbnails
- 📱 **Shorts or long-form:** 9:16 or 16:9 from one setting
- 🧍 **Consistent characters:** describe your cast once and it's used in every scene
- ✅ **Human in the loop:** nothing goes live until you click *Approve* (or turn approval off and run fully on autopilot)
- 📤 **Publishing:** YouTube upload with AI-content disclosure, plus cross-posting to Instagram, TikTok, X and more through [Postiz](https://postiz.com)
- 🗂 **Many channels:** one YAML file per channel, each with its own schedule
- 🪶 **Tiny:** 3 Python dependencies, no database, no Redis, nothing else to run

## 60-second demo (no API keys)

```bash
git clone https://github.com/JDRox/channelforge && cd channelforge
pip install -e .            # Python 3.10+ and ffmpeg required
channelforge make demo      # renders a real Short in data/episodes/demo/
channelforge dashboard      # open http://localhost:8420
```

The demo channel uses placeholder art and no voice so it works anywhere. Swap in real providers when you're ready.

## Run it 24/7 with Docker

```bash
cp .env.example .env        # add your keys
docker compose up -d        # dashboard + autopilot on http://localhost:8420
```

## Make your own channel

Copy `channels/kids-songs.example.yml` or `channels/facts.example.yml` to `channels/<name>.yaml` and edit it:

```yaml
name: Mind Blown Daily
niche: mind-blowing science and history facts
audience: adults 18-35 who scroll Shorts
style: fast, confident, cliffhanger in every line
format: short
scenes: 7
characters: "Dr. Spark, a cheerful robot scientist with a lightbulb head"   # optional

providers:
  llm:    { type: anthropic, model: claude-sonnet-5-5 }   # or ollama / openai
  voice:  { type: edge, voice: en-US-AndrewNeural }       # or piper / elevenlabs / openai
  images: { type: comfyui, workflow: workflows/sdxl_api.json, style: "cinematic, 35mm" }

music:    { folder: assets/music/facts, volume: 0.12 }
schedule: { times: ["11:50", "19:50"], timezone: Europe/London }
review:   { require_approval: true }

publish:
  youtube: { enabled: true, privacy: public, category_id: "27" }
  postiz:  { enabled: true, integrations: [{ id: "your-instagram-id", type: instagram, post_type: post }] }
```

Leave `topics:` empty and the AI brainstorms new topics without repeating itself. You can also list topics to work through first.

## Providers

| Step   | Free / local                             | Paid / cloud                       |
|--------|------------------------------------------|------------------------------------|
| Script | `ollama` (Llama, Qwen, Mistral...)       | `anthropic` (Claude), `openai`     |
| Voice  | `piper`, `edge`, `espeak`                | `elevenlabs`, `openai`             |
| Images | `comfyui` on your GPU                    | `openai`                           |
| Music  | your own tracks in `assets/music/`       | –                                  |

**ComfyUI:** export your workflow with *Save (API Format)* and put the placeholders `{{prompt}}`, `{{negative}}`, `{{seed}}`, `{{width}}` and `{{height}}` where they belong. `workflows/sdxl_api.json` is a ready-made SDXL example.

## Connect YouTube

1. In [Google Cloud Console](https://console.cloud.google.com/), create a project, enable **YouTube Data API v3**, and create an **OAuth client ID** of type *Desktop app*.
2. Run `channelforge auth-youtube` and sign in with the channel's Google account.
3. Paste the three lines it prints into `.env`. For more channels, use `--prefix YOUTUBE_KIDS` and set `credentials_env_prefix: YOUTUBE_KIDS` in that channel's config.

> New Google API projects can only upload **private** videos until Google approves an audit of the project. Request it from the API console once you're happy with your output.

## Commands

```
channelforge make <channel> [--topic "..."] [--count 3]   make videos now
channelforge dashboard                                    web UI + autopilot
channelforge run                                          autopilot only (headless)
channelforge list | approve <id> | publish <id>           manage episodes
channelforge channels | doctor                            check your setup
```

## Use it responsibly

- **Disclose AI content.** ChannelForge sets YouTube's "altered or synthetic content" flag by default.
- **Quality beats quantity.** YouTube demonetizes channels for "inauthentic" or mass-produced repetitive content. Keep approval on, publish fewer and better videos, and give each channel a real point of view.
- **Only use music, voices and characters you have rights to.** The writer prompt refuses real song lyrics and famous characters.
- **Kids' channels** must set `made_for_kids: true` (COPPA).
- **Protect the dashboard.** Set `CHANNELFORGE_TOKEN` before exposing it beyond localhost.

## How it works

```
channelforge/
  writer.py        topic brainstorm + structured script (JSON) from the LLM
  providers/       llm.py · voice.py · images.py (plug-in style, add your own)
  render.py        ffmpeg: Ken Burns clips, captions, music ducking, loudnorm
  pipeline.py      the production line + approval gate
  scheduler.py     per-channel schedules, one job at a time (GPU friendly)
  publish/         youtube.py (resumable upload) · postiz.py (cross-posting)
  dashboard/       standard-library web server + single-file glass UI
```

Every episode is a folder in `data/episodes/<channel>/<id>/` containing `episode.json`, scene images, audio, `video.mp4` and `thumbnail.jpg`. You can see and back up everything.

## Roadmap

- [ ] Word-level animated captions (karaoke style)
- [ ] Image-to-video scenes (Wan, LTX-Video, Kling)
- [ ] AI music generation per video
- [ ] Analytics loop: learn which topics and hooks perform and feed that back to the writer
- [ ] TikTok and Instagram Reels direct upload
- [ ] One-click templates: kids songs, Bible stories, history, finance, motivation

PRs welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

GNU AGPL-3.0. Build something great with it. You're free to use, change and
share it — if you run a modified version (including as a network service) or
distribute it, your version must stay open under the same licence, so
improvements flow back to everyone.
