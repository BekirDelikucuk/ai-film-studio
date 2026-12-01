# Implementation Tasks: Local Video Renderer

**Feature:** 001-local-renderer
**Status:** Completed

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

- [x] T006: Implement PathResolver, ImageValidator and AudioValidator protocols with fake-provider contract tests.
- [x] T007: Implement LocalPathResolver with Windows-compatible path validation, authorized root containment, reparse point rejection and filesystem unit tests.
- [x] T008: Implement PillowImageValidator with PNG/JPEG format checks, pixel limits, integrity verification, full decoding and unit tests.
- [x] T009: Implement WaveAudioValidator with PCM format validation, bounded audio reading, exact frame-based duration checking and unit tests.
- [x] T010: Implement StoryboardValidator with dependency injection, immutable validated results, ordered asset validation, contextual error handling and unit/integration tests.

## Phase C - Media Infrastructure

- [x] T011: Implement FFmpeg and FFprobe executable discovery with explicit path overrides, controlled PATH lookup, immutable results and unit tests.
- [x] T012: Implement ProcessRunner with safe argument execution, output capture, configurable timeouts, cancellation, child process cleanup and unit/integration tests.
- [x] T013: Implement immutable media metadata models, MediaProbe protocol, FFprobe JSON inspection, optional frame counting and unit/integration tests.
- [x] T014: Implement full FFmpeg media decode validation with strict error handling, local protocol restrictions, timeout and cancellation propagation, and unit/integration tests.

## Phase D - Shot Rendering

- [x] T015: Implement static image rendering with exact frame counts.
- [x] T016: Implement zoom-in and zoom-out camera movements.
- [x] T017: Implement pan-left and pan-right camera movements.
- [x] T018: Implement silence generation, audio normalization and audio padding.
- [x] T019: Implement complete shot rendering with normalized video and intermediate audio.

## Phase E - Video Composition

- [x] T020: Implement ordered video composition.
- [x] T021: Implement frame-accurate audio composition and final AAC encoding.
- [x] T022: Implement final media validation and protected atomic output publication.

## Phase F - Cache and Recovery

- [x] T023: Implement RenderJob and RenderArtifact models.
- [x] T024: Implement deterministic SHA-256 cache keys.
- [x] T025: Implement cached artifact storage and validation.
- [x] T026: Implement atomic JSON job manifests and recovery state.
- [x] T027: Implement render orchestration, progress reporting, failure handling and cache reuse.

## Phase G - CLI Integration

- [x] T028: Implement application configuration and dependency construction.
- [x] T029: Implement validate, render and inspect CLI commands.
- [x] T030: Implement CLI error handling, output protection and entry point.

## Phase H - End-to-End Verification

- [x] T031: Generate deterministic local image and audio test fixtures.
- [x] T032: Render and validate the 60-second pilot storyboard.
- [x] T033: Verify cache reuse, cache corruption recovery and interrupted job recovery.
- [x] T034: Verify invalid input rejection, output protection and offline execution.
- [x] T035: Execute complete quality checks, document benchmark results and complete feature acceptance.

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

### T001 - Python Project Configuration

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


### T002 - Domain Enums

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

### T003 - Domain Errors and OutputProfile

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

### T006 — Application Provider Contracts

**Status:** Completed

**Changed files:**

- src/ai_film_studio/application/ports.py
- src/ai_film_studio/py.typed
- tests/unit/test_ports.py
- specs/001-local-renderer/plan.md
- specs/001-local-renderer/tasks.md

**Implemented functionality:**

- PathResolver protocol.
- ImageValidator protocol.
- AudioValidator protocol.
- Explicit provider method signatures and error contracts.
- Keyword-only audio duration_frames parameter.
- Infrastructure-independent application contracts.
- Fake-provider contract tests.
- PEP 561 typed package marker.

**Verification results:**

- Provider unit tests: 13 passed.
- Full test suite: 215 passed.
- Ruff lint: All checks passed.
- Ruff format: 31 files already formatted.
- Mypy provider tests: No issues found.
- Mypy source and provider tests: No issues found in 10 source files.
- Last measured project coverage: 99%.
- Last measured ports.py coverage: 100%.

**Resolved issues:**

- Added py.typed to resolve import-untyped errors.
- Corrected tests to avoid using return values from None-returning methods.

**Known limitations:**

- Provider contracts do not implement actual filesystem or media operations.
- Secure path resolution remains pending.
- Image and audio validation remain pending.
- Rendering and media verification providers will be introduced incrementally.

### T007 — Secure Path Resolution

**Status:** Completed

**Changed files:**

- src/ai_film_studio/infrastructure/filesystem.py
- tests/unit/test_filesystem.py
- specs/001-local-renderer/plan.md
- specs/001-local-renderer/tasks.md

**Implemented functionality:**

- Windows-compatible lexical path validation.
- Reserved filename and invalid character rejection.
- Absolute path and parent traversal rejection.
- Project, asset and output root validation.
- Authorized root containment.
- Overlapping asset and output root rejection.
- Symbolic link and detectable reparse point rejection.
- Existing asset readability validation.
- Non-destructive output path resolution.
- PathResolver protocol compatibility.

**Verification results:**

- Filesystem tests: 167 passed.
- Targeted security tests: 14 passed.
- Full regression suite: 382 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Mypy: No issues found in 12 source files.
- Filesystem coverage: 96%.
- Total project coverage: 98%.
- Real Windows symbolic link tests: Passed.
- Real Windows directory junction tests: Passed.

**Known limitations:**

- Hard links and mapped network drives are not detected.
- Complete reparse point detection is not guaranteed.
- TOCTOU protection is outside the initial threat model.
- Final output publication and overwrite authorization remain pending.

**Next task:** T008 — Image Validation.

### T008 — Local Image Validation

**Status:** Completed

**Changed files:**

- src/ai_film_studio/infrastructure/image_validator.py
- tests/unit/test_image_validator.py
- specs/001-local-renderer/plan.md
- specs/001-local-renderer/tasks.md

**Implemented functionality:**

- PillowImageValidator implementation.
- ImageValidator protocol compatibility.
- PNG and JPEG format validation.
- Case-insensitive filename extension checks.
- Image format and extension consistency.
- Maximum pixel count of 16,777,216.
- Animated image rejection.
- Image integrity verification and full pixel decoding.
- Decompression bomb protection.
- Source file preservation.
- Image resource cleanup.

**Verification results:**

- Pillow version: 13.0.0.
- Image validation tests: 39 passed.
- Full regression suite: 421 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Ruff lint: All checks passed.
- Ruff format: 35 files already formatted.
- Mypy: No issues found in 14 source files.
- Image validator coverage: 95%.
- Total project coverage: 97%.

**Known limitations:**

- Image validation does not guarantee FFmpeg decoder compatibility.
- Image resizing and color conversion remain pending.
- Alpha compositing belongs to the rendering stage.
- Complete detection of every possible image corruption is not guaranteed.

**Next task:** T009 — Local WAV Audio Validation.

### T009 — Local WAV Audio Validation

**Status:** Completed

**Changed files:**

- src/ai_film_studio/infrastructure/audio_validator.py
- tests/unit/test_audio_validator.py
- specs/001-local-renderer/plan.md
- specs/001-local-renderer/tasks.md

