# Implementation Plan: Local Video Renderer

**Feature:** 001-local-renderer
**Version:** 1.2.0
**Status:** Approved

## 1. Summary

Implement a local CLI application that validates structured storyboards and renders existing image and audio assets into cinematic MP4 videos using FFmpeg.

The implementation must support deterministic frame timing, camera movement, artifact caching, failure recovery and final media validation.

No AI inference is required.

## 2. Technical Context

- Language: Python 3.11
- Package manager: uv
- Validation: Pydantic v2
- CLI: Typer
- Terminal output: Rich
- Image validation: Pillow
- Rendering: FFmpeg
- Media inspection: FFprobe
- Persistence: JSON and local filesystem
- Testing: pytest
- Linting and formatting: Ruff
- Static type checking: mypy
- Target platform: Windows

Hardware:

- NVIDIA RTX 3050 Ti
- 4 GB VRAM
- 16 GB RAM

CPU rendering is the initial supported execution mode.

## 3. Constitution Compliance

- Local-only execution: Required.
- Paid APIs: Prohibited.
- Cloud inference: Prohibited.
- GPU concurrency: Not required.
- Modular monolith: Required.
- Specification-driven implementation: Required.
- Automated testing: Required.
- Human approval: Required.

No constitutional exceptions are required.

## 4. Source Structure

### Domain

- domain/enums.py
- domain/models.py
- domain/errors.py

Responsibilities:

- Storyboard and Shot models.
- CameraMotion and RenderStatus enums.
- OutputProfile model.
- RenderJob and RenderArtifact models.
- Frame-count validation.
- Domain-specific errors.

### Application

- application/ports.py
- application/validator.py
- application/render_service.py

Responsibilities:

- Define provider interfaces.
- Validate production input.
- Coordinate rendering stages.
- Manage progress.
- Coordinate cache reuse.
- Handle rendering failure and recovery.

### Infrastructure

- infrastructure/ffmpeg.py
- infrastructure/ffprobe.py
- infrastructure/filesystem.py
- infrastructure/cache.py
- infrastructure/manifest.py

Responsibilities:

- Execute FFmpeg commands.
- Inspect media properties.
- Validate decoding.
- Resolve and validate local paths.
- Calculate content hashes.
- Manage cached artifacts.
- Persist job manifests atomically.

### Interfaces

- interfaces/cli.py
- __main__.py
- config.py

Responsibilities:

- Parse command-line arguments.
- Load configuration.
- Construct application dependencies.
- Display progress and errors.
- Return meaningful process exit codes.

## 5. Implementation Phases

### Phase A: Domain Foundation

Implement enums, domain models and validation rules.

Verify JSON parsing, schema versions, unique shot identifiers, required fields, camera movement values and exact frame-count calculations.

#### Application Provider Contracts

T006 introduces the minimum provider interfaces required for Phase B.

**PathResolver**

- resolve_asset(relative_path: str) -> Path
- resolve_output(relative_path: str) -> Path

The implementation must resolve paths against configured project boundaries.

Unsafe paths must raise UnsafePathError.

Missing or inaccessible input assets must raise AssetValidationError.

Output path resolution does not create directories, write files or authorize overwriting.

**ImageValidator**

- validate(path: Path) -> None

The implementation must validate local PNG and JPEG files.

Invalid, unsupported or corrupted images must raise AssetValidationError.

**AudioValidator**

- validate(path: Path, *, duration_frames: int) -> None

The implementation must validate local WAV files and compare their duration against the authoritative video frame count at 24 FPS.

Audio longer than the permitted shot duration must raise AssetValidationError.

Shorter audio is accepted. Padding belongs to the rendering stage.

Missing optional audio is handled by the application service.

**Contract constraints**

- Use Python typing.Protocol.
- Use complete type annotations.
- Keep contracts independent of concrete infrastructure implementations.
- Providers must not access external network services.
- Application services must support dependency injection.
- Unit tests must use fake providers without filesystem access.
- Contracts must not perform actual validation or rendering.

