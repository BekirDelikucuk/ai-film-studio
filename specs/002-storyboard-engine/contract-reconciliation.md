# Repository Contracts and Design Reconciliation

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; design approval pending
**Specification:** Approved v1.0.0
**Baseline:** 39589de

## 1. RC-001 - Document Precedence

The approved specification and approved behavioral
contracts remain the authoritative requirements.

The implementation plan, architecture, data model
and detailed contracts refine those requirements.

This reconciliation document resolves differences
among proposed design artifacts.

It must not override approved requirements.

A conflict that cannot be resolved consistently
requires an explicit specification amendment.

Historical evidence and earlier document versions
must remain preserved.

## 2. RC-002 - Generation Stage Reconciliation

The final proposed logical stage sequence is:

1. Episode brief validation and snapshot.
2. Story outline generation.
3. Scene allocation generation and validation.
4. Ordered screenplay group generation.
5. Deterministic screenplay assembly.
6. Deterministic shot planning.
7. Ordered visual enrichment generation.
8. Deterministic creative storyboard assembly.
9. Revision publication and technical finalization.
10. Separate human review and approval.

Scene allocation is a validated intermediate
creative stage rather than an AI timing authority.

Every scene must reference existing outline entries.

Scene count must not exceed the requested shot count.

Each story beat must be referenced by at least one scene.

The flattened scene beat sequence must preserve
outline beat order, allowing repeated adjacent
references when a beat spans multiple scenes.

Validate actual index bounds against the accepted
outline rather than relying on static schema maxima.

Screenplay groups contain one or two ordered scenes.

Visual groups contain one or two ordered shots
from the same scene.

Application-owned scene, shot and speech identifiers
must remain stable across compatible recovery.

## 3. RC-003 - Operational Data Model Reconciliation

The operational schemas supplement the domain data
model's supporting metadata definitions.

GenerationAttempt includes request identity,
diagnostic reference and diagnostic truncation state.

GenerationJob includes committed_revision_id.

ResourceSession is an additional operational model.

JobHistory, CacheIndex, ResourceRecovery,
SceneAllocation and GenerationIdentity are
additional supporting contract models.

These fields and models must be reflected in
production runtime validation.

Creative document schemas remain separate.

All persisted record shapes must reject unknown fields.

Operational reference patterns do not replace
independent filesystem path authorization.

## 4. RC-004 - Generation Intent and Request Identity

A generation intent is identified by the canonical
GenerationIdentity envelope.

Its hash is the reusable generation key.

The generation key excludes execution IDs,
attempt IDs and transient timestamps.

A request identity additionally identifies the exact
effective messages, request-specific schema,
effective generation options and correction feedback
used in one provider request.

Record the accepted request identity in
GenerationAttempt and the cache index.

A corrected retry may retain the original generation
intent while having a different request identity.

Do not reuse an incompatible accepted result.

Deterministic stages use null for provider-specific
identity fields and accepted request identity.

Stochastic stages require all applicable provider,
model, prompt, schema and options identities.

Stage dependency hashes must follow a documented
stable order.

Partition IDs identify the exact ordered scenes
or shots represented by the request.

## 5. RC-005 - Job History and Recovery

JobHistory is a mutable logical job index.

GenerationJob represents an individual execution.

Every logical job stores an immutable validated
snapshot of its original episode brief.

Resume uses the stored snapshot and verifies
its canonical identity.

A changed external brief does not alter an
existing job's original inputs.

Execution references must be unique and ordered.

latest_execution_id must match the final entry.

A new execution references the preceding execution.

Do not reset a terminal execution to pending.

Recovery preserves all earlier attempt evidence.

Allow at most 256 executions per logical job.

Reject further resume requests with an actionable
history capacity error when this limit is reached.

## 6. RC-006 - Revision and Approval Identity

Approval is bound to both revision_id and the
canonical creative content SHA-256.

Content equality across distinct revisions does
not transfer approval between those revisions.

Edits and selective regeneration publish new
unapproved revisions.

Unchanged generated content may still receive a
new revision identity when explicitly regenerated.

Existing historical approval records remain valid
for their own unchanged original revisions.

The direct edit operation supports visual prompt,
composition and camera motion changes only.

Changes to authoritative timing or speech require
a newly validated upstream planning workflow.

## 7. RC-007 - Context Admission and Partitioning

Use the approved 4096-token initial context setting.

Reserve 512 tokens as the initial safety margin.

The conservative initial estimator counts UTF-8 bytes
of compact serialized messages and request schema.

This is an admission heuristic, not an exact tokenizer.

Include instructions and all essential source context.

Attempt two-item groups only when admitted.

Otherwise partition into ordered single-item groups.

Reject a necessary single-item request that cannot
fit the admitted budget.

Do not silently truncate required story information.

The full brief and outline may exceed admitted
single-request context capacity.

Such cases require a documented safe reduction
strategy or an actionable context-capacity error.

Provider metrics and explicit tests must verify
the safety and practical usability of this policy.

## 8. RC-008 - Resource Recovery

ResourceSession represents the current session state.

Persist active state before inference dispatch.

Persist request-in-flight state before sending
the actual provider request.

Any abandoned unsafe active session blocks new
inference until explicitly resolved.

