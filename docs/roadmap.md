# AI Film Studio — Development Roadmap

## Development Strategy

Develop one independently testable feature at a time.

Every feature requires an approved specification, plan, tasks and acceptance criteria.

Do not introduce later-phase dependencies prematurely.

## Phase 0 — Project Foundation

- [x] Windows development environment.
- [x] Docker Desktop and WSL2.
- [x] NVIDIA GPU integration.
- [x] Ollama installation.
- [x] Local Qwen Coder model.
- [x] Continue integration.
- [x] GitHub Spec Kit.
- [x] Python project initialization.
- [x] Project constitution.
- [x] Agent instructions.
- [x] Initial Git commit.
- [x] Product vision approval.
- [x] Architecture approval.
- [x] Roadmap approval.

## Phase 1 — Local Production Engine

### Feature 001: Local Video Renderer

Render structured storyboards containing local images and optional audio into cinematic MP4 videos.

Deliverable: A playable 60-second video using local assets.

### Feature 002: Storyboard Engine

Generate and validate structured storyboards using Ollama.

Dependency: Feature 001.

### Feature 003: Local Image Provider

Integrate ComfyUI and compatible SD 1.5 models.

Dependency: Feature 002.

### Feature 004: Local Speech Provider

Generate English narration and dialogue using Kokoro TTS.

Dependency: Feature 002.

### Feature 005: Episode Orchestrator

Coordinate storyboard, image, speech and rendering providers.

Dependencies: Features 001–004.

Deliverable: An AI-generated 60-second cinematic pilot.

## Phase 2 — Production Quality

### Feature 006: Character and Location Management

Manage recurring characters, reference images, appearance metadata, voice profiles and reusable locations.

### Feature 007: Audio and Subtitle Engine

Support narration, dialogue, music, sound effects, audio mixing and SRT subtitles.

### Feature 008: Local Motion Engine

Benchmark optional image-to-video and animation models.

Advanced local video generation remains experimental until hardware compatibility is verified.

### Feature 009: CapCut Integration

Investigate and validate optional CapCut MCP or draft-based timeline export.

### Feature 010: Long Episode Production

Support approximately ten-minute cinematic episodes.

Measure throughput, storage usage, visual quality and hardware consumption.

Deliverable: A complete locally generated cinematic episode.

## Phase 3 — Studio Interface

### Feature 011: Local REST API

Expose existing application use cases through FastAPI.

### Feature 012: Studio Dashboard

Create a React and TypeScript interface for project management, storyboards, characters, assets and render jobs.

### Feature 013: Timeline Editor

Support shot ordering, duration editing, audio placement, preview and targeted regeneration.

### Feature 014: Series Continuity

Manage seasons, episode history, canonical character facts and unresolved plot threads.

## Phase 4 — Production Optimization

### Feature 015: Resource Optimization

Improve model scheduling, memory management and rendering efficiency using measured benchmarks.

### Feature 016: Production Workflow Automation

Support reusable templates, batch episode preparation and human approval checkpoints.

The local implementation reached Feature 016 on 2026-12-05. Its final regression passed 4,451 tests. [Automation verification](../specs/016-production-workflow-automation/tasks.md)

On 2026-12-05 the developer elected to skip the physical network-disconnection checks. Local ComfyUI and guarded Kokoro smoke tests passed with the network connected. The CapCut Desktop video and editable subtitle import check passed in a disposable project. The current roadmap's local acceptance work is closed with the network-disconnection exception recorded. [Image acceptance](../specs/003-local-image-provider/acceptance.md) · [Speech acceptance](../specs/004-local-speech-provider/acceptance.md) · [CapCut acceptance](../specs/009-capcut-integration/acceptance.md)

## Completion Policy

A feature is complete only when:

- Its specification is approved.
- Its implementation plan is approved.
- Required tasks are completed.
- Acceptance criteria are verified.
- Automated tests pass.
- Known limitations are documented.
- Relevant documentation is updated.
- Changes are committed to Git.
