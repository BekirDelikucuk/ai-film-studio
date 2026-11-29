# Implementation Plan: Local Video Renderer

**Feature:** 001-local-renderer
**Version:** 1.0.0
**Status:** Draft

## 1. Summary

Implement a local CLI application that validates structured storyboards and renders existing image and audio assets into cinematic MP4 videos using FFmpeg.

The implementation must support deterministic frame timing, camera movement, artifact caching, failure recovery and final media validation.

No AI inference is required.

## 2. Technical Context

- Language: Python 3.11
- Package manager: uv
- Validation: Pydantic v2
- CLI: Typer
- Terminal output: Rich
- Image validation: Pillow
- Rendering: FFmpeg
- Media inspection: FFprobe
- Persistence: JSON and local filesystem
- Testing: pytest
- Linting and formatting: Ruff
- Static type checking: mypy
- Target platform: Windows

Hardware:

- NVIDIA RTX 3050 Ti
- 4 GB VRAM
- 16 GB RAM

CPU rendering is the initial supported execution mode.

## 3. Constitution Compliance

- Local-only execution: Required.
- Paid APIs: Prohibited.
- Cloud inference: Prohibited.
- GPU concurrency: Not required.
- Modular monolith: Required.
- Specification-driven implementation: Required.
- Automated testing: Required.
- Human approval: Required.

No constitutional exceptions are required.

## 4. Source Structure

### Domain

- domain/enums.py
- domain/models.py
- domain/errors.py

Responsibilities:

- Storyboard and Shot models.
- CameraMotion and RenderStatus enums.
- OutputProfile model.
- RenderJob and RenderArtifact models.
- Frame-count validation.
- Domain-specific errors.

### Application

- application/ports.py
- application/validator.py
- application/render_service.py

Responsibilities:

- Define provider interfaces.
- Validate production input.
- Coordinate rendering stages.
- Manage progress.
- Coordinate cache reuse.
- Handle rendering failure and recovery.

### Infrastructure

- infrastructure/ffmpeg.py
- infrastructure/ffprobe.py
- infrastructure/filesystem.py
- infrastructure/cache.py
- infrastructure/manifest.py

Responsibilities:

- Execute FFmpeg commands.
- Inspect media properties.
- Validate decoding.
- Resolve and validate local paths.
- Calculate content hashes.
- Manage cached artifacts.
- Persist job manifests atomically.

### Interfaces

- interfaces/cli.py
- __main__.py
- config.py

Responsibilities:

- Parse command-line arguments.
- Load configuration.
- Construct application dependencies.
- Display progress and errors.
- Return meaningful process exit codes.

## 5. Implementation Phases

### Phase A: Domain Foundation

Implement enums, domain models and validation rules.

Verify JSON parsing, schema versions, unique shot identifiers, required fields, camera movement values and exact frame-count calculations.

### Phase B: Input Validation

Implement safe local path resolution, image validation, WAV validation and FFmpeg availability checks.

All input assets must be validated before rendering begins.

### Phase C: Media Infrastructure

Implement FFmpeg and FFprobe subprocess adapters.

Use argument arrays with shell execution disabled.

Apply configurable timeouts.

Capture meaningful errors.

### Phase D: Shot Rendering

Implement static shots, zoom-in, zoom-out, pan-left and pan-right.

Preserve aspect ratio.

Use exact frame counts.

Normalize audio and generate silence when needed.

### Phase E: Video Composition

Combine shots in storyboard order.

Maintain exact video frame counts.

Avoid cumulative audio timing errors.

Encode final audio consistently.

Validate final output before publication.

### Phase F: Cache and Recovery

Implement SHA-256 cache keys.

Validate cached artifacts before reuse.

Persist job manifests atomically.

Regenerate only invalid or changed shots.

Preserve completed artifacts on failure.

### Phase G: CLI Integration

Expose storyboard validation, rendering and media inspection commands.

Display progress and actionable errors.

Protect existing output files by default.

### Phase H: End-to-End Verification

Generate local test fixtures.

Render a 60-second pilot.

Verify all acceptance criteria.

Document performance and known limitations.

