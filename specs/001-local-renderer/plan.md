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

### T015: Static Shot Rendering

Introduce the VideoRenderer protocol in application/ports.py.

Implement FFmpegShotRenderer in infrastructure/shot_renderer.py.

Rendering requirements:

- Accept a validated local PNG or JPEG image.
- Accept an authoritative positive integer frame count.
- Accept an immutable OutputProfile.
- Support CameraMotion.STATIC.
- Reject unsupported camera motions until implemented.
- Preserve the source image aspect ratio.
- Scale the source image to cover the target dimensions.
- Apply centered cropping.
- Produce square pixels using SAR 1:1.
- Use CPU-based libx264 encoding.
- Produce H.264 video at 1920x1080 and 24 FPS.
- Use the configured CRF and encoder preset.
- Use the yuv420p pixel format.
- Produce an intermediate video-only Matroska file.
- Render the exact requested video frame count.
- Execute FFmpeg through ProcessRunner.
- Use local file protocol restrictions.
- Preserve timeout and cancellation exceptions.
- Prevent unauthorized output overwrites.
- Render to a temporary file before publishing.
- Validate intermediate metadata and counted video frames.
- Perform full decoding verification before publishing.
- Remove temporary rendering files after success or failure.
- Preserve the original source image.

Input and output filesystem authorization remains the caller's responsibility.

Audio rendering is deferred to T018 and T019.

Zoom and pan rendering are deferred to T016 and T017.

Final MP4 publication and overwrite authorization remain separate responsibilities.

#### Static Rendering Hardening

- Stage the validated source image in a private temporary workspace.
- Copy source bytes without modifying the original image.
- Use a controlled input filename with a supported image extension.
- Select png_pipe or jpeg_pipe explicitly.
- Restrict input protocols to file.
- Remove staged source files during workspace cleanup.
- Verify literal pattern-like filenames through integration tests.
- Normalize source color range to limited-range video.
- Use scale out_range=tv and explicitly signal limited-range output.
- Encode normalized yuv420p video.
- Verify the exact counted video frame count.
- Reject unexpected codecs, dimensions, frame rates, pixel formats and streams.
- Verify output metadata and full decoding before publication.
- Publish verified intermediates using atomic no-replace hard-link creation.
- Reject output conflicts occurring during rendering.
- Check cancellation immediately before publication.
- Preserve existing destination content.
- Test literal image filenames containing sequence-pattern characters.

Hard-link publication requires a compatible local filesystem.

Filesystem authorization remains the caller's responsibility. Hostile concurrent filesystem modification, crash-durable publication and guaranteed cleanup after operating-system failures remain outside this task's scope.

Runtime sample aspect ratio and color range metadata validation remain pending; these properties are checked through integration tests.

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

### T016: Zoom Rendering Implementation Contract

- Extend the existing FFmpegShotRenderer.
- Support CameraMotion.ZOOM_IN and CameraMotion.ZOOM_OUT.
- Use a fixed zoom range of 1.00 to 1.15.
- Apply smoothstep frame-based interpolation.
- Anchor zoom movements to the image center.
- Use a 4x working canvas (7680x4320) to reduce pixel quantization.
- Decode the source image once for animated zoom shots.
- Generate the requested frame count using zoompan.
- Preserve the static rendering path for single-frame shots.
- Preserve the normalized 1920x1080 output profile.
- Preserve exact requested video frame counts.
- Handle single-frame shots as unzoomed static images.
- Preserve source staging and explicit demuxer selection.
- Preserve limited-range color normalization.
- Preserve metadata and full decode verification.
- Preserve timeout and cancellation behavior.
- Preserve atomic no-replace publication.
- Continue rejecting unsupported pan movements.

Verification:

- Test zoom-in and zoom-out direction.
- Test first, middle and final frame geometry.
- Test single-frame zoom requests.
- Test exact frame counts.
- Test normalized output metadata.
- Preserve all static rendering regression tests.
- Benchmark real CPU-based zoom rendering.

Status: Proposed implementation decisions pending verification.

#### T016 Anti-Jitter Benchmark Decision

- 2x zoom-in: slight visible jitter.
- 2x zoom-out: slight visible jitter.
- 4x zoom-in: no visible jitter observed.
- 4x zoom-out: no visible jitter observed.
- 4x zoom-in render time: 2.387 seconds.
- 4x zoom-in verified time: 2.800 seconds.
- 4x zoom-out render time: 2.306 seconds.
- 4x zoom-out verified time: 2.737 seconds.
- Both outputs contain exactly 120 frames at 24 FPS.
- Metadata, full decode and source integrity checks passed.

