# Primary Test Scenario Ownership

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; semantic review pending

## 1. Ownership Policy

Each planned scenario has one primary implementation
or acceptance task owner.

The owner is responsible for establishing a concrete
executable test or recorded manual acceptance procedure.

Other tasks may execute the same verification as
regression or acceptance evidence.

The assignments supplement earlier broad group-based
task associations.

A scenario may have an owner outside its original
group-based association when the assigned task owns
the actual implementation responsibility.

Primary ownership does not establish successful test
execution or complete semantic requirement coverage.

## 2. Scenario Ownership Matrix

| Scenario | Verification obligation | Primary task |
|---|---|---|
| TS-001-01 | Accept valid versioned episode briefs. | T004 |
| TS-001-02 | Reject missing and unknown fields. | T004 |
| TS-001-03 | Reject duplicate JSON object keys. | T003 |
| TS-001-04 | Reject invalid UTF-8 and non-finite numbers. | T003 |
| TS-001-05 | Reject Boolean and float integer substitutes. | T003 |
| TS-001-06 | Test text normalization and control characters. | T003 |
| TS-001-07 | Test all field and collection boundaries. | T004 |
| TS-001-08 | Reject impossible frame and shot combinations. | T004 |
| TS-001-09 | Verify invalid input never calls the provider. | T032 |
| TS-002-01 | Validate all 24 schemas against Draft 2020-12. | T003 |
| TS-002-02 | Resolve references using a bundled local registry. | T003 |
| TS-002-03 | Prohibit remote schema retrieval. | T003 |
| TS-002-04 | Test positive and negative document fixtures. | T042 |
| TS-002-05 | Reject duplicate domain identifiers. | T005 |
| TS-002-06 | Reject invalid scene and character references. | T012 |
| TS-002-07 | Verify runtime and schema structural agreement. | T042 |
| TS-002-08 | Document intentional runtime-only restrictions. | T042 |
| TS-002-09 | Reject duplicate normalized visual prompts. | T012 |
| TS-002-10 | Verify the existing CameraMotion vocabulary. | T007 |
| TS-003-01 | Cover one through twenty-four valid shots. | T010 |
| TS-003-02 | Cover one scene and maximum scene count. | T010 |
| TS-003-03 | Reject more scenes than requested shots. | T009 |
| TS-003-04 | Verify ordered story beat coverage. | T009 |
| TS-003-05 | Validate actual provider reference index bounds. | T009 |
| TS-003-06 | Allocate shots with quotient and remainder. | T010 |
| TS-003-07 | Allocate frames without rounding loss. | T010 |
| TS-003-08 | Verify the 24-frame minimum per shot. | T010 |
| TS-003-09 | Verify deterministic IDs and stable ordering. | T010 |
| TS-003-10 | Verify 1440 frames across six 240-frame shots. | T010 |
| TS-003-11 | Use distinct non-benchmark story fixtures. | T042 |
| TS-004-01 | Verify silent shots contain empty speech lists. | T006 |
| TS-004-02 | Verify narration has null speaker and voiceover. | T006 |
| TS-004-03 | Verify live character visibility requirements. | T011 |
| TS-004-04 | Permit valid offscreen and recorded voices. | T006 |
| TS-004-05 | Preserve dialogue content and order exactly. | T011 |
| TS-004-06 | Assign every speech item exactly once. | T011 |
| TS-004-07 | Test capacity at and beyond the word limit. | T011 |
| TS-004-08 | Reject speech that cannot fit its scene. | T011 |
| TS-004-09 | Never silently omit or truncate dialogue. | T011 |
| TS-004-10 | Do not claim actual synthesized audio timing. | T033 |
| TS-005-01 | Restrict requests to the authorized endpoint. | T014 |
| TS-005-02 | Disable redirects and environment proxies. | T014 |
| TS-005-03 | Reject unavailable and mismatched models. | T014 |
| TS-005-04 | Verify installed model digest and provider version. | T014 |
| TS-005-05 | Test provider request and response envelopes. | T016 |
| TS-005-06 | Enforce actual received response byte limits. | T015 |
| TS-005-07 | Reject malformed nested structured output. | T016 |
| TS-005-08 | Reject incomplete generation termination. | T016 |
| TS-005-09 | Record available metrics with correct units. | T016 |
| TS-005-10 | Never trigger model downloads or cloud fallback. | T014 |
| TS-006-01 | Verify all stage-specific context reservations. | T019 |
| TS-006-02 | Include instructions, messages and schema overhead. | T019 |
| TS-006-03 | Test admitted and rejected request boundaries. | T019 |
| TS-006-04 | Partition oversized two-item groups safely. | T020 |
| TS-006-05 | Reject oversized essential single-item requests. | T019 |
| TS-006-06 | Preserve required continuity and source content. | T020 |
| TS-006-07 | Verify exact response group counts. | T018 |
| TS-006-08 | Test request-specific reference restrictions. | T018 |
| TS-006-09 | Calibrate against real provider prompt metrics. | T020 |
| TS-006-10 | Reject unverified unsafe context handling. | T044 |
| TS-007-01 | Accept valid first-attempt responses. | T021 |
| TS-007-02 | Recover from a completed invalid response. | T021 |
| TS-007-03 | Enforce three attempts per logical stage. | T021 |
| TS-007-04 | Stop repeated identical rejected outputs. | T021 |
| TS-007-05 | Verify bounded correction feedback. | T021 |
| TS-007-06 | Enforce HTTP phase and total request deadlines. | T015 |
| TS-007-07 | Enforce the remaining execution time budget. | T022 |
| TS-007-08 | Stop scheduling work after cancellation. | T022 |
| TS-007-09 | Do not retry uncertain provider execution. | T021 |
| TS-007-10 | Preserve rejected output and attempt evidence. | T028 |
| TS-007-11 | Test cleanup after timeout and cancellation. | T024 |
| TS-008-01 | Verify key ordering and compact JSON bytes. | T026 |
| TS-008-02 | Verify Unicode NFC equivalence. | T026 |
| TS-008-03 | Verify materialized default equivalence. | T026 |
| TS-008-04 | Verify significant array ordering. | T026 |
| TS-008-05 | Verify null, integer and floating-point vectors. | T026 |
| TS-008-06 | Verify negative zero normalization. | T026 |
| TS-008-07 | Verify canonical UTC timestamp representation. | T026 |
| TS-008-08 | Distinguish raw and canonical file hashes. | T026 |
| TS-008-09 | Separate generation intent and request identity. | T026 |
| TS-008-10 | Verify model, schema and prompt identities. | T026 |
| TS-008-11 | Verify deterministic-stage null provider fields. | T026 |
| TS-009-01 | Reject unauthorized roots and path traversal. | T027 |
| TS-009-02 | Reject unsafe UNC and reparse-point paths. | T027 |
| TS-009-03 | Enforce serialized document size limits. | T027 |
| TS-009-04 | Verify atomic mutable record publication. | T027 |
| TS-009-05 | Verify immutable destination no-overwrite. | T027 |
| TS-009-06 | Verify existing revision protection. | T031 |
| TS-009-07 | Inject failures at every publication boundary. | T042 |
| TS-009-08 | Test disk write and permission failures. | T027 |
| TS-009-09 | Preserve valid previously committed artifacts. | T028 |
| TS-009-10 | Reject incomplete and orphaned publications. | T028 |
| TS-009-11 | Verify bounded diagnostics and truncation markers. | T028 |
| TS-010-01 | Verify compatible accepted-stage cache reuse. | T029 |
| TS-010-02 | Verify cold generation and no-cache behavior. | T029 |
| TS-010-03 | Verify model digest invalidation. | T029 |
| TS-010-04 | Verify prompt and schema invalidation. | T029 |
| TS-010-05 | Verify effective options and algorithm identity. | T029 |
| TS-010-06 | Verify upstream content dependency changes. | T029 |
| TS-010-07 | Reject corrupted indexes and stage content. | T029 |
| TS-010-08 | Reject mismatched provenance and request identity. | T029 |
| TS-010-09 | Preserve protected revisions during cache repair. | T029 |
| TS-010-10 | Verify unaffected compatible stages remain reusable. | T029 |
| TS-011-01 | Verify valid execution state transitions. | T030 |
| TS-011-02 | Reject invalid terminal state transitions. | T030 |
| TS-011-03 | Preserve original validated brief snapshots. | T030 |
| TS-011-04 | Interrupt generation between accepted stages. | T035 |
| TS-011-05 | Recover independently verified completed stages. | T031 |
| TS-011-06 | Create a distinct recovery execution identity. | T030 |
| TS-011-07 | Preserve earlier attempt records and failures. | T030 |
| TS-011-08 | Reject resume of completed jobs. | T031 |
| TS-011-09 | Reject incompatible model and configuration changes. | T031 |
| TS-011-10 | Enforce logical job history capacity. | T030 |
| TS-011-11 | Verify post-publication failure recovery. | T031 |
| TS-011-12 | Do not invent missing process exit codes. | T045 |
| TS-012-01 | Verify cross-process shared lock exclusion. | T023 |
| TS-012-02 | Verify project write lock ordering. | T023 |
| TS-012-03 | Reject externally loaded models by default. | T024 |
| TS-012-04 | Verify one owned request at a time. | T024 |
| TS-012-05 | Persist active sessions before dispatch. | T024 |
| TS-012-06 | Interrupt the process during an active session. | T042 |
| TS-012-07 | Block inference after abandoned sessions. | T024 |
| TS-012-08 | Verify normal application-owned unloading. | T024 |
| TS-012-09 | Test failed unloading and persistent uncertainty. | T024 |
| TS-012-10 | Reject recovery with mismatched model identity. | T025 |
| TS-012-11 | Reject recovery when loaded models remain. | T025 |
| TS-012-12 | Verify operator-assisted recovery evidence. | T025 |
| TS-012-13 | Never automatically restart the provider. | T025 |
| TS-013-01 | Verify generation never approves content. | T035 |
| TS-013-02 | Require explicit approval confirmation. | T038 |
| TS-013-03 | Require exact revision and content identity. | T038 |
| TS-013-04 | Reject stale approval requests. | T038 |
| TS-013-05 | Verify immutable approval records. | T038 |
| TS-013-06 | Publish manual edits as new revisions. | T036 |
| TS-013-07 | Regenerate only selected visual shot content. | T037 |
| TS-013-08 | Preserve unaffected valid shot content. | T037 |
| TS-013-09 | Preserve authoritative timing and speech. | T036 |
| TS-013-10 | Do not inherit approval across revisions. | T038 |
| TS-013-11 | Protect the source revision after every operation. | T031 |
| TS-014-01 | Verify all eight storyboard command contracts. | T040 |
| TS-014-02 | Verify required options and input validation. | T040 |
| TS-014-03 | Verify established exit-code mappings. | T040 |
| TS-014-04 | Verify inspect and validate start no inference. | T040 |
| TS-014-05 | Verify edit and approve start no inference. | T040 |
| TS-014-06 | Verify importing the CLI causes no network access. | T039 |
| TS-014-07 | Verify committed output identity on exit code 6. | T040 |
| TS-014-08 | Verify cancellation behavior and evidence. | T040 |
| TS-014-09 | Run the complete existing renderer regression. | T043 |
| TS-014-10 | Verify the accepted renderer pilot remains valid. | T043 |
| TS-015-01 | Run the complete pipeline with a fake provider. | T042 |
| TS-015-02 | Verify the 60-second six-shot pilot. | T042 |
| TS-015-03 | Verify an additional distinct episode brief. | T042 |
| TS-015-04 | Exercise minimum and maximum domain inputs. | T042 |
| TS-015-05 | Test context rejection independently of input validity. | T020 |
| TS-015-06 | Run real outline and scene allocation generation. | T044 |
| TS-015-07 | Run real screenplay and visual enrichment. | T044 |
| TS-015-08 | Verify full disconnected generation. | T045 |
| TS-015-09 | Record native stdout, stderr and actual exit code. | T045 |
| TS-015-10 | Record model digest, wall time and sampled VRAM. | T044 |
| TS-015-11 | Verify resource cleanup and local evidence. | T044 |
| TS-015-12 | Verify warm reuse and selective regeneration. | T044 |
| TS-015-13 | Do not count research benchmarks as acceptance. | T047 |
| TS-016-01 | Review English language quality. | T046 |
| TS-016-02 | Review coherent story progression. | T046 |
| TS-016-03 | Review narrative originality and final revelation. | T046 |
| TS-016-04 | Review character and location consistency. | T046 |
| TS-016-05 | Review photorealistic cinematic still-image prompts. | T046 |
| TS-016-06 | Review camera motion and composition compatibility. | T046 |
| TS-016-07 | Review dialogue and visual separation. | T046 |
| TS-016-08 | Review estimated timing and dramatic pacing. | T046 |
| TS-016-09 | Review the absence of critical continuity defects. | T046 |
| TS-016-10 | Record explicit human acceptance or rejection. | T046 |


