# Operational and Provider Output Contracts

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; design approval pending
**Dialect:** JSON Schema Draft 2020-12

## 1. Scope

This contract supplements data-model.md,
provider-contract.md and cli-persistence-contract.md.

Seven operational schemas and four compact provider
proposal schemas are introduced.

The existing eight creative schema files remain unchanged.

Operational fields introduced by this supplement must
be reflected in the final runtime data contracts.

## 2. Generation Options

Generation options contain only explicitly allowed fields.

The context length is initially fixed at 4096.

Output limits, temperature and seed remain bounded.

Stage-specific output budgets and residency rules
are independently enforced by application policies.

Provider-specific options must not be accepted
directly from model-generated content.

## 3. Generation Provenance

Deterministic and stochastic stages use the same
versioned provenance envelope.

Stochastic stages require valid provider identity,
model digest, prompt version, effective options
and an accepted attempt identity.

Pure deterministic stages use null for fields that
do not apply to inference.

Runtime validation must enforce these relationships.

Dependency hash arrays preserve their defined
stage-specific ordering.

A generation key identifies generation intent.
An accepted attempt retains its actual request identity.

## 4. Generation Attempts

Attempt numbers are limited to one through three
for each stage within an execution.

Completion timestamps must not precede start timestamps.

Response hashes identify complete received content only.

When the complete response is unavailable or exceeds
the configured limit, do not invent a complete hash.

The response byte counter may record a bounded
overflow sentinel of 1048577 bytes.

That sentinel means the HTTP response limit was
exceeded; it is not the complete response size.

Provider duration metrics use nanoseconds.

Application wall time uses seconds.

Missing metrics are omitted or represented through
the applicable nullable contract.

Diagnostic references identify bounded local evidence.

A truncated diagnostic must be marked explicitly.

## 5. Stage Artifacts

Accepted artifacts require independently verified
content, provenance and dependency relationships.

Cache indexes are not trusted as proof of validity.

The stage manifest is published only after required
content and provenance publication succeeds.

Additional deterministic stage kinds represent
brief validation and assembled screenplay output.

## 6. Generation Jobs

Each GenerationJob record represents one execution
within a logical generation job.

Earlier executions remain preserved.

A completed execution requires a valid committed
revision and resolved resource state.

The committed_revision_id field is null until a
revision has been successfully published.

A completed execution cannot contain an unresolved
resource uncertainty condition.

Terminal records must not be reset to pending.

Job histories and cache indexes require separate
repository-level envelope contracts.

## 7. Creative Revisions

Creative revisions identify immutable creative content.

Generated revisions may have no parent.

Manual edits and selective regeneration require
a valid source revision.

The content hash is calculated from validated
canonical creative content.

Approval is not stored as a mutable Boolean.

Approval requires an independently verified
matching ApprovalRecord.

## 8. Resource Sessions

Publish an active-session record before inference.

Persist request-in-flight state before dispatch.

A session cannot transition to released solely
because its owner process is no longer running.

An abandoned active session blocks subsequent
inference until resource uncertainty is resolved.

A released session requires verified cleanup
under the documented cooperative ownership model.

Resource recovery evidence and uncertainty resolution
must be preserved independently.

The session schema is a structural contract,
not a proof of provider quiescence.

## 9. Compact Provider Proposal Boundary

Provider proposal schemas contain no authoritative
episode identities, shot identities or frame counts.

Application-owned IDs are assigned after validation.

Provider schemas must be adapted into compact
request-specific schemas before submission.

The static schemas establish structural upper limits.

Dynamic requests must further restrict output
counts and allowed reference ranges.

No remote schema resolution is allowed.

## 10. Outline Mapping

Provider outline proposals contain story content,
character descriptions, locations and story beats.

The application assigns deterministic identities:

    character-001
    location-001
    beat-001

The application adds the validated episode identity,
schema version and English language metadata.

Model-generated text cannot authorize filesystem
access or alter provider configuration.

## 11. Scene Allocation Mapping

Provider allocation proposals reference the accepted
outline through zero-based collection indices.

Each index must resolve to an existing outline entry.

The dynamic request schema restricts scene count
to the requested shot count.

The application validates story beat coverage,
ordering and reference relationships.

It assigns authoritative scene identifiers.

Shot and frame allocation remain deterministic.

The scene purpose field is generation-stage context,
not an additional authoritative duration field.

## 12. Screenplay Partition Mapping

Generate screenplay groups of one or two scenes.

Use the accepted scene allocation as the source
of scene ordering, locations and visible characters.

Returned scene objects map positionally to the
explicitly requested ordered scenes.

Require the exact expected response count.

A mismatched count is rejected.

Speaker indices resolve to the accepted outline
character collection.

Narration requires a null speaker and voiceover.

The application assigns authoritative speech IDs.

Validate the complete assembled screenplay,
including cross-group ordering and reference integrity.

Speech capacity is checked before accepting the
authoritative shot plan.

The model must not silently replace earlier
accepted dialogue during later group generation.

## 13. Visual Enrichment Mapping

Generate one or two visual proposals from the
same scene in a single request.

The response count must equal the requested
shot count exactly.

Map proposals to explicitly ordered planned shots.

The application supplies authoritative shot IDs.

Accept composition, visual prompt and supported
camera motion only.

Selective regeneration requests exactly one proposal.

The final storyboard must detect duplicate
normalized visual prompts across all shots.

No punctuation-only acceptance requirement applies.

## 14. Context and Admission Constraints

Provider schema field maxima are structural limits.

They are not guarantees that the largest permitted
response fits the model output token budget.

Use request-specific constraints and bounded
context admission.

Prefer single-scene or single-shot requests
when necessary.

If essential context cannot fit, reject the request
with an actionable error.

Do not truncate essential source information.

The byte-based context estimator remains a proposed
policy requiring calibration and implementation tests.

## 15. Runtime Validation

JSON Schema validation does not establish:

- Strict integer representation.
- Duplicate JSON object key rejection.
- Valid Unicode normalization.
- Actual UTF-8 byte limits.
- Safe resolved filesystem paths.
- UUID generation correctness.
- UTC timestamp normalization.
- Monotonic chronological relationships.
- Complete dependency hash relationships.
- Legal generation state transitions.
- Provider resource ownership.
- Speech capacity and reference validity.
- Human creative quality.

Runtime validation is mandatory.

All relative storage references require independent
path authorization.

Schema patterns are not filesystem security controls.

## 16. Remaining Repository Contracts

Finalize the following before implementing their
respective infrastructure components:

- Logical job history envelope.
- Cache index envelope.
- Active request and uncertainty recovery evidence.
- Exact stage and partition identity rules.
- Immutable publication and crash recovery rules.
- Canonical serialization reference vectors.
- Provider request-specific schema construction.

These contracts must be included in the final
design readiness review.

## 17. Verification Status

Preparation verifies JSON serialization, unique
schema identifiers, reference targets and selected
strict object invariants.

Full JSON Schema meta-schema validation remains
pending.

Runtime equivalence and provider compatibility
tests remain pending.

The installed provider has not yet been tested
with these newly proposed schemas.

## 18. Governance

Specification approval: Granted.

Operational schema design approval: Pending.

Production implementation authorization:
Not granted.

Commercial model authorization: Pending.
