# Implementation Tasks: Local Video Renderer

**Feature:** 001-local-renderer
**Status:** Draft

## Execution Rules

- Complete tasks in dependency order.
- Implement one task at a time.
- Write tests before production code where practical.
- Execute relevant tests after implementation.
- Do not mark tasks complete without verification.
- Do not modify unrelated files.
- Do not introduce unapproved dependencies.
- Preserve local-only execution.

## Phase A - Domain Foundation

- [x] T001: Configure pytest, Ruff and mypy in pyproject.toml. Initialize required Python subpackages.
- [x] T002: Implement CameraMotion and RenderStatus enums with unit tests.
- [x] T003: Implement domain errors and the OutputProfile model with unit tests.
- [x] T004: Implement Shot model, positive integer frame validation and derived duration properties with unit tests.
- [x] T005: Implement Storyboard model, schema version validation and duplicate shot detection with unit tests.

## Phase B - Input Validation

- [ ] T006: Implement application provider contracts.
- [ ] T007: Implement secure Windows-compatible path resolution with unit tests.
- [ ] T008: Implement local PNG and JPEG validation with tests.
- [ ] T009: Implement local WAV validation and duration checking with tests.
- [ ] T010: Implement complete storyboard validation before rendering.

## Phase C - Media Infrastructure

- [ ] T011: Implement FFmpeg and FFprobe executable discovery.
- [ ] T012: Implement safe subprocess execution, timeout and cancellation handling.
- [ ] T013: Implement FFprobe JSON media metadata inspection.
- [ ] T014: Implement FFmpeg decoding verification.

## Phase D - Shot Rendering

- [ ] T015: Implement static image rendering with exact frame counts.
- [ ] T016: Implement zoom-in and zoom-out camera movements.
- [ ] T017: Implement pan-left and pan-right camera movements.
- [ ] T018: Implement silence generation, audio normalization and audio padding.
- [ ] T019: Implement complete shot rendering with normalized video and intermediate audio.

## Phase E - Video Composition

- [ ] T020: Implement ordered video composition.
- [ ] T021: Implement frame-accurate audio composition and final AAC encoding.
- [ ] T022: Implement final media validation and protected atomic output publication.

## Phase F - Cache and Recovery

- [ ] T023: Implement RenderJob and RenderArtifact models.
- [ ] T024: Implement deterministic SHA-256 cache keys.
- [ ] T025: Implement cached artifact storage and validation.
- [ ] T026: Implement atomic JSON job manifests and recovery state.
- [ ] T027: Implement render orchestration, progress reporting, failure handling and cache reuse.

## Phase G - CLI Integration

- [ ] T028: Implement application configuration and dependency construction.
- [ ] T029: Implement validate, render and inspect CLI commands.
- [ ] T030: Implement CLI error handling, output protection and entry point.

## Phase H - End-to-End Verification

- [ ] T031: Generate deterministic local image and audio test fixtures.
- [ ] T032: Render and validate the 60-second pilot storyboard.
- [ ] T033: Verify cache reuse, cache corruption recovery and interrupted job recovery.
- [ ] T034: Verify invalid input rejection, output protection and offline execution.
- [ ] T035: Execute complete quality checks, document benchmark results and complete feature acceptance.

## Requirement Traceability

| Tasks | Requirements |
|---|---|
| T001-T005 | FR-001, FR-002, FR-003 |
| T006-T010 | FR-004, FR-005, FR-006, FR-018, FR-024 |
| T011-T014 | FR-018, FR-021, FR-022 |
| T015-T019 | FR-007, FR-008, FR-009, FR-010, FR-011, FR-012, FR-023 |
| T020-T022 | FR-013, FR-020, FR-021, FR-025 |
| T023-T027 | FR-014, FR-015, FR-016, FR-017, FR-019 |
| T028-T030 | FR-017, FR-018, FR-020, FR-022 |
| T031-T035 | SC-001 through SC-012 |

## Task Completion Evidence

For every completed task record:

- Task ID
- Changed files
- Tests added
- Commands executed
- Actual test results
- Remaining limitations

Do not fabricate verification evidence.

## Implementation Evidence

### T001 â€” Python Project Configuration

**Status:** Completed

**Changed files:**

- pyproject.toml
- src/ai_film_studio/domain/__init__.py
- src/ai_film_studio/application/__init__.py
- src/ai_film_studio/infrastructure/__init__.py
- src/ai_film_studio/interfaces/__init__.py
- tests/unit/test_imports.py

**Verification results:**

- Pytest: 5 passed.
- Ruff lint: All checks passed.
- Ruff format: All checked files formatted.
- Mypy: No issues found in 5 source files.
- Coverage: 50%.
- uv offline test execution: Successful.

**Known limitations:**