MediaProbe, VideoRenderer and ArtifactStore contracts will be introduced incrementally before their corresponding implementations.

FFmpeg executable discovery belongs to T011 in Phase C.

### Phase B: Input Validation

Implement safe local path resolution, image validation, WAV validation and complete storyboard validation.

All input assets must be validated before rendering begins.

### T008: Local Image Validation

Implement PillowImageValidator in infrastructure/image_validator.py.

The implementation must satisfy the ImageValidator protocol.

Supported filename extensions:

- .png
- .jpg
- .jpeg

Filename extension matching is case-insensitive.

Validation requirements:

- Accept only PNG and JPEG image formats.
- Require the detected image format to match the filename extension.
- Require positive image dimensions.
- Limit the total pixel count to 16,777,216 pixels.
- Reject multi-frame and animated images.
- Verify image integrity using Pillow verify().
- Reopen the image and decode pixel data using Pillow load().
- Reject decompression bomb warnings and errors.
- Reject unreadable, unsupported, truncated and corrupted images.
- Raise AssetValidationError for validation failures.
- Close all image resources after validation.
- Do not modify source image files.
- Do not change global Pillow configuration.

Input paths must be resolved by PathResolver before validation.

Image resizing, color conversion, alpha compositing and aspect-ratio preservation belong to the rendering stage.

Validation must use local CPU execution without external services or new dependencies.

### T009: Local WAV Audio Validation

Implement WaveAudioValidator in infrastructure/audio_validator.py.

The implementation must satisfy the AudioValidator protocol.

Supported input audio:

- Case-insensitive .wav filename extension.
- Standard RIFF/WAVE format.
- Uncompressed integer WAVE_FORMAT_PCM.
- Mono or stereo channels.
- Sample widths of 1, 2, 3 or 4 bytes.
- Sample rates from 8000 to 192000 Hz.

Validation requirements:

- Use the Python 3.11 standard library wave module.
- Require a strictly positive integer duration_frames value.
- Require at least one audio sample frame.
- Reject unsupported, unreadable, malformed and truncated audio.
- Validate the declared audio frame count by reading the PCM payload in bounded chunks.
- Reject incomplete audio sample frames detected during reading.
- Compare audio duration using exact integer arithmetic.
- Reject audio longer than the permitted shot duration at 24 FPS.
- Accept audio shorter than or equal to the shot duration.
- Raise AssetValidationError for validation failures.
- Close file resources after validation.
- Do not modify source audio files.

Duration comparison:

audio_frames * 24 <= duration_frames * sample_rate

WAVE_FORMAT_EXTENSIBLE, floating-point WAV and compressed WAV are unsupported in the Python 3.11 implementation.

Audio normalization, resampling, silence generation and padding belong to T018.

Missing optional audio is handled by the application service in T010.

The validator assumes input paths have already been resolved by PathResolver.

No external services, GPU inference or new dependencies are required.

### T010: Storyboard Validation Service

Implement StoryboardValidator in application/validator.py.

Dependencies:

- PathResolver
- ImageValidator
- AudioValidator

Dependencies must be injected through the constructor.

Introduce immutable application-level dataclasses:

**ValidatedShot**

- shot: Shot
- image_path: Path
- audio_path: Path | None

**ValidatedStoryboard**

- storyboard: Storyboard
- shots: tuple[ValidatedShot, ...]

Public service method:

validate(storyboard: Storyboard) -> ValidatedStoryboard

Validation workflow:

1. Process shots in their original storyboard order.
2. Resolve each image path using PathResolver.
3. Validate the resolved image using ImageValidator.
4. Resolve the optional audio path when provided.
5. Validate audio using the authoritative shot duration_frames.
6. Preserve missing audio as None.
7. Construct a ValidatedShot for every successfully validated shot.
8. Return a ValidatedStoryboard only when all shots have passed validation.

Error handling:

- Stop validation on the first failed asset.
- Include the shot identifier and asset role in validation errors.
- Preserve the original provider exception through exception chaining.
- Raise StoryboardValidationError for expected provider validation failures.
- Do not silently ignore invalid assets.