**Implemented functionality:**

- WaveAudioValidator implementation.
- AudioValidator protocol compatibility.
- Standard integer PCM WAV validation.
- Mono and stereo channel support.
- Supported sample widths of 1, 2, 3 and 4 bytes.
- Sample rates from 8000 to 192000 Hz.
- Exact integer-based audio duration comparison.
- Bounded PCM payload reading.
- Truncated audio rejection.
- Source file preservation and resource cleanup.

**Verification results:**

- Audio validation tests: 49 passed.
- Full regression suite: 470 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Ruff lint: All checks passed.
- Ruff format: 37 files already formatted.
- Mypy: No issues found in 16 source files.
- Audio validator coverage: 92%.
- Total project coverage: 96%.

**Known limitations:**

- WAVE_FORMAT_EXTENSIBLE is unsupported in the Python 3.11 implementation.
- Floating-point and compressed WAV formats are unsupported.
- The wave module does not guarantee complete RIFF structural validation.
- FFmpeg compatibility remains to be verified.
- Audio normalization, resampling and padding remain pending.

**Next task:** T010 — Storyboard Validation.

### T010 — Storyboard Validation Service

**Status:** Completed

**Changed files:**

- src/ai_film_studio/application/validator.py
- tests/unit/test_validator.py
- tests/integration/test_storyboard_validation.py
- specs/001-local-renderer/plan.md
- specs/001-local-renderer/tasks.md

**Implemented functionality:**

- StoryboardValidator application service.
- Constructor-based dependency injection.
- Immutable ValidatedShot dataclass.
- Immutable ValidatedStoryboard dataclass.
- Ordered asset validation.
- Optional audio handling.
- Exact duration_frames propagation.
- Contextual validation errors.
- Original exception chaining.
- Fail-fast validation behavior.
- Original storyboard preservation.
- Integration with real local filesystem, image and audio providers.

**Verification results:**

- Unit tests: 16 passed.
- Integration tests: 7 passed.
- Full regression suite: 493 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Ruff lint: All checks passed.
- Ruff format: 40 files already formatted.
- Mypy: No issues found in 19 source files.
- Storyboard validator coverage: 100%.
- Total project coverage: 97%.

**Known limitations:**

- Validation represents the asset state at validation time.
- Concurrent filesystem modification is outside the initial threat model.
- Validation stops at the first failure.
- JSON loading and CLI integration remain pending.
- FFmpeg decoder compatibility remains to be verified.

**Next task:** T011 — FFmpeg and FFprobe Executable Discovery.

## Phase B Completion Evidence

**Phase:** Input Validation

**Status:** Completed

### Completed Tasks

- T006: Application Provider Contracts.
- T007: Secure Path Resolution.
- T008: Local Image Validation.
- T009: Local WAV Audio Validation.
- T010: Storyboard Validation Service.

### Quality Gates

| Quality Gate | Result |
|---|---|
| Full regression tests | 493 passed |
| Failed tests | 0 |
| Skipped tests | 0 |
| Ruff lint | Passed |
| Ruff formatting | Passed |
| Mypy | Passed |
| Total coverage | 97% |
| Application ports coverage | 100% |
| Storyboard validator coverage | 100% |
| Filesystem coverage | 96% |
| Image validator coverage | 95% |
| Audio validator coverage | 92% |

### Architectural Verification

- Domain models remain independent of infrastructure.
- Application services depend on provider protocols.
- Concrete providers are injected through constructors.
- Validation uses local filesystem resources.
- Validation tests run with uv offline mode.
- No paid APIs or additional external services are required.
- No GPU inference is required.
- No rendering is performed during validation.

### Remaining Limitations

- Complete filesystem security against hostile concurrent modifications is not guaranteed.
- Hard links, mapped network drives and some reparse point types are not detected.
- Python 3.11 WAV support excludes WAVE_FORMAT_EXTENSIBLE.
- Image and audio validation do not guarantee FFmpeg compatibility.
- Full runtime network isolation has not yet been independently verified.

### Next Phase

Phase C — Media Infrastructure.

### T011 — FFmpeg and FFprobe Executable Discovery

**Status:** Completed

**Changed files:**

- src/ai_film_studio/infrastructure/ffmpeg.py
- tests/unit/test_ffmpeg.py
- specs/001-local-renderer/plan.md
- specs/001-local-renderer/tasks.md

**Implemented functionality:**

- Immutable FFmpegExecutables dataclass.
- FFmpegDiscovery implementation.
- Explicit executable path overrides.
- Controlled absolute PATH directory lookup.
- Windows executable extension validation.
- Network and device path rejection.
- DependencyError handling.
- Unicode and space-containing path support.

**Verification results:**

- Discovery unit tests: 25 passed.
- Full regression suite: 518 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Ruff lint: Passed.
- Ruff format: 42 files.
- Mypy: No issues found in 21 source files.
- Discovery module coverage: 94%.
- Total project coverage: 96%.
- Real FFmpeg and FFprobe discovery: Passed.
- Installed FFmpeg version: 9.1-full_build.
- Required encoders available: 3 of 3.
- Required filters available: 9 of 9.

**Known limitations:**

- Executable authenticity is not verified.
- Discovery does not guarantee successful execution.
- Mapped network drives are not detected.
- Actual encoder and filter behavior requires further verification.

**Next task:** T012 — Safe Process Execution.

### T012 — Safe Local Process Execution

**Status:** Completed

**Changed files:**

- src/ai_film_studio/domain/errors.py
- src/ai_film_studio/infrastructure/process_runner.py
- tests/unit/test_process_runner.py
- tests/integration/test_media_processes.py
- specs/001-local-renderer/plan.md
- specs/001-local-renderer/tasks.md

**Implemented functionality:**

- Immutable ProcessResult dataclass.
- ProcessRunner implementation.
- Process execution without shell.
- Absolute executable path validation.
- Windows network and device path rejection.
- Configurable execution timeout.
- Cooperative cancellation using threading.Event.
- KeyboardInterrupt handling.
- Standard input isolation.
- Standard output and error capture.
- UTF-8 output decoding.
- Non-zero exit code handling.
- Bounded direct child process cleanup.
- Process execution exception hierarchy.
- Real FFmpeg and FFprobe execution.

**Verification results:**

- ProcessRunner unit tests: 38 passed.
- Media process integration tests: 4 passed.
- Full regression suite: 560 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Ruff lint: Passed.
- Ruff format: 45 files.
- Mypy: No issues found in 24 source files.
- ProcessRunner coverage: 100%.
- Total project coverage: 97%.
- Direct child termination after timeout: Passed.
- Direct child termination after cancellation: Passed.
- Successful cleanup resource closure: Passed.
- FFmpeg and FFprobe version execution: Passed.

**Known limitations:**

- Complete descendant process-tree termination is not implemented.
- Strict output memory limits are not implemented.
- Cleanup failures may prevent complete resource reclamation.
- Operating-system network isolation is not implemented.
- Production executable identity and version verification remain pending.
- FFmpeg adapters must enforce local media input restrictions.

**Next task:** T013 — FFprobe Metadata Inspection.

### T013 — FFprobe Metadata Inspection

**Status:** Completed

**Changed files:**

