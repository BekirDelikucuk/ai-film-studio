# Implementation Plan: Local Image Provider

**Branch**: `003-local-image-provider` | **Date**: 2026-12-03 | **Spec**: [spec.md](spec.md)
**Status**: Proposed, pending approval of specification, plan and ADR-0003.

## Summary
Integrate the measured local ComfyUI pipeline into the existing modular monolith, consume approved creative revisions, publish recoverable and reviewable local image candidates, and expose an explicit downstream binding contract. Do not modify renderer or creative domain semantics.

## Technical Context
Python 3.11 application; existing HTTPX, Pydantic, Pydantic Settings, Pillow, Typer and Rich; local JSON and filesystem; pytest with fake providers/transport, Ruff and strict Mypy. Windows RTX 3050 Ti 4 GiB VRAM, 16 GiB RAM. ComfyUI separate embedded Python runtime, configurable executable/root and numeric loopback port (research profile 8189; architecture default 8188 retained for original runtime). No runtime downloads, no new package. Measured research generation ~16 s per 1024x576 still, not an SLA. Fresh owned server per shot initially; no concurrent GPU operations. Max 24 shots per creative revision. Six-shot pilot acceptance.

## Constitution Check
Local-only, hardware constraints, explicit ports, human approval, recovery, no new dependencies, test-first and bounded local storage: design conforms subject to implementation/verification. New ADR requires developer approval. No violation exceptions requested. Recheck at release.

## Project Structure
```
src/ai_film_studio/image_provider/
  __init__.py
  domain/{models,errors}.py
  application/{ports,requests,workflow,service,review}.py
  infrastructure/{creative_input,comfyui,runtime,resources,storage}.py
  interfaces/cli.py
  config.py
  bootstrap.py
tests/unit/image_provider/test_*.py
tests/integration/test_image_provider_integration.py
specs/003-local-image-provider/
docs/adr/0003-local-image-provider.md
```
Each package has an __init__.py. Existing root interfaces/cli.py gains a lazy image command group only. Existing storyboard infrastructure model_session.py gains the reciprocal image resource guard, with targeted regression tests; no change to historical JSON contracts. Read actual remaining modules and tests before editing. No source files created by this design package.

## Design
- Creative adapter uses ProjectStorage(root), RevisionRepository(storage).read_revision(id), PublishedRevision.metadata/storyboard/sources and RevisionApproval(storage, coordinator).status(id). Revalidate under project lock; never acquire the same lock recursively. Use canonical content identity for structured records; raw SHA256 for PNG/model bytes. Do not reuse text-specific request_sha256.
- Explicit application ports for verified creative input, image provider, resource session, candidate store and review. Domain remains free from HTTP/process/filesystem side effects. Workflow construction is pure deterministic mapping with versioned prompt policy.
- Separate image storage under `.images/` (not an unauthorized extension of ProjectStorage writes). Reuse reviewed local path safety patterns; resolve before reading/writing, bounded strict JSON and media, staging on same filesystem, exclusive Windows publication. ProjectStorage may be used for read-only creative inputs; do not bypass its write restrictions. Candidate directory contains image, request, workflow, history, provenance; publish as a group. Immutable attempt and approval records, mutable job checkpoint via atomic replace, explicit reconciliation of crash gaps; no claim of power-loss transaction durability.
- Use shared ResourceCoordinator with exactly the existing per-user state directory and project lock. Keep shared lock held from admission through cleanup. Check existing active-session.json/uncertainty.json via validated existing ResourceSession semantics. Add image-active-session.json and image-uncertainty.json and reciprocal fail-closed guard to Ollama open_model_session under shared lock. Missing state is allowed only for never-started/released sessions; malformed state fails closed. Renderer/external clients remain outside cooperative lock; operator must avoid concurrent renderer/external inference. Recovery never kills unknown PID or unloads unrelated models.
- Own fresh ComfyUI subprocess for each shot using configured absolute executable, argument array, offline flag, localhost, only reviewed IPAdapter allowlist where needed; no shell. Validate process identity, executable and creation time plus listener owner; no attachment to pre-existing server. Record start intent before spawn; crash gap is uncertain. Monitor and close owned process, verify port release, archive evidence. Explicit operator recovery with restart/no-listener/Ollama empty checks and no unrelated process termination; do not claim physical GPU release from these alone.
- Resource admission defaults: RAM >=8192 MiB, commit >=12 GiB, VRAM free >=3400 MiB, temperature <88 C; runtime stop at temperature >=88 C or commit <512 MiB. Recheck before each shot and poll during execution. Check available disk against configured minimum (proposed 2 GiB plus bounded staged outputs). Explicit subprocess/network timeout, 180 s startup, 900 s generation, 5 s request timeout, 3 s polling interval, bounded cleanup. Samples are not continuous telemetry. Failure to measure blocks inference. No forced browser shutdown in application.
- HTTPX local-only, trust_env=False, follow_redirects=False; reject non-2xx, malformed or oversized payloads; explicit local endpoint validation. GET /system_stats, /object_info, /queue, /history; POST /prompt once per attempt; GET /history/{id}; retrieve /view with validated output parameters, not arbitrary server paths/URLs. Persist intent before POST; timeout is uncertain, never auto-resubmit. Validate exact prompt ID and workflow. Fresh server queue/history must be empty before dispatch, final queue empty and history contains only expected ID. Metadata normalization only known LoadImage.is_changed case. No broad metadata stripping.
- Configuration pins runtime commit, custom-node commit/source manifest, model digests and relevant config/package identity. Verify before and after session as applicable, avoid hardcoded machine-specific paths in production code. Use approved research installation without modifying original runtime. Full manifest hashing of large model files once per batch plus stat/identity validation per shot; rehash at end, fail closed on changes. No guarantee against malicious concurrent local modification; single-user trusted workstation.
- Review uses immutable approvals plus explicit candidate selections for export; no automatic approval. Manifest is separate from renderer Storyboard, Feature 005 owns conversion/audio/timeline. Preserve duration_frames and camera_motion verbatim.

## Delivery
788: foundations and US1 with red/green tests. 789: sequential recovery, review/CLI, integration. 790: opt-in real pilot/offline verification, regression, evidence and release. Run targeted tests per task; group reports per milestone. Full regression once at release (and after material fixes if needed). No commits/tags/merges until relevant approval and verification. Preserve PROJECT_HANDOFF.md and all research outputs.

## Complexity Tracking
No constitutional exceptions proposed. Dedicated image storage/session are required because existing storyboard contracts and write authorization are provider-specific.