## 6. Rendering Profile

- Resolution: 1920x1080
- FPS: 24
- Video encoder: libx264
- Video codec: H.264
- Pixel format: yuv420p
- Container: MP4
- Audio codec: AAC
- Audio sample rate: 48000 Hz
- Audio channels: 2
- CRF: 20
- Preset: fast

Quality settings remain configurable within validated limits.

## 7. Timing Strategy

Use integer frame counts internally.

Accept positive integer duration_frames directly.

Reject zero, negative, fractional, boolean and string frame counts.

Do not silently round durations.

The final expected video frame count equals the sum of all shot frame counts.

Use sample-accurate PCM audio during intermediate production.

Encode AAC during final composition to avoid cumulative encoder delay.

## 8. Camera Motion Strategy

Use FFmpeg filters.

Static shots must preserve a fixed frame.

Zoom shots must apply deterministic scaling over the requested frame count.

Horizontal pan shots must move across a valid image region.

Pan rendering must provide sufficient horizontal overscan.

Use fixed initial motion parameters.

Verify motion direction using controlled test images.

Handle single-frame shots without division by zero.

## 9. Filesystem Strategy

Resolve input paths against the configured project root.

Restrict input assets to the authorized asset root.

Restrict generated media to the authorized output root.

Reject traversal, unauthorized absolute paths, network URLs and filesystem boundary bypasses.

Use temporary files on the destination filesystem.

Preserve existing valid output on rendering failure.

Do not overwrite final output without authorization.

## 10. Cache and Recovery Strategy

Use SHA-256 content-based cache keys.

Include source hashes, timing, motion parameters, rendering settings and renderer versions.

Verify cached file hashes, media properties and decoding integrity.

Persist completed shot metadata after each successful render.

Resume interrupted jobs by revalidating existing artifacts.

Incomplete artifacts must never be treated as valid.

## 11. Error Handling

Handle:

- Invalid JSON.
- Unsupported schema versions.
- Missing assets.
- Invalid or corrupted media.
- Invalid shot durations.
- Missing FFmpeg or FFprobe.
- Unsafe paths.
- Subprocess timeouts.
- Rendering failures.
- Invalid cache metadata.
- Insufficient storage.
- User cancellation.
- Unauthorized output overwrite.

Return actionable errors and non-zero CLI exit codes.

## 12. Proposed CLI Contract

Validation:

python -m ai_film_studio validate STORYBOARD --project-root PATH

Rendering:

python -m ai_film_studio render STORYBOARD --project-root PATH --output NAME.mp4

Media inspection:

python -m ai_film_studio inspect VIDEO

Optional rendering flags:

- --overwrite
- --no-cache

Cache reuse is enabled by default.

The output path is relative to the authorized output directory.

## 13. Testing Strategy

### Unit Tests

- Model validation.
- Frame-count calculations.
- Duplicate shot detection.
- Enum validation.
- Cache key generation.
- Path security.
- Manifest serialization.
- Error handling.

### Integration Tests

- FFmpeg command execution.
- FFprobe metadata extraction.
- Image and audio validation.
- Camera movement rendering.
- Video composition.
- Cache validation.
- Atomic file operations.

### End-to-End Tests

- Render a 60-second storyboard.
- Verify exactly 1440 video frames.
- Verify output resolution and codecs.
- Verify full decoding.
- Verify cache reuse.
- Verify interrupted job recovery.
- Verify output protection.
- Verify offline execution.

## 14. Quality Gates

Run:

- uv run pytest
- uv run ruff check .
- uv run ruff format --check .
- uv run mypy src

All relevant tests must pass before a task is marked complete.

## 15. Definition of Done

- All approved functional requirements implemented.
- All acceptance criteria verified.
- No mandatory external network requests.
- No additional AI model dependencies.
- Successful execution on Windows.
- A playable 60-second MP4 produced.
- Recovery and cache behavior verified.
- Known limitations documented.
- Changes committed to the feature branch.

## 16. Out of Scope

Do not implement Ollama, ComfyUI, Kokoro, CapCut, REST API, GUI, character management or AI video generation in this feature.