- src/ai_film_studio/domain/media.py
- src/ai_film_studio/application/ports.py
- src/ai_film_studio/infrastructure/ffprobe.py
- tests/unit/test_media.py
- tests/unit/test_ffprobe.py
- tests/integration/test_ffprobe_integration.py
- specs/001-local-renderer/plan.md
- specs/001-local-renderer/tasks.md

**Implemented functionality:**

- Immutable StreamMetadata and MediaMetadata models.
- MediaProbe application protocol.
- FFprobeAdapter implementation.
- Structured JSON metadata parsing.
- Exact rational frame rates and time bases.
- Decimal duration representation.
- Optional frame counting.
- Separate reported and counted frame counts.
- MP4, MKV and WAV inspection.
- Local file protocol and demuxer restrictions.
- Duplicate JSON key rejection.
- Non-standard numeric constant rejection.
- Invalid metadata and media path rejection.
- Timeout and cancellation propagation.

**Verification results:**

- Media model tests: 4 passed.
- FFprobe unit tests: 61 passed.
- FFprobe integration tests: 4 passed.
- Full regression suite: 629 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Ruff lint: Passed.
- Ruff format: 50 files.
- Mypy: No issues found in 29 source files.
- Media domain coverage: 100%.
- FFprobe adapter coverage: 97%.
- Total project coverage: 97%.

**Real 1080p smoke test:**

- Resolution: 1920x1080.
- Frame rate: 24 FPS.
- Duration: 5.000000 seconds.
- Reported video frames: 120.
- Counted video frames: 120.
- Audio codec: AAC.
- Sample rate: 48000 Hz.
- Audio channels: 2.

**Known limitations:**

- Metadata inspection does not guarantee full media decodability.
- Frame counting increases inspection cost.
- Operating-system network isolation is not implemented.
- Media path authorization remains the caller's responsibility.
- Output profile enforcement remains pending.

**Next task:** T014 — Full Media Decode Validation.

### T014 — Full Media Decode Validation

**Status:** Completed

**Changed files:**

- src/ai_film_studio/application/ports.py
- src/ai_film_studio/infrastructure/decode_validator.py
- tests/unit/test_decode_validator.py
- tests/integration/test_decode_validator_integration.py
- specs/001-local-renderer/plan.md
- specs/001-local-renderer/tasks.md

**Implemented functionality:**

- MediaDecodeValidator application protocol.
- FFmpegDecodeValidator implementation.
- CPU-based video and audio decoding.
- Strict FFmpeg error detection.
- Empty output and empty output stream rejection.
- Local protocol and demuxer restrictions.
- Null muxer output.
- Configurable execution timeout.
- Cancellation propagation.
- Invalid media path rejection.
- Source media preservation.
- Malformed media and damaged payload rejection.

**Verification results:**

- DecodeValidator unit tests: 28 passed.
- DecodeValidator integration tests: 10 passed.
- Full regression suite: 667 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Ruff lint: Passed.
- Ruff format: 53 files.
- Mypy: No issues found in 32 source files.
- DecodeValidator coverage: 96%.
- Total project coverage: 97%.
- Real MP4 decoding: Passed.
- Real MKV decoding: Passed.
- Real WAV decoding: Passed.
- Truncated WAV rejection: Passed.
- Empty WAV rejection: Passed.
- Source media preservation: Passed.
- Metadata-success and decode-failure scenario: Passed.

**1080p smoke test:**

- Resolution: 1920x1080.
- Frame rate: 24 FPS.
- Duration: 5 seconds.
- Observed decode execution time: approximately 0.172 seconds.
- Exit code: 0.
- Standard error: Empty.

**Known limitations:**

- Successful decoding does not establish exact output profile compliance.
- Successful decoding does not guarantee detection of every possible media corruption.
- Visual correctness is not verified.
- Exact audio sample count validation remains pending.
- Operating-system network isolation is not implemented.
- Authorized filesystem containment remains the caller's responsibility.

**Next task:** T015 — Static Shot Rendering.

### T015 - Static Shot Rendering Completion Evidence

**Status:** Completed

**Implemented components:**

- VideoRenderer application protocol.
- FFmpegShotRenderer infrastructure adapter.
- Safe source image staging.
- Explicit PNG and JPEG demuxer selection.
- Aspect-ratio-preserving Lanczos scaling.
- Center cropping and square-pixel output.
- Limited-range color normalization.
- Exact frame-based rendering.
- CPU-based libx264 encoding.
- Video-only MKV intermediates.
- Metadata and full decode verification.
- Atomic no-replace publication.
- Timeout and cancellation propagation.
- Temporary workspace cleanup.

**Verification results:**

- Unit tests: 26 passed.
- Integration tests: 6 passed.
- Full regression: 699 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Ruff lint: Passed.
- Ruff format: 56 files.
- Mypy: 35 files without issues.
- Shot renderer coverage: 80%.
- Total project coverage: 95%.
- Literal filename protection: Passed.
- Output conflict protection: Passed.
- Source preservation: Passed.
- Cancellation before publication: Passed.

**Real rendering benchmark:**

- Resolution: 1920x1080.
- Frame rate: 24 FPS.
- Frame count: 120.
- Duration: 5 seconds.
- Video codec: H.264.
- Pixel format: yuv420p.
- File size: 23585 bytes.
- Render and verification time: 0.965 seconds.
- Source integrity: Passed.

**Known limitations:**

- Static camera motion only.
- Audio rendering deferred to T018 and T019.
- Runtime SAR and color range metadata validation pending.
- Hard-link publication requires a compatible filesystem.
- Additional filesystem error branch coverage remains pending.
- Hostile concurrent filesystem changes are outside MVP scope.
- Benchmark uses a simple synthetic image.
- Disconnected-network acceptance remains pending.

**Next task:** T016 ? Zoom In / Zoom Out Rendering.

### T016: Zoom Rendering Completion Evidence

**Status:** Completed

**Implemented components:**

- Zoom-in and zoom-out camera movements.
- Frame-based smoothstep interpolation.
- Fixed zoom range from 1.00 to 1.15.
- Center-anchored camera movement.
- 4x supersampling using a 7680x4320 working canvas.
- Source pre-cropping before animated scaling.
- Exact frame-based video generation.
- Static fallback for single-frame shots.
- Preservation of existing validation and publication behavior.

**Verification results:**

- Renderer unit tests: 28 passed.
- Renderer integration tests: 18 passed.
- Renderer total: 46 passed.
- Full regression: 713 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Total project coverage: 95%.
- Shot renderer coverage: 81%.
- Ruff lint: Passed.
- Ruff format: 56 files.
- Mypy: 21 files without issues.
- Extreme aspect ratio tests: 4 passed.

**Production benchmark:**

- Landscape zoom-in, 120 frames: 2.706 seconds.
- Landscape zoom-out, 120 frames: 2.769 seconds.
- Portrait zoom-in, 240 frames: 4.998 seconds.
- Portrait zoom-out, 240 frames: 5.045 seconds.
- FFmpeg observed peak working set: 811.45 MiB.
- FFprobe observed peak working set: 42.79 MiB.
- Process samples: 146.
- Benchmark exit code: 0.

**Visual acceptance:**

- Landscape zoom-in: No visible jitter observed.
- Landscape zoom-out: No visible jitter observed.
- Portrait zoom-in: No visible jitter observed.
- Portrait zoom-out: No visible jitter observed.

