# AI Film Studio — System Architecture

**Version:** 1.0.0
**Status:** Approved

## 1. Architecture Style

AI Film Studio uses a modular monolith with Ports and Adapters principles.

The application begins as a local CLI-based Python application.

A REST API and visual frontend may be introduced after the production engine is verified.

## 2. Technology Stack

### Development

- Python 3.11
- uv
- Git
- GitHub Spec Kit
- Cursor
- Continue
- Ollama
- Qwen 2.5 Coder 3B

### Application

- Pydantic
- Pydantic Settings
- Typer
- Rich
- Pillow
- HTTPX

### Quality Assurance

- pytest
- pytest-cov
- Ruff
- mypy

### Production Providers

- Ollama
- ComfyUI
- Kokoro TTS
- FFmpeg
- FFprobe
- Optional local motion models
- Optional CapCut integration

### Storage

- Local filesystem
- JSON manifests
- SQLite when required

## 3. Architectural Layers

### 3.1 Domain

Contains core entities, value objects and business rules.

The domain must not depend on external AI SDKs, HTTP clients, FFmpeg implementations or user interface frameworks.

Potential entities:

- Series
- Season
- Episode
- Scene
- Shot
- Character
- Location
- Asset
- VoiceProfile
- Timeline
- RenderJob

Entities will be introduced only when required by an approved feature.

### 3.2 Application

Contains use cases and orchestration logic.

Responsibilities:

- Validate production input.
- Coordinate providers.
- Manage production stages.
- Execute rendering workflows.
- Manage artifact reuse.
- Report progress.
- Handle cancellation and recovery.

Application services depend on explicit provider interfaces.

### 3.3 Infrastructure

Contains implementations of external and local service adapters.

Responsibilities:

- Ollama HTTP communication.
- ComfyUI HTTP communication.
- Kokoro speech synthesis.
- FFmpeg subprocess execution.
- FFprobe media inspection.
- Filesystem storage.
- Persistent job state.
- Optional CapCut integration.

### 3.4 Interfaces

Exposes application use cases to users.

Initial interface:

- Typer CLI.

Future interfaces:

- FastAPI REST API.
- React and TypeScript studio dashboard.

Business rules must not be duplicated inside interfaces.

## 4. Dependency Direction

Interfaces depend on application services.

Application services depend on domain models and provider contracts.

Infrastructure implements provider contracts.

Domain logic remains independent of infrastructure.

## 5. Provider Contracts

Introduce provider interfaces incrementally:

- ScriptProvider
- StoryboardProvider
- ImageProvider
- SpeechProvider
- MotionProvider
- VideoRenderer
- MediaProbe
- ArtifactStore
- EditorExporter

Each provider must expose validated inputs, explicit outputs and meaningful errors.

Provider implementations must be replaceable without changing domain behavior.

## 6. Production Pipeline

1. Create series and episode.
2. Generate screenplay.
3. Review and approve screenplay.
4. Generate structured storyboard.
5. Review and approve storyboard.
6. Resolve characters and locations.
7. Generate or reuse image assets.
8. Generate or reuse speech assets.
9. Generate optional motion assets.
10. Construct timeline.
11. Render individual shots.
12. Compose episode video and audio.
13. Validate final media.
14. Optionally export to CapCut.
15. Perform human quality review.

## 7. Resource Management

The target GPU contains 4 GB VRAM.

GPU-intensive workloads must not execute concurrently.

The resource manager must coordinate model unloading and workload transitions when AI providers are integrated.

Speech synthesis should use CPU inference where feasible.

Render benchmarks must determine supported model configurations.

## 8. Local Services

Ollama:

- Deployment: existing Docker Desktop container.
- Endpoint: http://127.0.0.1:11434

ComfyUI:

- Deployment: local Windows installation.
- Intended endpoint: http://127.0.0.1:8188

Both services must remain local.

The application must not automatically fall back to external services.

## 9. Persistence

The initial renderer uses JSON job manifests and local files.

SQLite may be introduced when persistent project and job queries are required.

Large media and model files must not be committed to Git.

## 10. Reliability

- Validate input before rendering.
- Preserve intermediate artifacts.
- Use content-aware cache keys.
- Validate generated media.
- Use atomic artifact writes.
- Handle interrupted processes.
- Resume valid completed work.
- Reject unsafe output paths.
- Prevent accidental overwrites.
- Report actionable errors.

## 11. Security

- Use localhost service bindings.
- Do not require external API keys.
- Do not execute untrusted shell commands.
- Use subprocess argument arrays.
- Validate filesystem boundaries.
- Review model and asset licenses.
- Review third-party MCP implementations before execution.

## 12. CapCut Integration

CapCut is an optional editor.

The canonical timeline belongs to AI Film Studio.

The CapCut exporter converts approved timeline data and assets into a supported editing workflow.

The core production system must remain functional without CapCut.

MCP-based integration must be verified against disposable projects before production use.

## 13. Architectural Constraints

- No paid inference.
- No mandatory cloud services.
- No unnecessary microservices.
- No mandatory frontend in the initial MVP.
- No mandatory advanced video models before benchmarks.
- No implementation outside an approved feature specification.

## 14. Verification Strategy

Use unit tests for domain behavior.

Use mocked providers for application tests.

Use integration tests for FFmpeg and filesystem operations.

Use opt-in hardware tests for real AI inference.

Use human review for cinematic and storytelling quality.

## 15. Failure Handling and Resource Safety

- All external provider calls must have explicit timeouts.
- Retry attempts must be bounded and configurable.
- Failed operations must return actionable error information.
- GPU resource ownership must be coordinated across production providers.
- GPU-intensive jobs must never execute concurrently.
- Model resources must be released before starting an incompatible workload.
- Intermediate artifacts must be validated before reuse.
- Cache keys must include relevant input hashes, model versions and configuration.
- Interrupted jobs must preserve successfully completed artifacts.
- Output files must be written atomically.
- Invalid or corrupted artifacts must be regenerated.
- Provider failures must never trigger cloud-based fallback.
- Insufficient memory or disk space must produce a controlled failure.