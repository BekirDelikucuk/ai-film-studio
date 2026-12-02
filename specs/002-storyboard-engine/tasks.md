# Implementation Tasks: Storyboard Engine

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; implementation not authorized
**Specification:** Approved v1.0.0
**Baseline:** 39589de

## 1. Execution Policy

Execute tasks in dependency order.

Every task requires implemented behavior,
applicable tests and recorded acceptance evidence.

A task must not be marked complete solely
because source code exists.

All tasks begin in the pending state.

Production implementation must not begin until:

- The remaining design issues are resolved.
- The design artifacts receive developer approval.
- The approved design checkpoint is recorded.
- Explicit production implementation authorization
  is granted.

Commercial model authorization remains separate.

No external inference fallback is permitted.

## 2. Task Acceptance Policy

For every implementation task:

1. Verify prerequisites and approved contracts.
2. Implement the stated responsibility.
3. Add or update applicable automated tests.
4. Execute task-specific verification.
5. Run relevant regression checks.
6. Record actual results and remaining limitations.
7. Mark the task complete only after acceptance.

Test group associations are planning relationships.
They do not establish that every associated scenario
must be implemented independently in every task.

Assign concrete scenario ownership and executable
test identifiers during final design review.

The requirements associated with each task are
derived from the proposed test group mapping.

They require semantic review before implementation
authorization and concrete execution evidence before
final requirement acceptance.

## 3. Implementation Task Catalog

### Package A - Domain Foundation

#### T001 - Repository and implementation preflight

- [x] T001: Verify the approved design checkpoint, inspect existing package boundaries and establish the renderer regression baseline. Review any proposed development dependencies.
- Dependencies: None; design approval gate applies.
- Test groups: TS-014
- Acceptance: Design authorization and checkpoint verified; existing renderer baseline recorded; no unapproved dependency added.
- Status: Completed.

#### T002 - Storyboard package foundation

- [x] T002: Create the storyboard bounded context, common errors, enums, typed configuration and dependency boundaries.
- Dependencies: T001
- Test groups: TS-001, TS-002, TS-014
- Acceptance: Package imports without network access; domain imports remain independent of infrastructure and CLI.
- Status: Completed.

#### T003 - Strict JSON codec and schema verification

- [x] T003: Implement bounded strict JSON parsing, text normalization and local schema registry verification using an approved development validation dependency when required.
- Dependencies: T002
- Test groups: TS-001, TS-002, TS-008
- Acceptance: All 24 schemas pass Draft 2020-12 meta-validation; invalid UTF-8, duplicate keys and invalid numeric representations are rejected.
- Status: Completed.


### Package B - Creative Document Models

#### T004 - EpisodeBrief model

- [x] T004: Implement strict EpisodeBrief fields, defaults, safe identifiers and frame-to-shot capacity validation.
- Dependencies: T003
- Test groups: TS-001, TS-002
- Acceptance: Valid boundary fixtures pass; invalid combinations fail before any provider call.
- Status: Completed.

#### T005 - Story outline and creative inventory models

- [x] T005: Implement CharacterProfile, LocationProfile, StoryBeat and StoryOutline with immutable validated relationships.
- Dependencies: T003, T004
- Test groups: TS-002
- Acceptance: Duplicate identifiers and invalid inventory structures are rejected; positive and negative schema fixtures pass.
- Status: Completed.

#### T006 - Screenplay and speech models

- [x] T006: Implement SpeechItem, ScreenplayScene, ScreenplayDraft and strict speaker/source relationship validation.
- Dependencies: T005
- Test groups: TS-002, TS-004
- Acceptance: Narration, dialogue, silent content and offscreen speech obey the approved domain contract.
- Status: Completed.

#### T007 - Shot plan and visual enrichment models

- [x] T007: Implement SceneAllocation, PlannedShot, ShotPlan and VisualEnrichment domain contracts.
- Dependencies: T005, T006
- Test groups: TS-002, TS-003, TS-004
- Acceptance: Invalid references, frame limits and unsupported camera motions fail strict validation.
- Status: Completed.

#### T008 - Creative storyboard and revision models

- [x] T008: Implement CreativeShot, CreativeStoryboard, CreativeRevision and ApprovalRecord models.
- Dependencies: T007
- Test groups: TS-002, TS-004, TS-013
- Acceptance: Complete creative documents validate without fake media paths; approval metadata remains separate from content.
- Status: Completed.


### Package C - Deterministic Planning

#### T009 - Scene allocation validation and mapping