- Only package imports are currently tested.
- Production rendering logic has not yet been implemented.
- Complete offline production verification remains pending.


### T002 â€” Domain Enums

**Status:** Completed

**Changed files:**

- src/ai_film_studio/domain/enums.py
- tests/unit/test_enums.py

**Implemented functionality:**

- CameraMotion enumeration with five supported values.
- RenderStatus enumeration with eight supported values.
- String conversion and invalid value rejection.

**Verification results:**

- T002 unit tests: 21 passed.
- Full test suite: 26 passed.
- Ruff lint: All checks passed.
- Ruff format: All checked files formatted.
- Mypy: No issues found in 6 source files.
- Domain enums coverage: 100%.
- Total project coverage: 94%.
- Offline test execution: Successful.

**Known limitations:**

- Camera movement rendering is not implemented.
- Render lifecycle transitions are not implemented.
- Enumeration values define supported states only.

### T003 â€” Domain Errors and OutputProfile

**Status:** Completed

**Changed files:**

- src/ai_film_studio/domain/errors.py
- src/ai_film_studio/domain/models.py
- tests/unit/test_errors.py
- tests/unit/test_output_profile.py

**Implemented functionality:**

- Base application exception.
- Eight domain-specific exception classes.
- Immutable Pydantic OutputProfile.
- Fixed video and audio output parameters.
- Configurable CRF and encoder preset.
- Strict input validation.
- JSON serialization and deserialization.

**Verification results:**

- Domain error tests: 26 passed.
- OutputProfile tests: 40 passed.
- Full test suite: 92 passed.
- Ruff lint: All checks passed.
- Ruff format: All checked files formatted.
- Mypy: No issues found in 8 source files.
- errors.py coverage: 100%.
- models.py coverage: 100%.
- Total project coverage: 98%.
- Offline test execution: Successful.

**Known limitations:**

- OutputProfile describes final MP4 output only.
- Intermediate rendering profile is not implemented.
- Actual FFmpeg rendering integration remains pending.

### T004 — Shot Model

**Status:** Completed

**Changed files:**

- src/ai_film_studio/domain/models.py
- tests/unit/test_shot.py

**Implemented functionality:**

- Immutable Pydantic Shot model.
- Strict positive integer frame validation.
- Required identifier and image path validation.
- Optional audio path validation.
- CameraMotion enumeration conversion.
- Derived frame_count, duration_seconds and has_audio properties.
- JSON serialization without derived properties.
- Unknown field rejection.
- Original path preservation.

**Verification results:**

- Shot unit tests: 55 passed.
- Full test suite: 147 passed.
- Ruff lint: All checks passed.
- Ruff format: All checked files formatted.
- Mypy: No issues found in 8 source files.
- models.py coverage: 100%.
- Total project coverage: 99%.
- Offline test execution: Successful.

**Known limitations:**

- File existence and media integrity are not validated.
- Filesystem security checks remain pending.
- Actual camera movement rendering is not implemented.
- Storyboard-level validation remains pending.

### T005 — Storyboard Model

**Status:** Completed

**Changed files:**

- src/ai_film_studio/domain/models.py
- tests/unit/test_storyboard.py
- tests/integration/test_pilot_storyboard.py

**Implemented functionality:**

- Immutable Pydantic Storyboard model.
- Required schema version validation.
- Required storyboard identifier and title validation.
- Non-empty shot collection validation.
- Immutable tuple-based shot collection.
- Nested Shot validation.
- Duplicate shot identifier rejection.
- Original shot order preservation.
- Derived shot count, total frames and total duration properties.
- JSON serialization and deserialization.

**Verification results:**

- Storyboard unit tests: 54 passed.
- Pilot integration test: 1 passed.
- Full test suite: 202 passed.
- Ruff lint: All checks passed.
- Ruff format: All checked files formatted.
- Mypy: No issues found in 8 source files.
- models.py coverage: 100%.
- Total project coverage: 99%.
- Offline test execution: Successful.

**Pilot storyboard verification:**

- Storyboard ID: pilot-001
- Title: The Last Signal
- Schema version: 1.0
- Shot count: 6
- Total frames: 1440
- Total duration: 60 seconds
- Validation result: PASS

**Known limitations:**

- Asset existence and filesystem security validation remain pending.
- Image and audio integrity validation remain pending.
- FFmpeg rendering integration is not implemented.
- Complete offline production verification remains pending.

## Phase A Completion Summary

**Phase:** Domain Foundation

**Status:** Completed

All five implementation tasks have passed their verification checks.

- T001: Completed
- T002: Completed
- T003: Completed
- T004: Completed
- T005: Completed

Total automated tests: 202 passed.

Total code coverage: 99%.

The domain foundation is ready for Phase B — Input Validation.