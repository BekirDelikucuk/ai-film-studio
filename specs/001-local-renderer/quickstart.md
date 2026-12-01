# Quickstart: Local Video Renderer

**Feature:** 001-local-renderer
**Status:** Implemented and Verified
**Platform:** Windows / PowerShell

## 1. Scope

Feature 001 renders existing local PNG or JPEG images
and optional PCM WAV audio into a verified MP4.

No AI model inference is required.

## 2. Prerequisites

- Windows.
- Python 3.11.
- uv.
- Git.
- FFmpeg with libx264 and AAC support.
- FFprobe.
- Local filesystem with hard-link support.

The verified development environment uses FFmpeg
and FFprobe 9.1.

GPU acceleration is not required.

## 3. Environment Setup

Run all commands from the repository root.

First-time dependency installation:

```powershell
uv sync --locked
```

After dependencies have been downloaded:

```powershell
uv sync --locked --offline
```

Verify installed tools:

```powershell
uv run --offline python --version
ffmpeg -version
ffprobe -version
```

Initial dependency installation may require network
access. Rendering requires no external service.

## 4. Generate an Example Project

Create a new deterministic pilot project:

```powershell
$pilot = Join-Path (Get-Location).Path (
    "output/phase-h/pilot-quickstart-" +
    [guid]::NewGuid().ToString("N").Substring(0,8)
)

New-Item -ItemType Directory -Path "output/phase-h" -Force | Out-Null

uv run --offline python scripts/generate_pilot_fixtures.py --project-root "$pilot"
```

The generator requires a new project directory directly
under output/phase-h with a pilot- prefix.

Keep the same PowerShell session for subsequent steps.

The generated project contains:

- Six shots.
- Six PNG images.
- Four PCM WAV audio files.
- Two silent shots.
- A storyboard JSON document.
- A fixture manifest.

Generated project structure:

```text
pilot-quickstart-.../
    storyboard.json
    fixture-manifest.json
    assets/
    output/
```

Generated projects and media are excluded from Git.

## 5. Validate the Storyboard

```powershell
uv run --offline python -m ai_film_studio validate "$pilot/storyboard.json" --project-root "$pilot"
```

Expected result: VALIDATION PASSED.

All referenced local assets are checked before rendering.

## 6. Render the Pilot Film

```powershell
uv run --offline python -m ai_film_studio render "$pilot/storyboard.json" --project-root "$pilot" --output pilot.mp4
```

Expected result: RENDER COMPLETED.

Expected output:

```text
$pilot/output/pilot.mp4
```

Final media profile:

- Resolution: 1920x1080.
- Video codec: H.264.
- Frame rate: 24 FPS.
- Pixel format: yuv420p.
- Audio codec: AAC.
- Audio sample rate: 48000 Hz.
- Audio channels: stereo.
- Total frames: 1440.
- Duration: 60 seconds.

The output argument is relative to the authorized
output directory.

Do not prepend output/ to the output argument.

## 7. Inspect the Film

```powershell
uv run --offline python -m ai_film_studio inspect "$pilot/output/pilot.mp4"
```

The inspect command reports technical media metadata.

It is not an independent full-decode command.

The renderer performs full media verification before
publishing the final MP4.

## 8. Reuse Cached Shots

Render the unchanged storyboard to another output:

```powershell
uv run --offline python -m ai_film_studio render "$pilot/storyboard.json" --project-root "$pilot" --output pilot-warm.mp4
```

For unchanged sources, render settings and tool
identities, all six cached shots should be reusable.

Cache reuse still performs integrity validation,
composition and final media verification.

## 9. Recover an Interrupted Job

Cancel an active render using Ctrl+C.

After resolving the failure, run the original render
command again if the output was not published.

Valid completed cache artifacts may be reused.

The retry creates a new render job.

Historical manifests are preserved.

There is no separate CLI resume command.

Forced termination and power-loss durability are
not guaranteed.

## 10. Protect Existing Outputs

Existing output files are protected by default.

An unauthorized replacement returns exit code 4.

Use overwrite only when replacement is intentional:

```powershell
uv run --offline python -m ai_film_studio render "$pilot/storyboard.json" --project-root "$pilot" --output pilot.mp4 --overwrite
```

The existing output is not deleted before replacement.

Replacement media is verified before publication.

## 11. Render Without Shared Cache

```powershell
uv run --offline python -m ai_film_studio render "$pilot/storyboard.json" --project-root "$pilot" --output pilot-no-cache.mp4 --no-cache
```

This disables shared artifact cache reads and writes
for the current render request.

Job manifests and job-owned artifacts may still exist.

## 12. Persistent Project State

Rendering can initialize:

```text
.cache/
    artifacts/
    jobs/
```

Cache identities include source content, relevant
render settings and tool identities.

Do not manually modify cache contents or job manifests
during active rendering.

Concurrent cache writers are outside the accepted scope.

## 13. CLI Exit Codes

| Code | Meaning |
|---:|---|
| 0 | Success |
| 1 | General operation or internal failure |
| 2 | Invalid input or arguments |
| 3 | Missing or invalid dependency |
| 4 | Existing output protected |
| 5 | Operation timeout |
| 6 | Output published but completion persistence failed |
| 130 | Operation cancelled |

For exit code 6, inspect the published output and
job state before retrying.

## 14. Run Quality Checks

```powershell
uv run --offline pytest
uv run --offline ruff check .
uv run --offline ruff format --check .
uv run --offline mypy src scripts/generate_pilot_fixtures.py
```

The final regression contains 3668 passing tests.

See benchmark.md for measured performance.

## 15. Offline Execution

After dependencies and assets are available locally,
rendering can operate without internet connectivity.

Real disconnected execution was verified in T034.

The uv offline option restricts uv network activity.

It does not establish an operating-system network sandbox.

The T034 transcript preserves wrapper success markers
and exit codes but does not contain native CLI stdout.

## 16. Known Limitations

- Local PNG/JPEG and optional PCM WAV input.
- Fixed normalized 1080p and 24 FPS output profile.
- Static, zoom-in, zoom-out and horizontal pan movements.
- Sequential shot rendering.
- No transitions or multi-track audio mixing.
- No AI image, screenplay or speech generation.
- No AI video generation or upscaling.
- No CapCut integration, REST API or GUI.
- Concurrent cache writers are outside the accepted scope.
- Hostile concurrent filesystem changes are outside the scope.
- No forced-termination or power-loss durability guarantee.
- Long-film and photorealistic-source performance are unverified.
- Human review is required before publishing a film.


## 17. Verified Quickstart Results

The documented core workflow was executed using a
new isolated pilot project and the existing local
Python environment.

- Fixture generation: passed.
- Storyboard validation: passed.
- Cold rendering: passed.
- Media inspection: passed.
- Warm rendering: passed.
- Cold render wall time: 136.124 seconds.
- Warm render wall time: 84.909 seconds.
- Warm cache hits: six of six.
- Independent full decoding: two of two passed.
- Both outputs matched the original pilot SHA-256.

Fresh dependency installation was not repeated.

Windows project, storyboard, image, audio and output
paths containing spaces were also verified in a
separate two-second production render.
