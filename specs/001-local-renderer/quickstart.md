# Quickstart: Local Video Renderer

**Status:** Planned usage — implementation pending

## Prerequisites

- Windows
- Python 3.11
- uv
- FFmpeg
- FFprobe

## Environment Setup

Run:

    uv sync --locked

After dependencies have been downloaded, use offline mode when required:

    uv sync --locked --offline

## Verify Dependencies

    uv run python --version
    ffmpeg -version
    ffprobe -version

## Example Project Structure

    projects/pilot/
        storyboard.json
        assets/
            shot-001.png
            shot-002.png
        output/

## Validate Storyboard

    uv run python -m ai_film_studio validate projects/pilot/storyboard.json --project-root projects/pilot

## Render Video

    uv run python -m ai_film_studio render projects/pilot/storyboard.json --project-root projects/pilot --output pilot.mp4

## Expected Output

    projects/pilot/output/pilot.mp4

## Inspect Video

    uv run python -m ai_film_studio inspect projects/pilot/output/pilot.mp4

## Resume Rendering

Run the original render command again after resolving the failure.

Valid cached artifacts are reused automatically.

## Overwrite Output

Use the --overwrite option only when replacing an existing final video is intentional.

## Run Tests

    uv run pytest
    uv run ruff check .
    uv run ruff format --check .
    uv run mypy src

## Limitations

Feature 001 requires existing local image and optional WAV audio assets.

AI image generation, screenplay generation, speech synthesis and CapCut integration are not yet available.