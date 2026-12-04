# AI Film Studio

AI Film Studio is a local-first toolkit for producing cinematic episodes on Windows. It takes a structured storyboard through image and speech generation, timeline editing, and verified MP4 rendering. Human approvals stay tied to the exact revisions and assets they cover, so a project can be reviewed and resumed without losing its production history.

## What it does

- **Plan and generate** storyboards with Ollama, cinematic stills with ComfyUI, and English speech with Kokoro. Track recurring characters, locations, and unresolved story threads.
- **Edit and preview** shot order, frame durations, and audio placement in a browser dashboard backed by a loopback API. Save immutable timeline revisions and review alternate stills before applying them.
- **Render and deliver** 1920×1080 H.264 video at 24 fps with stereo AAC and optional SRT subtitles. Assemble longer episodes from approved segments or export a portable package for manual editing in CapCut Desktop.
- **Prepare episodes in batches** from reusable templates. Pause for approvals, resume from saved checkpoints, and reuse verified packages. Benchmark render caching and inspect local RAM, commit headroom, and GPU memory.

## Get started

Install Python 3.11, uv, FFmpeg, and FFprobe. From the repository root, sync the local environment and inspect the CLI.

```powershell
uv sync
uv run ai-film-studio --help
```

Set up a project with a storyboard and the local images and audio it references, then validate and render it.

```powershell
uv run ai-film-studio validate C:/path/to/project/storyboard.json --project-root C:/path/to/project
uv run ai-film-studio render C:/path/to/project/storyboard.json --project-root C:/path/to/project --output episode.mp4
```

The core renderer can work with existing media on the CPU. Local model runtimes are configured separately. Development and live image acceptance targeted Windows with an RTX 3050 Ti Laptop GPU and 16 GB of system RAM.

## Guides

| Workflow | Guide |
| --- | --- |
| Local image generation | [ComfyUI provider quickstart](specs/003-local-image-provider/quickstart.md) |
| Browser studio and timeline | [Dashboard](specs/012-studio-dashboard/quickstart.md) · [Timeline editor](specs/013-timeline-editor/quickstart.md) |
| Audio, subtitles, and CapCut | [Audio and subtitles](specs/007-audio-subtitle-engine/quickstart.md) · [CapCut Desktop import](specs/009-capcut-integration/quickstart.md) |
| Multi-episode workflows | [Long-episode assembly](specs/010-long-episode-production/quickstart.md) · [Series continuity](specs/014-series-continuity/quickstart.md) · [Batch preparation](specs/016-production-workflow-automation/quickstart.md) |
| Hardware and performance | [Resource benchmarks](specs/015-resource-optimization/quickstart.md) |

The local acceptance recorded a 60-second pilot, the ten-minute *The Second Signal* master, and a verified CapCut Desktop import. Production media and model weights are stored locally outside the repository. Experimental motion generation and physical network-isolation checks are documented separately. [Acceptance and roadmap](docs/roadmap.md)

## Development checks

```powershell
uv run pytest -q
uv run ruff check .
uv run mypy src
```

The final implementation regression passed 4,451 tests. Ordinary tests use fixtures and fake model providers. [Verification record](specs/016-production-workflow-automation/tasks.md)