Resource recovery requires the documented operator
assertion of provider restart and client quiescence.

The recovery command must communicate both required
operator assertions before accepting its confirmation.

Verify installed model identity, empty loaded-model
state and shared lock ownership.

A resolved recovery record requires zero loaded models
and matching expected and observed model digests.

Archive recovery evidence before clearing uncertainty.

The recovery checks do not independently prove
that an operator restart actually occurred.

Failed provider observations must retain uncertainty.

Failures that prevent complete ResourceRecovery
construction must remain recorded in bounded
resource diagnostics without invented observations.

## 9. RC-009 - Canonical Serialization

Canonicalization version 1.0 uses validated content.

Normalize applicable text to Unicode NFC.

Trim outer whitespace according to field policy.

Materialize documented defaults before hashing.

Use the Python 3.11 JSON serializer with:

- ensure_ascii=False
- sort_keys=True
- separators=(",", ":")
- allow_nan=False

Encode the result as UTF-8 without BOM.

Do not append a newline to canonical bytes.

Preserve array order.

Use enum string values and explicit null values.

Normalize accepted operational timestamps to
UTC before serialization.

Canonical floating-point behavior is tied to
the declared serialization implementation version.

Normalize negative zero to positive zero in
generation option values.

Reject non-finite values before canonicalization.

Canonicalization is not claimed to implement
RFC 8785 JSON Canonicalization Scheme.

Reference vectors must cover ordering, Unicode,
defaults, integers, floats, nulls and timestamps.

## 10. RC-010 - Publication and Repository Layout

Use the existing CLI persistence directory layout.

Repository records use the following conventions:

    .storyboard/jobs/JOB_ID/history.json
    .storyboard/jobs/JOB_ID/episode-brief.json
    .storyboard/executions/EXECUTION_ID.json
    .storyboard/executions/EXECUTION_ID/accepted-stages.json
    .storyboard/executions/EXECUTION_ID/publication-intent.json
    .storyboard/stages/EXECUTION_ID/STAGE_ID/
    .storyboard/attempts/ATTEMPT_ID.json
    .storyboard/provenance/EXECUTION_ID/STAGE_ID.json
    .storyboard/cache/GENERATION_KEY.json

Revision metadata and publication intent both store the canonical
source_manifest_sha256. The creative content hash continues to cover
the creative storyboard document alone.

Accepted stage directories contain the validated
content and stage artifact manifest.

Request diagnostics use separately bounded
application-generated references.

The JobHistory and CacheIndex files are mutable
indexes and require atomic replacement.

Accepted stage content, terminal execution history,
provenance, creative revisions and approval records
must remain protected against unauthorized replacement.

Use exclusive temporary files and directories.

Windows immutable publication must not replace
existing destinations.

Verify all required referenced content before reuse.

A crash may leave incomplete or orphaned artifacts.

Do not declare incomplete artifacts accepted.

A committed revision remains preserved if a later
index update or resource cleanup fails.

Use exit code 6 for applicable post-publication
failures as defined in the CLI contract.

## 11. RC-011 - Schema Verification and Runtime Authority

The twenty-four JSON Schema files define proposed
structural contracts.

Resolve schema references using a local registry.

Never retrieve remote schemas during validation.

The common schema is a shared definitions resource.

It is not a standalone creative document validator.

The four provider proposal schemas are structural
upper-limit templates.

Request-specific schemas require additional
count and reference restrictions.

Strict runtime validation remains authoritative
for integer representations, normalization,
reference relationships and application invariants.

Full Draft 2020-12 meta-schema validation,
positive and negative fixtures, and runtime
equivalence tests are mandatory quality gates.

A development-only JSON Schema validator may be
introduced after explicit dependency review.

Document preparation does not establish runtime
or provider schema compatibility.

## 12. RC-012 - Bounded Execution Policy

Each provider request has a 180-second hard
client deadline.

Each logical inference stage permits at most
three automatic attempts per execution.

Repeated identical rejected content terminates
ineffective automatic retries.

At most one outline and one scene allocation stage
are used per normal generation execution.

Screenplay and visual enrichment requests may
partition into at most 24 single-item groups each.

The maximum normal generation structure therefore
contains 50 logical inference stages.

Additional correction attempts remain within
the stage-level retry budget.

Use an initial total execution scheduling deadline
of 1800 seconds, excluding human review.

Stop scheduling new work when the job deadline
is reached.

An active request must respect the remaining
job budget when this is shorter than its
ordinary request deadline.

Reserve a separate bounded cleanup period
of up to 30 seconds.

Do not represent client termination as verified
server-side inference termination.

Persist completed valid stages and record timeout,
failure or resource uncertainty explicitly.

These deadlines are proposed engineering limits,
not measured generation performance targets.

## 13. Remaining Verification

Repository and runtime models are not implemented.

Full schema meta-validation remains pending.

The conservative context admission policy still
requires practical provider verification.

Canonical serialization vectors must be tested.

Complete disconnected engine acceptance remains
mandatory after implementation.

Commercial model approval remains pending.

## 14. Governance

Specification approval: Granted.

Repository and reconciliation approval: Pending.

Implementation plan approval: Pending.

Production implementation authorization:
Not granted.

Commercial model authorization: Pending.