Constraints:

- Preserve storyboard ordering and frame counts.
- Do not modify the original storyboard.
- Do not generate silence or pad audio.
- Do not perform rendering.
- Do not import concrete infrastructure implementations.
- Do not create files or directories.
- Do not access external network services.
- Use fake providers for application unit tests.
- Use real local providers for integration tests.

Successful validation represents the asset state at validation time and does not guarantee that files remain unchanged afterward.

JSON loading and CLI argument handling remain outside this service.

### Phase C: Media Infrastructure

Implement FFmpeg and FFprobe subprocess adapters.

Use argument arrays with shell execution disabled.

Apply configurable timeouts.

Capture meaningful errors.

### T011: FFmpeg and FFprobe Executable Discovery

Implement executable discovery in infrastructure/ffmpeg.py.

Introduce an immutable FFmpegExecutables dataclass:

- ffmpeg: Path
- ffprobe: Path

Introduce FFmpegDiscovery with the public method:

discover(*, ffmpeg_path: Path | None = None, ffprobe_path: Path | None = None) -> FFmpegExecutables

Discovery requirements:

- Prefer explicitly configured executable paths.
- Require explicit paths to be absolute.
- Do not fall back to PATH when an explicit path is invalid.
- Search absolute PATH directories in their original order.
- Ignore empty and relative PATH entries.
- Do not implicitly search the current working directory.
- Require existing executable files.
- Require the .exe extension on Windows.
- Reject explicit UNC and Windows device paths.
- Return resolved absolute executable paths.
- Raise DependencyError for missing or invalid executables.
- Preserve underlying filesystem exceptions when applicable.

Security and operational constraints:

- Executable paths and PATH configuration are trusted operator configuration.
- Storyboard data must not control executable selection.
- Do not execute subprocesses during discovery.
- Do not download or install dependencies automatically.
- Do not use external services or cloud fallbacks.

Executable identity, version verification, process execution and timeout handling belong to T012.

Discovery alone does not establish executable authenticity or guarantee successful execution.

### T012: Safe Local Process Execution

Implement ProcessRunner in infrastructure/process_runner.py.

Introduce an immutable ProcessResult dataclass containing:

- command: tuple[str, ...]
- returncode: int
- stdout: str
- stderr: str
- elapsed_seconds: float

Introduce process execution errors:

- ProcessExecutionError
- ProcessTimeoutError
- ProcessCancelledError

Execution requirements:

- Use subprocess.Popen with argument sequences.
- Disable shell execution.
- Require absolute executable paths.
- Reject Windows batch and command scripts.
- Disable interactive standard input.
- Capture stdout and stderr.
- Decode process output using UTF-8 with replacement for invalid bytes.
- Use monotonic timing.
- Require a finite positive timeout.
- Use a default timeout of 120 seconds.
- Support cooperative cancellation using threading.Event.
- Check cancellation at intervals of approximately 100 milliseconds.
- Handle KeyboardInterrupt.
- Terminate and reap the direct child process after cancellation or timeout.
- Preserve useful process failure diagnostics.
- Raise an execution error for non-zero exit codes.
- Do not retry automatically.

Security and resource constraints:

- Executable paths must originate from trusted operator configuration.
- Arguments must be constructed by application adapters.
- Storyboard data must not provide arbitrary command-line options.
- FFmpeg adapters must enforce local media input restrictions.
- No shell command construction.
- No external services or cloud fallback.

Testing requirements:

- Test successful execution.
- Test stdout and stderr capture.
- Test non-zero exit codes.
- Test invalid executable paths.
- Test execution timeouts.
- Test cancellation before and during execution.
- Test argument preservation.
- Test Unicode and space-containing arguments.
- Verify real FFmpeg and FFprobe execution.

The initial runner supports trusted commands with reasonably bounded diagnostic output.

Complete process-tree termination, strict output memory limits and operating-system network sandboxing remain outside the initial implementation.

#### Process Cleanup Hardening