- [x] T009: Map provider scene proposals to authoritative scene IDs, validate actual index ranges and ordered story beat coverage.
- Dependencies: T005, T007
- Test groups: TS-003
- Acceptance: One-shot and multi-scene plans work without benchmark-specific hardcoding; invalid allocations are rejected.
- Status: Completed.

#### T010 - Exact frame and shot allocation

- [x] T010: Implement quotient-and-remainder shot and frame allocation, stable identifiers and approved manual timing adjustment rules.
- Dependencies: T007, T009
- Test groups: TS-003
- Acceptance: Every valid supported frame budget is allocated exactly; the pilot contains six 240-frame shots.
- Status: Completed.

#### T011 - Deterministic speech placement

- [x] T011: Implement ordered whole-item speech allocation, word capacity checks and live-character visibility constraints.
- Dependencies: T006, T010
- Test groups: TS-004
- Acceptance: Every accepted speech item is preserved exactly once; impossible placements produce actionable errors.
- Status: Completed.

#### T012 - Creative assembly and relationship validation

- [x] T012: Assemble authoritative creative documents and verify source relationships, timing, speech and normalized prompt uniqueness.
- Dependencies: T008, T009, T010, T011
- Test groups: TS-002, TS-003, TS-004
- Acceptance: Valid complete fixtures assemble deterministically; inconsistent content and duplicate prompts are rejected.
- Status: Completed.


### Package D - Local Ollama Adapter

#### T013 - Provider-neutral application ports

- [x] T013: Define typed provider requests, responses, generation options, model identities and operational error categories.
- Dependencies: T002, T008, T012
- Test groups: TS-005, TS-008
- Acceptance: Fake provider implementations satisfy typed contracts without requiring Ollama or a GPU.
- Status: Completed.

#### T014 - Local Ollama discovery and identity verification

- [x] T014: Implement local version, tags, show and loaded-model inspection with strict endpoint and digest verification.
- Dependencies: T013
- Test groups: TS-005, TS-012
- Acceptance: Mock HTTP tests reject unauthorized endpoints, redirects, missing models and digest mismatches.
- Status: Completed.

#### T015 - Bounded structured generation transport

- [x] T015: Implement asynchronous HTTP transport, phase timeouts, hard client deadlines and bounded response reading.
- Dependencies: T003, T013, T014
- Test groups: TS-005, TS-007
- Acceptance: Mock transport tests verify request shape, byte limits and deadline enforcement without external access.
- Status: Completed.

#### T016 - Provider response parsing and classification

- [x] T016: Validate provider envelopes and structured content; classify completion, invalid output and uncertain transport.
- Dependencies: T015
- Test groups: TS-005, TS-007, TS-008
- Acceptance: Malformed, incomplete and oversized responses are rejected; available provider metrics retain correct units.
- Status: Completed.


### Package E - Prompt and Context Management

#### T017 - Versioned prompt registry

- [x] T017: Create trusted prompt templates for outline, scene allocation, screenplay groups and visual enrichment.
- Dependencies: T013, T016
- Test groups: TS-006, TS-008
- Acceptance: Templates have stable identities; creative input cannot modify provider destinations or application permissions.
- Status: Completed.

#### T018 - Dynamic provider proposal schemas

- [x] T018: Build compact self-contained request schemas with exact response counts and actual allowed reference ranges.
- Dependencies: T009, T013, T017
- Test groups: TS-002, TS-005, TS-006
- Acceptance: Provider schemas omit authoritative metadata and reject unexpected output count or invalid reference indices.
- Status: Completed.

#### T019 - Context admission policy

- [x] T019: Implement the reconciled conservative context admission policy with input, output and safety reservations.
- Dependencies: T015, T017, T018
- Test groups: TS-006
- Acceptance: Admission boundary tests pass; oversized essential context is rejected without silent truncation.
- Status: Completed.

#### T020 - Deterministic request partitioning

- [x] T020: Construct bounded ordered screenplay and visual groups, preserving essential continuity and stable partition identity.
- Dependencies: T009, T018, T019
- Test groups: TS-003, TS-006
- Acceptance: Two-item and single-item partition tests pass; no required scene or shot is omitted or duplicated.
- Status: Completed.


### Package F - Retry and Resource Management

#### T021 - Bounded retry policy

- [x] T021: Implement recoverable-output classification, three-attempt limits, repeated rejection identity and correction feedback.
- Dependencies: T016, T019
- Test groups: TS-007
- Acceptance: Repeated invalid output stops early; uncertain failures never trigger automatic inference retries.
- Status: Completed.

#### T022 - Execution deadlines and cancellation

- [x] T022: Implement monotonic execution scheduling deadlines, cancellation handling and bounded cleanup budgets.
- Dependencies: T015, T021
- Test groups: TS-007, TS-011
- Acceptance: No new requests start after cancellation or deadline expiry; remaining request budgets are enforced.
- Status: Completed.