Decision: Select 4x supersampling for zoom rendering.

Synthetic-source peak memory benchmarks are completed.
Photorealistic source benchmarks remain pending.

#### T016 Final Implementation Decision

- Use 4x supersampling for animated zoom rendering.
- Center-crop the source before large-canvas scaling.
- Preserve the original static rendering path.
- Decode animated source images once.
- Generate exact frame counts with zoompan.
- Preserve smoothstep interpolation and center anchoring.
- Preserve limited-range yuv420p output.
- Preserve existing verification and atomic publication.

Acceptance evidence:

- Full regression: 713 passed.
- All four production visual acceptance cases passed.
- No visible jitter observed in the tested outputs.
- FFmpeg observed peak working set: 811.45 MiB.
- Benchmark exit code: 0.

Status: Implemented and verified within the tested MVP scope.

### T017: Pan Rendering Implementation Contract

- Extend the existing FFmpegShotRenderer.
- Support CameraMotion.PAN_LEFT and CameraMotion.PAN_RIGHT.
- Use a fixed zoom factor of 1.15 for animated pan shots.
- Use a 4x working canvas.
- Center-crop before large-canvas scaling.
- Use frame-based smoothstep interpolation.
- Move the camera horizontally across the available crop range.
- Keep the vertical camera position centered.
- Define pan direction according to camera movement.
- Prevent black borders and exposed canvas areas.
- Preserve exact requested frame counts.
- Use the static path for single-frame requests.
- Preserve all existing static and zoom behavior.
- Preserve source integrity and temporary workspace cleanup.
- Preserve normalized output metadata.
- Preserve timeout and cancellation propagation.
- Preserve atomic no-replace publication.

Verification:

- Test pan-left and pan-right direction.
- Test first, middle and final frame positions.
- Test constant zoom throughout animated pan shots.
- Test vertical center stability.
- Test single-frame and two-frame requests.
- Test landscape and portrait sources.
- Test extreme aspect ratios.
- Preserve all existing rendering regression tests.
- Benchmark CPU performance and observed memory usage.
- Perform visual acceptance checks.

Status: Proposed implementation decisions pending verification.

#### T017 Final Implementation Decision

- Support all five defined camera movements.
- Use 4x supersampling for animated pan rendering.
- Use a fixed 1.15 zoom factor.
- Apply horizontal smoothstep interpolation.
- Preserve the vertical center position.
- Preserve the source pre-crop optimization.
- Preserve single-frame static fallback.
- Preserve existing media verification and publication behavior.

Acceptance evidence:

- Full regression: 727 passed.
- Renderer tests: 60 passed.
- All four production visual acceptance cases passed.
- No visible jitter observed in tested outputs.
- FFmpeg observed peak working set: 800.30 MiB.
- Benchmark exit code: 0.

Status: Implemented and verified within the tested MVP scope.

### T018: Audio Normalization Implementation Contract

Architecture:

- Introduce an AudioNormalizer application protocol.
- Implement an FFmpegAudioNormalizer infrastructure adapter.
- Reuse FFmpegDiscovery and ProcessRunner.
- Reuse existing media probe and decode validation adapters.
- Keep video rendering and audio normalization separate.
- Combine normalized media in T019.

Audio profile:

- WAV intermediate container.
- PCM signed 16-bit little-endian audio.
- 48000 Hz sample rate.
- Two channels with stereo layout.
- Exactly 2000 samples per video frame per channel.
- No AAC encoding at this stage.
- No loudness normalization or audio mixing.

Timing:

- Derive target sample count from integer video frame count.
- Reject invalid or non-positive frame counts.
- Reject source audio longer than the shot duration.
- Generate exact-duration silence for missing audio.
- Normalize valid source audio to the intermediate profile.
- Pad shorter audio with trailing silence.
- Preserve exact target sample counts.
- Do not silently truncate longer source audio.

Resource and safety requirements:

- Process audio locally without network services.
- Accept only validated local WAV input.
- Preserve source file integrity.
- Preserve existing output files.
- Use temporary workspaces before publication.
- Verify intermediate output before publication.
- Preserve timeout and cancellation propagation.
- Clean temporary files after failures.
- Avoid loading complete audio files into memory.

Verification:

