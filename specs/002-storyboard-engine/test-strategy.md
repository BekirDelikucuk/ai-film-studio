# Test Strategy and Acceptance Plan

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; design approval pending
**Specification:** Approved v1.0.0
**Baseline:** 39589de

## 1. Objective

Verify the implemented Storyboard Engine against all
approved functional requirements, success criteria
and behavioral contracts.

Separate structural validity, application correctness,
real provider behavior and human creative quality.

Research benchmarks are supporting evidence only.

## 2. Test Execution Boundaries

Ordinary automated tests must not start real inference.

Use fake providers and mocked local HTTP transports
for deterministic automated tests.

Use isolated temporary project roots and isolated
shared resource state for filesystem tests.

Do not modify existing user projects, approved creative
revisions or the production Ollama installation during
ordinary tests.

Real provider tests require explicit opt-in selection.

Document the exact opt-in command before implementation
acceptance.

## 3. Test Organization

Extend the existing test organization:

    tests/unit/storyboard/
    tests/integration/storyboard/
    tests/e2e/storyboard/
    tests/fixtures/storyboard/

Keep renderer tests and accepted renderer fixtures
unchanged unless a justified correction is approved.

Use deterministic fixtures for expected results.

Do not depend on random model output for ordinary
unit test success.

## 4. Test Data Strategy

Create independent fixtures for:

- Valid minimal episode briefs.
- Invalid JSON and invalid field representations.
- One-shot and multi-shot stories.
- A 1440-frame six-shot cinematic pilot.
- A distinct non-benchmark episode.
- Maximum supported document structure.
- Silent scenes and multiple speech sources.
- Rejected and accepted provider responses.
- Corrupted and incompatible stored artifacts.
- Interrupted generation and resource uncertainty.
- Approved revisions and subsequent edits.

Domain validity and AI context admissibility are
separate properties.

A structurally valid large input may encounter a
documented context capacity failure.

## 5. Test Group Catalog

### TS-001 - Episode brief and strict JSON validation

Test level: Unit.

- TS-001-01: Accept valid versioned episode briefs.
- TS-001-02: Reject missing and unknown fields.
- TS-001-03: Reject duplicate JSON object keys.
- TS-001-04: Reject invalid UTF-8 and non-finite numbers.
- TS-001-05: Reject Boolean and float integer substitutes.
- TS-001-06: Test text normalization and control characters.
- TS-001-07: Test all field and collection boundaries.
- TS-001-08: Reject impossible frame and shot combinations.
- TS-001-09: Verify invalid input never calls the provider.

### TS-002 - Creative models and schema conformance

Test level: Unit and integration.

- TS-002-01: Validate all 24 schemas against Draft 2020-12.
- TS-002-02: Resolve references using a bundled local registry.
- TS-002-03: Prohibit remote schema retrieval.
- TS-002-04: Test positive and negative document fixtures.
- TS-002-05: Reject duplicate domain identifiers.
- TS-002-06: Reject invalid scene and character references.
- TS-002-07: Verify runtime and schema structural agreement.
- TS-002-08: Document intentional runtime-only restrictions.
- TS-002-09: Reject duplicate normalized visual prompts.
- TS-002-10: Verify the existing CameraMotion vocabulary.

### TS-003 - Scene allocation and deterministic planning

Test level: Unit.

- TS-003-01: Cover one through twenty-four valid shots.
- TS-003-02: Cover one scene and maximum scene count.
- TS-003-03: Reject more scenes than requested shots.
- TS-003-04: Verify ordered story beat coverage.
- TS-003-05: Validate actual provider reference index bounds.
- TS-003-06: Allocate shots with quotient and remainder.
- TS-003-07: Allocate frames without rounding loss.
- TS-003-08: Verify the 24-frame minimum per shot.
- TS-003-09: Verify deterministic IDs and stable ordering.
- TS-003-10: Verify 1440 frames across six 240-frame shots.
- TS-003-11: Use distinct non-benchmark story fixtures.

### TS-004 - Speech placement and capacity

Test level: Unit and integration.

- TS-004-01: Verify silent shots contain empty speech lists.
- TS-004-02: Verify narration has null speaker and voiceover.
- TS-004-03: Verify live character visibility requirements.
- TS-004-04: Permit valid offscreen and recorded voices.
- TS-004-05: Preserve dialogue content and order exactly.
- TS-004-06: Assign every speech item exactly once.
- TS-004-07: Test capacity at and beyond the word limit.
- TS-004-08: Reject speech that cannot fit its scene.
- TS-004-09: Never silently omit or truncate dialogue.
- TS-004-10: Do not claim actual synthesized audio timing.