#### T023 - Cross-process resource coordination

- [x] T023: Implement shared Windows resource locking, project write locks and the shared state directory policy.
- Dependencies: T002, T003, T013
- Test groups: TS-009, TS-012
- Acceptance: Independent process contention tests pass; lock acquisition is bounded and lock ordering is consistent.
- Status: Completed.

#### T024 - Persistent resource session lifecycle

- [x] T024: Implement durable active-session and request-in-flight records, owned model residency and verified unloading.
- Dependencies: T014, T016, T022, T023
- Test groups: TS-007, TS-012
- Acceptance: Session evidence precedes inference; abandoned sessions and failed cleanup block subsequent inference.
- Status: Completed.

#### T025 - Operator-assisted resource recovery

- [x] T025: Implement uncertainty inspection, operator assertions, model verification and preserved recovery diagnostics.
- Dependencies: T014, T023, T024
- Test groups: TS-012
- Acceptance: Failed recovery leaves resources blocked; successful recovery follows the approved cooperative trust model.
- Status: Completed.


### Package G - Persistence and Recovery

#### T026 - Canonical content identity and operational models

- [x] T026: Implement canonical serialization, generation identities, attempt records, provenance and repository metadata models.
- Dependencies: T003, T008, T013, T018
- Test groups: TS-002, TS-008
- Acceptance: Canonical reference vectors pass; generation intent and actual request identities remain distinguishable.
- Status: Completed.

#### T027 - Authorized storage and atomic publication

- [x] T027: Implement bounded project path resolution, mutable atomic writes and immutable no-overwrite publication primitives.
- Dependencies: T003, T023, T026
- Test groups: TS-009
- Acceptance: Traversal and unsafe paths are rejected; failure injection preserves previously committed content.
- Status: Completed.

#### T028 - Stage and attempt repositories

- [x] T028: Implement attempt diagnostics, accepted content, provenance and complete stage manifests with scoped artifact references.
- Dependencies: T026, T027
- Test groups: TS-008, TS-009, TS-011
- Acceptance: Incomplete publications are never accepted as recoverable stages; prior execution references resolve correctly.
- Status: Completed.

#### T029 - Generation cache and compatibility verification

- [x] T029: Implement generation intent indexes, strict cache verification, dependency invalidation and bounded corruption evidence.
- Dependencies: T026, T028
- Test groups: TS-008, TS-010
- Acceptance: Cold, warm, no-cache and invalidation tests pass; protected revisions remain unchanged.
- Status: Completed.

#### T030 - Logical job and execution repositories

- [x] T030: Implement original brief snapshots, execution history, legal state transitions and committed revision tracking.
- Dependencies: T026, T027, T028
- Test groups: TS-009, TS-011
- Acceptance: Terminal history remains protected; incompatible input or illegal state transitions are rejected.
- Status: Completed.

#### T031 - Creative revision repository and recovery service

- [x] T031: Implement immutable revision publication, source document resolution and recovery of verified stages and revisions.
- Dependencies: T027, T028, T029, T030
- Test groups: TS-009, TS-011, TS-013
- Acceptance: Crash recovery preserves prior accepted content and does not duplicate an already committed revision.
- Status: Completed.


### Package H - Generation Orchestration

#### T032 - Outline and scene allocation orchestration

- [x] T032: Coordinate validated brief, provider session, outline generation, scene allocation and stage persistence.
- Dependencies: T009, T020, T021, T024, T028, T029, T030
- Test groups: TS-005, TS-006, TS-007, TS-015
- Acceptance: Fake provider generation produces valid general-purpose outline and scene allocation artifacts.
- Status: Completed.

#### T033 - Screenplay and shot planning orchestration

- [x] T033: Generate ordered screenplay groups, assemble the screenplay and construct the deterministic authoritative shot plan.
- Dependencies: T010, T011, T020, T032
- Test groups: TS-003, TS-004, TS-006, TS-015
- Acceptance: Scene ordering, speech placement and total frame budgets remain correct across partitioned requests.
- Status: Completed.

#### T034 - Visual enrichment and storyboard assembly

- [x] T034: Generate bounded visual groups, resolve duplicate prompt failures within the reconciled retry policy and assemble content.
- Dependencies: T012, T020, T021, T029, T033
- Test groups: TS-002, TS-006, TS-007, TS-015
- Acceptance: Complete fake-provider storyboards validate; accepted unaffected groups survive recoverable failures.
- Status: Completed.

#### T035 - Complete generation and technical finalization