**Known limitations:**

- Benchmarks use synthetic source images.
- Memory measurements are sampled observations,
  not guaranteed upper bounds.
- Photorealistic source benchmarks remain pending.
- Static rendering resource hardening remains pending.
- Runtime SAR and color range validation remain pending.
- Pan movements are not yet supported.

**Next task:** T017 - Pan Left / Pan Right Rendering.

### T017: Pan Rendering Completion Evidence

**Status:** Completed

**Implemented components:**

- Pan-left and pan-right camera movements.
- Fixed 1.15 zoom factor during animated pan shots.
- Frame-based smoothstep interpolation.
- Horizontal camera movement with fixed vertical center.
- 4x supersampling using a 7680x4320 working canvas.
- Source pre-cropping before animated scaling.
- Static fallback for single-frame shots.
- Exact frame counts and normalized video output.
- Preservation of source integrity and atomic publication.

**Verification results:**

- Renderer unit tests: 30 passed.
- Renderer integration tests: 30 passed.
- Renderer total: 60 passed.
- Full regression: 727 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Total project coverage: 94%.
- Shot renderer coverage: 81%.
- Real pan geometry tests: 8 passed.
- Extreme aspect ratio tests: 8 passed.
- Ruff lint and format: Passed.
- Mypy: 21 files without issues.

**Production benchmark:**

- Landscape pan-left, 120 frames: 2.963 seconds.
- Landscape pan-right, 120 frames: 2.779 seconds.
- Portrait pan-left, 240 frames: 5.076 seconds.
- Portrait pan-right, 240 frames: 6.831 seconds.
- FFmpeg observed peak working set: 800.30 MiB.
- FFprobe observed peak working set: 42.77 MiB.
- Process samples: 171.
- Job state: Completed.
- Benchmark exit code: 0.

**Visual acceptance:**

- Landscape pan-left: No visible jitter observed.
- Landscape pan-right: No visible jitter observed.
- Portrait pan-left: No visible jitter observed.
- Portrait pan-right: No visible jitter observed.
- Camera movement directions: Passed.
- Black border checks: Passed.
- Vertical center stability: Passed.
- Constant zoom factor: Passed.

**Known limitations:**

- Benchmarks use synthetic source images.
- Memory measurements are sampled observations.
- Photorealistic source benchmarks remain pending.
- Static rendering resource hardening remains pending.
- Runtime SAR and color range validation remain pending.
- Additional renderer error-path coverage remains pending.

**Next task:** T018 - Audio Normalization.

### T018: Audio Normalization Completion Evidence

**Status:** Completed

**Implemented components:**

- AudioNormalizer application protocol.
- FFmpegAudioNormalizer infrastructure adapter.
- Exact-duration silence generation.
- PCM WAV input normalization.
- Mono-to-stereo channel conversion.
- 48000 Hz sample rate conversion.
- Signed 16-bit little-endian PCM output.
- Exact 2000 audio samples per video frame per channel.
- Trailing silence padding.
- Rejection of source audio longer than the shot.
- Integer sample-based duration calculations.
- Source staging and integrity preservation.
- Temporary workspace cleanup.
- No-replace atomic publication.
- Timeout and cancellation propagation.
- WAV size limit enforcement.
- Metadata and full decode verification.

**Short audio defect resolution:**

- Seven short audio cases originally became complete silence.
- Pre-pad resampled inputs shorter than 1024 samples.
- Calculate the converted sample budget using integer ceiling division.
- Remove temporary padding before final shot-duration padding.
- All seven original failing cases now pass.
- Exact sample boundary tests passed.

**Verification results:**

- Audio normalizer unit tests: 36 passed.
- Audio normalizer integration tests: 63 passed.
- Audio normalizer total: 99 passed.
- Very short audio tests: 25 passed.
- Resampling threshold tests: 12 passed.
- PCM bit depth conversion tests: 8 passed.
- Truncated WAV rejection: Passed.
- Full regression: 826 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Audio normalizer coverage: 94%.
- Total project coverage: 94%.
- Ruff lint and format: Passed.
- Mypy: 22 files without issues.

**Production smoke benchmark before short-input hardening:**

- Five-second silence: 0.170 seconds.
- Mono 24 kHz normalization: 0.180 seconds.
- Mono 44.1 kHz normalization: 0.181 seconds.
- Exact stereo PCM: 0.191 seconds.
- One-frame silence: 0.119 seconds.
- One-frame audio: 0.118 seconds.
- Fractional-duration audio: 0.133 seconds.
- Smoke test exit code: 0.

**Known limitations:**

- Benchmarks use synthetic PCM test signals.
- Resampling and bit depth conversion are not lossless.
- Arbitrary waveform preservation is not guaranteed.
- Input WAV support is limited to validated classic PCM.
- File staging and initial input validation are not
  immediately interruptible during all operations.
- Loudness normalization and audio mixing are out of scope.
- Audio and video container synchronization is pending T019.

**Next task:** T019 - Complete Shot Rendering.


### T019: Complete Shot Rendering Completion Evidence

Status: Completed.

Implemented components:

- CompleteShotRenderer application protocol.
- FFmpegCompleteShotRenderer production adapter.
- FFmpegCompleteShotVerifier production adapter.
- Sequential audio normalization and video rendering.
- Lossless stream-copy MKV muxing.
- Mandatory integrity verification before publication.
- Atomic no-replace output publication.

Verified intermediate profile:

- Matroska container.
- H.264 video, 1920x1080, 24 FPS.
- YUV420P, square pixels, limited color range.
- PCM signed 16-bit little-endian stereo audio.
- Audio sample rate: 48000 Hz.
- Exactly 2000 audio samples per channel per video frame.

Integrity acceptance:

- Exact video frame counts.
- Exact PCM sample counts.
- H.264 packet SHA-256 preservation.
- H.264 extradata SHA-256 preservation.
- Decoded PCM SHA-256 preservation.
- Video presentation timestamp preservation.
- Video and audio PTS tolerance: 0.5 milliseconds.
- Track end difference tolerance: 1 millisecond.
- Container duration tolerance: 1 millisecond.
- Full media decode verification.

Test evidence:

- Independent complete shot benchmark: 8/8 passed.
- Complete shot renderer unit tests: 25 passed.
- Complete shot verifier packet tests: 35 passed.
- Complete shot verifier workflow tests: 46 passed.
- Real complete shot integration tests: 33 passed.
- Static geometry hardening tests: 16 passed.
- Packet JSON hardening tests: 50 passed.
- Critical error path tests: 15 passed.

Resource acceptance:

- Production benchmark: 5/5 passed.
- Total rendered media duration: 70 seconds.
- Total measured processing time: 36.238 seconds.
- Aggregate realtime factor: 1.932.
- FFmpeg sampled peak working set: 813.91 MiB.
- FFprobe sampled peak working set: 42.95 MiB.
- Python sampled peak working set: 38.79 MiB.

Final Phase D regression:

- 1046 tests passed.
- Zero failed or skipped tests.
- Overall coverage: 97%.
- Shot renderer coverage: 89%.
- Audio normalizer coverage: 96%.
- Complete shot renderer coverage: 100%.
- Complete shot verifier coverage: 99%.