### TS-005 - Provider adapter and model identity

Test level: Mock HTTP integration.

- TS-005-01: Restrict requests to the authorized endpoint.
- TS-005-02: Disable redirects and environment proxies.
- TS-005-03: Reject unavailable and mismatched models.
- TS-005-04: Verify installed model digest and provider version.
- TS-005-05: Test provider request and response envelopes.
- TS-005-06: Enforce actual received response byte limits.
- TS-005-07: Reject malformed nested structured output.
- TS-005-08: Reject incomplete generation termination.
- TS-005-09: Record available metrics with correct units.
- TS-005-10: Never trigger model downloads or cloud fallback.

### TS-006 - Context admission and partitioning

Test level: Unit, integration and opt-in calibration.

- TS-006-01: Verify all stage-specific context reservations.
- TS-006-02: Include instructions, messages and schema overhead.
- TS-006-03: Test admitted and rejected request boundaries.
- TS-006-04: Partition oversized two-item groups safely.
- TS-006-05: Reject oversized essential single-item requests.
- TS-006-06: Preserve required continuity and source content.
- TS-006-07: Verify exact response group counts.
- TS-006-08: Test request-specific reference restrictions.
- TS-006-09: Calibrate against real provider prompt metrics.
- TS-006-10: Reject unverified unsafe context handling.

### TS-007 - Retry, timeout and cancellation

Test level: Unit and integration.

- TS-007-01: Accept valid first-attempt responses.
- TS-007-02: Recover from a completed invalid response.
- TS-007-03: Enforce three attempts per logical stage.
- TS-007-04: Stop repeated identical rejected outputs.
- TS-007-05: Verify bounded correction feedback.
- TS-007-06: Enforce HTTP phase and total request deadlines.
- TS-007-07: Enforce the remaining execution time budget.
- TS-007-08: Stop scheduling work after cancellation.
- TS-007-09: Do not retry uncertain provider execution.
- TS-007-10: Preserve rejected output and attempt evidence.
- TS-007-11: Test cleanup after timeout and cancellation.

### TS-008 - Canonical serialization and provenance

Test level: Unit and integration.

- TS-008-01: Verify key ordering and compact JSON bytes.
- TS-008-02: Verify Unicode NFC equivalence.
- TS-008-03: Verify materialized default equivalence.
- TS-008-04: Verify significant array ordering.
- TS-008-05: Verify null, integer and floating-point vectors.
- TS-008-06: Verify negative zero normalization.
- TS-008-07: Verify canonical UTC timestamp representation.
- TS-008-08: Distinguish raw and canonical file hashes.
- TS-008-09: Separate generation intent and request identity.
- TS-008-10: Verify model, schema and prompt identities.
- TS-008-11: Verify deterministic-stage null provider fields.

### TS-009 - Persistence and immutable publication

Test level: Filesystem integration.

- TS-009-01: Reject unauthorized roots and path traversal.
- TS-009-02: Reject unsafe UNC and reparse-point paths.
- TS-009-03: Enforce serialized document size limits.
- TS-009-04: Verify atomic mutable record publication.
- TS-009-05: Verify immutable destination no-overwrite.
- TS-009-06: Verify existing revision protection.
- TS-009-07: Inject failures at every publication boundary.
- TS-009-08: Test disk write and permission failures.
- TS-009-09: Preserve valid previously committed artifacts.
- TS-009-10: Reject incomplete and orphaned publications.
- TS-009-11: Verify bounded diagnostics and truncation markers.

### TS-010 - Cache reuse and invalidation

Test level: Integration.

- TS-010-01: Verify compatible accepted-stage cache reuse.
- TS-010-02: Verify cold generation and no-cache behavior.
- TS-010-03: Verify model digest invalidation.
- TS-010-04: Verify prompt and schema invalidation.
- TS-010-05: Verify effective options and algorithm identity.
- TS-010-06: Verify upstream content dependency changes.
- TS-010-07: Reject corrupted indexes and stage content.
- TS-010-08: Reject mismatched provenance and request identity.
- TS-010-09: Preserve protected revisions during cache repair.
- TS-010-10: Verify unaffected compatible stages remain reusable.

### TS-011 - Job recovery and execution history

Test level: Integration and subprocess.