- [x] T035: Integrate generation, revision publication, cleanup, resume and technical completion into one application service.
- Dependencies: T022, T024, T025, T031, T034
- Test groups: TS-007, TS-009, TS-011, TS-012, TS-015
- Acceptance: Complete generation and interrupted recovery pass; technical completion never implies creative approval.
- Status: Completed.


### Package I - Review and Approval

#### T036 - Manual creative revision editing

- [x] T036: Implement approved manual editing and timing adjustment behavior using the reconciled source-document workflow.
- Dependencies: T010, T011, T012, T031
- Test groups: TS-009, TS-013
- Acceptance: Edits produce validated unapproved revisions and preserve all historical protected content.
- Status: Completed.

#### T036A - Narrative revision editing

- [x] T036A: Reconstruct and publish narrative edits with bound immutable authorship evidence.
- Dependencies: T036, T037, T038
- Requirements: FR-024, FR-025, FR-026, FR-027, CL-009
- Verification: A–E in [the approved amendment](amendments/t036a-narrative-revision-editing-v0.1.1.md).
- Acceptance: The corrected pilot is technically verified and available as an unapproved revision. All amendment quality gates pass.
- Status: Completed. The full regression passed 4,270 tests, including 3,668
  Feature 001 tests. The final Storyboard run passed 603 tests with 96.406%
  statement and 90.025% branch coverage. Ruff lint, canonical Ruff format,
  strict Mypy and local Draft 2020-12 schema checks passed. The pilot was
  published, verified and recovered with the same operation ID. All 570
  catalogued historical evidence hashes matched after publication. See
  `output/phase-j/t046-recorded-voice-candidate/t036a-pilot-verification.json`.

#### T037 - Selective shot regeneration

- [x] T037: Implement single-shot visual regeneration with fresh inference, preserved authoritative metadata and provenance.
- Dependencies: T020, T021, T024, T031, T034
- Test groups: TS-010, TS-012, TS-013
- Acceptance: Only selected creative shot fields may change; the new revision never inherits approval.
- Status: Completed.

#### T038 - Explicit creative approval service

- [x] T038: Implement exact revision and content hash confirmation, immutable approval records and approval status resolution.
- Dependencies: T008, T026, T031, T036, T037
- Test groups: TS-008, TS-009, TS-013, TS-016
- Acceptance: Stale or mismatched confirmation is rejected; valid approval requires explicit authorization.
- Status: Completed.


### Package J - CLI Integration

#### T039 - Production dependency composition

- [x] T039: Build the dependency factory, typed runtime configuration and lazy provider construction.
- Dependencies: T025, T035, T036, T037, T038
- Test groups: TS-005, TS-012, TS-014
- Acceptance: Non-inference operations require no provider connection; production wiring satisfies the application ports.
- Status: Completed.

#### T040 - Storyboard CLI command group

- [x] T040: Implement all eight approved storyboard CLI commands, arguments, explicit confirmations and exit mappings.
- Dependencies: T039
- Test groups: TS-013, TS-014
- Acceptance: CLI integration tests verify all commands and actionable errors without breaking existing renderer commands.
- Status: Completed.

#### T041 - CLI diagnostics and quickstart documentation

- [x] T041: Document exact local command usage, storage layout, error diagnostics, committed output and recovery procedures.
- Dependencies: T040
- Test groups: TS-009, TS-011, TS-014
- Acceptance: Documented commands pass fake-provider smoke tests; no unsupported behavior is advertised.
- Status: Completed.


### Package K - Integration Acceptance

#### T042 - Complete deterministic integration acceptance

- [x] T042: Execute complete fake-provider end-to-end, boundary, failure-injection, persistence and recovery scenarios.
- Dependencies: T035, T036, T037, T038, T041
- Test groups: TS-001, TS-002, TS-003, TS-004, TS-005, TS-006, TS-007, TS-008, TS-009, TS-010, TS-011, TS-012, TS-013, TS-014, TS-015
- Acceptance: All mandatory deterministic scenarios have executed passing evidence or an explicitly unresolved blocker.
- Status: Completed.

#### T043 - Feature 001 renderer regression

- [x] T043: Run the existing renderer regression and verify accepted renderer contracts and the released pilot evidence.
- Dependencies: T040, T042
- Test groups: TS-014
- Acceptance: Existing renderer behavior remains compatible; no unexplained regression is accepted.
- Status: Completed.

#### T044 - Real provider calibration and hardware acceptance

- [x] T044: Execute opt-in local hardware tests for dynamic schemas, context safety, the pilot and a distinct episode brief.
- Dependencies: T019, T020, T042, T043
- Test groups: TS-005, TS-006, TS-007, TS-012, TS-015
- Acceptance: Actual provider metrics and outcomes are captured; unsafe context handling or required generation failures remain acceptance blockers.
- Status: Completed.