- Validate exact sample count using WAV metadata.
- Validate readable PCM sample data.
- Validate codec, sample rate and channel count.
- Perform full media decode verification.
- Test missing audio and generated silence.
- Test shorter and exact-duration audio.
- Test rejection of longer audio.
- Test mono and stereo PCM input.
- Test 24000 Hz and 44100 Hz resampling.
- Test single-frame and non-integer-second shot durations.
- Test malformed input and existing output protection.
- Test timeout and cancellation propagation.
- Perform real FFmpeg integration tests.
- Benchmark representative audio normalization operations.

Status: Proposed implementation decisions pending verification.

#### T018 Short Audio Resampling Defect

Observed behavior:

- PCM bit depth conversion: 8 of 8 passed.
- Truncated WAV rejection: Passed.
- Very short audio preservation: 3 of 10 passed.
- Seven nonzero short audio sources became complete silence.
- Output sample count and technical format remained valid.

Proposed fix:

- Preserve the existing pipeline for normal-length audio.
- Pre-pad resampled sources shorter than 1024 input samples.
- Resample to the normalized 48000 Hz profile.
- Calculate the converted source sample budget using integer
  ceiling division.
- Trim temporary resampling padding to that sample budget.
- Apply final shot-duration padding and exact sample trimming.
- Preserve source files and existing publication safeguards.

Limitations:

- Resampling and bit depth conversion are not lossless.
- Arbitrary source waveform preservation is not guaranteed.
- The short-input threshold requires local verification.

Status: Implemented and verified on Windows.

#### T018 Final Implementation Decision

- Retain the separate AudioNormalizer application protocol.
- Use FFmpegAudioNormalizer as the local infrastructure adapter.
- Normalize audio to stereo PCM s16le WAV at 48000 Hz.
- Calculate all shot-duration sample budgets using integer arithmetic.
- Generate silence for missing audio.
- Pad shorter audio and reject longer source audio.
- Preserve compatible stereo PCM samples.
- Retain the 1024-input-sample pre-padding threshold.
- Apply integer ceiling division to short resampled source budgets.
- Preserve existing local processing and publication safeguards.
- Defer AAC encoding until final video composition.

Acceptance evidence:

- Audio normalizer tests: 99 passed.
- Very short audio tests: 25 passed.
- Resampling threshold tests: 12 passed.
- Full regression: 826 passed.
- Audio normalizer coverage: 94%.
- Total project coverage: 94%.

Status: Implemented and verified within the tested MVP scope.

### T019: Complete Shot Rendering Implementation Contract

Architecture:

- Reuse the verified VideoRenderer application protocol.
- Reuse the verified AudioNormalizer application protocol.
- Introduce a complete shot rendering abstraction.
- Compose video rendering, audio normalization and local muxing.
- Execute media processing sequentially.
- Keep final storyboard composition outside this task.

Intermediate media profile:

- Matroska MKV container.
- Exactly one H.264 video stream.
- Exactly one PCM s16le audio stream.
- 1920x1080 resolution.
- 24 frames per second.
- yuv420p pixel format.
- Square pixels and limited video color range.
- 48000 Hz stereo audio.
- Exactly 2000 audio samples per video frame per channel.
- Preserve normalized video and audio streams through stream copy.
- No additional lossy encoding during shot muxing.

Timing and synchronization:

- Treat integer video frame count as authoritative.
- Derive exact PCM sample count from frame count.
- Do not use approximate duration as the sole acceptance criterion.
- Do not silently truncate streams with shortest-duration muxing.
- Verify actual Matroska timestamp behavior.
- Verify decoded PCM sample count after muxing.
- Verify decoded audio content against normalized PCM.
- Investigate timestamp rounding before final composition.

Safety and resource requirements:

- Reuse authorized local asset paths.
- Use isolated temporary workspaces.
- Preserve original source files.
- Preserve existing output files.
- Execute FFmpeg with local protocol restrictions.
- Propagate timeouts and cancellation.
- Clean temporary artifacts after failures.
- Verify complete intermediate media before publication.
- Publish without replacing an existing destination.
- Avoid additional GPU requirements and paid services.

Verification:

- Test all five camera movements.
- Test shots without source audio.
- Test shorter and exact-duration audio.
- Test one-frame and non-integer-second shots.
- Test source audio rejection and rendering failures.
- Verify exact video frame counts.
- Verify exact decoded PCM sample counts.
- Verify normalized PCM preservation after muxing.
- Verify video and audio metadata.
- Perform full media decode verification.
- Inspect timestamp rounding and synchronization.
- Benchmark representative complete shots.
- Perform visual and auditory acceptance checks.

Status: Proposed implementation decisions pending verification.