- TS-011-01: Verify valid execution state transitions.
- TS-011-02: Reject invalid terminal state transitions.
- TS-011-03: Preserve original validated brief snapshots.
- TS-011-04: Interrupt generation between accepted stages.
- TS-011-05: Recover independently verified completed stages.
- TS-011-06: Create a distinct recovery execution identity.
- TS-011-07: Preserve earlier attempt records and failures.
- TS-011-08: Reject resume of completed jobs.
- TS-011-09: Reject incompatible model and configuration changes.
- TS-011-10: Enforce logical job history capacity.
- TS-011-11: Verify post-publication failure recovery.
- TS-011-12: Do not invent missing process exit codes.

### TS-012 - Resource ownership and uncertainty

Test level: Integration and subprocess.

- TS-012-01: Verify cross-process shared lock exclusion.
- TS-012-02: Verify project write lock ordering.
- TS-012-03: Reject externally loaded models by default.
- TS-012-04: Verify one owned request at a time.
- TS-012-05: Persist active sessions before dispatch.
- TS-012-06: Interrupt the process during an active session.
- TS-012-07: Block inference after abandoned sessions.
- TS-012-08: Verify normal application-owned unloading.
- TS-012-09: Test failed unloading and persistent uncertainty.
- TS-012-10: Reject recovery with mismatched model identity.
- TS-012-11: Reject recovery when loaded models remain.
- TS-012-12: Verify operator-assisted recovery evidence.
- TS-012-13: Never automatically restart the provider.

### TS-013 - Creative editing, regeneration and approval

Test level: Unit and integration.

- TS-013-01: Verify generation never approves content.
- TS-013-02: Require explicit approval confirmation.
- TS-013-03: Require exact revision and content identity.
- TS-013-04: Reject stale approval requests.
- TS-013-05: Verify immutable approval records.
- TS-013-06: Publish manual edits as new revisions.
- TS-013-07: Regenerate only selected visual shot content.
- TS-013-08: Preserve unaffected valid shot content.
- TS-013-09: Preserve authoritative timing and speech.
- TS-013-10: Do not inherit approval across revisions.
- TS-013-11: Protect the source revision after every operation.

### TS-014 - CLI and renderer compatibility

Test level: Integration and regression.

- TS-014-01: Verify all eight storyboard command contracts.
- TS-014-02: Verify required options and input validation.
- TS-014-03: Verify established exit-code mappings.
- TS-014-04: Verify inspect and validate start no inference.
- TS-014-05: Verify edit and approve start no inference.
- TS-014-06: Verify importing the CLI causes no network access.
- TS-014-07: Verify committed output identity on exit code 6.
- TS-014-08: Verify cancellation behavior and evidence.
- TS-014-09: Run the complete existing renderer regression.
- TS-014-10: Verify the accepted renderer pilot remains valid.

### TS-015 - Complete generation and offline acceptance

Test level: Fake-provider E2E and opt-in real hardware.

- TS-015-01: Run the complete pipeline with a fake provider.
- TS-015-02: Verify the 60-second six-shot pilot.
- TS-015-03: Verify an additional distinct episode brief.
- TS-015-04: Exercise minimum and maximum domain inputs.
- TS-015-05: Test context rejection independently of input validity.
- TS-015-06: Run real outline and scene allocation generation.
- TS-015-07: Run real screenplay and visual enrichment.
- TS-015-08: Verify full disconnected generation.
- TS-015-09: Record native stdout, stderr and actual exit code.
- TS-015-10: Record model digest, wall time and sampled VRAM.
- TS-015-11: Verify resource cleanup and local evidence.
- TS-015-12: Verify warm reuse and selective regeneration.
- TS-015-13: Do not count research benchmarks as acceptance.

### TS-016 - Human creative quality acceptance

Test level: Manual acceptance.

- TS-016-01: Review English language quality.
- TS-016-02: Review coherent story progression.
- TS-016-03: Review narrative originality and final revelation.
- TS-016-04: Review character and location consistency.
- TS-016-05: Review photorealistic cinematic still-image prompts.
- TS-016-06: Review camera motion and composition compatibility.
- TS-016-07: Review dialogue and visual separation.
- TS-016-08: Review estimated timing and dramatic pacing.
- TS-016-09: Review the absence of critical continuity defects.
- TS-016-10: Record explicit human acceptance or rejection.


## 6. Schema Validation Gate

Validate all 24 contract resources against the
JSON Schema Draft 2020-12 meta-schema.

Resolve all references using a local registry.

Treat the common definitions resource separately
from standalone document validators.

Test valid and invalid instances for every
applicable document schema.

Verify runtime-only invariants independently.

A development-only JSON Schema validation dependency
requires dependency review before introduction.