- Kill the direct child process when it is still running.
- Wait for direct child termination using a bounded timeout.
- Drain captured process output using a bounded timeout.
- Apply a five-second timeout to each cleanup wait operation.
- Do not attempt to kill an already exited process.
- Report cleanup failures through ProcessExecutionError.
- Preserve underlying cleanup exceptions through exception chaining.
- Verify direct child termination using real subprocess tests.
- Verify stdout and stderr resource closure after successful cleanup.
- Simulate KeyboardInterrupt and communication failures using mock-based tests.

Cleanup timeouts are separate from execution timeouts.

Complete descendant process-tree termination and guaranteed resource reclamation after cleanup failure remain outside the MVP scope.

### T013: FFprobe Metadata Inspection

Introduce immutable media metadata dataclasses in domain/media.py.

Introduce:

- StreamMetadata
- MediaMetadata

Introduce the MediaProbe protocol in application/ports.py.

Implement FFprobeAdapter and JSON metadata parsing in infrastructure/ffprobe.py.

Inspection requirements:

- Accept existing absolute local media file paths.
- Support MP4, MKV and WAV input extensions.
- Use the previously discovered FFprobe executable.
- Execute through ProcessRunner.
- Restrict FFprobe input protocols to file.
- Restrict input demuxers to mov, matroska and wav.
- Request container and stream metadata in JSON format.
- Support optional frame counting using -count_frames.
- Preserve all reported stream types and stream ordering.
- Preserve stream indices and reject duplicate indices.
- Distinguish reported frame counts from counted frames.
- Represent frame rates and time bases using Fraction.
- Represent durations using Decimal.
- Represent unavailable optional metadata using None.
- Reject malformed JSON and invalid metadata values.
- Preserve cancellation and timeout exceptions.
- Raise MediaValidationError for inspection and parsing failures.

Constraints:

- Metadata inspection does not modify media files.
- Frame counts must not be inferred from rounded duration metadata.
- Audio packet or decoded frame counts must not be interpreted as PCM sample counts.
- Missing metadata must not be silently replaced with expected output profile values.
- Metadata inspection does not establish full media decodability.
- File authorization remains the responsibility of the calling application.
- Protocol and demuxer restrictions do not constitute operating-system network isolation.

Full decoding verification belongs to T014.

Output profile enforcement belongs to subsequent rendering and artifact validation tasks.

#### Metadata Parser Hardening

- Reject non-standard JSON numeric constants, including NaN and Infinity.
- Reject duplicate JSON object keys.
- Reject invalid metadata field types and numeric values.
- Preserve unavailable frame rates as None.
- Require positive time base values when reported.
- Reject empty container format name components.
- Reject Windows UNC and device media paths before process execution.
- Reject directory paths before process execution.
- Verify that invalid media paths do not invoke ProcessRunner.

Metadata parsing does not replace full decoding verification or output profile enforcement.

### T014: Full Media Decode Validation

Introduce the MediaDecodeValidator protocol in application/ports.py.

Implement FFmpegDecodeValidator in infrastructure/decode_validator.py.

Validation requirements:

- Accept existing absolute and authorized local media paths.
- Support MP4, MKV and WAV inputs.
- Execute FFmpeg through ProcessRunner.
- Use CPU-based decoding.
- Decode all video and audio streams.
- Reject media without video or audio streams.
- Do not use stream copy.
- Use the null muxer without creating output media files.
- Enable strict decoding error handling.
- Reject non-zero process exit codes and reported decoding errors.
- Restrict input protocols and demuxers.
- Support configurable execution timeouts.
- Use a default execution timeout of 120 seconds.
- Preserve timeout and cancellation exceptions.
- Raise MediaValidationError for decoding failures.
- Preserve original media content.

Testing requirements:

- Verify valid MP4 decoding.
- Verify valid MKV decoding.
- Verify valid WAV decoding.
- Reject malformed and corrupted media.
- Test media with damaged payloads.
- Verify command arguments and local protocol restrictions.
- Verify timeout and cancellation propagation.
- Verify that validation creates no output media files.

Metadata inspection and full decoding are separate validation stages.