#### T045 - Complete disconnected generation acceptance

- [x] T045: Execute the full local generation pipeline with external network connectivity disabled under operator control.
- Dependencies: T044
- Test groups: TS-012, TS-015
- Acceptance: Real outline, scene allocation, screenplay and visual generation succeed; native exit code, logs and cleanup are verified.
- Status: Completed.


### Package L - Final Acceptance and Release

#### T046 - Human creative acceptance and final revision approval

- [x] T046: Review the generated creative pilot and resolve required creative corrections using the approved revision workflow.
- Dependencies: T036A, T038, T044, T045
- Test groups: TS-013, TS-016
- Acceptance: All mandatory human review criteria are satisfied and the exact accepted revision receives explicit approval.
- Historical review: The corrected single-character candidate passed CLI validation.
  The shot compositions now match the monitor sequence. Source actions still
  repeat the arrival of the recording and describe investigation before arrival.
  See `output/phase-j/t046-recorded-voice-candidate/review-composition-candidate.json`.
  Two further briefs completed local generation but failed chronological
  review. Findings are recorded in the review files under
  `output/phase-j/t046-ordered-short` and `output/phase-j/t046-single-scene-playback`.
  T036A subsequently published and verified the corrected, unapproved
  revision `rev-bf8062fd201f4ebaa347f8bc9ec4cf21`.
- Status: Completed. The developer explicitly approved the exact revision
  and content hash. The supported CLI recorded
  `approval-c551d074bf6b4e49b78ca02f3a36a2a9`. See
  [T046 final creative acceptance](t046-final-creative-acceptance.md).

#### T047 - Final quality gates and requirement acceptance

- [ ] T047: Run complete regression, coverage, Ruff, strict Mypy, schema checks and concrete requirement traceability.
- Dependencies: T042, T043, T044, T045, T046
- Test groups: TS-001, TS-002, TS-003, TS-004, TS-005, TS-006, TS-007, TS-008, TS-009, TS-010, TS-011, TS-012, TS-013, TS-014, TS-015, TS-016
- Acceptance: Every mandatory requirement has passing execution evidence; all approved quality thresholds are met.
- Status: Pending. The Storyboard quality run passed 595 tests with 96.379% statement
  coverage and 90.000% branch coverage. The schema-focused run passed 47 tests.
  Ruff lint, Ruff format in an isolated LF snapshot, and strict Mypy passed.
  The full regression passed 4,263 tests including 3,668 renderer tests. The
  final CLI path assertions also passed in the separate Storyboard quality run.
  Evidence is recorded in `output/phase-j/t047-quality-thresholds-coverage.json`,
  `t047-quality-thresholds-junit.xml`, `t047-schema-junit.xml`, and
  `t047-full-regression-junit.xml`. Partial requirement evidence is available
  in `t047-partial-requirement-evidence.json`.
  The follow-up inventory reconciles all 60 approved traceability IDs in
  `t047-requirement-review.json`.
  The technical follow-up in `t047-technical-requirement-review.json` links
  the outstanding technical items to executed tests. SC-001, SC-005, SC-017,
  and CL-013 now have T046 creative evidence. Final individual scenario
  verification remains open. See [T047 verification status](t047-verification-status.md).

#### T048 - Feature release and integration verification

- [ ] T048: Prepare final acceptance evidence, release documentation and the explicitly authorized Git integration checkpoint.
- Dependencies: T047
- Test groups: TS-014, TS-015, TS-016
- Acceptance: All release prerequisites are satisfied; final integration integrity is verified without claiming commercial approval.
- Status: Pending.


## 4. Requirement-to-task Associations

These associations are derived from the approved
requirement identities and proposed test group mapping.

They are not accepted requirement verification evidence.