Remaining limitations:

- Photorealistic source performance remains unverified.
- Sampled memory peaks are not hard resource limits.
- Packet JSON is buffered in memory.
- Cancellation is cooperative.
- Hard-link publication requires filesystem support.
- Fully disconnected offline acceptance remains pending.
- Multi-shot composition and cumulative timing remain
  within Phase E scope.

Phase D: Completed.
Feature 001 completed tasks: 19/35.

**Next task:** T020 - Ordered Video Composition.

### T020: Ordered Video Composition Completion Evidence

Status: Completed.

#### Production implementation

- Immutable CompositionClip domain descriptor.
- VideoComposer application provider protocol.
- FFmpegVideoComposer infrastructure adapter.
- FFmpegVideoCompositionVerifier infrastructure adapter.
- Ordered local MKV source staging.
- Safe FFconcat manifest generation.
- Cumulative integer duration calculations.
- Two-stage H.264 stream-copy composition.
- Timestamp preflight validation.
- Exact CFR timestamp correction.
- MP4 limited-range color signalling.
- Ordered decoded frame SHA-256 comparison.
- Strict media and timeline verification.
- Atomic no-replace intermediate publication.
- Cancellation, timeout and failure propagation.
- Temporary workspace cleanup.

#### Research and arithmetic acceptance

- Benchmark V6 strict acceptance: 5/5.
- Maximum measured corrected PTS error: 0 ms.
- Decoded frame integrity: 5/5.
- Manifest arithmetic smoke tests: 6/6.
- Maximum manifest boundary error: one-third microsecond.
- Manifest stress case: 14400 frames and 600 seconds.

#### Automated test acceptance

| Test group | Passed |
| --- | ---: |
| Composition domain | 33 |
| Video composer | 41 |
| Composition verifier core | 98 |
| Timestamp preflight | 37 |
| Verifier workflow | 47 |
| JSON and frame hash parsers | 51 |
| Real FFmpeg integration | 18 |
| Total new T020 tests | 325 |
| Full project regression | 1371 |

- Full regression duration: 130.79 seconds.
- Failed tests: 0.
- Skipped tests: 0.
- Project coverage: 97%.
- Composition domain coverage: 100%.
- Video composer coverage: 98%.
- Composition verifier coverage: 100%.
- Ruff lint: passed.
- Ruff format: 78 files passed.
- Mypy: 25 source files passed.

#### Final production benchmark

- Source clips: 5.
- Expected frames: 1680.
- Actual frames: 1680.
- Video duration: 70.0 seconds.
- Average frame rate: 24 FPS.
- Video time base: 1/24000.
- Duration ticks: 1680000.
- Composition processing time: 43.513 seconds.
- Real-time factor: 1.6087x.
- Output size: 1025221 bytes.
- Output SHA-256: `635f1d77207801159d2360a403f31bdfd00ed1e6fbaf194cd8a0b6c9ec902aed`.
- Source integrity: passed.
- Temporary cleanup: passed.
- Strict verification: passed.

#### Scope and limitations

- Video-only MP4 composition is implemented.
- No video re-encoding is performed during composition.
- Benchmark timing excludes source shot rendering.
- Benchmark sources are synthetic normalized intermediates.
- Arbitrary H.264 encoder configurations are not certified.
- Ten-minute manifest arithmetic is verified, but ten-minute
  real media composition performance remains unmeasured.
- Process output memory usage is not strictly bounded.
- Atomic publication requires local hard-link support.
- Final audio composition and AAC encoding belong to T021.
- Final audiovisual verification and publication belong to T022.

**Next task:** T021 - Frame-accurate Audio Composition and AAC Encoding.

### T021: Frame-accurate Audio Composition and AAC Encoding Completion Evidence

Status: Completed and verified.

Implementation:

- Added AudioComposer application protocol.
- Reused the immutable CompositionClip domain descriptor.
- Implemented FFmpegAudioComposer.
- Implemented FFmpegAudioCompositionVerifier.
- Added bounded local source staging and PCM extraction.
- Added sample-accurate ordered PCM concatenation.
- Added SHA-256 verification of the composed PCM master.
- Added classic RIFF/WAV size protection.
- Added single-pass native AAC-LC encoding.
- Added strict AAC packet timeline verification.
- Added exact priming and trailing padding validation.
- Added exact decoded PCM sample count verification.
- Added protected atomic publication and temporary cleanup.
- Preserved local-only execution and cancellation semantics.

Research acceptance:

- PCM source extraction: 11/11 passed.
- Lossless PCM composition: 8/8 passed.
- Strict AAC V2 verification: 8/8 passed.
- Signal alignment and final remux: 5/5 passed.
- Zero measured signal lag in sampled windows.
- AAC and H.264 packet hashes preserved during research remux.
- Production smoke test: 3/3 passed.
- Audio sample budget smoke test: 10/10 passed.

Permanent test acceptance:

- Audio composer unit tests: 60 passed.
- AAC timeline unit tests: 130 passed.
- AAC workflow and parser unit tests: 79 passed.
- Real FFmpeg integration tests: 20 passed.
- Total new permanent tests: 289.
- Combined composition regression: 361 passed.
- Full project regression: 1660 passed.
- Full regression runtime: 157.63 seconds.
- Failed tests: 0.
- Skipped tests: 0.
- Project coverage: 97%.
- Audio composer coverage: 96%.
- Audio composition verifier coverage: 100%.
- Ruff lint: passed.
- Ruff formatting: 84 files passed.
- Mypy: 27 source files passed.

Final production benchmark:

- Source clips: 5.
- Video frame budget: 1680.
- Presentation duration: 70 seconds.
- Expected samples per channel: 3360000.
- Decoded samples per channel: 3360000.
- AAC profile: LC.
- Sample rate: 48000 Hz.
- Channels: 2.
- Audio time base: 1/48000.
- Priming: 1024 samples.
- Trailing padding: 768 samples.
- Packet count: 3283.
- Production processing time: 4.056 seconds.
- Real-time factor: 17.2598.
- Output size: 225802 bytes.
- Strict AAC verification: passed.
- Decoded PCM reference equality: passed.
- Source integrity: passed.
- Reference integrity: passed.
- Temporary cleanup: passed.

Benchmark output SHA-256:

`6ec54ff596f93d17eaead6b0da6af9f855af0af0b081dcbf2cea292eb521e47c`

Decoded PCM SHA-256:

`f9d42ebdbc75a688b2f8cf293c764a474cd1d41f6c703f220c3f76bae8a29f97`

Local evidence:

`output/phase-e/production-t021-final-d1429d1e/benchmark-report.json`

Limitations:

- Benchmark evidence applies to the tested local FFmpeg configuration.
- Source media consists of synthetic benchmark intermediates.
- Full ten-minute production performance remains unmeasured.
- Peak process memory was not measured in this benchmark.
- AAC is lossy; exact PCM equality applies before AAC encoding
  and between decoded outputs produced by the tested configuration.
- Caller authorization remains responsible for filesystem boundaries.
- Final audiovisual validation and delivery publication belong to T022.

**Next task:** T022 - Final Media Validation and Protected Atomic Output Publication.

### T022: Final Media Validation and Protected Atomic Publication Completion Evidence

Status: Implemented and verified.

Production components:

