# Final Design Resolution

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; developer design approval pending
**Specification:** Approved v1.0.0
**Baseline:** 39589de

## Authority

The approved specification and behavioral contracts
remain authoritative.

This document supplements and reconciles the proposed
implementation plan and detailed design contracts.

Where explicitly stated, a resolution supersedes an
earlier proposed design restriction.

Historical documents and reports remain preserved.

No resolution grants commercial model authorization.

## Design Decisions

### DR-001 - Manual timing adjustment

Implementation tasks: T010, T011, T012, T036, T040.

Extend the existing edit command to support explicit
manual frame allocation changes.

No additional CLI command is required.

The edited document may change individual shot
duration_frames values provided that:

- The shot count and shot identities remain unchanged.
- Every duration remains a strict integer of at least 24.
- The original total frame budget is preserved exactly.
- Scene order and source speech content remain unchanged.

Rebuild the authoritative ShotPlan with the requested
frame allocation and a distinct manual planning identity.

Revalidate speech capacity using the updated frame counts.

Preserve existing speech assignments when they remain
valid. Otherwise apply deterministic ordered whole-item
speech placement within the original scene.

Reject impossible speech placement.

Do not truncate, omit or rewrite speech.

Preserve visual descriptions unless explicitly edited.

Recompute all affected source and creative content hashes.

Publish a new unapproved creative revision.

The original approved revision remains unchanged.

The edited input must not directly authorize changes
to source references, hashes or approval records.

This resolution supersedes the visual-only restriction
in the proposed CP-005 and RC-006 design text.

The approved CL-003 timing policy remains authoritative.

### DR-002 - Practical context admission

Implementation tasks: T017, T018, T019, T020, T044.

Retain the initial 4096-token model context.

Use compact self-contained request schemas.

Remove descriptive schema annotations that are not
required for structural output constraints.

Preserve required properties and validation semantics.

Calculate the conservative admission estimate from
compact serialized message content and request schema,
with the documented output reserve and safety margin.

Do not claim that byte counts are exact token counts.

Use only relevant validated creative source data.

Partition two-item requests into single-item requests
before dispatch when admission fails.

Never discard essential source information merely
to force a request through admission.

Before completing T020, execute an explicitly authorized
opt-in calibration using the intended local model,
actual prompt templates and actual request schemas.

Verify that representative pilot requests can be
admitted and handled without known unsafe truncation.

Compare observed provider metrics with the estimator.

Record all attempted calibration requests.

If the initial estimator or schemas cannot support
the mandatory pilot, stop and amend the detailed
design before continuing orchestration implementation.

Do not silently increase context, reduce required
content or switch models.

A valid large brief may produce a documented
context-capacity error.

T044 remains the complete production hardware gate.

Early calibration does not replace T044 or T045.

### DR-003 - Immutable revision source manifest

Implementation tasks: T026, T028, T031, T038.

Every published creative revision must contain an
immutable sources.json companion manifest.

The manifest contains:

- schema_version: literal string 1.0.
- revision_id: matching revision identity.
- episode_id: matching episode identity.
- sources: ordered collection of exactly five entries.

The five required source kinds, in order, are:

- episode_brief
- story_outline
- scene_allocation
- screenplay
- shot_plan

Each source entry contains:

- kind: one of the five required source kinds.
- document_reference: authorized relative reference.
- content_sha256: canonical content digest.

The manifest must resolve immutable source content.

Never resolve a historical revision through a mutable
latest-job or cache pointer alone.

Each source is independently parsed, validated
and checked against its recorded content identity.

Verify all relationships against CreativeStoryboard.

A timing edit creates a new source ShotPlan while
preserving unaffected source documents.

Revision publication includes the complete manifest.

A missing or mismatched source manifest prevents
creative validation and approval.

The complete manifest participates in revision
integrity verification without changing the definition
of the creative content hash.

### DR-004 - Cross-execution accepted stage references

Implementation tasks: T026, T028, T029, T030, T031.

