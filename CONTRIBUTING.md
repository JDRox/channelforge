# Contributing

Thanks for helping! The easiest wins:

- **New providers.** Add a class to `channelforge/providers/` (voice, images or llm) and register it in that file's `PROVIDERS` map. Keep extra dependencies optional: call a CLI or an HTTP API rather than adding a required package.
- **Channel templates.** Add a `channels/<idea>.example.yml` with a niche, style and settings that work well.
- **Dashboard.** Everything lives in `channelforge/dashboard/static/index.html`, with no build step.

## Dev setup

```bash
pip install -e ".[dev]"
pytest -q            # needs ffmpeg for the end-to-end tests
```

Please keep the core light: standard library, `requests`, `PyYAML` and `Pillow`.
