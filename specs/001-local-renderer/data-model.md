# Data Model: Local Video Renderer

**Feature:** 001-local-renderer
**Version:** 1.1.0
**Status:** Partially Implemented

## 1. Overview

The Local Video Renderer uses typed Pydantic models for storyboard validation, rendering configuration, job tracking and artifact recovery.

All models operate locally without external dependencies or network services.

## 2. Storyboard

Represents the complete input required to render a video.

### Fields

| Field | Type | Required |
|---|---|---|
| schema_version | string | Yes |
| storyboard_id | string | Yes |
| title | string | Yes |
| shots | list[Shot] | Yes |

### Validation Rules

- Supported schema version: 1.0.
- Storyboard identifier must not be empty.
- Title must not be empty.
- At least one shot is required.
- Shot identifiers must be unique.
- Shot order must follow the input array.
- Unknown fields must be rejected.

### Derived Properties

- frame_count
- duration_seconds
- has_audio

Derived properties must not be accepted as authoritative input.

## 3. Shot

Represents a single cinematic shot.

### Fields

| Field | Type | Required |
|---|---|---|
| shot_id | string | Yes |
| image_path | string | Yes |
| audio_path | string or null | No |
| duration_frames | integer | Yes |
| camera_motion | CameraMotion | No |

Default camera motion: static.

### Validation Rules

- Shot identifier must not be empty.
- Image path must reference a supported local image.
- Audio path must reference a supported local WAV file when provided.
- Frame count must be a positive integer.
- Frame count is the authoritative duration at 24 FPS.
- Reject fractional, boolean and string frame counts.
- Audio must not exceed the shot duration.
- Asset paths must remain within the authorized asset root.

### Derived Properties

- frame_count
- has_audio

## 4. CameraMotion

Supported enumeration values:

- static
- zoom_in
- zoom_out
- pan_left
- pan_right

Unsupported values must be rejected.

Camera motion parameters remain fixed renderer defaults for the initial feature.

Custom keyframes are outside the current scope.

## 5. OutputProfile

Represents the normalized rendering configuration.

### Default Values

| Field | Value |
|---|---|
| width | 1920 |
| height | 1080 |
| fps | 24 |
| container | mp4 |
| video_codec | h264 |
| video_encoder | libx264 |
| pixel_format | yuv420p |
| audio_codec | aac |
| audio_sample_rate | 48000 |
| audio_channels | 2 |
| crf | 20 |
| preset | fast |

Resolution, frame rate, container and normalized audio format are fixed for Feature 001.

Encoding quality parameters may be configurable within validated limits.

## 6. RenderJob

Represents persistent information about a rendering operation.

### Fields

| Field | Type |
|---|---|
| job_id | string |
| storyboard_id | string |
| storyboard_hash | string |
| status | RenderStatus |
| created_at | datetime |
| updated_at | datetime |
| completed_shots | list[string] |
| failed_shot_id | string or null |
| output_path | string |
| error_message | string or null |
| artifacts | list[RenderArtifact] |

### RenderStatus

- pending
- validating
- rendering
- composing
- verifying
- completed
- failed
- cancelled

Job manifests must be written atomically.

A resumed job must revalidate its artifacts before considering any shot complete.

## 7. RenderArtifact

Represents a rendered intermediate video.

### Fields

| Field | Type |
|---|---|
| shot_id | string |
| cache_key | string |
| file_path | string |
| file_hash | string |
| frame_count | integer |
| duration_seconds | decimal |
| file_size_bytes | integer |
| renderer_version | string |
| ffmpeg_version | string |
| created_at | datetime |

An artifact is valid only when:

- Its file exists.
- Its expected content hash matches.
- Its cache key matches the current render request.
- Its media properties match the output profile.
- Its expected frame count is correct.
- Its decoding verification succeeds.

## 8. Cache Key Composition

Use SHA-256 over a deterministic representation of:

- Image content hash.
- Audio content hash or explicit silence marker.
- Frame count.
- Camera motion.
- Effective camera motion parameters.
- Output profile.
- Renderer version.
- FFmpeg version.

Shot identifiers must not be the sole basis of cache identity.

## 9. Filesystem Rules

Resolve relative paths against the configured project root.

Validate resolved input paths against the authorized asset root.

Validate resolved output paths against the authorized output root.

Reject path traversal, external URLs, unauthorized absolute paths and filesystem boundary bypasses.

## 10. Timing Rules

Use integer frame counts as the authoritative internal timing representation.

Accept positive integer frame counts directly through the duration_frames field.

Reject fractional values, strings, booleans and non-positive frame counts.

Do not accumulate binary floating-point duration errors.

Expected final frame count is the sum of all shot frame counts.

The fixed video frame rate is 24 FPS.

## 11. Serialization

Storyboards and job manifests use UTF-8 JSON.

Dates use ISO 8601 UTC timestamps.

Schema versions must be explicitly supported.

Serialization must be deterministic where used for cache key calculation.

Derived properties must not be included as authoritative storyboard input fields.

## 12. Persistence

Use local JSON manifests and media files.

Do not introduce SQLite for Feature 001.

Persist job manifests atomically.

