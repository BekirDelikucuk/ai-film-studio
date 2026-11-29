# Technical Research: Local Video Renderer

**Feature:** 001-local-renderer
**Status:** Proposed technical decisions
**Version:** 1.0.0

## R-001: Video Rendering Engine

### Decision

Use FFmpeg through Python subprocess calls.

### Alternatives

- MoviePy
- OpenCV
- PyAV

### Rationale

FFmpeg provides image scaling, camera animation, audio processing, encoding and video composition without requiring additional heavy Python dependencies.

### Verification

Verify FFmpeg and FFprobe availability and required encoder support on the target Windows machine.

## R-002: Media Validation

### Decision

Use FFprobe JSON output for media metadata inspection.

Use FFmpeg decoding checks when verifying cached and final artifacts.

### Rationale

Metadata inspection verifies media properties but does not guarantee that the entire file can be decoded.

## R-003: Storyboard Validation

### Decision

Use Pydantic v2 models and a versioned local JSON contract.

### Rationale

Typed models provide structured validation errors and predictable application boundaries.

No external schema resolution is required.

## R-004: Image Validation

### Decision

Use Pillow to verify supported image formats and image integrity.

Preserve aspect ratio through scaling and center cropping.

### Rationale

Pillow provides lightweight image inspection without requiring GPU inference.

## R-005: Camera Movement

### Decision

Use FFmpeg filters for static images, zoom-in, zoom-out and horizontal panning.

### Rationale

Deterministic image animation is computationally cheaper than generative video inference.

### Verification

Use controlled test images to verify movement direction, frame count and output dimensions.

## R-006: Video Output

### Decision

Use the following normalized output profile:

- Container: MP4
- Video codec: H.264
- Encoder: libx264
- Width: 1920
- Height: 1080
- FPS: 24
- Pixel format: yuv420p
- Audio codec: AAC
- Audio sample rate: 48000 Hz
- Audio channels: 2

Use CRF 20 and the fast encoder preset as initial configurable defaults.

### Rationale

A normalized profile simplifies video composition and provides broad playback compatibility.

Encoding quality and speed must be benchmarked before establishing production defaults.

## R-007: Duration Representation

### Decision

Use integer frame counts internally.

Accept positive integer duration_frames in the storyboard.

Avoid accumulated floating-point duration errors.

### Rationale

Frame-based timing provides deterministic shot and episode durations.

A 60-second episode must contain exactly 1440 video frames.

## R-008: Audio Normalization

### Decision

Normalize audio to stereo at 48000 Hz.

Generate silence for missing audio.

Pad short audio to the shot duration.

Reject audio that exceeds the permitted shot duration.

### Rationale

Consistent audio streams simplify clip concatenation and synchronization.

AAC encoder delay and padding must be considered during final audio verification.

## R-009: Artifact Caching

### Decision

Use SHA-256-based cache keys.

Include:

- Source image content hash.
- Source audio content hash, when available.
- Shot duration in frames.
- Camera movement parameters.
- Output profile.
- Renderer version.
- FFmpeg version.

### Rationale

Content-aware caching allows safe reuse of unchanged shots.

Cached clips must also pass media validation.

## R-010: Job Persistence

### Decision

Use local JSON manifests for the initial feature.

### Alternatives

- SQLite
- External job queue
- Distributed task processing

### Rationale

JSON manifests are sufficient for a sequential, single-user rendering workflow.

SQLite may be introduced in a later feature.

## R-011: Atomic Artifact Writes

### Decision

Render to temporary files in the destination filesystem.

Validate temporary artifacts before moving them into their final locations.

Use atomic replacement for authorized output overwrites.

Prevent unauthorized replacement of existing files.

### Rationale

Interrupted renders must not corrupt previously valid artifacts.

## R-012: Process Management

### Decision

Use subprocess argument arrays with shell execution disabled.

Apply explicit execution timeouts.

Capture actionable FFmpeg error messages.

Terminate child processes safely after cancellation or timeout.

### Rationale

This approach improves Windows compatibility, security and failure recovery.

## R-013: Offline Execution

### Decision

Use only installed binaries, local files and local Python dependencies.

Reject network URLs and unauthorized paths.

Restrict FFmpeg inputs to supported local media types and required local protocols.

### Rationale

The complete rendering workflow must operate without external services.

## R-014: Testing Strategy

### Decision

Use pytest with generated image and audio fixtures.

Separate unit, integration and end-to-end tests.

Do not require real AI models.

### Rationale

The renderer can be verified independently from GPU inference and external providers.

## R-015: Hardware Compatibility

### Decision

Use CPU-based FFmpeg encoding as the initial supported rendering mode.

Execute shots sequentially.

### Rationale

The target RTX 3050 Ti GPU is reserved for later AI workloads.

CPU rendering avoids mandatory GPU contention.

## Open Verification Items

- Confirm libx264 encoder availability.
- Confirm AAC encoder availability.
- Confirm zoompan filter availability.
- Confirm concat demuxer availability.
- Verify Windows paths containing spaces.
- Benchmark rendering speed.
- Verify frame accuracy and audio synchronization.
- Verify interruption recovery.
- Verify offline execution.

These items require actual execution evidence before being marked complete.