Successful decoding does not establish exact output profile compliance, visual correctness or complete detection of every possible media corruption.

Operating-system network isolation and hostile concurrent filesystem modifications remain outside the MVP threat model.

#### Strict Decode Execution

- Enable FFmpeg strict error detection with -xerror and -err_detect explode.
- Abort when output is empty or any selected output stream produces no packets.
- Map all video and audio streams using optional stream mappings.
- Use the null output muxer.
- Reject reported decoding errors even when the process returns exit code zero.
- Preserve timeout and cancellation exceptions.
- Verify source file integrity before and after decoding in integration tests.
- Verify that decoding creates no additional media files.
- Test malformed containers, truncated audio payloads and empty audio streams.

Successful decoding is not equivalent to exact frame count validation, audio sample count validation or output profile compliance.

The caller remains responsible for authorized filesystem containment.

### Phase D: Shot Rendering

Implement static shots, zoom-in, zoom-out, pan-left and pan-right.

Preserve aspect ratio.

Use exact frame counts.

Normalize audio and generate silence when needed.

### Phase E: Video Composition

Combine shots in storyboard order.

Maintain exact video frame counts.

Avoid cumulative audio timing errors.

Encode final audio consistently.

Validate final output before publication.

### Phase F: Cache and Recovery

Implement SHA-256 cache keys.

Validate cached artifacts before reuse.

Persist job manifests atomically.

Regenerate only invalid or changed shots.

Preserve completed artifacts on failure.

### Phase G: CLI Integration

Expose storyboard validation, rendering and media inspection commands.

Display progress and actionable errors.

Protect existing output files by default.

### Phase H: End-to-End Verification

Generate local test fixtures.

Render a 60-second pilot.

Verify all acceptance criteria.

Document performance and known limitations.

## 6. Rendering Profile

- Resolution: 1920x1080
- FPS: 24
- Video encoder: libx264
- Video codec: H.264
- Pixel format: yuv420p
- Container: MP4
- Audio codec: AAC
- Audio sample rate: 48000 Hz
- Audio channels: 2
- CRF: 20
- Preset: fast

Quality settings remain configurable within validated limits.

## 7. Timing Strategy

Use integer frame counts internally.

Accept positive integer duration_frames directly.

Reject zero, negative, fractional, boolean and string frame counts.

Do not silently round durations.

The final expected video frame count equals the sum of all shot frame counts.

Use sample-accurate PCM audio during intermediate production.

Encode AAC during final composition to avoid cumulative encoder delay.

## 8. Camera Motion Strategy

Use FFmpeg filters.

Static shots must preserve a fixed frame.

Zoom shots must apply deterministic scaling over the requested frame count.

Horizontal pan shots must move across a valid image region.

Pan rendering must provide sufficient horizontal overscan.

Use fixed initial motion parameters.

Verify motion direction using controlled test images.

Handle single-frame shots without division by zero.

## 9. Filesystem Strategy

Resolve input paths against the configured project root.

Restrict input assets to the authorized asset root.

Restrict generated media to the authorized output root.

Reject traversal, unauthorized absolute paths, network URLs and filesystem boundary bypasses.

Use temporary files on the destination filesystem.

Preserve existing valid output on rendering failure.

Do not overwrite final output without authorization.

### T007: Secure Local Path Resolution

Implement LocalPathResolver in infrastructure/filesystem.py.

Constructor parameters:

- project_root: Path
- asset_root: Path
- output_root: Path

Configured roots must be existing local directories.

Asset and output roots must remain within the configured project root.

Asset paths are resolved relative to project_root.

Output paths are resolved relative to output_root.

The resolver must reject:

- Empty and whitespace-only paths.
- Absolute and rooted paths.
- Windows drive-relative paths.
- UNC and device namespace paths.
- External URLs.
- Parent traversal components.
- Reserved Windows device names.
- Alternate data stream syntax.
- Invalid Windows filename characters.
- Components ending with a space or period.
- Symbolic links, junctions and other reparse points within asset and output paths.
- Resolved paths outside authorized roots.

