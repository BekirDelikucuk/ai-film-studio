# AI Film Studio Constitution

## I. Local-Only Execution

- All AI inference MUST run locally.
- Paid APIs, cloud inference and mandatory subscriptions are prohibited.
- Initial software, dependency and model downloads are permitted.
- Core production workflows MUST support offline execution after installation.
- No external API keys shall be required.

## II. Hardware Constraints

The target development and production environment is:

- Windows
- NVIDIA RTX 3050 Ti
- 4 GB VRAM
- 16 GB RAM

GPU-intensive workloads MUST execute sequentially.

AI models MUST release GPU resources when another workload requires them.

Experimental models MUST be benchmarked before becoming mandatory dependencies.

## III. Specification-Driven Development

Every feature MUST have:

- An approved specification.
- A technical implementation plan.
- A task list.
- Measurable acceptance criteria.
- Automated tests or documented manual verification.

Production code MUST NOT be implemented before the relevant specification is approved.

Implementation MUST remain within the approved scope.

## IV. Architecture

The application MUST begin as a modular monolith.

Use:

- Python 3.11
- uv
- Pydantic
- Typer
- FFmpeg
- SQLite when persistent storage becomes necessary

Maintain explicit boundaries between:

- Domain
- Application
- Infrastructure
- Interfaces

External services MUST be accessed through provider interfaces.

Avoid unnecessary frameworks and infrastructure.

## V. Local AI Providers

The approved initial provider strategy is:

- Ollama for screenplay and storyboard generation.
- ComfyUI for image generation.
- Kokoro for English speech synthesis.
- FFmpeg for video rendering and composition.

Reuse the existing Ollama container running in Docker Desktop with WSL2.

Ollama API endpoint:

http://127.0.0.1:11434

Local coding assistance uses Continue with Ollama.

Additional AI models require compatibility and licensing verification.

## VI. Video Production Requirements

The long-term production goals are:

- English-language cinematic mini-series.
- Photorealistic visual style.
- 1920x1080 output resolution.
- 16:9 aspect ratio.
- 24 frames per second.
- Approximately 10 minutes per episode.
- Two episodes per week.

The initial MVP MUST produce a playable 60-second pilot using local resources.

Full-motion AI video generation is optional until hardware feasibility is demonstrated.

## VII. Reliability and Reproducibility

Rendering MUST support recovery after interruption.

Valid completed artifacts SHOULD be reused.

Record relevant prompts, seeds, model versions, workflow versions and rendering parameters.

A failed shot MUST NOT require regeneration of an entire episode.

## VIII. Testing and Quality

Use pytest for automated testing.

Use Ruff for linting and formatting.

Use mypy for static type checking.

External AI providers MUST be mocked in ordinary automated tests.

Real GPU inference tests MUST be explicitly enabled.

No implementation task may be marked complete without verification evidence.

## IX. Security and Privacy

Local services MUST bind to localhost by default.

Do not commit credentials, model weights, generated production media or private data.

Review third-party dependencies before execution.

Track commercial usage rights for AI models and production assets.

## X. CapCut Integration

CapCut integration MUST remain optional.

The core renderer MUST function without CapCut.

Third-party CapCut MCP servers MUST be reviewed before installation.

Integration testing MUST use disposable projects.

Existing CapCut projects MUST NOT be modified without explicit approval and backup.

## XI. Human Creative Control

The user MUST be able to review and modify scripts, characters, storyboards and final videos.

Automatic publishing is outside the MVP scope.

Generated content MUST receive human review before commercial publication.

## XII. Cost Control

The application MUST require zero paid inference APIs and zero mandatory software subscriptions.

Electricity, storage and hardware consumption SHOULD be measured separately.

No dependency may introduce mandatory recurring charges without an approved constitutional amendment.

## Governance

This constitution takes precedence over implementation plans and AI-generated suggestions.

Architectural changes require an approved Architecture Decision Record.

Specification changes MUST precede behavioral changes.

Any violation MUST be resolved before the affected feature is completed.

**Version:** 1.0.0

**Status:** Approved

**Created:** 2026-11-28