## 13. Relationships

- One Storyboard contains one or more Shots.
- Each Shot has one CameraMotion.
- One RenderJob references one Storyboard.
- One RenderJob tracks zero or more RenderArtifacts.
- RenderArtifact records identify rendered content and validation metadata.
- OutputProfile describes the normalized final MP4 output.
- Intermediate artifacts use a separate intermediate media profile.

## 14. Future Extensions

The following models are outside Feature 001:

- Series
- Season
- Episode
- Character
- Location
- VoiceProfile
- GeneratedImage
- GeneratedSpeech
- SubtitleTrack

Introduce these models only when required by approved feature specifications.

## 15. Authoritative Frame-Based Timing

The storyboard input contract uses duration_frames exclusively.

- duration_frames must be a positive integer.
- Floating-point values, strings and booleans are invalid.
- The fixed output frame rate is 24 FPS.
- duration_seconds is a derived property, not an input field.
- frame_count equals duration_frames.
- total_frames equals the sum of shot frame counts.
- total_duration_seconds equals total_frames divided by 24.
- Each video frame corresponds to exactly 2000 audio samples per channel at 48000 Hz.

Derived duration properties must not be serialized as authoritative storyboard input.

## 16. Intermediate Media Profile

The OutputProfile model describes final MP4 output only.

Intermediate rendering uses:

- Container: MKV.
- Video codec: H.264.
- Resolution: 1920x1080.
- Frame rate: 24 FPS.
- Pixel format: yuv420p.
- Audio codec: pcm_s16le.
- Audio sample rate: 48000 Hz.
- Audio channels: 2.

Intermediate artifact validation must use the intermediate media profile.

Final output validation must use the final MP4 profile.

AAC encoding occurs during final composition.

Frame counts and audio sample counts are authoritative for timing.

## Implementation Status — Phase B Checkpoint

### Implemented Domain Models

- CameraMotion
- RenderStatus
- OutputProfile
- Shot
- Storyboard

### Implemented Application Models

- ValidatedShot
- ValidatedStoryboard

The validated application models use immutable dataclasses and resolved local asset paths.

Storyboard shots are represented internally as an immutable tuple while retaining JSON array serialization.

### Pending Domain Models

- RenderJob
- RenderArtifact

These models will be implemented during Phase F.

### Verification

- Full regression suite: 493 passed.
- Domain model coverage: 100%.
- Storyboard validation service coverage: 100%.
- Total project coverage: 97%.

The remaining model definitions are design contracts and have not yet been fully implemented or verified.

## Implementation Status — Phase C Checkpoint

Phase C introduces immutable runtime metadata models for local media inspection.

### StreamMetadata

Implemented in domain/media.py.

| Field | Type |
|---|---|
| index | int |
| codec_type | str |
| codec_name | str or None |
| width | int or None |
| height | int or None |
| pixel_format | str or None |
| average_frame_rate | Fraction or None |
| nominal_frame_rate | Fraction or None |
| time_base | Fraction or None |
| reported_frame_count | int or None |
| counted_frame_count | int or None |
| duration_seconds | Decimal or None |
| duration_ts | int or None |
| start_time | Decimal or None |
| sample_rate | int or None |
| channels | int or None |
| channel_layout | str or None |
| sample_format | str or None |
| initial_padding | int or None |
| bit_rate | int or None |

### MediaMetadata

| Field | Type |
|---|---|
| path | Path |
| format_names | tuple[str, ...] |
| streams | tuple[StreamMetadata, ...] |
| duration_seconds | Decimal or None |
| file_size_bytes | int or None |
| bit_rate | int or None |
| start_time | Decimal or None |

Derived properties:

- video_streams
- audio_streams
- stream_count

### Runtime Constraints

- Metadata models are immutable dataclasses.
- JSON field validation is performed by the FFprobe metadata parser.
- Missing optional values are represented by None.
- Reported and counted video frames remain distinct.
- Frame rates and time bases use exact rational values.
- Audio frame counts are not equivalent to PCM sample counts.
- Metadata inspection and full decoding remain separate operations.
- These runtime models do not yet define a persisted cache schema.

Phase C verification completed with 667 passing tests and 97% total coverage.

## Phase F: T023 Persistent Domain Model Contract

Status: Implemented and verified.

RenderJob and RenderArtifact retain the fields defined
in Sections 6 and 7, with the following implementation rules.

### Shared validation

- Use strict, frozen Pydantic models.
- Reject unknown fields.
- Require nonblank identifiers, paths and version strings.
- Require lowercase 64-character SHA-256 hashes.
- Store timezone-aware timestamps normalized to UTC.
- Serialize timestamps using ISO 8601.
- Perform no filesystem access from domain models.

### RenderArtifact

- Represents one completed intermediate MKV artifact.
- Require positive integer frame_count and file_size_bytes.
- Retain duration_seconds as Decimal metadata.
- Frame count remains authoritative for timing.
- Canonical duration equals frame_count divided by 24,
  rounded to 12 decimal places using ROUND_HALF_EVEN.
- Reject inconsistent duration metadata.
- Use deterministic decimal string serialization.
- Artifact records do not establish physical file validity.

