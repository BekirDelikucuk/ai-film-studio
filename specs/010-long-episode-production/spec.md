# Feature 010: Long Episode Production

**Status:** Approved and verified

**Baseline:** `7b7bb81878785b5a64c0b10eb4db35bb51bc10b5`

## Objective

Deliver a complete locally generated English cinematic episode of approximately ten minutes, with measured time, resource consumption, storage, and human visual review. Preserve all existing pilot approvals and output artifacts.

## Proposed requirements

| ID | Requirement |
|---|---|
| FR-001 | Define an approved long-episode plan with segment order, creative continuity and a target of 14,400 frames at 24 fps. Every segment must satisfy the released creative storyboard limits. |
| FR-002 | Bind segment inputs to approved creative revisions, explicit images and speech assets, and selected registry snapshots. Preserve asset lineage and verify hashes before assembly. |
| FR-003 | Run local GPU-heavy work sequentially. Keep independent segment checkpoints and retry only work whose identity and state are verified. Preserve uncertain operations and partial evidence. |
| FR-004 | Join verified segment renders with exact frame and audio continuity. Publish a separate 1920×1080, 24 fps MP4 and verify a full decode with exact cumulative frame count and duration. |
| FR-005 | Record actual per-provider and end-to-end timing, sampled resources, disk usage, reuse and failure/retry information. Record image and narrative review separately. |
| FR-006 | Preserve the original 60-second pilot. A structural test may use fixtures and must be reported separately from the real locally generated episode. |

## Decisions for approval

- Use six proposed 100-second segments as the default planning scaffold. Each fits within the existing 120-second and 24-shot creative limits. The approved narrative may choose different segment lengths that sum to the same target.
- Confirm the production story direction before generation. One option is a new episode that reuses Emma and the observatory subject to the required reuse approvals. Another is a separately approved standalone episode. No existing creative revision is extended in place.
- Use the proven still-image renderer and approved local speech for the main production path. Experimental motion and additional soundtrack assets are optional and require explicit creative and usage approvals.

## Acceptance

- Fixture tests cover exact segment-boundary timing, malformed or tampered segments, interruption, output conflicts and recovery.
- A real local episode decodes end to end with the approved segment order, 14,400 video frames and the intended audio. Record exact profile and hash.
- Measure throughput and resource peaks on the target Windows laptop. Document any limitations against future production cadence.
- Obtain human creative review for the actual assembled episode and separate local release authorization.
