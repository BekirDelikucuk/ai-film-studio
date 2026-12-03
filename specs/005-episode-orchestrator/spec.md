# Feature 005: Episode Orchestrator

**Status:** Developer approved. See [approval.md](approval.md).

**Baseline:** `eb1fbfe8ba7b8977e5b8ab1680e55e2d7ebf74f3`

## Deliverable

Produce a playable 60-second local English pilot titled *Signal from Tomorrow* from the six-shot approved creative revision. Use explicitly selected approved local image candidates, approved speech, and the existing renderer. Publish an MP4 at 1920×1080, 24 fps and exactly 1,440 video frames.

## Proposed requirements

| ID | Requirement |
|---|---|
| FR-001 | Verify the Feature 002 creative revision and approval. Match the revision, content digest, approval ID, and ordered shot inventory across upstream inputs. |
| FR-002 | Validate the Feature 003 image-binding manifest and recheck every selected candidate's explicit image approval and current bytes. Require exactly one approved image per shot. |
| FR-003 | Verify the Feature 004 speech job and manifest, including the exact bytes for each selected spoken line. Require approved clip identities for pilot dialogue. Silent shots need no speech clip. |
| FR-004 | Preserve shot order, frame counts and camera motion. Produce renderer-compatible per-shot audio for spoken shots and report any timing overflow before rendering. |
| FR-005 | Invoke the existing Feature 001 renderer and reuse its local job recovery and output protection. Support documented resume without repeating verified preparation or rendering unnecessarily. |
| FR-006 | Verify the published MP4 by media probing and a complete decode. Record the source identities, final digest, frame count, resolution, frame rate and audio presence. |
| FR-007 | Keep the approved revision and provider artifacts immutable. Store assembly state and output separately inside authorized local paths. |

## Decisions for approval

1. Use the released provider commands to prepare creative inputs and let the orchestrator consume their verified artifacts. Approval remains an explicit boundary.
2. For the pilot, place the existing speech at the start of its shot and retain silence for the remainder. A proposed deterministic policy for future multi-line shots is ordered concatenation without added gaps. Preserve generated text and speed. A revised placement policy requires approval before implementation.
3. Use existing still-image camera motion and approved speech for the MVP soundtrack. Additional music, effects and monitor compositing require a separate approved decision and verified assets.

## Acceptance

- Tests cover incomplete or tampered upstream inputs, mismatched revisions, invalid timing and interrupted assembly.
- The delivered pilot decodes end to end and includes all six source shots, approved English speech, 1920×1080 output, 24 fps and 1,440 frames. Record media-probe and digest evidence.
- Human review confirms the selected images, speech and completed film independently. Technical playback evidence does not authorize public or commercial distribution.