## 3. Additional Resolution Obligations

The following targeted verification obligations
supplement the original 172 scenarios:

| ID | Resolution | Primary task | Verification |
|---|---|---|---|
| DV-001 | DR-001 | T036 | Valid manual timing edit preserves exact total and creates a new unapproved revision. |
| DV-002 | DR-001 | T036 | Invalid duration or speech capacity rejects the edit without replacing source content. |
| DV-003 | DR-002 | T020 | Actual pilot prompts and dynamic schemas pass early controlled context calibration. |
| DV-004 | DR-003 | T031 | Immutable source manifest resolves all five verified source documents. |
| DV-005 | DR-003 | T038 | Missing or corrupted source prevents creative approval. |
| DV-006 | DR-004 | T031 | Recovery reuses verified artifacts from their original execution identities. |
| DV-007 | DR-005 | T031 | Interruption after revision publication does not create a duplicate revision. |
| DV-008 | DR-006 | T034 | Global duplicate prompts trigger bounded current-group retry. |
| DV-009 | DR-007 | T025 | Missing recovery observations remain null and resources remain blocked. |
| DV-010 | DR-008 | T003 | All 28 minimum schema resources pass local meta-schema validation. |
| DV-011 | DR-009 | T043 | Renderer compatibility and cooperative ownership limits are verified and documented. |
| DV-012 | DR-009 | T001 | Existing renderer and resource boundaries are inspected before integration. |

## 4. Evidence Policy

The original 172 scenarios remain preserved.

The 12 additional resolution obligations are tracked
separately.

A concrete test inventory must link each applicable
obligation to actual pytest node IDs, controlled
subprocess tests or documented manual acceptance.

Do not claim that scenario counts equal pytest
test case counts.

All verification remains pending.

## 5. Governance

Primary ownership assignments: Proposed.

Semantic requirement coverage: Pending review.

Executed test acceptance: Pending.