No dependency is installed by this preparation step.

## 7. Proposed Quality Gates

Required ordinary automated test suite:

- Zero failures and errors.
- No unexplained skipped mandatory tests.
- Ruff lint passes.
- Ruff formatting verification passes.
- Strict Mypy passes.
- Git diff integrity checks pass.

Proposed Feature 002 production coverage thresholds:

- Statement coverage: at least 95 percent.
- Branch coverage: at least 90 percent.

Measure the new storyboard production package
separately from the existing renderer baseline.

Report coverage for root CLI and other integration
changes separately when applicable.

Also report overall production coverage.

Do not conceal coverage gaps through unjustified
exclusions or unrelated renderer coverage.

Opt-in hardware tests may be excluded from ordinary
automated test execution, but must be executed
separately for final feature acceptance.

## 8. Failure Injection Strategy

Inject controlled failures at:

- Provider request dispatch and response reading.
- JSON decoding and output validation.
- Attempt evidence publication.
- Stage content and provenance publication.
- Stage manifest and cache index publication.
- Job progress publication.
- Revision publication.
- Resource cleanup and finalization.

Verify both the reported failure and the resulting
persistent state.

A test is incomplete if it checks only the exception
while ignoring lost or corrupted stored content.

## 9. Real Hardware Acceptance

Run on the target RTX 3050 Ti Laptop GPU workstation.

Use the configured installed Llama 3.2 model and
verify its expected digest.

Record actual inference requests, accepted and
rejected outputs, provider metrics and wall time.

Record sampled GPU memory usage without claiming
that sampled measurements establish an exact peak.

Record the provider loaded-model state before and
after controlled execution.

The complete engine must produce the required
60-second six-shot creative pilot.

The real engine must also exercise a distinct brief
to demonstrate general-purpose behavior.

Report every attempted real test, including failures.

## 10. Offline Acceptance

Execute the complete implemented generation pipeline
with the required model already installed.

Disable external network connectivity through a
controlled operator procedure.

Keep required local Docker and loopback communication
available.

Verify network observations before and after generation.

Use native process capture that records the actual
process exit code, stdout and stderr.

Do not substitute a wrapper exit code for an
unavailable native process exit code.

Verify that outline, scene allocation, screenplay
and visual enrichment all execute locally.

Verify accepted revision content and provenance.

Restore the operator's original network configuration
after the controlled test.

Before-and-after network observations are not
continuous packet capture or OS-level isolation proof.

## 11. Human Creative Acceptance

Review the complete generated storyboard.

Review every criterion defined by TS-016.

Use the following result vocabulary:

- accepted
- rejected
- not_reviewed

Record defects and required changes explicitly.

Structural validity must not be treated as creative
acceptance.

A revised storyboard requires a new content-bound
approval.

No aggregate creative score may conceal a critical
narrative or continuity defect.

## 12. Requirements Traceability

The companion traceability.md records the proposed
mapping for all 30 FR, 17 SC and 13 CL identities.

Each requirement must ultimately reference concrete
implemented tests and recorded execution evidence.

Test group mapping alone does not establish complete
semantic coverage or successful acceptance.

The implementation task breakdown must refine the
group mappings into executable acceptance obligations.

## 13. Design Issues Requiring Closure

Before production authorization, reconcile:

- The approved manual timing adjustment behavior
  with the initial visual-only direct edit command.
- Complete provider schema admission usability
  within the conservative context budget.
- Authoritative source document lookup for every
  immutable creative revision.
- Stable stage references when recovery reuses
  artifacts from an earlier execution.
- Recovery of a committed revision after technical
  finalization failure without duplicate publication.
- Duplicate prompt rejection and the retry scope
  for failures detected during final assembly.
- Durable diagnostics when a resource recovery
  observation cannot satisfy the complete schema.
- Dependency review for full schema validation.
- Existing renderer integration and shared resource
  ownership limitations.

These issues must receive concrete design decisions,
not merely be marked complete by document counting.

## 14. Final Acceptance Evidence

Record actual results for:

- Test counts and outcomes.
- Statement and branch coverage.
- Static quality gates.
- Requirement-level traceability.
- Schema conformance.
- Real provider and offline execution.
- Resource cleanup and recovery.
- Human creative acceptance.
- Renderer regression.
- Release and repository integrity.

No predicted metric is accepted as a measured result.

## 15. Governance

Specification approval: Granted.

Test strategy approval: Pending.

Traceability semantic review: Pending.

Production implementation authorization:
Not granted.

Commercial model authorization: Pending.