- FinalMediaComposer application protocol.
- AtomicOutputPublisher infrastructure component.
- FFmpegFinalMediaComposer.
- FFmpegFinalMediaVerifier.
- Public video and audio track validation interfaces.

Filesystem and publication acceptance:

- Windows atomic publication capability: 9/9 passed.
- Production publisher smoke test: 19/19 passed.
- Real symbolic link and junction rejection verified.
- Unauthorized overwrite rejection verified.
- Explicitly authorized atomic replacement verified.
- Source and destination alias rejection verified.
- Publication collision and failure protection verified.
- Cancellation before publication verified.

Permanent tests:

- Atomic publisher and security: 63/63 passed.
- Final media composer: 59/59 passed.
- Final media verifier: 91/91 passed.
- Real audiovisual integration: 12/12 passed.
- Total new T022 tests: 225.
- Full project regression: 1885 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Full regression execution time: 218.87 seconds.
- Overall branch-aware coverage: 97%.
- Atomic publisher coverage: 97%.
- Final composer coverage: 98%.
- Final verifier coverage: 94%.
- Video composition verifier coverage: 100%.
- Audio composition verifier coverage: 99%.
- Ruff lint: passed.
- Ruff format: 92 files compliant.
- Mypy: 30 source files compliant.
- Git diff check: passed.

Production final media benchmark:

- Duration: exactly 70 seconds.
- Video: H.264, 1920x1080, 24 FPS, yuv420p.
- Decoded video frames: 1680.
- Audio: AAC-LC, 48000 Hz, stereo.
- Exact decoded audio samples: 3360000 per channel.
- Video time base: 1/24000.
- Audio time base: 1/48000.
- Exact audiovisual track duration difference: zero.
- Packet hashes and codec extradata preserved.
- Full audiovisual decode: passed.
- Source video and audio integrity: preserved.
- Final composition and verification time: 13.991 seconds.
- Output size: 1266097 bytes.
- Temporary workspace cleanup: passed.

Benchmark evidence:

- output/phase-e/production-t022-smoke-ab952543/benchmark-report.json
- output/phase-e/production-t022-smoke-ab952543/final-film-70s.mp4
- SHA-256: f9ecf418e2d9bc7d0005d452e6eb54664c4a22627e345571a5defb77c60fe3c0

Human playback acceptance:

- 70-second final MP4 opened and played successfully.
- Video, camera motion and shot transitions accepted.
- Intermittent audio was traced to intentional silence in
  the synthetic source audio.
- Source and final silence events matched.
- Direct source playback confirmed the same audio pattern.
- No new silence was introduced by final composition.

Continuous audio acceptance:

- Three consecutive ten-second shots.
- Duration: 30 seconds.
- Exact decoded samples: 1440000 per channel.
- Source and final decoded PCM: byte-identical.
- Audio time windows checked: 300.
- Stereo channel windows checked: 600.
- Shot boundaries verified: 2.
- Minimum RMS: 4943.378.
- Acceptance threshold: RMS greater than 1000.
- Human playback confirmed uninterrupted audio.

Known limitations:

- Synthetic media does not establish cinematic quality.
- Continuous test tones do not establish real TTS quality.
- Ten-minute end-to-end production performance remains unmeasured.
- Filesystem authorization remains the caller's responsibility.
- Hostile concurrent filesystem changes remain outside MVP guarantees.
- Atomic visibility does not guarantee crash durability.
- Process output memory consumption is not strictly bounded.
- Local filesystem hard-link support is required.
- Human review remains required before commercial publication.

Phase E acceptance:

- T020: completed.
- T021: completed.
- T022: completed.
- Phase E media composition infrastructure: completed and verified.

**Next task:** T023 - RenderJob and RenderArtifact domain models.

### T023: RenderJob and RenderArtifact Completion Evidence

Status: Implemented and verified.

Production implementation:

- domain/render_job.py
- RenderArtifact persistent metadata model.
- RenderJob persistent lifecycle model.
- Canonical Decimal duration calculation.
- Explicit manifest schema version 1.0.
- Strict, frozen Pydantic validation.
- Immutable artifact and completed-shot collections.
- Validated lifecycle transitions.
- Immutable artifact recording operations.
- Completed shot and frame count properties.
- SHA-256 digest validation.
- Explicit ISO 8601 timestamp parsing and UTC normalization.
- Nested JSON serialization and deserialization.

Lifecycle acceptance:

- All 64 source-target state combinations tested.
- 15 permitted transitions accepted.
- 49 prohibited transitions rejected.
- Terminal states protected.
- Completed artifacts preserved on failure and cancellation.
- Duplicate artifact records rejected.
- Invalid model instances revalidated.

Serialization acceptance:

- Standalone artifact JSON round trip passed.
- Nested job JSON round trip passed.
- JSON dictionary round trip passed.
- UTC timestamp normalization passed.
- Invalid timestamps rejected.
- Canonical decimal string serialization passed.
- Deterministic serialization passed.
- Unsupported manifest schema versions rejected.

Verification:

- Production domain smoke: 26/26 passed.
- RenderArtifact unit tests: 100 passed.
- RenderJob unit tests: 197 passed.
- Serialization regression tests: 71 passed.
- Total permanent T023 tests: 368 passed.
- Combined domain regression: 606 passed.
- Full project regression: 2253 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Full regression execution time: 233.84 seconds.
- Render job module branch-aware coverage: 99%.
- Overall branch-aware coverage: 97%.
- Ruff lint: passed.
- Ruff format: 96 files compliant.
- Mypy: 31 source files compliant.
- Git diff check: passed.

Known limitations:

- Domain records do not prove physical artifact validity.
- Filesystem authorization is an application responsibility.
- Storyboard membership and complete-shot coverage require
  application-level validation.
- Physical cache storage remains within T025.
- Atomic manifest persistence remains within T026.
- Recovery and orchestration remain within T026 and T027.
- Normal terminal states cannot be reopened using transition().
- Recovery requires a separate validated operation.

**Next task:** T024 - Deterministic SHA-256 Cache Keys.

### T024: Deterministic SHA-256 Cache Keys Completion Evidence

Status: Implemented and verified.

Production implementation:

- infrastructure/cache_keys.py
- Shared build_video_filter() implementation.
- Canonical UTF-8 JSON serialization.
- Streaming SHA-256 file hashing.
- Immutable MediaToolIdentity model.
- Explicit intermediate renderer revision.
- Deterministic shot cache identity generation.
- Separate canonical storyboard identity generation.

Cache identity acceptance:

- Source image and audio content hashes included.
- Explicit silence identity included.
- Effective image input format included.
- Authoritative frame count included.
- Camera motion and effective filter included.
- Complete output profile included.
- Intermediate media profile included.
- Renderer revision included.
- FFmpeg and FFprobe version and executable hashes included.
- Shot identifiers and filenames excluded.
- File timestamps excluded.
- Storyboard shot order preserved in storyboard identity.

Security acceptance:

- Bounded 1 MiB streaming reads.
- Symbolic links rejected.
- Windows junctions and reparse points rejected.
- Detectable file changes before, during and after hashing rejected.
- File growth and truncation rejected.
- Cancellation and process timeout preserved.
- Executable stability checked before and after hashing.
- Executable stability checked after version inspection.
- Real FFmpeg and FFprobe executable identities preserved.

