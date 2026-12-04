# ADR 0010 — Checkpointed production batches

**Status** Accepted on 2026-12-05.

Use immutable, digest-addressed templates and batch inputs with one atomically updated project-local checkpoint per batch. The checkpoint records readiness, input evidence and preparation results for each episode. The existing project lock serializes batch updates.

Verify approval evidence through the existing readers and reuse the existing episode preparer's content-addressed renderer packages. A retry checks recorded outputs before advancing. The checkpoint stays separate from provider job state and creative approvals.

Typer exposes the batch workflow locally within the existing modular monolith. The feature adds no dependencies.