#### T019 Playback Compatibility Decision

Observed behavior:

- Normalized WAV audio playback succeeded.
- Intermediate MKV video playback succeeded.
- Intermediate MKV audio was not audible in the tested player.
- Extracted PCM audio matched the normalized source SHA-256.
- Independent complete-shot full decode verification passed.
- H.264 and AAC MP4 playback succeeded according to user acceptance.

Decision:

- Retain Matroska with H.264 video and PCM s16le audio
  as the intermediate shot format.
- Retain MP4 with H.264 video and AAC audio
  as the final delivery format.
- Avoid unnecessary lossy intermediate audio encoding.
- Treat intermediate playback compatibility separately
  from media content integrity.
- Use temporary MP4 previews when required for human review.

Limitations:

- The exact player compatibility issue has not been isolated.
- MP4 playback acceptance is based on user observation.
- Final storyboard synchronization remains pending.

Status: Intermediate media architecture retained.


#### T019 Verified Muxing Decisions

Independent benchmark results:

- Eight complete shot scenarios passed.
- All five camera motions verified.
- Exact video frame counts and PCM sample counts verified.
- Decoded PCM SHA-256 matched in all eight cases.
- H.264 packet and extradata hashes matched in all eight cases.
- Video presentation timestamps were preserved.
- Square pixels and limited color range verified.
- Video and audio time bases were 1/1000.
- Maximum video PTS error: 0.333334 milliseconds.
- Maximum audio PTS error: 0.333334 milliseconds.
- Maximum calculated track end difference: 0.333334 milliseconds.
- Maximum container duration error: 0.666667 milliseconds.

Production acceptance criteria:

- Exact frame and sample counts.
- Exact video packet and codec extradata hash preservation.
- Exact decoded PCM hash preservation.
- Zero initial presentation timestamps.
- Maximum video and audio PTS error: 0.5 milliseconds.
- Maximum calculated track end difference: 1 millisecond.
- Maximum container duration error: 1 millisecond.
- Full media decode verification.
- No-replace publication after successful verification.

Architecture:

- CompleteShotRenderer application protocol.
- FFmpegCompleteShotRenderer infrastructure adapter.
- Separate complete shot verification component.
- Sequential processing with isolated temporary workspace.
- No additional dependencies.

Status: Independent benchmark verified.
Production implementation pending verification.

Multi-shot cumulative timing verification remains in Phase E.


### Phase D Final Hardening and Resource Evidence

Implemented and verified:

- Static rendering crops the source before scaling.
- Extreme aspect ratio and single-frame inputs verified.
- Strict packet JSON parsing rejects duplicate keys.
- Non-standard JSON numeric constants are rejected.
- Stream indices and PCM packet size types are validated.
- FFprobe packet output is restricted to required fields.
- Cancellation checks are performed in timestamp loops.
- Runtime complete shot validation includes square pixels
  and limited video color range.

Production resource benchmark:

| Case | Duration | Processing time | Realtime factor |
| --- | ---: | ---: | ---: |
| Extreme landscape | 10 s | 2.492 s | 4.013 |
| Extreme portrait | 10 s | 2.628 s | 3.805 |
| Landscape zoom | 10 s | 6.279 s | 1.593 |
| Portrait pan | 10 s | 6.169 s | 1.621 |
| Long zoom | 30 s | 18.670 s | 1.607 |
| Total | 70 s | 36.238 s | 1.932 |

Resource observations:

- FFmpeg sampled peak working set: 813.91 MiB.
- FFprobe sampled peak working set: 42.95 MiB.
- Python sampled peak working set: 38.79 MiB.
- Memory sampling cycles: 220.
- Five production benchmark scenarios passed.
- Source integrity and temporary cleanup passed.
- Benchmark exit code: 0.

Limitations:

- Synthetic images do not represent all photorealistic sources.
- Sampled process peaks are not aggregate system memory usage.
- Short-lived processes may be missed by the sampler.
- Packet JSON remains buffered in memory.
- Cancellation is cooperative, not instantaneous.
- Standalone video renderer metadata does not independently
  enforce sample aspect ratio and color range.
  Complete shot verification enforces both before publication.
- Multi-shot cumulative timing is deferred to Phase E.
- Fully disconnected offline acceptance remains pending.
- Atomic no-replace publication requires hard-link support.

Status: Production resource benchmark and final regression verified.
Phase D implementation and acceptance completed.


### Phase D Completion Record

Status: Completed.

All five Phase D implementation tasks are complete:

