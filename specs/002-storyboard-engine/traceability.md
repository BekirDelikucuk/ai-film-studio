# Requirements Traceability Matrix

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed mapping; semantic review pending
**Specification:** Approved v1.0.0

## 1. Traceability Policy

Requirement descriptions below are extracted from
the approved specification.

The detailed behavioral contracts remain authoritative
for the complete CL requirements.

Mappings identify intended verification groups.

All requirements remain pending implementation
and execution evidence.

Mapping completeness must not be interpreted
as requirement acceptance.

## 2. Functional Requirements

| ID | Approved requirement | Planned test groups | Status |
|---|---|---|---|
| FR-001 | Accept a versioned episode brief. | TS-001, TS-002 | Pending |
| FR-002 | Validate episode briefs before inference. | TS-001, TS-005 | Pending |
| FR-003 | Support a local language model provider interface. | TS-005, TS-015 | Pending |
| FR-004 | Integrate the existing local Ollama service. | TS-005, TS-012, TS-015 | Pending |
| FR-005 | Generate structured English screenplay drafts. | TS-002, TS-006, TS-015, TS-016 | Pending |
| FR-006 | Generate ordered scene plans. | TS-002, TS-003, TS-015 | Pending |
| FR-007 | Generate ordered cinematic shot plans. | TS-002, TS-003, TS-015 | Pending |
| FR-008 | Generate English visual prompts. | TS-002, TS-006, TS-015, TS-016 | Pending |
| FR-009 | Support optional narration and dialogue text. | TS-002, TS-004, TS-015 | Pending |
| FR-010 | Use positive integer frame counts at 24 FPS. | TS-001, TS-003 | Pending |
| FR-011 | Require exact requested storyboard frame totals. | TS-003, TS-015 | Pending |
| FR-012 | Require unique scene and shot identifiers. | TS-002, TS-003 | Pending |
| FR-013 | Validate scene and shot relationships. | TS-002, TS-003, TS-004 | Pending |
| FR-014 | Reuse the existing CameraMotion vocabulary. | TS-002, TS-014 | Pending |
| FR-015 | Validate structured model responses locally. | TS-001, TS-002, TS-005 | Pending |
| FR-016 | Reject malformed and unsupported model output. | TS-001, TS-002, TS-005, TS-007 | Pending |
| FR-017 | Support bounded generation retry policies. | TS-007 | Pending |
| FR-018 | Apply explicit provider timeouts. | TS-005, TS-007 | Pending |
| FR-019 | Execute generation stages sequentially. | TS-007, TS-012, TS-015 | Pending |
| FR-020 | Record model identity and generation provenance. | TS-005, TS-008, TS-015 | Pending |
| FR-021 | Persist validated local generation documents. | TS-009, TS-011 | Pending |
| FR-022 | Preserve completed valid generation stages. | TS-009, TS-011 | Pending |
| FR-023 | Invalidate incompatible cached generation results. | TS-008, TS-010 | Pending |
| FR-024 | Support human inspection and editing. | TS-013, TS-014 | Pending |
| FR-025 | Require explicit content approval. | TS-013, TS-016 | Pending |
| FR-026 | Invalidate approval when approved content changes. | TS-008, TS-013 | Pending |
| FR-027 | Protect existing approved documents from unauthorized replacement. | TS-009, TS-013 | Pending |
| FR-028 | Report actionable generation and validation errors. | TS-005, TS-007, TS-009, TS-014 | Pending |
| FR-029 | Support offline generation after local installation. | TS-005, TS-015 | Pending |
| FR-030 | Preserve the accepted Feature 001 rendering contract. | TS-002, TS-014 | Pending |


## 3. Success Criteria

| ID | Approved criterion | Planned test groups | Status |
|---|---|---|---|
| SC-001 | A valid local episode brief produces a structured English screenplay draft. | TS-015, TS-016 | Pending |
| SC-002 | A screenplay produces a valid creative storyboard. | TS-002, TS-015 | Pending |
| SC-003 | The pilot storyboard contains exactly 1440 frames. | TS-003, TS-015 | Pending |
| SC-004 | The initial pilot contains six 240-frame shots. | TS-003, TS-015 | Pending |
| SC-005 | Every pilot shot has a nonempty visual prompt. | TS-002, TS-015, TS-016 | Pending |
| SC-006 | Camera motions match the existing renderer vocabulary. | TS-002, TS-014 | Pending |
| SC-007 | Invalid structured output is rejected. | TS-001, TS-002, TS-005, TS-007 | Pending |
| SC-008 | Generation retries remain within configured bounds. | TS-007 | Pending |
| SC-009 | Completed valid stages can be recovered and reused. | TS-010, TS-011 | Pending |
| SC-010 | Generation provenance is recorded. | TS-008, TS-015 | Pending |
| SC-011 | Generated content requires explicit human approval. | TS-013, TS-016 | Pending |
| SC-012 | Existing approved documents are protected. | TS-009, TS-013 | Pending |
| SC-013 | Real disconnected local generation succeeds. | TS-015 | Pending |
| SC-014 | The feature operates on the target Windows hardware. | TS-012, TS-015 | Pending |
| SC-015 | Ordinary automated tests require no real AI inference. | TS-005, TS-014, TS-015 | Pending |
| SC-016 | Existing Feature 001 regression tests remain successful. | TS-014 | Pending |
| SC-017 | A human reviewer accepts the pilot's story and shot-plan quality. | TS-016 | Pending |


## 4. Behavioral Contracts

| ID | Approved contract summary | Planned test groups | Status |
|---|---|---|---|
| CL-001 | Episode brief fields and accepted limits. | TS-001, TS-002 | Pending |
| CL-002 | Versioned creative document structures. | TS-002, TS-004, TS-013 | Pending |
| CL-003 | Deterministic shot timing and frame allocation. | TS-003, TS-004 | Pending |
| CL-004 | Model selection and separate license authorization. | TS-005, TS-008, TS-015 | Pending |
| CL-005 | Structured output and strict runtime validation. | TS-001, TS-002, TS-005 | Pending |
| CL-006 | Sequential generation and bounded context budgeting. | TS-003, TS-006, TS-012, TS-015 | Pending |
| CL-007 | Bounded retry, timeout and cancellation semantics. | TS-007, TS-012 | Pending |
| CL-008 | Generation provenance and content-based identity. | TS-008, TS-010 | Pending |
| CL-009 | Human editing and hash-bound explicit approval. | TS-013, TS-016 | Pending |
| CL-010 | Atomic local persistence and compatible stage recovery. | TS-009, TS-010, TS-011 | Pending |
| CL-011 | Sequential GPU ownership and verified model unloading. | TS-012, TS-015 | Pending |
| CL-012 | Separate storyboard CLI and protected publication. | TS-009, TS-014 | Pending |
| CL-013 | Human creative quality review and selective regeneration. | TS-004, TS-013, TS-016 | Pending |


## 5. Coverage Summary

| Requirement category | Defined | Mapped | Accepted |
|---|---:|---:|---:|
| Functional requirements | 30 | 30 | 0 |
| Success criteria | 17 | 17 | 0 |
| Behavioral contracts | 13 | 13 | 0 |
| Total | 60 | 60 | 0 |

## 6. Implementation Traceability

The implementation task breakdown must associate
each requirement with concrete implementation tasks
and test obligations.

Final acceptance must identify executed test IDs,
test evidence and any applicable human review.

Do not mark a requirement accepted merely because
a test group has been assigned.

## 7. Approval

Traceability mapping approval: Pending.

Semantic coverage review: Pending.

Executed requirement acceptance: Pending.