Verification:

- Initial hash capability: 7/7 passed.
- Production smoke: 26 successful checks.
- Initial smoke script had an incorrect expected count of 25.
- Cache identity unit tests: 101 passed.
- Filesystem security tests: 15 passed.
- Media tool identity tests: 26 passed.
- Total permanent T024 tests: 142 passed.
- Real tool identity regression: 3/3 passed.
- Final cache identity stability: 3/3 passed.
- Full project regression: 2395 passed.
- Failed tests: 0.
- Skipped tests: 0.
- Full regression time: 239.22 seconds.
- Cache module branch-aware coverage: 100%.
- Cache module statements: 156.
- Cache module branches: 56.
- Overall project coverage: 97%.
- Ruff lint: passed.
- Ruff format: 100 files compliant.
- Mypy: 32 source files compliant.
- Git diff check: passed.

Production identity evidence:

- FFmpeg executable SHA-256:
  3ab4a9c404504ebff6662d6a48661db952f88ee7fb7d5949a711cad7a763b2cf
- FFprobe executable SHA-256:
  ff181a5b52664aae7a9f673c3a718440706b33511e8a3e38064ff4f21f1a7bed
- Synthetic reference shot cache key:
  ab2c3747888d08358d2b7a908d28a771e5f6c2b9a007b0a38b046b037adf090c
- Reference storyboard hash:
  ac9534c0092918c6c9385fd5f364fcb1831646d23363cbd8438c6a48a1310675
- Initial real tool identity inspection: 0.426 seconds.
- Two repeated real identity inspections: 0.938 seconds.

Known limitations:

- Cache identities do not establish physical artifact validity.
- The application layer owns source path authorization.
- Source files must remain stable during rendering.
- Hostile concurrent filesystem changes are outside MVP guarantees.
- Executable hashes do not fingerprint the entire runtime environment.
- Renderer contract revision requires deliberate maintenance.
- Cache storage and automatic reuse are not implemented in T024.

**Next task:** T025 - Cached Artifact Storage and Validation.

## T025 Completion Evidence

Status: Completed and verified.

Implemented persistent local content-addressed artifact
storage, independent media validation, strict metadata
parsing, protected publication and corruption quarantine.

- Storage capability: 12/12.
- Metadata smoke: 21/21.
- Standalone verifier smoke: 15/15.
- Real cache smoke: 17/17.
- Permanent T025 tests: 283/283.
- Production benchmark: 6/6.
- Full project regression: 2678 passed.
- Regression runtime: 234.65 seconds.
- Project coverage: 97%.
- Metadata / storage / verifier coverage: 100% / 96% / 99%.
- Ruff: passed, 107 files formatted.
- Mypy: passed, 34 source files.
- Git diff check: passed.

The 60-second production benchmark measured:

- Complete shot render: 37.183 seconds.
- Verified cache lookup: 6.297 seconds.
- Cold cache workflow: 43.765 seconds.
- Warm cache workflow: 6.373 seconds.
- Render versus lookup speedup: 5.91x.
- Render versus lookup time reduction: 83.07%.
- Cold versus warm speedup: 6.87x.

The benchmark excludes AI generation, final composition
and automatic orchestration.

The trusted sequential filesystem scope and documented
cache limitations remain applicable.

Next task: T026 Atomic JSON Job Manifests and Recovery State.

## T026 Completion Evidence

Status: Completed and verified.

Implemented strict atomic JSON job persistence,
authorized lifecycle updates, safe filesystem access
and current-identity recovery reconciliation.

- Atomic JSON capability: 15/15.
- Timestamp security: 40/40.
- Persistent domain regression: 501/501.
- Codec and policy smoke: 32/32.
- Repository smoke: 29/29.
- Combined manifest unit tests: 183/183.
- Recovery reconciliation smoke: 28/28.
- Recovery unit tests: 86/86.
- Combined T026 unit tests: 309/309.
- Real recovery integration: 4/4.
- New permanent tests: 313/313.
- Full project regression: 2991 passed.
- Regression runtime: 294.56 seconds.
- Project coverage: 97%.
- Recovery domain and application coverage: 100%.
- Ruff: passed, 120 files formatted.
- Mypy: passed, 39 source files.
- Git diff check: passed.

The 60-second production recovery benchmark verified:

- Three reusable and three pending shots.
- One unrecorded cached artifact recovered.
- One corrupted cache entry quarantined.
- Changed source content assigned a new cache identity.
- Recovery reconciliation: 2.162 seconds.
- Pending shot restoration: 22.045 seconds.
- Final revalidation: 4.233 seconds.
- Six final reusable artifacts, 1440 frames.
- Historical manifest preserved byte-for-byte.

The benchmark used controlled interrupted disk state,
not a forced operating system shutdown.

Automatic render orchestration remains T027 scope.

Next task: T027 Render Orchestration, Progress Reporting,
Failure Handling and Cache Reuse.

## T027 Completion Evidence

Status: Implemented and verified.

- Sequential local RenderService implemented.
- Immutable request, result and progress models implemented.
- Stable source snapshots and content identities verified.
- Job-owned artifact registration implemented.
- Persistent failure, cancellation and recovery verified.
- Shared cache reuse and no-cache isolation verified.
- Protected atomic MP4 publication verified.
- 266 new permanent tests passed.
- Full regression: 3257 passed in 410.73 seconds.
- Overall coverage: 97 percent.
- Ruff and Mypy passed.

60-second production benchmark:

| Mode | Wall seconds | Cache hits | Rendered shots |
|---|---:|---:|---:|
| Cold cache | 95.523 | 0 | 6 |
| Warm cache | 56.322 | 6 | 0 |
| Changed asset | 62.372 | 5 | 1 |
| No-cache | 89.510 | 0 | 6 |

All four films contain exactly 1440 frames.
All four audio and video durations equal 60 seconds.
All final output hashes verified.
All persistent manifests verified.

Benchmark report:
output/phase-f/t027-orchestration-benchmark-aa35ba47/benchmark-report.json

Human playback review is not claimed by this evidence.

Next task: T028 Application Configuration and
Dependency Construction.

## T028 Completion Evidence

Status: Implemented and verified.

- Immutable explicit application configuration implemented.
- Secure local project layout initialization implemented.
- Production dependency construction implemented.
- Read-only validation construction verified.
- Project-independent inspection construction verified.
- Explicit executable configuration verified.
- Operation timeout propagation verified.
- Real local FFmpeg rendering through the production factory verified.
- Cache reuse across independent dependency graphs verified.

Quality acceptance:

- New permanent tests: 175.
- Full regression: 3432 passed.
- Failures, errors and skipped tests: zero.
- Overall coverage: 96.74 percent.
- Configuration coverage: 100 percent.
- Bootstrap coverage: 100 percent.
- Project layout coverage: 87.31 percent.
- Ruff, Mypy and Git diff checks passed.

Acceptance evidence:
output/phase-g/t028-acceptance.json

Next task: T029 Implement validate, render and inspect CLI commands.

## T029 Completion Evidence

Status: Implemented and verified.