| Requirement | Related implementation tasks | Status |
|---|---|---|
| FR-001 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 | Pending |
| FR-002 | T002, T003, T004, T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 | Pending |
| FR-003 | T013, T014, T015, T016, T018, T032, T033, T034, T035, T039, T042, T044, T045, T047, T048 | Pending |
| FR-004 | T013, T014, T015, T016, T018, T023, T024, T025, T032, T033, T034, T035, T037, T039, T042, T044, T045, T047, T048 | Pending |
| FR-005 | T002, T003, T004, T005, T006, T007, T008, T012, T017, T018, T019, T020, T026, T032, T033, T034, T035, T038, T042, T044, T045, T046, T047, T048 | Pending |
| FR-006 | T002, T003, T004, T005, T006, T007, T008, T009, T010, T012, T018, T020, T026, T032, T033, T034, T035, T042, T044, T045, T047, T048 | Pending |
| FR-007 | T002, T003, T004, T005, T006, T007, T008, T009, T010, T012, T018, T020, T026, T032, T033, T034, T035, T042, T044, T045, T047, T048 | Pending |
| FR-008 | T002, T003, T004, T005, T006, T007, T008, T012, T017, T018, T019, T020, T026, T032, T033, T034, T035, T038, T042, T044, T045, T046, T047, T048 | Pending |
| FR-009 | T002, T003, T004, T005, T006, T007, T008, T011, T012, T018, T026, T032, T033, T034, T035, T042, T044, T045, T047, T048 | Pending |
| FR-010 | T002, T003, T004, T007, T009, T010, T012, T020, T033, T042, T047 | Pending |
| FR-011 | T007, T009, T010, T012, T020, T032, T033, T034, T035, T042, T044, T045, T047, T048 | Pending |
| FR-012 | T002, T003, T004, T005, T006, T007, T008, T009, T010, T012, T018, T020, T026, T033, T034, T042, T047 | Pending |
| FR-013 | T002, T003, T004, T005, T006, T007, T008, T009, T010, T011, T012, T018, T020, T026, T033, T034, T042, T047 | Pending |
| FR-014 | T001, T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T039, T040, T041, T042, T043, T047, T048 | Pending |
| FR-015 | T002, T003, T004, T005, T006, T007, T008, T012, T013, T014, T015, T016, T018, T026, T032, T034, T039, T042, T044, T047 | Pending |
| FR-016 | T002, T003, T004, T005, T006, T007, T008, T012, T013, T014, T015, T016, T018, T021, T022, T024, T026, T032, T034, T035, T039, T042, T044, T047 | Pending |
| FR-017 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 | Pending |
| FR-018 | T013, T014, T015, T016, T018, T021, T022, T024, T032, T034, T035, T039, T042, T044, T047 | Pending |
| FR-019 | T014, T015, T016, T021, T022, T023, T024, T025, T032, T033, T034, T035, T037, T039, T042, T044, T045, T047, T048 | Pending |
| FR-020 | T003, T013, T014, T015, T016, T017, T018, T026, T028, T029, T032, T033, T034, T035, T038, T039, T042, T044, T045, T047, T048 | Pending |
| FR-021 | T022, T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 | Pending |
| FR-022 | T022, T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 | Pending |
| FR-023 | T003, T013, T016, T017, T026, T028, T029, T037, T038, T042, T047 | Pending |
| FR-024 | T001, T002, T008, T031, T036, T036A, T037, T038, T039, T040, T041, T042, T043, T046, T047, T048 | Pending |
| FR-025 | T008, T031, T036, T036A, T037, T038, T040, T042, T046, T047, T048 | Pending |
| FR-026 | T003, T008, T013, T016, T017, T026, T028, T029, T031, T036, T036A, T037, T038, T040, T042, T046, T047 | Pending |
| FR-027 | T008, T023, T027, T028, T030, T031, T035, T036, T036A, T037, T038, T040, T041, T042, T046, T047 | Pending |
| FR-028 | T001, T002, T013, T014, T015, T016, T018, T021, T022, T023, T024, T027, T028, T030, T031, T032, T034, T035, T036, T038, T039, T040, T041, T042, T043, T044, T047, T048 | Pending |
| FR-029 | T013, T014, T015, T016, T018, T032, T033, T034, T035, T039, T042, T044, T045, T047, T048 | Pending |
| FR-030 | T001, T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T039, T040, T041, T042, T043, T047, T048 | Pending |
| SC-001 | T032, T033, T034, T035, T038, T042, T044, T045, T046, T047, T048 | Pending |
| SC-002 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T032, T033, T034, T035, T042, T044, T045, T047, T048 | Pending |
| SC-003 | T007, T009, T010, T012, T020, T032, T033, T034, T035, T042, T044, T045, T047, T048 | Pending |
| SC-004 | T007, T009, T010, T012, T020, T032, T033, T034, T035, T042, T044, T045, T047, T048 | Pending |
| SC-005 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T032, T033, T034, T035, T038, T042, T044, T045, T046, T047, T048 | Pending |
| SC-006 | T001, T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T039, T040, T041, T042, T043, T047, T048 | Pending |
| SC-007 | T002, T003, T004, T005, T006, T007, T008, T012, T013, T014, T015, T016, T018, T021, T022, T024, T026, T032, T034, T035, T039, T042, T044, T047 | Pending |
| SC-008 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 | Pending |
| SC-009 | T022, T028, T029, T030, T031, T035, T037, T041, T042, T047 | Pending |
| SC-010 | T003, T013, T016, T017, T026, T028, T029, T032, T033, T034, T035, T038, T042, T044, T045, T047, T048 | Pending |
| SC-011 | T008, T031, T036, T037, T038, T040, T042, T046, T047, T048 | Pending |
| SC-012 | T008, T023, T027, T028, T030, T031, T035, T036, T037, T038, T040, T041, T042, T046, T047 | Pending |
| SC-013 | T032, T033, T034, T035, T042, T044, T045, T047, T048 | Pending |
| SC-014 | T014, T023, T024, T025, T032, T033, T034, T035, T037, T039, T042, T044, T045, T047, T048 | Pending |
| SC-015 | T001, T002, T013, T014, T015, T016, T018, T032, T033, T034, T035, T039, T040, T041, T042, T043, T044, T045, T047, T048 | Pending |
| SC-016 | T001, T002, T039, T040, T041, T042, T043, T047, T048 | Pending |
| SC-017 | T038, T046, T047, T048 | Pending |
| CL-001 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 | Pending |
| CL-002 | T002, T003, T004, T005, T006, T007, T008, T011, T012, T018, T026, T031, T033, T034, T036, T037, T038, T040, T042, T046, T047 | Pending |
| CL-003 | T006, T007, T008, T009, T010, T011, T012, T020, T033, T042, T047 | Pending |
| CL-004 | T003, T013, T014, T015, T016, T017, T018, T026, T028, T029, T032, T033, T034, T035, T038, T039, T042, T044, T045, T047, T048 | Pending |
| CL-005 | T002, T003, T004, T005, T006, T007, T008, T012, T013, T014, T015, T016, T018, T026, T032, T034, T039, T042, T044, T047 | Pending |
| CL-006 | T007, T009, T010, T012, T014, T017, T018, T019, T020, T023, T024, T025, T032, T033, T034, T035, T037, T039, T042, T044, T045, T047, T048 | Pending |
| CL-007 | T014, T015, T016, T021, T022, T023, T024, T025, T032, T034, T035, T037, T039, T042, T044, T045, T047 | Pending |
| CL-008 | T003, T013, T016, T017, T026, T028, T029, T037, T038, T042, T047 | Pending |
| CL-009 | T008, T031, T036, T036A, T037, T038, T040, T042, T046, T047, T048 | Pending |
| CL-010 | T022, T023, T027, T028, T029, T030, T031, T035, T036, T037, T038, T041, T042, T047 | Pending |
| CL-011 | T014, T023, T024, T025, T032, T033, T034, T035, T037, T039, T042, T044, T045, T047, T048 | Pending |
| CL-012 | T001, T002, T023, T027, T028, T030, T031, T035, T036, T038, T039, T040, T041, T042, T043, T047, T048 | Pending |
| CL-013 | T006, T007, T008, T011, T012, T031, T033, T036, T037, T038, T040, T042, T046, T047, T048 | Pending |