### RenderJob

- Add required schema_version with supported value 1.0.
- Preserve the existing RenderStatus enumeration.
- Store completed_shots and artifacts as immutable tuples.
- Serialize tuple collections as JSON arrays.
- Reject duplicate completed shot identifiers.
- Reject duplicate artifact shot identifiers.
- Require completed_shots and artifact shot IDs to agree.
- Require updated_at greater than or equal to created_at.
- Require a nonblank error_message for failed jobs.
- Permit failed_shot_id only for failed jobs.
- Permit error_message for failed or cancelled jobs.
- Pending jobs contain no completed artifacts.
- Composing, verifying and completed jobs require
  at least one completed artifact.
- Validate normal lifecycle transitions explicitly.
- Treat completed, failed and cancelled states as terminal
  for the normal execution lifecycle.

### Recovery boundary

- Recovery is a separate operation owned by T026 and T027.
- Interrupted jobs must revalidate all referenced artifacts.
- Manifest status alone cannot establish artifact validity.
- Cache validation and physical path authorization remain
  infrastructure and application responsibilities.
- Storyboard membership and total shot completion must
  be checked by the application layer.
- Do not introduce filesystem persistence in T023.

### Implementation confirmation

- RenderJob and RenderArtifact are implemented in domain/render_job.py.
- Frame counts remain authoritative for timing.
- Decimal duration metadata uses 12 fractional digits.
- ISO 8601 timestamps with an explicit timezone are accepted
  and normalized to UTC.
- Explicit timestamp parsing resolves nested strict JSON validation.
- Normal lifecycle operations return newly validated models.
- No filesystem access occurs within the domain models.
- Artifact records must be independently validated before reuse.

### Verification

- Production smoke: 26 passed.
- Permanent domain tests: 368 passed.
- Lifecycle transition matrix: 64 passed.
- Combined domain regression: 606 passed.
- Full project regression: 2253 passed.
- Render job module coverage: 99%.
- Overall project coverage: 97%.

T023 is complete. Physical cache and recovery implementation
remain pending in T024-T027.

## Phase F: T024 Deterministic Cache Identity Contract

Status: Implemented and verified.

### Canonical identity

- Use SHA-256 over compact, sorted-key UTF-8 JSON.
- Use explicit cache schema version 1.0.
- Reject non-finite JSON numbers.
- Produce lowercase 64-character hexadecimal digests.
- Hash source file bytes rather than names or timestamps.
- Use bounded streaming reads with cancellation checks.

### Shot cache identity inputs

- Image content SHA-256.
- Effective image input format: PNG or JPEG.
- Audio content SHA-256 or explicit silence marker.
- Authoritative integer frame count.
- Requested camera motion.
- Effective FFmpeg video filter expression.
- Complete validated OutputProfile.
- Intermediate media profile.
- Renderer implementation version.
- FFmpeg build version and executable SHA-256.
- FFprobe build version and executable SHA-256.

### Shared renderer parameters

Extract the existing video filter algorithm into a pure
shared function. Preserve all existing rendering behavior.

Both rendering and cache identity generation must use
the same filter implementation.

### Renderer version

Use an explicit intermediate renderer contract revision.
Increment this revision whenever relevant rendering,
normalization, muxing or verification behavior changes.

The package version alone is not sufficient.

### Tool identity

Inspect both configured local media executables.
Hash each executable once per render-session initialization.
Do not execute version discovery for every shot.
Use the executable identities in the shot cache payload.

Executable identity is not a complete fingerprint of
external libraries, CPU behavior or operating system state.

### Invalidation

Exclude shot identifiers, asset filenames, absolute paths,
file timestamps and storyboard titles from shot cache keys.

Identical content with the same effective media format and
render configuration must generate identical shot cache keys.

Changes to any identity input must generate a new key.

### Storyboard identity

Compute a separate canonical hash of the validated storyboard.
Preserve shot order and all serialized storyboard fields.

Storyboard identity is distinct from shot cache identity.
Asset content changes are detected through shot cache keys.

### Security and scope

- Source paths must be authorized by the application layer.
- Reject unsupported or nonlocal source paths.
- Reject symbolic links and filesystem reparse points.
- Reject files that change detectably during hashing.
- Inputs and tools must remain stable during the render session.
- Hostile concurrent filesystem modifications are outside MVP scope.
- T024 does not create or validate physical cached artifacts.
- T025 owns cache storage and media integrity verification.
- T027 owns cache reuse and source stability orchestration.

### Implementation confirmation

- Deterministic cache identities implemented in cache_keys.py.
- Shared filter algorithm used by renderer and cache key builder.
- Media tool identity includes version and executable digest.
- File identity inspection hardened against detectable changes.
- Shot cache identity and storyboard identity remain separate.
- No physical cache storage introduced by T024.

### Verification

- Permanent cache tests: 142 passed.
- Filesystem and tool identity tests: 41 passed.
- Final production identity stability: 3/3 passed.
- Full project regression: 2395 passed.
- Cache module coverage: 100%.
- Overall project coverage: 97%.

T024 is complete. Physical artifact storage and validation
remain pending in T025.