A stage_id is scoped to its originating execution.

Do not resolve a reused stage through the current
execution directory merely because its ID matches.

Each execution maintains an accepted-stages.json
companion index.

The index contains:

- schema_version: literal string 1.0.
- execution_id: current execution identity.
- stages: ordered collection of zero to 256 entries.

Each entry contains:

- stage_id: logical stage identity.
- source_execution_id: originating execution identity.
- artifact_reference: authorized relative manifest path.
- generation_key_sha256: expected generation identity.
- content_sha256: expected accepted content identity.

Stage IDs must be unique within the current index.

Reused artifacts remain stored under their original
execution identities.

Independently verify content, provenance, dependencies
and cache compatibility before recording reuse.

The GenerationJob accepted_stage_ids collection
is a progress summary, not the authoritative
cross-execution reference mechanism.

Publish the complete accepted-stage index before
declaring the corresponding stage recoverable.

Recovery must reconcile an interrupted progress
summary with independently verified index entries.

Do not copy or rewrite historical provenance to
pretend the current execution generated reused content.

### DR-005 - Idempotent revision finalization

Implementation tasks: T030, T031, T035, T040.

Persist a revision publication intent before attempting
immutable revision directory publication.

The publication-intent.json record contains:

- schema_version: literal string 1.0.
- job_id: logical job identity.
- execution_id: publishing execution identity.
- revision_id: reserved application-generated identity.
- content_sha256: expected creative content digest.
- source_manifest_sha256: expected source manifest digest.
- status: reserved or published.
- created_at: UTC timestamp.
- updated_at: UTC timestamp.

Place this record in the execution's managed storage.

The reserved revision ID must not change during
recovery of the same publication intent.

After interruption, inspect the intended destination.

If the complete intended revision exists and matches
all recorded identities, reuse that committed revision.

If no complete destination exists, resume publication
only from independently verified accepted stage content.

A conflicting destination is a protected-output error.

Never overwrite an existing immutable revision.

Persist committed_revision_id after publication.

A failure after publication preserves the committed
revision and returns the applicable committed-output
diagnostic.

An authorized recovery execution references the
existing publication intent and revision.

It must not generate a duplicate replacement simply
because the earlier execution did not reach completed.

Unresolved resource uncertainty still blocks inference
and must be handled according to the resource contract.

### DR-006 - Global visual prompt uniqueness

Implementation tasks: T012, T021, T034, T037.

Use the existing normalized visual prompt comparison
policy: NFC, case folding and collapsed whitespace.

Before accepting a visual enrichment group, compare
its prompts against each other and against all previously
accepted visual prompts in the current storyboard.

A duplicate prompt is a recoverable output validation
failure when the provider request has definitively ended.

Apply the existing three-attempt limit for that group.

Retain previously accepted unaffected groups.

Correction feedback must identify the collision
without exceeding context and diagnostic limits.

Do not start a new logical stage solely to reset
an exhausted retry budget.

Validate complete storyboard uniqueness again
during final assembly.

A final assembly inconsistency that cannot be attributed
to an unaccepted current group must fail explicitly.

Do not silently modify earlier accepted content.

For selective regeneration, compare against every
unaffected shot before accepting the replacement.

Manual editing must also reject duplicate prompts.

### DR-007 - Incomplete resource recovery diagnostics

Implementation tasks: T024, T025, T026.

Keep the existing ResourceRecovery schema for complete
operator-assisted recovery observations.

Introduce a separate immutable failed-recovery evidence
record when observations are unavailable or incomplete.

The failure record contains:

- schema_version: literal string 1.0.
- recovery_id: application-generated recovery identity.
- prior_session_id: session identity or null.
- prior_execution_id: execution identity or null.
- expected_model_digest: digest or null.
- observed_model_digest: digest or null.
- provider_version: string or null.
- loaded_models_count: integer or null.
- shared_lock_acquired: Boolean.
- operator_confirmed_restart: Boolean.
- operator_confirmed_clients_quiescent: Boolean.
- error_category: nonempty bounded string.
- diagnostic: bounded string.
- created_at: UTC timestamp.