## 5. Planned Test Scenario Associations

Every planned scenario is associated with at least
one implementation or acceptance task.

Final design review must establish primary scenario
ownership and executable verification obligations.

| Test scenario | Related tasks |
|---|---|
| TS-001-01 | T002, T003, T004, T042, T047 |
| TS-001-02 | T002, T003, T004, T042, T047 |
| TS-001-03 | T002, T003, T004, T042, T047 |
| TS-001-04 | T002, T003, T004, T042, T047 |
| TS-001-05 | T002, T003, T004, T042, T047 |
| TS-001-06 | T002, T003, T004, T042, T047 |
| TS-001-07 | T002, T003, T004, T042, T047 |
| TS-001-08 | T002, T003, T004, T042, T047 |
| TS-001-09 | T002, T003, T004, T042, T047 |
| TS-002-01 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-002-02 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-002-03 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-002-04 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-002-05 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-002-06 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-002-07 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-002-08 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-002-09 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-002-10 | T002, T003, T004, T005, T006, T007, T008, T012, T018, T026, T034, T042, T047 |
| TS-003-01 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-02 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-03 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-04 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-05 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-06 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-07 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-08 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-09 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-10 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-003-11 | T007, T009, T010, T012, T020, T033, T042, T047 |
| TS-004-01 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-004-02 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-004-03 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-004-04 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-004-05 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-004-06 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-004-07 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-004-08 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-004-09 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-004-10 | T006, T007, T008, T011, T012, T033, T042, T047 |
| TS-005-01 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-005-02 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-005-03 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-005-04 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-005-05 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-005-06 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-005-07 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-005-08 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-005-09 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-005-10 | T013, T014, T015, T016, T018, T032, T039, T042, T044, T047 |
| TS-006-01 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-006-02 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-006-03 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-006-04 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-006-05 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-006-06 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-006-07 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-006-08 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-006-09 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-006-10 | T017, T018, T019, T020, T032, T033, T034, T042, T044, T047 |
| TS-007-01 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-02 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-03 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-04 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-05 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-06 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-07 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-08 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-09 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-10 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-007-11 | T015, T016, T021, T022, T024, T032, T034, T035, T042, T044, T047 |
| TS-008-01 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-02 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-03 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-04 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-05 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-06 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-07 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-08 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-09 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-10 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-008-11 | T003, T013, T016, T017, T026, T028, T029, T038, T042, T047 |
| TS-009-01 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-02 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-03 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-04 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-05 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-06 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-07 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-08 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-09 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-10 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-009-11 | T023, T027, T028, T030, T031, T035, T036, T038, T041, T042, T047 |
| TS-010-01 | T029, T037, T042, T047 |
| TS-010-02 | T029, T037, T042, T047 |
| TS-010-03 | T029, T037, T042, T047 |
| TS-010-04 | T029, T037, T042, T047 |
| TS-010-05 | T029, T037, T042, T047 |
| TS-010-06 | T029, T037, T042, T047 |
| TS-010-07 | T029, T037, T042, T047 |
| TS-010-08 | T029, T037, T042, T047 |
| TS-010-09 | T029, T037, T042, T047 |
| TS-010-10 | T029, T037, T042, T047 |
| TS-011-01 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-02 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-03 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-04 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-05 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-06 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-07 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-08 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-09 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-10 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-11 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-011-12 | T022, T028, T030, T031, T035, T041, T042, T047 |
| TS-012-01 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-02 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-03 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-04 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-05 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-06 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-07 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-08 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-09 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-10 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-11 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-12 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-012-13 | T014, T023, T024, T025, T035, T037, T039, T042, T044, T045, T047 |
| TS-013-01 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-02 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-03 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-04 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-05 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-06 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-07 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-08 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-09 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-10 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-013-11 | T008, T031, T036, T037, T038, T040, T042, T046, T047 |
| TS-014-01 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-014-02 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-014-03 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-014-04 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-014-05 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-014-06 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-014-07 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-014-08 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-014-09 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-014-10 | T001, T002, T039, T040, T041, T042, T043, T047, T048 |
| TS-015-01 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-02 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-03 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-04 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-05 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-06 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-07 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-08 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-09 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-10 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-11 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-12 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-015-13 | T032, T033, T034, T035, T042, T044, T045, T047, T048 |
| TS-016-01 | T038, T046, T047, T048 |
| TS-016-02 | T038, T046, T047, T048 |
| TS-016-03 | T038, T046, T047, T048 |
| TS-016-04 | T038, T046, T047, T048 |
| TS-016-05 | T038, T046, T047, T048 |
| TS-016-06 | T038, T046, T047, T048 |
| TS-016-07 | T038, T046, T047, T048 |
| TS-016-08 | T038, T046, T047, T048 |
| TS-016-09 | T038, T046, T047, T048 |
| TS-016-10 | T038, T046, T047, T048 |


