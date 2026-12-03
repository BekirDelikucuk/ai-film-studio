# Feature Specification: Local Image Provider

**Feature Branch**: `003-local-image-provider`  
**Created**: 2026-12-03  
**Status**: Proposed — developer approval required  
**Baseline**: `e8db311f8ef03031cc5ead978c6af81aaf46a08b`

## User Scenarios & Testing

### US1 — Generate a local image for an approved shot (P1)
As a creator, I can generate a candidate still for a selected shot of an explicitly approved creative revision without external inference.
Independent test: a fake provider produces a valid PNG for a verified revision; the candidate and its provenance are published without modifying the revision.

1. Given an approved revision and valid configuration, when a selected shot is generated, then one verified candidate is published with its source identity, effective workflow and image digest.
2. Given an unapproved, corrupt or mismatched revision, no provider dispatch occurs.
3. Given an invalid output or uncertain execution, no accepted asset is published and the failure remains inspectable.

### US2 — Generate and recover a sequential image batch (P1)
As a creator, I can generate all ordered shots and resume an interrupted batch without repeating verified completed work.
Independent test: interrupt a fake six-shot batch after two publications and resume; exactly four remaining shots are dispatched.

1. Valid completed artifacts are reused only after identity and byte validation.
2. An uncertain provider request blocks new inference until explicit recovery; no blind retry of a POST.
3. A failed shot preserves earlier candidates and leaves subsequent shots pending.

### US3 — Review and selectively regenerate images (P1)
As a creator, I can inspect candidates, explicitly approve one for a shot, and generate another candidate without destroying history.
Independent test: approve one of two valid candidates, verify its exact binding and reject a mismatched hash.

1. Generation never implies creative image approval.
2. A new candidate does not replace an existing approved binding automatically.
3. Export an ordered verified image binding manifest only for the exact revision when every shot has an explicitly selected approved candidate.

## Functional Requirements

- **FR-001** Verify revision content, source manifest and separate creative approval using Feature 002 before dispatch; bind revision ID, canonical content hash and approval ID.
- **FR-002** Build deterministic, versioned English prompts from ordered shot visual prompt, composition and relevant character/location profiles; preserve creative data and record explicit overrides. Never silently discard essential instructions.
- **FR-003** Support text-only generation and optional single-character reference conditioning using approved, project-local reference bytes. Reject ambiguous multi-character reference assignments; text-only is an explicit alternative, not silent fallback.
- **FR-004** Validate local configuration, selected model hashes, runtime identity, reference digest, supported node API and workflow before generation. No downloads or installations at runtime.
- **FR-005** Use only configured numeric IPv4 loopback ComfyUI and Ollama endpoints, explicit timeouts, no proxy inheritance, redirects, remote fallback or arbitrary user-supplied executable workflows.
- **FR-006** Construct the allowlisted eight-node text-only or twelve-node conditioned workflow, single batch item, explicit seed and settings. Persist exact request and effective workflow identity.
- **FR-007** Coordinate project-before-shared locking and one owned inference workload at a time; refuse unrelated running providers, loaded Ollama models, unresolved resource records or insufficient resources. Never terminate unrelated processes.
- **FR-008** Persist ownership and dispatch intent before starting the server/request; bound readiness and generation polling; verify owned process exit, listener release and terminal evidence. Uncertainty blocks subsequent cooperating workloads pending recovery.
- **FR-009** Validate prompt identity, successful history, single expected output, safe filename, bounded PNG bytes, dimensions, RGB decode, SHA256 and exact workflow metadata. Permit only the proven LoadImage.is_changed addition with the verified reference hash. Verify final empty queue and sole expected history entry for owned fresh server.
- **FR-010** Publish immutable candidates and provenance atomically; use versioned records, safe relative references and exclusive publication. Never overwrite historical artifacts.
- **FR-011** Resume by validating all persisted candidate/request identities and media; preserve original attempts, do not repeat unknown submissions. Selective regeneration creates a new operation/candidate identity.
- **FR-012** Require explicit human image approval bound to revision, shot, candidate ID and image SHA256. A separate explicit selection identifies the intended approved candidate per shot for export; no implicit latest selection.
- **FR-013** Provide CLI generate, resume, regenerate-shot, inspect, approve, export-bindings and recover-resources. Non-inference commands must not start ComfyUI. Keep existing CLI commands and exit conventions intact.
- **FR-014** Record resource samples, elapsed time, provider/runtime/model/workflow identities, parameters, input/reference hashes, output digest and cleanup evidence. Separate technical validation, visual approval and commercial authorization.
- **FR-015** Enforce bounded input/response/media sizes, safe local path resolution, rejection of symlinks/reparse points, unsafe Windows names and multiply-linked files; no secrets or generated assets in Git.
- **FR-016** Real GPU tests require explicit opt-in. Verify disconnected generation, recovery and existing regression suite before release. Do not claim human visual acceptance or commercial rights from technical success.

## Edge Cases

Unapproved or tampered creative revision; missing model/reference; multiple visible characters; zero characters; unsupported node signature; malformed JSON/PNG; wrong prompt ID; extra outputs; metadata drift; disk pressure; thermal or commit limit; timeout after dispatch; crash before/after publication; stale shared session; unrelated process; invalid approval or changed asset; conflicting export selections. Each must fail closed with actionable diagnostics and preserve evidence.

## Key Entities

ImageRequest, ModelProfile, ReferenceBinding, ImageCandidate, ImageAttempt, ImageBatch, ImageApproval, ImageBindingManifest, ImageResourceSession. See data-model.md and contracts/README.md.

## Success Criteria

- **SC-001** All six pilot shots can produce technically verified 1024x576 candidates sequentially on the target workstation; no paid or remote inference.
- **SC-002** A forced interruption test preserves and reuses valid completed candidates; no duplicate uncertain dispatch.
- **SC-003** Invalid approvals, unsafe paths, tampered bytes and unauthorized providers are rejected before use.
- **SC-004** One disconnected generation succeeds through the implemented provider; sampled resource gates and owned shutdown verified.
- **SC-005** All new tests and existing regression tests, Ruff lint/format and strict Mypy pass; record actual counts and measurements.
- **SC-006** Export binds exactly one explicitly selected approved candidate to each original shot in order, preserving frame counts and camera motion; an incomplete or visually rejected set cannot be represented as production-approved.

## Scope and assumptions

Proposed defaults: 1024x576, seed 783302, 20 steps, CFG 7, dpmpp_2m, karras, denoise 1, batch 1, adapter weight 0.5. Seed and weight are explicit configurable request values within the supported profile; no assertion of optimality or pixel reproducibility. MVP supports one reference per conditioned shot. Technical feature acceptance is separate from final pilot visual acceptance; a complete approved binding export is tested using fixtures if real pilot candidates are rejected. No false approvals.

Out of scope: speech synthesis (004), episode assembly and deterministic monitor compositing (005 proposal), reusable character/location registry (006), advanced motion, training, new model downloads, commercial publishing, 10-minute throughput guarantee, GUI/REST. Existing quality backlog remains open. Native image resolution is not final rendered video resolution.
