# Feature 008: Local Motion Engine

**Status:** Developer approved. See [approval.md](approval.md).

**Baseline:** `9b5cacd130319ece9a9e8aeae9bff424137c5e3d`

## Objective

Evaluate optional local image-to-video or frame animation against the existing still-image camera movement on the target RTX 3050 Ti with 4 GB VRAM. Deliver a reproducible benchmark and verified motion previews. Retain the approved pilot as an immutable production artifact.

## Proposed requirements

| ID | Requirement |
|---|---|
| FR-001 | Use a bounded, explicitly selected approved source image with recorded candidate, image digest, and approval. Keep benchmark previews and production approvals separate. |
| FR-002 | Generate the baseline preview with the released local renderer and document its input, requested motion, exact frames and measured runtime. |
| FR-003 | Evaluate at most one experimental local motion runtime in the initial comparison after approving its exact model, workflow, dependencies and usage rights. Coordinate owned execution with the existing shared GPU admission and preserve uncertainty on failure. |
| FR-004 | Verify preview dimensions, frame count, frame rate, codec, file digest and full decode. Record actual elapsed time, sampled VRAM and temperature, and any admission or cleanup failure. |
| FR-005 | Record separate human assessments for motion quality, identity drift and artifacts. A reproducible failure or resource-limit result is a valid benchmark outcome. |

## Decisions for approval

- Use one short shot for the initial baseline and comparison. Select the actual shot and experimental output parameters once the input and runtime have been reviewed.
- Treat image-to-video as an opt-in experiment. Pilot playback and rendering depend only on existing still-image motion. Integration of an experimental result into a production episode requires its own approval.
- Choose an exact model and installation only after a read-only inventory and compatibility review. No model or dependency addition is authorized by this draft.

## Acceptance

- A baseline preview is fully playable and bound to the approved input.
- The experimental attempt is either measured and independently verified or recorded with its concrete feasibility blocker and preserved logs.
- Release evidence documents technical and visual results separately. The original pilot remains byte-identical.
