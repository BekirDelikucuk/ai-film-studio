# AI Film Studio — Product Vision

**Version:** 1.0.0
**Status:** Approved

## 1. Product Overview

AI Film Studio is a local-first AI-powered cinematic video production application.

It enables independent creators to produce recurring cinematic mini-series using locally hosted AI models, automated production workflows and free video editing tools.

The application aims to provide a cost-efficient alternative to commercial AI video production platforms such as Everygen.

## 2. Problem Statement

Commercial AI video generation platforms introduce recurring subscription costs, generation limits and vendor dependencies.

Independent creators need an affordable and repeatable production pipeline that supports long-form storytelling, recurring characters and automated video production.

## 3. Target User

- Independent YouTube content creators.
- Software developers.
- Low-budget filmmakers.
- AI-assisted storytellers.

## 4. Target Environment

- Windows
- NVIDIA RTX 3050 Ti
- 4 GB VRAM
- 16 GB RAM
- Docker Desktop with WSL2
- Locally hosted Ollama
- Cursor with Continue

## 5. Production Goals

- English-language cinematic mini-series.
- Photorealistic visual style.
- Consistent fictional characters.
- Recurring locations and environments.
- Ten-minute episodes.
- Two episodes per week.
- 1920x1080 resolution.
- 16:9 aspect ratio.
- 24 FPS.
- Zero paid API usage.
- Zero mandatory software subscriptions.

Production throughput is a target that must be validated through hardware benchmarks.

## 6. Core Capabilities

### 6.1 Project Management

Create and manage multiple cinematic series, seasons and episodes.

### 6.2 Screenplay Generation

Generate original English-language stories, episode scripts, dialogue and scene descriptions using local language models.

### 6.3 Storyboard Generation

Convert approved scripts into structured and editable cinematic shot descriptions.

### 6.4 Character Management

Maintain recurring character appearances, reference images, clothing, personalities and voice profiles.

### 6.5 Image Generation

Generate cinematic images locally through ComfyUI and compatible open-weight models.

### 6.6 Speech Generation

Generate English narration and character dialogue using local text-to-speech models.

### 6.7 Motion Generation

Create cinematic camera movements, image animations and optional AI-generated motion clips.

Advanced video generation is subject to hardware feasibility.

### 6.8 Audio Production

Combine dialogue, narration, music, ambient audio and sound effects.

### 6.9 Video Composition

Assemble individual shots into complete episodes using FFmpeg.

### 6.10 CapCut Integration

Optionally export production assets and editable timeline information to CapCut.

MCP or draft-based automation requires compatibility and security validation.

### 6.11 Production Recovery

Resume interrupted jobs and reuse validated assets without unnecessary regeneration.

## 7. MVP Definition

The initial MVP must generate a playable 60-second cinematic pilot using entirely local resources.

The MVP includes:

- Structured storyboard input.
- Local image assets.
- Optional local audio assets.
- Cinematic camera movements.
- Sequential shot rendering.
- Final MP4 composition.
- Render progress.
- Artifact reuse and recovery.

AI providers will be integrated incrementally after the local renderer is verified.

## 8. Out of Scope for Initial MVP

- Cloud inference.
- Paid generation APIs.
- Multi-user SaaS deployment.
- Subscription billing.
- Automatic YouTube publishing.
- Mandatory full-motion AI video generation.
- Advanced timeline editing.
- Distributed GPU rendering.

## 9. Success Metrics

- A playable 60-second pilot.
- Verified 1920x1080 output.
- Verified 24 FPS.
- Zero required external API calls.
- Successful offline execution.
- Successful recovery from interrupted rendering.
- Measurable render duration and resource consumption.
- Human-approved cinematic quality.

## 10. Long-Term Vision

Build a complete local cinematic production studio with a visual interface, interchangeable AI providers, recurring character management, editable storyboards, reusable assets and automated episode generation.

## 11. Production Constraints

- Native AI image and video generation resolutions may be lower than the final output resolution.
- Upscaling and cinematic composition may be used to achieve 1920x1080 output.
- Full-motion AI video generation is not a mandatory requirement.
- Ten-minute episodes and two episodes per week are production targets, not guaranteed performance levels.
- Production throughput must be validated using real hardware benchmarks.
- All mandatory production capabilities must remain available offline after initial installation.
- Commercial publishing requires verified model and asset usage rights.