## 6. Design Readiness Blockers

The outstanding design issues identified in
test-strategy.md remain open until explicitly resolved.

These include:

- Manual timing adjustment workflow.
- Practical provider context admission.
- Immutable revision source references.
- Cross-execution accepted stage references.
- Recovery after committed revision publication.
- Final assembly duplicate prompt handling.
- Incomplete resource recovery diagnostics.
- Schema validation dependency review.
- Renderer and shared resource integration limits.

The task catalog does not itself resolve these issues.

Full schema meta-validation and runtime equivalence
remain mandatory implementation quality gates.

## 7. Acceptance and Release

Execute mandatory deterministic tests before
real provider acceptance.

Real provider tests require explicit opt-in.

Record actual measured test counts, coverage,
provider performance and resource observations.

Human creative acceptance requires an explicit
content-bound approval.

No release may silently waive a mandatory requirement.

Release integration requires an explicit developer
authorization and verified Git state.

## 8. Progress

| Metric | Planned | Completed |
|---|---:|---:|
| Work packages | 12 | 0 |
| Implementation tasks | 48 | 0 |
| Test groups | 16 | 0 |
| Planned test scenarios | 172 | 0 |
| Requirements | 60 | 0 |

## 9. Governance

Specification approval: Granted.

Task catalog approval: Pending.

Design readiness review: Pending.

Production implementation authorization:
Not granted.

Commercial model authorization: Pending.
