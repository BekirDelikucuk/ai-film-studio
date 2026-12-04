# Feature 016 — Production Workflow Automation

**Status** Functional scope, technical plan and ADR approved on 2026-12-05.

The roadmap calls for reusable templates, batch episode preparation and human approval checkpoints. This increment focuses on preparing multiple local episodes using the existing production stages.

| ID | Requirement |
| --- | --- |
| FR-001 | Save and reuse a versioned production template with explicit inputs and local stage settings. |
| FR-002 | Prepare an ordered batch of episode work from a selected template and episode-specific inputs. Record each episode's status and source identities. |
| FR-003 | Pause at the applicable human approval checkpoints. Continue only when the expected approved revision or artifact is available. |
| FR-004 | Resume a partially completed batch from durable state and reuse verified completed work. |
| FR-005 | Use the existing local provider and GPU ownership rules during batch execution. Report failures, pending approvals and completed work per episode. |

## Acceptance

- A reusable template prepares two distinct episode entries with reproducible input identities.
- An approval checkpoint pauses its dependent work until matching approval is recorded.
- An interrupted batch resumes from verified state without repeating completed work.
- A failed episode remains visible with its recorded outcome and recovery information.

Automatic publication and external scheduling are outside the approved scope.

See the [technical plan](plan.md), [task catalog](tasks.md) and [checkpointed production batches ADR](../../docs/adr/0010-checkpointed-production-batches.md).