- T015: Static shot rendering.
- T016: Zoom camera movements.
- T017: Pan camera movements.
- T018: Audio normalization and silence generation.
- T019: Verified complete shot rendering.

Final regression: 1046 passed.
Overall coverage: 97%.

The production intermediate media pipeline is accepted
for the tested synthetic-source scenarios.

Final MP4 composition, cumulative synchronization,
cache orchestration and pilot film acceptance remain
outside the completed Phase D scope.

Next phase: Phase E - Video Composition.
Next task: T020 - Ordered Video Composition.

### T020: Ordered Video Composition Contract

Status: Implemented and verified.

Application contract:

- Introduce an immutable composition clip descriptor.
- Each descriptor contains an authorized local MKV path
  and a strictly positive expected frame count.
- Introduce a VideoComposer application protocol.
- Accept a nonempty ordered sequence of composition clips.
- Accept an OutputProfile and optional cancellation event.
- Produce a verified video-only MP4.
- Do not overwrite an existing output.

Infrastructure contract:

- Implement FFmpegVideoComposer.
- Implement FFmpegVideoCompositionVerifier.
- Reuse the existing FFmpeg discovery and process runner.
- Reuse existing media probing and decode validation.
- Validate source compatibility before composition.
- Preserve source files and storyboard order.
- Use isolated local temporary workspaces.
- Generate safe ASCII staging filenames.
- Use FFconcat safe mode and file-only protocols.
- Compute durations using cumulative integer frame boundaries.
- Use two-stage H.264 stream-copy composition.
- Validate timestamp assumptions before correction.
- Reject unexpected FFmpeg warnings.
- Handle only the specifically recognized PCM layout warning.
- Apply combined timestamp correction and MP4 color signalling.
- Validate the corrected output before publication.
- Use atomic no-replace publication.
- Clean temporary files after success, failure or cancellation.

Output video profile:

- MP4 container.
- Exactly one H.264 video stream.
- No audio, subtitle or data streams.
- 1920x1080 resolution.
- YUV420P pixel format.
- Sample aspect ratio 1:1.
- Limited color range.
- Video timescale 24000.
- Average frame rate exactly 24 FPS.
- Exact expected frame and packet counts.
- Presentation timestamps exactly n * 1000.
- Packet duration exactly 1000 timestamp units.
- Strictly increasing decoding timestamps.
- Track duration exactly total_frames / 24 seconds.

Verification requirements:

- Validate source media and expected frame counts.
- Verify complete ordered decoded frame hash equality.
- Verify profile, timestamps and track duration.
- Perform full decoding before publication.
- Propagate cancellation and timeout exceptions.
- Never silently fall back to re-encoding.

Scope boundaries:

- T021 owns sample-accurate audio composition and AAC encoding.
- T022 owns final audiovisual verification and publication.
- T020 intermediate MP4 publication does not replace T022.
- Cache and job recovery remain within Phase F.

Research acceptance:

- Benchmark V6 strict acceptance: 5/5.
- Maximum measured presentation timestamp error: 0 ms.
- Production implementation completed.
- Real FFmpeg integration: 18/18 passed.
- Full regression: 1371 passed, 97% coverage.
- Production benchmark: 1680 frames, 70 seconds.
- Total production composition time: 43.513 seconds.

### T021: Frame-accurate Audio Composition Contract

Status: Implemented and verified.

Application contract:

- Reuse the immutable CompositionClip descriptor.
- Introduce an AudioComposer application protocol.
- Accept a nonempty ordered sequence of composition clips.
- Accept OutputProfile and an optional cancellation event.
- Return a verified audio-only MP4 path.
- Require caller-authorized local paths.
- Never overwrite existing destinations.

Infrastructure contract:

- Implement FFmpegAudioComposer.
- Implement FFmpegAudioCompositionVerifier.
- Validate source container and stream compatibility.
- Stage source files in isolated local workspaces.
- Extract PCM using local FFmpeg audio stream copy.
- Require exact source sample counts.
- Concatenate source samples in storyboard order.
- Use bounded PCM copy buffers.
- Verify the composed PCM master using SHA-256.
- Enforce classic WAV size limits.
- Encode AAC-LC exactly once using a 192 kbps target.
- Preserve the exact 48000 Hz presentation timeline.
- Validate priming and trailing padding metadata.
- Require exact decoded sample counts.
- Reject malformed media and unexpected diagnostics.
- Propagate cancellation and timeout exceptions.
- Publish atomically without replacement.
- Clean temporary files after success or failure.