Existing input assets must be readable regular files.

Missing or inaccessible input assets raise AssetValidationError.

Unsafe paths raise UnsafePathError.

Output resolution must not create directories, write files or authorize overwriting.

Existing output files may be resolved successfully.

Existing directories must not be accepted as output files.

Use Python 3.11-compatible filesystem APIs.

Use temporary directories for filesystem tests.

Do not introduce third-party dependencies.

The initial threat model assumes trusted local project directories without concurrent malicious filesystem modification.

Path resolution alone does not guarantee protection against time-of-check/time-of-use races. Output publication must perform additional safety checks.

#### Filesystem Security Limitations

The local path resolver is designed for trusted local project directories.

Verified protections include:

- Windows-compatible relative path validation.
- Authorized directory containment.
- Symbolic link rejection.
- Windows directory junction rejection.
- Detection of supported reparse points.
- Input file readability checks.
- Non-destructive output path resolution.

Known limitations:

- Hard links are not currently detected.
- Mapped network drives are not currently detected.
- Python 3.11 cannot guarantee detection of every reparse point type.
- Path resolution does not eliminate time-of-check/time-of-use races.
- Concurrent malicious filesystem modification is outside the initial threat model.
- Output resolution does not authorize overwriting.

Projects must reside on trusted local storage without untrusted links.

Output publication must perform additional safety and overwrite checks in T022.

These limitations must be reviewed before final feature acceptance.

## 10. Cache and Recovery Strategy

Use SHA-256 content-based cache keys.

Include source hashes, timing, motion parameters, rendering settings and renderer versions.

Verify cached file hashes, media properties and decoding integrity.

Persist completed shot metadata after each successful render.

Resume interrupted jobs by revalidating existing artifacts.

Incomplete artifacts must never be treated as valid.

## 11. Error Handling

Handle:

- Invalid JSON.
- Unsupported schema versions.
- Missing assets.
- Invalid or corrupted media.
- Invalid shot durations.
- Missing FFmpeg or FFprobe.
- Unsafe paths.
- Subprocess timeouts.
- Rendering failures.
- Invalid cache metadata.
- Insufficient storage.
- User cancellation.
- Unauthorized output overwrite.

Return actionable errors and non-zero CLI exit codes.

## 12. Proposed CLI Contract

Validation:

python -m ai_film_studio validate STORYBOARD --project-root PATH

Rendering:

python -m ai_film_studio render STORYBOARD --project-root PATH --output NAME.mp4

Media inspection:

python -m ai_film_studio inspect VIDEO

Optional rendering flags:

- --overwrite
- --no-cache

Cache reuse is enabled by default.

The output path is relative to the authorized output directory.

## 13. Testing Strategy

### Unit Tests

- Model validation.
- Frame-count calculations.
- Duplicate shot detection.
- Enum validation.
- Cache key generation.
- Path security.
- Manifest serialization.
- Error handling.

### Integration Tests

- FFmpeg command execution.
- FFprobe metadata extraction.
- Image and audio validation.
- Camera movement rendering.
- Video composition.
- Cache validation.
- Atomic file operations.

### End-to-End Tests

- Render a 60-second storyboard.
- Verify exactly 1440 video frames.
- Verify output resolution and codecs.
- Verify full decoding.
- Verify cache reuse.
- Verify interrupted job recovery.
- Verify output protection.
- Verify offline execution.

## 14. Quality Gates

Run:

- uv run pytest
- uv run ruff check .
- uv run ruff format --check .
- uv run mypy src

All relevant tests must pass before a task is marked complete.

## 15. Definition of Done

- All approved functional requirements implemented.
- All acceptance criteria verified.
- No mandatory external network requests.
- No additional AI model dependencies.
- Successful execution on Windows.
- A playable 60-second MP4 produced.
- Recovery and cache behavior verified.
- Known limitations documented.
- Changes committed to the feature branch.

## 16. Out of Scope

Do not implement Ollama, ComfyUI, Kokoro, CapCut, REST API, GUI, character management or AI video generation in this feature.