- Strict local storyboard JSON loader implemented.
- Validate, render and inspect CLI commands implemented.
- Typer parsing and help presentation verified.
- Production factory and RenderService delegation verified.
- Real local FFmpeg CLI rendering verified.
- Warm-cache reuse and no-cache rendering verified.
- Existing output protection verified.
- Explicit overwrite authorization verified.
- Media metadata inspection verified.
- Unsafe filesystem path rejection verified.
- Terminal-safe presentation verified.

Quality acceptance:

- New permanent tests: 115.
- Full regression: 3547 passed.
- Failures, errors and skipped tests: zero.
- Overall coverage: 96.68 percent.
- CLI coverage: 99.15 percent.
- Storyboard loader coverage: 90.91 percent.
- Ruff, Mypy and Git diff checks passed.
- Six production and test source hashes verified.

Acceptance evidence:
output/phase-g/t029-acceptance.json

Next task: T030 Implement CLI error handling,
output protection and entry point.

## T030 Completion Evidence

Status: Implemented and verified.

- Central CLI exception handling implemented.
- Documented exit codes verified.
- Terminal-safe stderr presentation verified.
- Distinct committed-output warnings verified.
- Typer 0.29.3 compatibility verified.
- Module and installed console entry points verified.
- Real subprocess rendering and inspection verified.
- Existing output protection verified.
- Unsafe output path rejection verified.
- Real Windows Ctrl+C cancellation verified.
- Cancelled manifest persistence verified.
- Incomplete output publication prevented.
- Transient workspace cleanup verified.

Quality acceptance:

- New permanent tests: 96.
- Combined CLI tests: 211 passed.
- Full regression: 3643 passed.
- Failures, errors and skipped tests: zero.
- Overall coverage: 96.65 percent.
- CLI error coverage: 100.00 percent.
- CLI runtime coverage: 97.30 percent.
- CLI command coverage: 99.15 percent.
- Ruff, Mypy and Git diff checks passed.
- Seven production and test file hashes verified.
- Manual cancellation exit code: 130.
- Manual cancellation checks: five of five passed.

Acceptance evidence:
output/phase-g/t030-acceptance.json

Phase G CLI Integration: completed.

Next task: T031 Generate deterministic local image
and audio test fixtures.

## T031 Completion Evidence

Status: Implemented and verified.

- Reusable deterministic fixture generator implemented.
- Six PNG and four PCM WAV sources generated.
- Two silent shots preserved.
- Canonical pilot storyboard preserved.
- Independent reproduction verified.
- Eleven of eleven source file hashes matched.
- Fixture manifests were byte-identical.
- Production media and CLI validation passed.
- Existing project output protection verified.
- All twelve existing project files preserved.

Quality acceptance:

- New permanent tests: 25.
- Permanent fixture tests: 25 passed.
- Combined acceptance: 138 passed.
- Generator coverage: 87.42 percent.
- Ruff, Mypy and Git diff checks passed.
- Full regression deferred to T035.

Acceptance evidence:
output/phase-h/t031-acceptance.json

Next task: T032 Render and validate the
60-second pilot storyboard.

## T032 Completion Evidence

Status: Implemented and verified.

- The Last Signal 60-second technical pilot rendered.
- Production CLI completed with exit code zero.
- Six shots and 1440 frames verified.
- 1920x1080 H.264 video at 24 FPS verified.
- AAC stereo audio at 48000 Hz verified.
- 2880000 presentation and decoded samples per channel.
- Full media decoding passed.
- Human playback acceptance: eight of eight.
- Automatic audio acceptance: eight of eight.
- Independent final track verification passed.
- Six verified persistent cache artifacts.
- Completed job manifest preserved.
- Transient workspace removed.
- Original media fixtures preserved.
- Cold render time: 110.783 seconds.
- Real-time factor: 1.846383.
- Nine source report hashes verified.

Acceptance evidence:
output/phase-h/t032-acceptance.json

Next task: T033 Cache reuse, cache corruption
recovery and interrupted job recovery.

## T033 Completion Evidence

Status: Implemented and verified.

Measured 60-second pilot benchmark:

| Scenario | Seconds | Cache hits | Rendered shots |
|---|---:|---:|---:|
| Cold | 110.783 | 0 | 6 |
| Warm | 75.037 | 6 | 0 |
| Selective invalidation | 76.949 | 5 | 1 |
| Corruption recovery | 76.354 | 5 | 1 |
| Interrupted recovery | 98.300 | 2 | 4 |

Acceptance:

- Content-based warm cache reuse verified.
- Selective source invalidation verified.
- Same-size one-byte corruption detected.
- Corrupted cache entry quarantined.
- Single corrupted artifact regenerated.
- Real interrupted job persisted.
- Two completed cached shots preserved and reused.
- Four remaining shots rendered during recovery.
- Historical cancelled manifest preserved.
- Recovered MP4 byte-identical to original.
- Supplementary real cancellation exit code 130 verified.
- Original first interruption exit code remains unknown.
- Incomplete output protection verified.
- Workspace cleanup verified.
- Original pilot and earlier acceptance evidence preserved.
- All 24 final evidence hashes verified.
- Ruff and Mypy checks passed.

Final acceptance evidence:
output/phase-h/t033-final-acceptance.json

Next task: T034 Invalid input rejection,
output protection and offline execution.

## T034 Completion Evidence

Status: Implemented and verified.

- Invalid input rejection: eleven of eleven passed.
- Expected invalid input exit code 2 verified.
- Unauthorized overwrite exit code 4 verified.
- Existing output hash, size and modification time preserved.
- Explicit authorized overwrite verified.
- Replacement media fully decoded.
- Real disconnected offline validation passed.
- Real disconnected offline cold rendering passed.
- All three offline CLI exit codes were zero.
- Zero connected physical adapters before and after execution.
- Zero active default routes before and after execution.
- Empty-cache precondition verified.
- Operator reported six rendered shots and zero cache hits.
- Exactly 1440 video frames.
- Exactly 2880000 audio presentation samples per channel.
- Offline final MP4 byte-identical to original pilot.
- Offline cold render time: 113.997 seconds.
- Persistent job and six cache artifacts verified.
- Independent full media decoding passed.
- Original pilot and previous acceptance evidence preserved.
- All 16 final evidence hashes verified.

Evidence limitation:

The original transcript lacks native Python CLI stdout.
Wrapper success markers and actual process exit codes
were preserved. Shot statistics are operator-reported.

This limitation is documented in the final acceptance
report and does not invalidate functional offline
acceptance.

Final acceptance evidence:
output/phase-h/t034-acceptance.json

Next task: T035 Complete quality checks,
benchmark documentation and final feature acceptance.


## T035 Completion Evidence

Status: Implemented and verified.

- Final regression: 3668 of 3668 passed.
- Zero failures, errors or skips.
- Combined coverage: 96.6543 percent.
- Four static quality gates passed.
- Seven benchmark scenarios documented.
- Five Quickstart workflow commands verified.
- Fourteen FFmpeg capabilities verified.
- Windows spaced paths verified in production.
- All 50 specification traceability items mapped.
- Previous acceptance evidence and original pilot preserved.
- Known limitations documented.

All 35 implementation tasks are complete.

Feature acceptance is restricted to the tested
Feature 001 Local Renderer scope.

Final Git checkpoint completes the repository
delivery record.

See acceptance.md, benchmark.md, traceability.md
and quickstart.md for final documentation.