Output contract:

- MP4 container with exactly one audio stream.
- No video, subtitle or data streams.
- AAC-LC, 48000 Hz, stereo.
- Audio time base 1/48000.
- Presentation start at zero.
- Presentation duration equals total video frames / 24.
- Exactly 2000 decoded samples per channel per video frame.
- AAC bitrate is a target, not an exact measured bitrate.
- No silent fallback to resampling or another encoder.

Research acceptance:

- PCM extraction: 11/11.
- PCM composition: 8/8.
- Strict AAC verification: 8/8.
- Signal and remux verification: 5/5.
- Production implementation completed.
- Production smoke test: 3/3 passed.
- Unit tests: 269/269 passed.
- Real FFmpeg integration: 20/20 passed.
- Full regression: 1660 passed, 97% coverage.
- Audio composer coverage: 96%.
- Audio verifier coverage: 100%.
- Production benchmark: 70 seconds, 3360000 samples per channel.
- Total production audio composition time: 4.056 seconds.
- Exact AAC presentation timeline verified.

### T022: Final Media Validation and Protected Publication Contract

Status: Implemented and verified.

Requirements:

- FR-020: Prevent unauthorized output overwrites.
- FR-021: Validate final media metadata.
- FR-025: Produce final output using atomic file operations.
- SC-009: Protect existing output files by default.

Application contract:

- Introduce a FinalMediaComposer application protocol.
- Accept verified video-only and audio-only MP4 inputs.
- Accept a positive integer expected video frame count.
- Accept OutputProfile.
- Accept explicit overwrite authorization, defaulting to false.
- Accept an optional cancellation event.
- Return the verified final MP4 path.
- Require caller-authorized local filesystem boundaries.

Composition contract:

- Stage source files in an isolated local workspace.
- Validate the video and audio presentation timelines.
- Use FFmpeg stream-copy remuxing.
- Do not perform additional video or audio encoding.
- Preserve video and audio packet payload hashes.
- Preserve codec extradata and exact presentation timestamps.
- Preserve AAC priming and trailing padding semantics.
- Preserve video color range and sample aspect ratio.
- Use video track timescale 24000.
- Use movie timescale 48000.
- Enable edit lists, faststart and color metadata writing.
- Disable automatic negative timestamp shifting.

Final media verification:

- Require exactly one video stream and one audio stream.
- Require the approved final OutputProfile.
- Require video SAR 1:1 and limited color range.
- Require exactly the expected decoded video frame count.
- Require exactly 2000 decoded audio samples per video frame.
- Require zero presentation start for both streams.
- Require exact track duration equality using rational arithmetic.
- Verify packet timing, packet content and codec configuration.
- Verify AAC priming and trailing padding.
- Require complete audiovisual decoding before publication.
- Do not use artificial trimming or padding to pass validation.

Protected publication:

- Introduce AtomicOutputPublisher as a separate infrastructure component.
- Require absolute local MP4 paths.
- Reject lexical traversal, symbolic links and detectable reparse points.
- Reject non-regular source and destination files.
- Reject source and destination aliases.
- Require an existing destination parent directory.
- Check output authorization before expensive composition.
- Revalidate path safety immediately before publication.
- Preserve an existing output unless overwrite is explicitly authorized.
- Use atomic hard-link creation for no-replace publication.
- Use os.replace for authorized replacement of an existing target.
- Keep staging and destination on the same filesystem.
- Check cancellation immediately before publication.
- Never publish unverified final media.
- Never delete an existing output before replacement.
- Reject publication failures without unsafe fallback.

Limitations:

- Filesystem root authorization remains the caller's responsibility.
- Detectable reparse point checks are defense in depth.
- Hostile concurrent filesystem modification is outside MVP guarantees.
- Atomic visibility does not imply crash-durable publication.
- Compatible local filesystem support is required.
- Publication is the final commit point of the media operation.
- Cancellation cannot roll back an already committed publication.
- Human review remains required before commercial publication.

Production acceptance:

- All three T022 production components implemented.
- Public track validation interfaces implemented.
- Permanent T022 tests: 225 passed.
- Real audiovisual integration: 12/12 passed.
- Full regression: 1885 passed, 97% coverage.
- Production 70-second audiovisual composition: passed.
- Exact video and audio track durations verified.
- Packet payload and codec configuration preserved.
- Protected atomic publication verified.
- Source integrity and temporary cleanup verified.
- Human playback review: passed.
- Continuous 30-second audio acceptance: passed.
- Phase E completed and verified.