Null means the corresponding observation is unavailable.

Do not invent a provider version, digest or model count.

A failed-recovery record cannot authorize clearing
the uncertainty marker.

Record recovery evidence before clearing uncertainty.

If evidence cannot be persisted, remain blocked
and expose an actionable persistence failure.

Preserve the earlier active-session record and all
available historical recovery evidence.

### DR-008 - Schema validation dependency policy

Implementation tasks: T001, T003, T026, T047.

Use a reviewed development-only JSON Schema validator
to verify Draft 2020-12 conformance.

The proposed dependency is jsonschema.

Before adding it, inspect the existing environment,
dependency declarations and lock file.

If a compatible validator is already available,
prefer the existing approved dependency.

Review license, Python compatibility, transitive
dependencies and offline installation availability.

Record the dependency decision before installation.

Do not introduce a runtime dependency solely for
development-time schema checks.

Do not fetch schema documents from remote URLs.

The complete local schema registry must include
all applicable contract resources.

The 24 existing schema files remain historical
proposed design resources.

DR-003, DR-004, DR-005 and DR-007 introduce four
additional companion record shapes.

Materialize those four machine-readable schemas
during T003 before declaring schema verification
complete.

The updated minimum schema gate is 28 resources.

Record supplemental contract changes and verify
all references locally.

Runtime validation must remain strict and independent
of structural JSON Schema validation.

No package is installed by this design step.

### DR-009 - Renderer and resource integration limits

Implementation tasks: T001, T023, T039, T043.

Preserve the accepted Feature 001 renderer contract.

Feature 002 shared resource coordination guarantees
exclusion only among participating application
processes using the same shared state directory.

Do not claim that the Feature 001 renderer currently
participates in this new lock protocol.

The initial workstation operating policy requires
the operator to execute rendering and inference
workloads sequentially.

Close or pause unrelated Ollama clients during
controlled hardware acceptance.

Do not automatically terminate external processes
or unload externally owned models.

Inspect existing renderer resource behavior during
T001 and document the verified integration boundary.

Any required change to accepted renderer behavior
needs separate compatibility assessment and approval.

Future orchestration features must provide a common
resource scheduling policy.

Feature 001 ordinary regression remains mandatory.


## Task Dependency Refinements

Retain the existing 48 task identities.

The detailed implementation ordering must account
for the following shared prerequisites:

- T013 defines the typed operational contracts needed
  by provider and resource components.
- T023 introduces the minimal authorized atomic
  shared-state publication primitives needed by T024.
- T026 completes canonical identity and remaining
  operational models.
- T027 generalizes and verifies the complete project
  persistence primitives.
- T028 through T031 use the completed repository models.

Do not create circular dependencies by requiring
T024 to import infrastructure introduced only in T027.

T003 owns all 28 minimum schema resource definitions
and meta-schema validation.

T020 includes the early opt-in context calibration
obligation described by DR-002.

T044 and T045 remain final hardware and offline
acceptance gates.

## Remaining Contract Conventions

All supplemental record shapes reject unknown fields.

All record identities and hashes use the existing
safe identifier and SHA-256 contracts.

Relative references require independent path safety
validation.

Operational JSON record size remains 262144 bytes.

Timestamp fields use validated UTC timestamps.

Diagnostic strings remain subject to the 2048-byte
runtime limit.

Supplemental immutable records use exclusive
no-overwrite publication.

Mutable companion indexes use bounded atomic
replacement.

Publication and crash-recovery tests remain mandatory.

## Verification Status

Nine design issues have proposed concrete resolutions.

Their implementation has not yet been verified.

Supplemental schema conformance remains pending.

Context safety and provider compatibility remain
subject to actual opt-in calibration.

Semantic requirement coverage requires review.

## Governance

Specification approval: Granted.

Final design resolution approval: Pending.

Production implementation authorization:
Not granted.

Commercial model authorization: Pending.
