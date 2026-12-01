# Data Model: Local Video Renderer

**Feature:** 001-local-renderer
**Version:** 1.1.0
**Status:** Implemented and Verified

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

## Phase F: T025 Artifact Cache Contract

Status: Implemented and verified.

### Storage layout

The application supplies an authorized local cache root.

- artifacts/<first-two-hex>/<cache-key>/artifact.mkv
- artifacts/<first-two-hex>/<cache-key>/metadata.json
- quarantine/<cache-key>-<unique-id>/

Use .cache as the default configured cache directory.

### Persistent cache metadata

CachedArtifactMetadata contains:

- schema_version: Literal 1.0
- cache_key: lowercase SHA-256
- file_hash: lowercase SHA-256
- frame_count: strict positive integer
- file_size_bytes: strict positive integer
- renderer_version: nonblank string
- ffmpeg_version: nonblank string
- created_at: timezone-aware UTC timestamp

Metadata is immutable and strictly validated.
Unknown fields are rejected.

Metadata does not contain shot IDs, storyboard IDs,
absolute file paths or redundant duration values.

Frame count is authoritative. Duration is derived.

### Publication

- Use a private staging directory on the target filesystem.
- Copy media using bounded streaming reads.
- Verify staged media before publication.
- Record actual file size and SHA-256.
- Flush media and metadata before publication.
- Publish the completed directory using a same-volume rename.
- Never replace an existing valid cache entry.
- Remove only owned staging files on unsuccessful publication.
- Reject cancellation before the publication commit point.

### Lookup and validation

A cache hit requires:

- Safe authorized cache paths.
- Supported metadata schema.
- Matching expected cache key.
- Matching expected renderer and FFmpeg identity.
- Matching expected frame count.
- Matching physical size and SHA-256.
- Normalized H.264 video profile.
- Exact decoded video frame count.
- Normalized stereo 48 kHz PCM audio.
- Exact audio sample budget.
- Valid presentation timestamps.
- Successful full decoding.

Use existing media verification infrastructure where possible.

### Invalid entries

Missing entries are cache misses.
Invalid entries must never be returned as reusable artifacts.

Distinguish corruption from operational failures.
Cancellation and timeout must propagate without quarantine.
Unsafe paths must be rejected without destructive cleanup.

Quarantine only safely identified invalid cache entries.
A failed quarantine operation must not permit unsafe reuse.

### Render job integration

A validated cache entry can produce a shot-specific
RenderArtifact using the requested shot ID.

Cache metadata must remain independent of shot identity.
Automatic render orchestration remains within T027.

### Scope and limitations

The MVP uses a trusted local filesystem and sequential jobs.
Cross-process locking and hostile concurrent modifications
are outside the current implementation scope.

Atomic directory visibility does not guarantee durability
against every power-loss scenario.

Automatic eviction and storage quotas remain future work.

### Capability evidence

- Same-volume directory publication: passed.
- Metadata and content preservation: passed.
- Existing nonempty entry protection: passed.
- Quarantine relocation: passed.
- Storage capability smoke: 12/12 passed.

### T025 Implementation Confirmation

Implemented components:

- CachedArtifactMetadata immutable domain model.
- CachedMediaValidator and ArtifactCache application ports.
- FFmpegCompleteShotVerifier.validate_cached.
- Shared audiovisual timeline validation.
- LocalArtifactCache content-addressed storage.
- Strict bounded metadata parsing.
- SHA-256 and file size verification.
- Same-volume staged directory publication.
- Safe quarantine for definite integrity failures.
- Cross-shot artifact reuse.
- Cancellation and timeout propagation.

Acceptance evidence:

- Storage capability smoke: 12/12 passed.
- Metadata smoke: 21/21 passed.
- Standalone verifier smoke: 15/15 passed.
- Real artifact cache smoke: 17/17 passed.
- Metadata unit tests: 93/93 passed.
- Storage unit tests: 75/75 passed.
- Filesystem security tests: 34/34 passed.
- Standalone verifier unit tests: 69/69 passed.
- Real FFmpeg integration tests: 12/12 passed.
- New permanent tests: 283/283 passed.
- Verifier regression: 200/200 passed.
- Full project regression: 2678/2678 passed.
- Full regression runtime: 234.65 seconds.
- Overall branch-aware coverage: 97%.
- Cache metadata coverage: 100%.
- Artifact storage coverage: 96%.
- Complete shot verifier coverage: 99%.
- Ruff lint and formatting: passed, 107 files.
- Mypy strict checks: passed, 34 source files.
- Git diff validation: passed.

Production benchmark:

- Six synthetic ten-second shots.
- 1920x1080, 24 FPS, 1440 total frames.
- Total media duration: 60 seconds.
- Tool identity inspection: 0.435 seconds.
- Cache key calculation: 0.076 seconds.
- Complete shot rendering: 37.183 seconds.
- Cache storage: 6.506 seconds.
- Verified cache lookup: 6.297 seconds.
- Cold cache workflow: 43.765 seconds.
- Warm cache workflow: 6.373 seconds.
- Render versus lookup speedup: 5.91x.
- Cold versus warm speedup: 6.87x.
- Render versus lookup time reduction: 83.07%.
- Cached media bytes: 15692205.
- Three warm lookups per shot; median used.
- Source and published artifact integrity preserved.

Benchmark report:

output/phase-f/t025-cache-benchmark-adacedf8/benchmark-report.json

Implementation limitations:

- Trusted local sequential filesystem operation.
- No hostile concurrent filesystem safety guarantee.
- No cross-process locking or automatic cache eviction.
- Atomic visibility is not full power-loss durability.
- Ambiguous media validation failures propagate without
  automatic quarantine.
- Cache key and rendered content association relies on
  authorized application orchestration.
- Tool and asset stability during rendering remains an
  orchestration responsibility.
- Performance results use synthetic media and exclude AI
  generation, final composition and job orchestration.
- Rare post-publication cleanup failures are not covered
  by a transactional rollback guarantee.

T025 accepted. T026 and T027 remain pending.

## Phase F: T026 Job Manifest and Recovery Contract

Status: Implemented and verified.

### Persistent representation

Use the existing RenderJob and RenderArtifact models.

- Preserve schema version 1.0.
- Preserve immutable domain models.
- Preserve normal lifecycle transition rules.
- Preserve canonical decimal duration serialization.
- Normalize timestamps to UTC.
- Reject invalid timezone offsets and timestamp overflow.

### Physical storage

The application supplies an authorized local job root.

Default proposed layout:

- .cache/jobs/<job-id>/manifest.json

Job identifiers used as directory names must satisfy
a restricted safe filename policy.

Manifest paths must be derived from validated identifiers,
not arbitrary paths supplied by manifest documents.

### Repository operations

- Create a new manifest without replacing an existing job.
- Load an existing manifest using its job identifier.
- Update an existing manifest atomically.
- Return a missing result for an absent manifest.
- Reject malformed and inconsistent manifests.

Existing job identity, creation timestamp, storyboard
identity and output destination must remain immutable.

Reject stale updates and unauthorized lifecycle changes.
Use expected previous state checks for sequential updates.

### Strict JSON ingestion

- UTF-8 JSON only.
- Maximum manifest size: 4 MiB.
- Reject duplicate object keys.
- Reject nonstandard numeric constants.
- Validate nested models and required fields.
- Reject unsupported schema versions.
- Reject manifest job ID mismatches.
- Never interpret recorded artifact paths as authorized paths.

### Atomic publication

- Prepare a private same-directory temporary file.
- Serialize a validated immutable job snapshot.
- Flush and fsync staged data.
- Read back and validate the staged manifest.
- Use no-replace publication for initial creation.
- Use os.replace for authorized updates.
- Check cancellation before the publication commit point.
- Do not report cancellation after successful publication.
- Preserve the previous valid manifest on pre-commit failure.
- Clean only temporary files owned by the current operation.

### Recovery reconciliation

Recovery is separate from normal job status transitions.

The recovery operation receives the current validated
storyboard and expected current cache identities.

- Reconcile artifacts in current storyboard order.
- Revalidate candidate artifacts through ArtifactCache.
- Do not trust manifest status or file paths alone.
- Reject stale cache identities.
- Treat missing or definitively corrupted entries as pending.
- Preserve valid reusable artifacts.
- Report reusable and pending shot identifiers.
- Propagate cancellation and operational failures.
- Do not modify the original manifest during reconciliation.

Recovery creates a validated recovery result, not an
unauthorized transition out of a terminal job state.

T027 owns creation and execution of a new recovery attempt,
progress reporting and automatic render continuation.

### Filesystem safety

- Reject traversal and unsafe filename components.
- Reject symbolic links and detectable reparse points.
- Require local absolute authorized roots.
- Never follow manifest-controlled artifact paths.
- Never delete corrupted manifests automatically.

### Scope and limitations

The MVP assumes a trusted local filesystem and a
sequential single-writer workflow.

Expected-state checks are not cross-process locking.

Atomic publication does not guarantee full durability
against all hardware failures or power-loss scenarios.

Final output validation and automatic render continuation
remain orchestration responsibilities.

### Capability evidence

- Atomic JSON publication: passed.
- Atomic replacement: passed.
- Previous manifest preservation: passed.
- Incomplete staged JSON rejection: passed.
- Failed replacement protection: passed.
- Manifest capability smoke: 15/15 passed.

### T026 Implementation Confirmation

Implemented components:

- Hardened persistent domain timestamp validation.
- ManifestError and ManifestConflictError.
- RecoveryError.
- JobManifestRepository application protocol.
- Strict bounded UTF-8 manifest codec.
- Safe canonical persistent job identifiers.
- Domain manifest lifecycle update policy.
- LocalJobManifestRepository.
- Immutable RecoveryState domain model.
- RecoveryReconciler application service.

Verified behaviors:

- Initial manifest no-replace publication.
- Atomic authorized manifest replacement.
- Staged JSON read-back validation.
- File flush and fsync before publication.
- Stale snapshot update rejection.
- Immutable job identity and history.
- Single-operation lifecycle updates.
- Terminal state preservation.
- Corrupt manifest preservation.
- Safe local filesystem path handling.
- Symbolic link and Windows junction rejection.
- Cancellation before publication.
- Successful publication preserved after commit point.
- Recovery using current content identities.
- Recovery of cached but unrecorded artifacts.
- Recovery after interrupted and cancelled jobs.
- Changed source cache identity invalidation.
- Definite cache corruption quarantine.
- Storyboard order preservation.
- Historical manifest preservation.

Acceptance evidence:

- Atomic JSON capability smoke: 15/15 passed.
- Timestamp security tests: 40/40 passed.
- Persistent domain regression: 501/501 passed.
- Codec and policy smoke: 32/32 passed.
- Repository smoke: 29/29 passed.
- Manifest codec tests: 95/95 passed.
- Manifest policy tests: 27/27 passed.
- Manifest repository tests: 29/29 passed.
- Repository security tests: 32/32 passed.
- Combined manifest tests: 183/183 passed.
- Recovery reconciliation smoke: 28/28 passed.
- RecoveryState unit tests: 35/35 passed.
- RecoveryReconciler unit tests: 51/51 passed.
- Combined T026 unit tests: 309/309 passed.
- Real recovery integration tests: 4/4 passed.
- New permanent tests: 313/313 passed.
- Full project regression: 2991/2991 passed.
- Full regression runtime: 294.56 seconds.
- Overall branch-aware coverage: 97%.
- RecoveryState coverage: 100%.
- RecoveryReconciler coverage: 100%.
- Manifest policy coverage: 100%.
- Manifest codec coverage: 97%.
- Manifest repository coverage: 94%.
- RenderJob coverage: 99%.
- Ruff lint and formatting: passed, 120 files.
- Mypy strict checks: passed, 39 source files.
- Git diff validation: passed.

Production recovery benchmark:

- Six ten-second shots.
- 1920x1080, 24 FPS, 1440 total frames.
- Total media duration: 60 seconds.
- Initially rendered shots: 5.
- Initially recorded manifest shots: 4.
- Reusable shots: 001, 004 and 006.
- Pending shots: 002, 003 and 005.
- Unrecorded cached shot recovered: 004.
- Reusable frames: 720.
- Reusable media duration: 30 seconds.
- Scenario-specific reuse ratio: 50%.
- Initial scenario preparation: 31.208 seconds.
- Recovery reconciliation: 2.162 seconds.
- Pending shot restoration: 22.045 seconds.
- Final revalidation: 4.233 seconds.
- Quarantined corrupt entries: 1.
- Final reusable artifacts: 6/6.
- Final reusable frames: 1440.
- Historical manifest preserved byte-for-byte.
- Temporary workspace cleanup verified.

Benchmark report:

output/phase-f/t026-recovery-benchmark-d196da2b/benchmark-report.json

Implementation limitations:

- Trusted local sequential single-writer workflow.
- No cross-process synchronization or locking.
- Expected-state checks are not concurrent compare-and-swap.
- Atomic publication is not guaranteed power-loss durability.
- Initial manifest publication requires hard-link support.
- Post-commit cleanup failures may leave temporary files.
- Recovery trusts application-supplied current cache identities.
- Manifest artifact paths are historical metadata, not authorization.
- Ambiguous media validation failures propagate.
- Recovery may quarantine definitively corrupted cache entries.
- Previous job manifests remain unchanged during reconciliation.
- Interrupted disk state was constructed in a controlled test.
- No forced operating system shutdown was performed.
- Pending shot restoration was driven by the benchmark harness.
- Automatic orchestration and final MP4 production are not included.

Recovery evaluates every current storyboard shot,
including valid cached artifacts not recorded in the
previous job manifest.

T026 accepted. T027 remains pending.

## Phase F: T027 Render Orchestration Contract

Status: Implemented and verified.

### Application service

Implement application/render_service.py.

Use dependency injection and existing application ports.

The application service must not import concrete
infrastructure adapters or invoke external network services.

Process all shots sequentially in storyboard order.

### Render request

Accept:

- Validated domain storyboard.
- Authorized relative output destination.
- OutputProfile.
- Explicit overwrite authorization, default false.
- Explicit cache enablement, default true.
- Optional previous job identifier.
- Optional cooperative cancellation event.
- Optional typed progress observer.

Create a unique job identifier for each render attempt.

Preserve historical job manifests without reopening
terminal lifecycle states.

### Preflight

- Validate the complete storyboard and all assets.
- Resolve the authorized output destination.
- Reject unauthorized output replacement.
- Validate total frame and audio sample budgets.
- Inspect required local tool identities.
- Calculate current content-based shot cache identities.

No shot rendering may begin before preflight succeeds.

### Cache and source consistency

When shared caching is enabled:

- Reconcile current storyboard identities with the cache.
- Reuse only verified current artifacts.
- Render cache misses sequentially.
- Verify newly rendered artifacts before storage.
- Preserve completed artifacts on interruption.
- Check source identities before and after rendering.
- Reject changed sources before cache publication.

Use private stable asset snapshots where necessary
to prevent inconsistent render and cache identities.

When shared caching is disabled:

- Do not read or write the shared artifact cache.
- Render every shot.
- Preserve verified artifacts in a job-owned directory.
- Record job-owned artifacts in the persistent manifest.

### Persistent job lifecycle

Use the existing RenderJob transition rules.

Persist pending, validating, rendering, composing,
verifying and completed states as applicable.

Record each verified artifact using one atomic
manifest update before reporting it as completed.

Cancellation and failures must retain previously
committed artifact records.

Use a fresh cancellation-independent persistence
operation when recording terminal failure states.

Preserve the original operational error if a secondary
manifest update also fails.

### Progress reporting

Use immutable typed progress events.

Report:

- Current job identifier and lifecycle phase.
- Total and completed shots.
- Total and completed frames.
- Current shot identifier when applicable.
- Cache reuse and newly rendered shot counts.
- Actionable failure information.

Progress must reflect verified and persisted work.

Progress observer failures must not invalidate
successfully committed media or manifest state.

### Composition and final publication

Build CompositionClip descriptors in storyboard order.

Compose video and audio tracks sequentially.

Persist verifying state before final media verification
and publication.

Delegate final media verification and protected atomic
publication to the existing final media composer.

Successful MP4 publication is an irreversible commit point.

A cleanup error after that commit must not be reported
as an unsuccessful media publication.

Cancellation after successful publication must not
invalidate the committed output.

If final manifest completion fails after publication,
report the committed output and the persistence failure
as distinct facts.

Never delete a verified committed output to simulate
a rollback of the manifest transaction.

### Failure and recovery

- Preserve typed operational exceptions.
- Do not retry indefinitely.
- Reuse definite valid cache hits.
- Regenerate definite missing or corrupted cache entries.
- Preserve ambiguous operational validation errors.
- Retain completed artifacts for future attempts.
- Do not trust historical artifact paths as authorization.

### Workspace ownership

Use authorized job-owned directories.

Use generated safe filenames for intermediate media.

Do not derive physical filenames directly from arbitrary
storyboard or shot identifiers.

Clean only temporary files owned by the current operation.

Retain committed job manifests and verified artifacts.

### Scope

Trusted local sequential single-writer operation.

No cross-process transaction or locking guarantee.

No full power-loss durability guarantee.

Final media publication and manifest persistence are
separate filesystem transactions.

CLI dependency construction and presentation belong
to T028 through T030.

### T027 Implementation and Verification Evidence

Baseline Git checkpoint: f7371d8.

Implemented production components:

- domain/render_request.py
- domain/progress.py
- application/render_dependencies.py
- application/render_service.py
- infrastructure/render_identity.py
- infrastructure/render_workspace.py
- infrastructure/job_artifact_registrar.py

Additional hardening:

- OutputCommittedError distinguishes committed output
  from incomplete manifest persistence.
- Final media publication survives post-commit
  workspace cleanup failures.

Verified orchestration behavior:

- Complete storyboard validation before shot rendering.
- Protected output preflight.
- Sequential shot processing.
- Stable private source snapshots.
- Deterministic content and local tool identities.
- Verified cache reuse and selective regeneration.
- Persistent job-owned artifacts in no-cache mode.
- Atomic manifest updates after completed shots.
- Typed progress reporting.
- Cooperative cancellation and recovery.
- Ordered video and audio composition.
- Verified atomic final MP4 publication.
- Historical manifest preservation.

Permanent tests added: 266.

- Unit tests: 262 passed.
- Real FFmpeg integration tests: 4 passed.
- Full project regression: 3257 passed in 410.73 seconds.
- Project coverage: 97 percent.
- RenderService coverage: 93 percent.
- JobArtifactRegistrar coverage: 96 percent.
- RenderIdentity coverage: 100 percent.
- RenderWorkspace coverage: 91 percent.
- Ruff formatting: 136 files passed.
- Mypy: 46 source files passed.
- Git diff check passed.

Production benchmark:

- Report: output/phase-f/t027-orchestration-benchmark-aa35ba47/benchmark-report.json
- Six shots, 240 frames each.
- Total: 1440 frames and 60 seconds.
- Output: 1920x1080, 24 FPS, H.264, AAC stereo at 48 kHz.
- Cold cache: 95.523 seconds, zero hits, six renders.
- Warm cache: 56.322 seconds, six hits, zero renders.
- Changed asset: 62.372 seconds, five hits, one render.
- No-cache: 89.510 seconds, zero hits, six renders.
- Cold-to-warm speedup: 1.696x.
- Warm time reduction: 41.038 percent.
- Changed asset time reduction: 34.705 percent.
- Only shot-003 regenerated after source modification.
- Exact audio and video durations verified.
- All four final output hashes verified.
- Existing output protection verified.
- All manifests verified.
- Historical manifest preserved.
- All transient workspaces removed.

Known limitations:

- Synthetic benchmark assets do not establish cinematic quality.
- Human playback review was requested but is not recorded
  as completed by this automated acceptance evidence.
- AI image generation, TTS and upscaling are excluded
  from these benchmark timings.
- The service assumes trusted sequential local execution.
- Cache and manifest persistence are separate transactions.
- Final media publication cannot be atomically combined
  with manifest completion.
- No cross-process locking or power-loss durability guarantee.
- Ambiguous cache media validation errors propagate.
- Job-owned intermediates can increase disk usage.
- No-cache mode retains artifacts without shared cache reuse.
- Complete CLI configuration and presentation remain
  within T028 through T030.

## Phase G: T028 Application Configuration Contract

Status: Implemented and verified.

### Configuration Boundary

Configuration is trusted operator input, never storyboard data.

Introduce an immutable, strictly validated ApplicationSettings
model in config.py.

Configuration construction must not create directories,
execute subprocesses or access external services.

Settings are supplied explicitly by the caller. Automatic
environment variable and dotenv loading are outside this task.
Existing controlled PATH discovery remains supported.

### Project Layout

Introduce a validated ProjectLayout and local filesystem
initialization adapter.

Default layout:

- project_root: explicitly supplied local directory
- asset_root: project_root/assets
- output_root: project_root/output
- cache_root: project_root/.cache
- jobs_root: cache_root/jobs

Directory names are single safe path components.

Asset, output and cache roots must be distinct, including
case-insensitive comparison on Windows.

The project and asset roots must already exist.

Render initialization may create missing output, cache and
jobs directories only after layout preflight succeeds.

Validation dependency construction is read-only and requires
existing project, asset and output roots.

Missing input directories must not be created automatically.

Reject network paths, traversal, reserved Windows names,
symbolic links and detectable reparse points.

Inspect existing ancestors before creating directories.

No existing file or directory may be overwritten.

Directory creation is not a multi-directory atomic transaction.

### Local Tool Configuration

Optional explicit absolute FFmpeg and FFprobe executable paths
are accepted from trusted operator settings.

FFmpegDiscovery remains responsible for executable verification
and controlled PATH lookup.

Discovery does not execute subprocesses.

Default probe, decode, render and composition operation
timeouts are 120 seconds.

Timeouts must be finite positive numbers, excluding booleans.

Timeout configuration applies to individual media operations,
not the entire render job.

Existing internal tool-identity inspection limits remain
unchanged unless explicitly extended in a later task.

### Output Profile

Reuse the existing immutable OutputProfile domain model.

Keep fixed 1920x1080, 24 FPS, H.264, yuv420p and
48 kHz stereo AAC delivery parameters.

Allow existing validated CRF and encoder preset settings.

Cache use and overwrite authorization remain per-request
RenderRequest options rather than implicit global switches.

### Dependency Construction

Introduce a CLI-independent composition root in bootstrap.py.

Provide separate dependency construction functions:

- build_validation_dependencies
- build_render_dependencies
- build_inspection_dependencies

Validation construction must not discover executables
or create persistent cache state.

Render construction must wire the existing verified
production adapters into RenderService.

Inspection construction must not require project layout
or initialize project directories.

Reuse one ProcessRunner within each media dependency graph.

Do not use global mutable service instances.

Dependency construction must not start rendering.

### Acceptance Requirements

- Strict settings validation and immutability.
- No filesystem writes during settings construction.
- Safe layout preflight and render directory initialization.
- Existing input and output protection.
- Explicit executable override behavior.
- Timeout propagation to configured media adapters.
- Read-only validation dependency construction.
- Project-independent media inspection construction.
- Real local FFmpeg rendering using production factory.
- Existing regression suite remains passing.

### Scope Limitations

No CLI commands or entry-point changes in T028.
No model downloads, cloud services or external API calls.
No automatic dotenv loading.
No cross-process locking.
No hostile concurrent filesystem mutation guarantee.
No new cache eviction or retention policy.

### T028 Implementation and Verification Evidence

Baseline Git checkpoint: 0811b4f.

Implemented production components:

- config.py
- bootstrap.py
- infrastructure/project_layout.py

Configuration behavior:

- Immutable ApplicationSettings, ToolSettings and TimeoutSettings.
- Explicit operator-controlled configuration.
- No automatic environment or dotenv configuration loading.
- Validated local executable overrides.
- Finite positive operation timeouts.
- Reuse of the immutable OutputProfile domain model.
- Default output profile remains 1920x1080 at 24 FPS.

Filesystem behavior:

- Existing project and asset roots required.
- Safe output, cache and jobs directory initialization.
- Directory overlap rejection.
- Symbolic link and detectable reparse point rejection.
- Windows junction rejection.
- Existing output preservation.
- Read-only validation layout preparation.

Production dependency construction:

- build_validation_dependencies.
- build_inspection_dependencies.
- build_render_dependencies.
- Shared ProcessRunner within each media dependency graph.
- Independent dependency graphs across factory calls.
- No rendering or subprocess execution during construction.
- Timeout propagation to configured media operations.
- Actual production RenderService construction.

Permanent tests added: 175.

- Unit tests: 173 passed.
- Integration tests: 2 passed.
- Combined T028 acceptance: 175 passed.
- Full project regression: 3432 passed.
- Failures: 0.
- Errors: 0.
- Skipped: 0.
- JUnit elapsed seconds: 407.937.
- Project coverage: 96.74 percent.
- Configuration coverage: 100.00 percent.
- Bootstrap coverage: 100.00 percent.
- Project layout coverage: 87.31 percent.
- Ruff formatting: 143 files passed.
- Mypy: 49 source files passed.
- Git diff check passed.

Real local integration verified:

- Storyboard and asset validation without FFmpeg discovery.
- Production factory cold-cache rendering.
- Cache reuse after constructing an independent dependency graph.
- Persistent job manifest preservation.
- Project-independent media inspection and decoding.
- Transient workspace cleanup.

Machine-readable evidence:

- output/phase-g/t028-pytest.xml
- output/phase-g/t028-coverage.json
- output/phase-g/t028-acceptance.json

The acceptance report contains SHA-256 hashes of its
original pytest and coverage reports.

Known limitations:

- Validation construction requires an existing output root.
- Inspection construction requires both FFmpeg and FFprobe.
- Explicit settings do not automatically load environment variables.
- OutputProfile must be passed explicitly to RenderRequest.
- Directory initialization is not a multi-directory transaction.
- Internal tool identity inspection timeouts remain unchanged.
- Trusted sequential local execution is assumed.
- No hostile concurrent filesystem mutation guarantee.
- CLI commands and entry points remain in T029 and T030.

## Phase G: T029 CLI Commands Contract

Status: Implemented and verified.

### Interface Boundary

Implement a Typer application in interfaces/cli.py.

Use Rich for readable local terminal output.

CLI commands must delegate to existing application services
and the verified production composition root.

Do not duplicate rendering, asset validation, cache or
manifest persistence logic.

Importing the CLI module must not initialize directories,
discover executables or execute subprocesses.

### Storyboard Loading

Introduce a dedicated local storyboard loading adapter.

Accept explicitly selected local JSON storyboard files.

Require regular readable files.
Reject symbolic links, detectable reparse points,
network paths and unsafe file types.

Apply a bounded input size of 4 MiB.

Decode UTF-8 JSON and reject duplicate object keys
and non-standard non-finite JSON constants.

Validate the parsed document using the existing strict
Storyboard domain model.

Do not load remote schemas or access external resources.

The storyboard file is an explicitly selected operator
input. Its asset references remain constrained by the
existing authorized asset root policy.

### Validate Command

validate STORYBOARD --project-root PATH

Load and validate the storyboard.

Construct only validation dependencies.

Validate all referenced assets.

Display storyboard ID, title, shot count, total frame
count, duration and successful validation status.

Do not initialize output directories, persistent cache
or job state.

The configured project, asset and output roots must
already exist under the current T028 contract.

### Render Command

render STORYBOARD --project-root PATH --output NAME.mp4

Optional flags:

- --overwrite
- --no-cache

Use ApplicationSettings and build_render_dependencies.

Pass the configured OutputProfile explicitly into
RenderRequest.

Default to cache enabled and overwrite disabled.

Do not convert the output name into an unrestricted
absolute path.

Pass output authorization to RenderService.

Display real RenderProgress events and final RenderResult
information.

Do not report success before RenderService returns.

### Inspect Command

inspect VIDEO

Construct project-independent inspection dependencies.

Inspect local supported media with frame counting enabled.

Display container metadata and available video and audio
stream properties.

Unknown or unavailable metadata must not be fabricated.

Inspection is not a claim of full decode validation.

### Output Presentation

Use literal-safe rendering of untrusted storyboard titles,
shot identifiers, file paths and metadata.

Use bounded, readable progress output.

Do not expose environment secrets.

Keep the CLI usable in redirected and non-interactive
terminal sessions.

### Acceptance

Test command parsing using Typer CliRunner.

Verify dependency construction and service delegation.

Verify strict storyboard loading and malformed input
rejection.

Verify cache and overwrite flag forwarding.

Verify validation does not discover media executables.

Verify inspection requires no project layout.

Verify real local FFmpeg rendering through the CLI app.

### Scope Limitations

T029 implements command behavior and presentation.

Centralized exception-to-exit-code mapping, interrupt
handling and installed/module entry points belong to T030.

No external APIs or cloud services.

No automatic environment or dotenv configuration loading.

No interactive prompts or destructive default actions.

### T029 Implementation and Verification Evidence

Baseline Git checkpoint: 54453a7.

Implemented production modules:

- infrastructure/storyboard_loader.py
- interfaces/cli.py

Storyboard loading:

- Explicit local JSON file selection.
- Maximum input size of 4 MiB.
- UTF-8 and UTF-8 BOM support.
- Duplicate JSON object key rejection.
- Non-standard JSON constant rejection.
- Strict Storyboard domain validation.
- Regular file and filesystem identity checks.
- Symbolic link and detectable reparse point rejection.
- Windows reserved filename rejection.
- Unsafe path component and alternate data stream rejection.
- Source storyboard preservation.

CLI functionality:

- Typer application with validate, render and inspect commands.
- Rich terminal presentation.
- Read-only storyboard and asset validation.
- Production dependency construction through bootstrap.
- Real RenderService orchestration.
- Explicit OutputProfile forwarding.
- Cache enabled by default.
- Overwrite disabled by default.
- Explicit --overwrite authorization.
- Explicit --no-cache behavior.
- Actual RenderProgress event reporting.
- Final RenderResult presentation.
- Project-independent local media inspection.
- Frame counting and available stream metadata display.

Terminal presentation safety:

- Literal Rich Text rendering.
- Non-printable character escaping.
- Terminal escape sequence neutralization.
- Storyboard title and shot identifier sanitization.
- Warning message sanitization.
- Printable Unicode text preservation.

Permanent tests added: 115.

- Unit tests: 113 passed.
- Security tests: 40 passed, included in unit tests.
- Real integration tests: 2 passed.
- Final targeted acceptance: 115 passed.
- Full project regression: 3547 passed.
- Failures: 0.
- Errors: 0.
- Skipped: 0.
- JUnit elapsed seconds: 446.834.
- Project coverage: 96.68 percent.
- CLI coverage: 99.15 percent.
- Storyboard loader coverage: 90.91 percent.
- Ruff formatting: 149 files passed.
- Mypy: 51 source files passed.
- Git diff check passed.

Real CLI integration evidence:

- Three-shot synthetic storyboard.
- Total duration: 3 seconds.
- Total frames: 72.
- Resolution: 1920x1080.
- Frame rate: 24 FPS.
- Video codec: H.264.
- Pixel format: yuv420p.
- Audio codec: AAC.
- Audio sample rate: 48000 Hz.
- Audio channels: 2.
- Cold-cache rendering: 13.058 seconds.
- Warm-cache rendering: 6.881 seconds.
- No-cache rendering: 12.855 seconds.
- Authorized overwrite: 6.758 seconds.
- Warm-cache reuse: three hits, zero newly rendered shots.
- Existing output rejected without overwrite authorization.
- Historical manifest preservation verified.
- Transient workspace cleanup verified.
- Output media inspection and complete decoding verified.

Machine-readable evidence:

- output/phase-g/t029-pytest.xml
- output/phase-g/t029-coverage.json
- output/phase-g/t029-acceptance.json

The acceptance report records SHA-256 hashes of the
original test reports and all six new production and
test files. These hashes were rechecked before closure.

Known limitations:

- Centralized exception-to-exit-code mapping belongs to T030.
- Installed and module entry points belong to T030.
- Operation cancellation and interrupt presentation belong to T030.
- Inspection reports metadata and is not full decode validation.
- Validation requires existing project, asset and output roots.
- Benchmark results apply to short synthetic media only.
- Human cinematic quality acceptance is not established.
- Trusted sequential local execution is assumed.
- No hostile concurrent filesystem mutation guarantee.

## Phase G: T030 CLI Runtime Contract

Status: Implemented and verified.

### Runtime Boundary

Preserve the existing Typer command application.

Introduce a centralized CLI runtime that invokes the
application and translates operation failures into
documented process exit codes.

Keep rendering, validation, cache and manifest logic
inside their existing application and infrastructure layers.

### Exit Codes

- 0: successful execution or explicit help.
- 1: general operation or unexpected internal failure.
- 2: invalid arguments, storyboard, assets or configuration.
- 3: missing or invalid local dependencies.
- 4: existing output without overwrite authorization.
- 5: local process timeout.
- 6: output committed but job completion persistence failed.
- 130: operator cancellation or keyboard interruption.

Specific exception types must take precedence over
their general parent exception classes.

### Error Presentation

Write application errors to stderr.

Use literal terminal-safe text.

Escape non-printable characters in externally derived
error messages.

Do not display raw tracebacks for ordinary CLI failures.

Unexpected internal exceptions receive a generic message
rather than an unrestricted exception dump.

Output protection messages must explain explicit
overwrite authorization.

### Publication Boundary

OutputCommittedError must not be presented as a
failed media publication.

Report the published output path and job identifier.

Advise the operator to inspect the existing output
before retrying.

Do not delete or automatically overwrite published output.

### Cancellation

Map ProcessCancelledError and KeyboardInterrupt
to exit code 130.

Handle Typer abort behavior consistently.

Reuse existing production cancellation and manifest
persistence behavior.

Do not promise that every interruption occurs before
the output publication boundary.

### Entry Points

Support both invocation forms:

- python -m ai_film_studio
- ai-film-studio

Both invocation forms must use the same runtime boundary.

Importing the package or CLI modules must not execute
commands, create directories or discover executables.

### Acceptance

Verify all documented exit codes.

Verify terminal-safe stderr presentation.

Verify output protection and committed-output warnings.

Verify module and installed console entry points.

Verify actual subprocess help, validation, rendering
and inspection.

Assess real operator interruption on Windows.

Preserve the existing T029 command tests.

Execute the complete project regression suite.

### Limitations

No automatic retry or overwrite.
No changes to rendering algorithms.
No new cloud or network dependencies.
No operating-system sandbox.
No guarantee against forced process termination.
No cross-process transaction guarantee.

### T030 Implementation and Verification Evidence

Baseline Git checkpoint: a53f212.

Implemented production modules:

- interfaces/cli_errors.py
- interfaces/cli_runtime.py
- __main__.py

Updated production module:

- __init__.py

Public CLI exit codes:

- 0: successful execution or explicit help.
- 1: general operation or unexpected internal failure.
- 2: invalid arguments, storyboard, assets or configuration.
- 3: missing or invalid dependency.
- 4: existing output without overwrite authorization.
- 5: process timeout.
- 6: verified output committed but job persistence failed.
- 130: operator cancellation or keyboard interruption.

Runtime behavior:

- Central exception classification.
- Specific exceptions take precedence over parent types.
- Terminal-safe error messages.
- Literal Rich stderr presentation.
- Bounded externally derived error text.
- Generic presentation of unexpected internal exceptions.
- Actionable output protection messages.
- Distinct committed-output warning.
- Existing production cancellation behavior preserved.
- No automatic retry or overwrite.

Typer compatibility:

- Verified against installed Typer 0.29.3.
- Public Typer Exit and Abort exceptions.
- Vendored UsageError and NoArgsIsHelpError exceptions.
- Explicit help returns exit code zero.
- No-arguments help returns exit code two.
- No additional Click dependency installed.
- Existing dependency lock preserved.

Entry points:

- python -m ai_film_studio
- ai-film-studio

Both entry points use the same production runtime.

Importing the package and CLI modules does not execute
CLI commands or initialize project directories.

Permanent tests added: 96.

- Unit tests: 88 passed.
- Real subprocess integration tests: 8 passed.
- Combined T029 and T030 CLI acceptance: 211 passed.
- Full project regression: 3643 passed.
- Failures: 0.
- Errors: 0.
- Skipped: 0.
- JUnit elapsed seconds: 439.036.
- Project coverage: 96.65 percent.
- CLI error coverage: 100.00 percent.
- CLI runtime coverage: 97.30 percent.
- CLI command coverage: 99.15 percent.
- Ruff formatting: 155 files passed.
- Mypy: 54 source files passed.
- Git diff check passed.

Real subprocess integration verified:

- Module and installed entry point help.
- Invalid command exit codes.
- Import side-effect checks.
- Missing FFmpeg dependency handling.
- Invalid storyboard handling.
- Real local two-second MP4 production.
- Media metadata inspection and decoding.
- Existing output protection.
- Unsafe output path rejection.
- Historical job manifest preservation.
- Transient workspace cleanup.

Real Windows Ctrl+C acceptance:

- Manual interruption during FFmpeg execution.
- Process exit code: 130.
- Cancellation checks: five of five passed.
- Job ID: job-e53c5eba12cb47aa9d02b9081511bd3d.
- Persisted job status: cancelled.
- Completed shots: zero.
- Persistent cached artifacts: zero.
- Final output was not published.
- Transient workspace was removed.

The manual cancellation test is not included in the
automated regression test count.

Machine-readable evidence:

- output/phase-g/t030-pytest.xml
- output/phase-g/t030-coverage.json
- output/phase-g/t030-acceptance.json

All five referenced acceptance evidence hashes and
all seven changed production and test file hashes
were verified before task closure.

Known limitations:

- Typer vendored exception APIs are version-sensitive.
- Timeout and committed-output exit codes were verified
  through controlled unit tests.
- Manual cancellation occurred before the first completed shot.
- Completed artifact recovery remains in T033.
- Forced process termination was not tested here.
- Trusted sequential local execution is assumed.
- No operating-system sandbox or cross-process transaction
  guarantee is provided.

## Phase H: T031 Deterministic Fixture Contract

Status: Implemented and verified.

### Purpose

Generate repeatable local media inputs for the
60-second technical pilot storyboard.

Preserve the existing canonical pilot storyboard.

Create generated project variants without modifying
the canonical storyboard or existing media.

### Image Fixtures

- Six distinct RGB PNG images.
- Source resolution: 960x540.
- Fixed geometric patterns and color palettes.
- Visible asymmetric reference geometry.
- No random numbers, timestamps or external assets.
- No system font dependencies.
- No GPU or AI image generation required.

### Audio Fixtures

- Classic PCM WAV files.
- Signed 16-bit samples.
- Fixed integer-generated low-amplitude test tones.
- Mono and stereo input coverage.
- Sample rates: 24000, 44100 and 48000 Hz.
- Full-duration and short-duration audio coverage.
- Missing audio coverage for automatic silence.
- No external audio assets or TTS dependencies.

### Generated Pilot Variant

- Preserve storyboard identity and shot order.
- Preserve six shots of 240 frames each.
- Preserve original camera motion settings.
- Assign deterministic WAV sources to four shots.
- Leave two shots without audio sources.
- Total duration remains 60 seconds at 24 FPS.

### Reproducibility

Provide a reusable local fixture generation script.

Generate two independent project directories and
compare media and storyboard SHA-256 hashes.

Record relative paths, file sizes and SHA-256 hashes.

Byte-identical reproduction is required in the current
locked local software environment.

### Storage and Safety

Generated projects remain under ignored output storage.

The generator must not overwrite existing projects.

Keep generator source and permanent tests in Git.

Require no downloads, paid APIs or network access.

### Acceptance

- Generated storyboard passes strict domain validation.
- All image and audio assets pass production validation.
- WAV metadata and sample counts match the contract.
- Independent generations produce matching file hashes.
- Existing canonical storyboard remains unchanged.
- Existing generated project is not overwritten.
- Ruff, Mypy and permanent tests pass.

### Scope

T031 creates technical test inputs, not cinematic artwork.

Actual 60-second film rendering belongs to T032.
Recovery acceptance belongs to T033.
Offline execution acceptance belongs to T034.

### T031 Implementation and Verification Evidence

Baseline Git checkpoint: 7242cba.

Implemented developer tool:

- scripts/generate_pilot_fixtures.py

Permanent test module:

- tests/unit/test_pilot_fixtures.py

Verified fixture profile:

- Six distinct RGB PNG images.
- Source resolution: 960x540.
- Four signed 16-bit PCM WAV sources.
- Mono and stereo source coverage.
- Sample rates: 24000, 44100 and 48000 Hz.
- Full-length and short-duration source audio.
- Two shots with no source audio.
- Six shots of 240 frames each.
- Total duration: 1440 frames, 60 seconds at 24 FPS.

Canonical storyboard preservation:

- Storyboard ID and title preserved.
- Shot identity, order and duration preserved.
- Original image paths preserved.
- Original camera motions preserved.
- Audio references assigned only to generated variants.
- Original canonical storyboard remains unchanged.

Reproducibility acceptance:

- Two independently generated pilot projects.
- Eleven matching source files.
- Byte-identical fixture manifests.
- Matching SHA-256 hashes and file sizes.
- All assets passed production validation.
- Real CLI storyboard validation passed.
- Existing project regeneration rejected.
- All twelve existing project files preserved.
- Validation did not initialize a cache.

Quality acceptance:

- Permanent fixture tests: 25 passed.
- Combined acceptance: 138 passed.
- Failures, errors and skipped tests: zero.
- Generator coverage: 87.42 percent.
- Ruff formatting: 157 files passed.
- Mypy: 55 source files passed.
- Git diff check passed.

Generated project locations:

- output/phase-h/pilot-primary-0403d79e
- output/phase-h/pilot-reproduction-e31371b1

Machine-readable evidence:

- output/phase-h/t031-pytest.xml
- output/phase-h/t031-coverage.json
- output/phase-h/t031-pilot-projects.json
- output/phase-h/t031-acceptance.json

All five referenced evidence hashes, three source
hashes and eleven generated source file hashes
were verified before task closure.

Known limitations:

- Fixtures are synthetic technical test inputs.
- Audio contains test tones rather than speech.
- Reproducibility is verified in the locked environment.
- Generator assumes trusted sequential local storage.
- Generator is not an operating-system sandbox.
- Developer CLI error presentation may include tracebacks.
- Coverage does not include every entry point branch.
- Full project regression is deferred to T035.
- Actual pilot rendering remains in T032.

## Phase H: T032 Pilot Rendering Contract

Status: Implemented and verified.

### Input

- Use the verified T031 primary pilot project.
- Preserve all eleven fixture source files.
- Preserve the original fixture manifest.
- Start without an existing render cache.
- Use six shots of 240 frames each.

### Execution

- Use the production CLI validate command.
- Use the production CLI render command.
- Use default output protection.
- Do not authorize overwrite.
- Use the default production rendering profile.
- Record CLI execution time and exit code.
- Preserve a complete render transcript.

### Final Media Acceptance

- MP4 container.
- Exactly one video and one audio stream.
- H.264 video at 1920x1080.
- Constant 24 FPS.
- Exactly 1440 decoded video frames.
- YUV420P pixel format.
- AAC stereo audio at 48000 Hz.
- Exact 60-second audio presentation timeline.
- Expected presentation sample count: 2880000 per channel.
- Full media decoding must succeed.
- Production final media verification must succeed.

### Audio Content Acceptance

- Preserve all four expected test-tone regions.
- Verify both missing-audio regions are silent.
- Verify short source audio is padded with silence.
- Allow codec boundary effects around transitions.
- Inspect interior regions separately from boundaries.

### Job Acceptance

- Exactly one completed pilot render job.
- Six completed shots and six artifact records.
- Initial render contains zero cache hits.
- Six persistent verified cache artifacts.
- Job output path matches the published MP4.
- Transient workspace is removed.
- Record final output size and SHA-256 hash.

### Human Acceptance

- Open the produced film locally.
- Verify all six shots play in storyboard order.
- Observe static, zoom and pan behavior.
- Listen to test-tone and silence regions.
- Check for unexpected playback interruptions.
- Record the operator's actual observations.

### Scope

This is a synthetic technical acceptance film,
not an AI-generated cinematic production.

T033 handles cache reuse and recovery.
T034 handles offline and protection acceptance.
T035 handles final feature acceptance.

### T032 Implementation and Verification Evidence

Baseline Git checkpoint: 4f087fd.

Technical pilot: The Last Signal.
Storyboard ID: pilot-001.

Execution used the production CLI without overwrite
authorization and without an existing render cache.

Verified final output:

- Duration: 60 seconds.
- Video frames: exactly 1440.
- Resolution: 1920x1080.
- Frame rate: 24 FPS.
- Video codec: H.264.
- Pixel format: yuv420p.
- Audio codec: AAC.
- Sample rate: 48000 Hz.
- Audio channels: two.
- Presentation samples per channel: 2880000.
- Decoded samples per channel: 2880000.
- Output file size: 4755417 bytes.
- Output SHA-256: 62837fc37f6521d3f8a9e33f459b848a776066d3e839356f33c43dae205c5bb4.

Production pipeline acceptance:

- Complete storyboard and asset validation passed.
- Six shots rendered successfully.
- Video and audio composition passed.
- Production final verification passed.
- Atomic final publication passed.
- CLI process exit code zero.
- Independent video track verification passed.
- Independent audio track verification passed.
- Independent full media decode passed.

Job and artifact acceptance:

- Job ID: job-ffa0d7669e174b1988d4a1c37446f17a.
- Job status: completed.
- Six completed shots.
- Six persistent verified cache artifacts.
- Zero initial cache hits.
- Completed manifest preserved.
- Transient workspace removed.
- Eleven fixture sources preserved.
- Original fixture manifest preserved.

Human playback acceptance: eight of eight passed.

- Complete playback.
- Correct storyboard shot order.
- Smooth zoom and pan motion.
- Correct static camera behavior.
- Audible test-tone regions.
- Expected silent regions.
- No unexpected freezing or visible corruption.

Human playback evidence is operator-reported.

Automatic audio content acceptance:

- Eight of eight measured regions passed.
- Four active test-tone regions.
- Four silence or padding regions.
- Total scheduled test-tone duration: 34 seconds.
- Total scheduled silence duration: 26 seconds.
- Both channels verified independently.
- Every measured silence region had zero RMS.
- Region measurements excluded 250 ms at each boundary.

Cold render benchmark:

- End-to-end CLI render seconds: 110.783.
- Average end-to-end FPS: 12.998.
- Real-time factor: 1.846383.
- Rendered shots: six.
- Cache hits: zero.

Machine-readable acceptance:

- output/phase-h/t032-render-execution.json
- output/phase-h/t032-media-verification.json
- output/phase-h/t032-human-playback.json
- output/phase-h/t032-audio-acceptance.json
- output/phase-h/t032-final-verification.json
- output/phase-h/t032-acceptance.json

All nine referenced source report hashes were verified.

No production source changes or additional permanent
tests were required for T032.

Known limitations:

- Synthetic technical pilot, not AI cinematic production.
- Benchmark excludes AI image generation, TTS and upscale.
- Human acceptance is operator-reported.
- Audio content checks exclude codec boundary regions.
- Independent final track verification does not reproduce
  deleted source composition intermediates.
- Warm-cache and recovery acceptance remains in T033.
- Full project regression remains scheduled for T035.

## Phase H: T033 Cache and Recovery Contract

Status: Implemented and verified.

### Baseline

Use the verified T032 60-second technical pilot.
Reference cold render duration: 110.783 seconds.

Preserve the original pilot film, source fixtures,
completed job manifest and acceptance evidence.

### Warm Cache Acceptance

- Reuse all six verified cached artifacts.
- Render zero new shots.
- Produce a separately named verified MP4.
- Record end-to-end execution time.
- Compare cold and warm render performance.
- Verify final video and audio timelines.

### Selective Invalidation

- Use an isolated project with copied cache entries.
- Modify exactly one source image.
- Reuse five unaffected cached artifacts.
- Render exactly one changed shot.
- Verify that the changed shot receives a new cache key.
- Preserve the original pilot project.

### Cache Corruption Recovery

- Use an isolated project with copied cache entries.
- Corrupt exactly one cached media artifact.
- Detect the artifact integrity mismatch.
- Quarantine the corrupted entry.
- Regenerate exactly one shot.
- Reuse the remaining five valid entries.
- Verify the regenerated artifact and final output.

### Interrupted Job Recovery

- Use a separate initially uncached project.
- Interrupt rendering after at least one completed shot.
- Record actual exit code and cancelled job state.
- Preserve completed verified cached artifacts.
- Prevent publication of an incomplete final film.
- Retry through the supported production interface.
- Reuse all eligible completed artifacts.
- Render only remaining shots.
- Preserve the historical cancelled manifest.
- Verify the recovered final film.

### Final Acceptance

- Verify 1440 video frames at 24 FPS.
- Verify 1920x1080 H.264 video.
- Verify AAC stereo at 48000 Hz.
- Verify 2880000 audio presentation samples per channel.
- Verify successful full media decoding.
- Record execution times and cache statistics.
- Preserve original pilot and evidence hashes.

### Scope

Cache reuse is content-based and validated before reuse.
Recovery must not silently trust corrupt media.

No cross-process locking or forced-termination guarantee
is implied by this acceptance contract.

Full project regression remains scheduled for T035.

### T033 Functional Acceptance Evidence

Baseline Git checkpoint: 81a41c9.

All functional cache and recovery scenarios passed.

#### Measured Benchmark

| Scenario | Seconds | Cache hits | Rendered shots | Speedup | Time reduction |
|---|---:|---:|---:|---:|---:|
| cold | 110.783 | 0 | 6 | 1.000000 | 0.00% |
| warm | 75.037 | 6 | 0 | 1.476378 | 32.27% |
| changed | 76.949 | 5 | 1 | 1.439694 | 30.54% |
| corrupt | 76.354 | 5 | 1 | 1.450913 | 31.08% |
| recovery | 98.300 | 2 | 4 | 1.126989 | 11.27% |

#### Warm Cache

- Six of six cached artifacts reused.
- Zero new shot renders.
- Identical content keys across separate project roots.
- Byte-identical final MP4.

#### Selective Invalidation

- Only shot-003 image source changed.
- Five unaffected cache entries reused.
- Exactly one shot regenerated.
- Only the changed shot received a new cache key.
- Old cache entry preserved.
- Seven valid cache entries retained.

#### Corruption Recovery

- One byte changed without changing artifact size.
- Only shot-004 required regeneration.
- Five valid entries reused.
- Corrupted entry quarantined.
- Original cache keys preserved.
- Six valid entries restored.
- Recovered MP4 was byte-identical to the original.

#### Interrupted State and Recovery

- Real Windows Ctrl+C interruption.
- Two completed shots and 480 frames preserved.
- Two persistent cached artifacts fully decoded.
- Cancelled job state persisted.
- Incomplete final MP4 was not published.
- Transient workspace removed.
- Retry created a new render job.
- Both completed cached artifacts reused.
- Exactly four remaining shots rendered.
- Historical cancelled manifest preserved.
- Completed job manifest verified.
- Recovered output was byte-identical to the original.

All completed scenario films passed media inspection
and full decoding with 1440 video frames and 2880000
audio presentation samples per channel.

Original T032 project and acceptance evidence preserved.

#### Evidence Exception

The actual T033 interrupted process exit code was
not captured because PowerShell Ctrl+C interrupted
the recording commands.

No exit code has been inferred or fabricated.

T030 independently verified actual cancellation exit
code 130. That result does not establish the exit
code of the T033 interrupted process.

T033 functional recovery acceptance is complete.
The original exit-code recording criterion remains
an explicit evidence exception.

#### Evidence

output/phase-h/t033-acceptance.json

Verified source report count:
19.

No permanent tests or production source changes
were added during T033.

#### Limitations

- Recovery uses a new job and validated content cache.
- No separate CLI resume command is available.
- Forced termination and power loss were not tested.
- Concurrent writers are outside the accepted scope.
- Benchmark excludes AI image generation, TTS and upscale.
- Recovery time excludes processing before interruption.

### T033 Final Acceptance Resolution

The previously documented exit-code evidence
exception was resolved through a separate real
Windows cancellation test.

Supplementary cancellation acceptance:

- Independent uncached pilot project.
- Renderer launched in a separate Windows console.
- Real operator Ctrl+C interruption.
- Actual process return code: 130.
- Cancelled job manifest persisted.
- One completed shot and 240 frames preserved.
- Completed artifact hash and size verified.
- Full artifact decoding passed.
- Incomplete final MP4 was not published.
- Transient workspace removed.
- Earlier T033 evidence preserved.

The first T033 interruption exit code remains unknown.
The supplementary result is independent evidence
and is not attributed to the first process.

All T033 functional acceptance scenarios passed.
All acceptance criteria are now satisfied through
the combined functional and supplementary tests.

Final machine-readable evidence:

- output/phase-h/t033-acceptance.json
- output/phase-h/t033-supplementary-acceptance.json
- output/phase-h/t033-final-acceptance.json

All 24 referenced final evidence hashes verified.

No production source changes or additional
permanent tests were required for T033.

Full project regression remains scheduled for T035.

## Phase H: T034 Offline and Protection Contract

Status: Implemented and verified.

### Invalid Input Acceptance

Use the production CLI and isolated local fixtures.

Reject:

- Malformed JSON.
- Duplicate shot identifiers.
- Non-integer frame counts.
- Unsupported camera motion.
- Missing image sources.
- Invalid image contents.
- Missing audio sources.
- Audio exceeding shot duration.
- Asset path traversal.
- Remote asset URLs.
- Output path traversal.

Invalid input must produce exit code 2.

Invalid input must not publish a final film.
The original valid fixtures must remain preserved.

### Output Protection Acceptance

- Use an isolated project and a valid existing MP4.
- Reject unauthorized replacement with exit code 4.
- Preserve the existing output SHA-256 hash.
- Preserve the existing output file size.
- Do not create a render job for protected output.
- Allow replacement only with explicit overwrite.
- Verify the authorized replacement media.
- Preserve the original T032 pilot project.

### Offline Acceptance

- Use an independent project with no render cache.
- Ensure required local dependencies are available.
- Disconnect external network connectivity manually.
- Record network adapter and route observations.
- Execute production CLI validation successfully.
- Execute production CLI cold rendering successfully.
- Verify the resulting MP4 and completed job.
- Reconnect networking after execution.
- Preserve the offline execution transcript.

### Offline Media Profile

- Six shots.
- Exactly 1440 video frames.
- Exactly 60 seconds.
- H.264 at 1920x1080 and 24 FPS.
- AAC stereo at 48000 Hz.
- 2880000 audio presentation samples per channel.
- Full decoding must succeed.
- Zero cache hits and six newly rendered shots.

### Scope and Limitations

Offline execution means successful rendering without
external network connectivity in the tested environment.

This does not establish an operating-system network
sandbox or prohibit every possible future network action.

No changes to firewall policies, system services or
network adapter configurations are automated.

Full project regression remains scheduled for T035.

### T034 Implementation and Verification Evidence

Baseline Git checkpoint: f60be79.

#### Invalid Input Acceptance

- Eleven invalid input scenarios rejected.
- All invalid operations returned exit code 2.
- Valid input revalidation passed.
- No unauthorized output was published.
- No escaped output was created.
- No render job was created by invalid operations.
- Original valid fixtures preserved.

#### Output Protection Acceptance

- Unauthorized overwrite rejected with exit code 4.
- Existing output hash, size and modification time preserved.
- All existing files preserved.
- No render job created for protected output.
- Authorized overwrite returned exit code zero.
- Explicit overwrite replaced the isolated MP4.
- Output SHA-256 changed as expected.
- Five cached shots reused.
- One changed shot rendered.
- Replacement metadata and full decoding passed.
- Original T032 pilot preserved.

#### Real Offline Execution

- Operator disconnected external connectivity.
- Wi-Fi and Ethernet were disconnected.
- Zero connected physical network adapters before execution.
- Zero connected physical network adapters after execution.
- Zero active default routes before execution.
- Zero active default routes after execution.
- Production validation exit code zero.
- Production cold render exit code zero.
- Production media inspection exit code zero.
- Empty-cache precondition verified.
- Operator reported six rendered shots and zero cache hits.
- Completed persistent job manifest verified.
- Six persistent cache artifacts fully decoded.
- Transient workspace removed.
- Eleven source fixtures preserved.

#### Offline Final Media

- Duration: exactly 60 seconds.
- Video: 1920x1080 H.264 at 24 FPS.
- Pixel format: yuv420p.
- Video frames: exactly 1440.
- Audio: AAC stereo at 48000 Hz.
- Audio presentation samples per channel: 2880000.
- Independent full decoding passed.
- Output file size: 4755417 bytes.
- Offline MP4 byte-identical to original pilot.

#### Measured Benchmark

- Original cold render: 110.783 seconds.
- Offline cold render: 113.997 seconds.
- Authorized overwrite: 93.140 seconds.
- Offline difference: 3.214 seconds.
- No causal network-performance claim is made.

#### PowerShell Execution Note

The initial script launch was blocked by execution
policy. The successful run used a separate PowerShell
process with a process-scoped execution policy.

No permanent execution policy changes were required.

#### Transcript Evidence Limitation

The original PowerShell transcript was preserved.

PowerShell Start-Transcript did not capture the native
Python CLI stdout in this execution.

The transcript retained wrapper progress markers,
successful exit codes and network observations.

Native shot statistics were supplied by the operator.
The empty-cache precondition and six completed cache
artifacts provide supporting persistent evidence.

The absence of native stdout is not treated as proof
of zero cache hits.

No missing stdout lines were fabricated or inserted
into the original transcript.

Functional offline acceptance is supported by actual
exit codes, before-and-after network observations,
operator-reported console output, persistent job state
and independent media verification.

The original transcript remains a partial record,
not a complete native process output archive.

#### Acceptance Evidence

- output/phase-h/t034-invalid-acceptance.json
- output/phase-h/t034-output-protection.json
- output/phase-h/t034-authorized-overwrite.json
- output/phase-h/t034-offline-acceptance.json
- output/phase-h/t034-acceptance.json

All 16 referenced final acceptance hashes verified.

#### Limitations

- Network observations were taken before and after execution.
- Continuous packet capture was not performed.
- This acceptance does not establish an OS network sandbox.
- Independent media decoding occurred after offline execution.
- Native CLI stdout was not captured in the transcript.
- Invalid output paths may initialize empty cache directories.
- AI generation, TTS and upscale are outside this renderer test.
- No production source changes or additional permanent tests.
- Full project regression remains scheduled for T035.

## Phase H: T035 Final Feature Acceptance Contract

Status: Implemented and verified.

### Regression Acceptance

- Execute the complete permanent pytest suite.
- Record actual collected and executed test counts.
- Expected test count: 3668.
- Investigate any unexpected collection difference.
- Require zero test failures.
- Require zero test errors.
- Report all skips and expected failures explicitly.
- Record JUnit XML and complete pytest output.
- Measure production statement and branch coverage.
- Preserve coverage JSON and HTML reports.
- Do not disable tests to obtain acceptance.

### Static Quality Acceptance

- Ruff lint must pass.
- Ruff formatting verification must pass.
- Strict Mypy verification must pass.
- Git diff verification must pass.
- Production source files must remain preserved
  unless an explicitly approved defect fix is required.

### Previous Acceptance Evidence

- Verify T031 deterministic fixture acceptance.
- Verify T032 pilot film production acceptance.
- Verify T033 cache and recovery acceptance.
- Verify T034 offline and protection acceptance.
- Preserve original evidence hashes.
- Preserve original pilot media and fixture sources.
- Preserve all previously documented evidence limitations.

### Benchmark Documentation

Record the measured 60-second pilot results for:

- Original cold rendering.
- Warm cache rendering.
- Selective cache invalidation.
- Cache corruption recovery.
- Interrupted job recovery.
- Authorized overwrite.
- Real offline cold rendering.

Include cache hit counts, newly rendered shot counts,
elapsed wall-clock times and applicable limitations.

### Requirements and Quickstart Acceptance

- Review every existing requirements checklist item.
- Verify the implemented feature against the approved
  specification and implementation plan.
- Review documented CLI examples against the actual CLI.
- Validate the local quickstart workflow.
- Document known limitations and deferred functionality.
- Do not mark unverified requirements as complete.

### Final Acceptance

- Produce a machine-readable final acceptance report.
- Record actual regression and static quality results.
- Record acceptance evidence references and hashes.
- Complete T035 only after acceptance gates pass.
- Complete the feature task checklist.
- Update applicable feature document status fields.
- Create the final protected Git checkpoint.

### Scope and Limitations

Feature 001 is the deterministic local audiovisual
renderer foundation.

Feature 001 does not implement AI image generation,
AI speech generation, generative video, upscaling,
external editor automation or a complete AI film studio.

Previously documented cache, cancellation, filesystem,
network isolation and evidence limitations remain valid.

The first T033 cancellation exit code remains unknown.
A separate real cancellation test verified exit code 130.

T034 native CLI stdout was not captured in the
PowerShell transcript. Actual wrapper exit codes,
operator-reported terminal statistics, persistent
artifacts and independent media verification support
the functional offline acceptance.

No unsupported performance or security guarantees
may be introduced during final documentation.


### T035 Final Verification Evidence

- Permanent regression: 3668 of 3668 tests passed.
- Failures, errors, skips and expected failures: zero.
- Statement coverage: 97.5316 percent.
- Branch coverage: 93.5578 percent.
- Combined coverage: 96.6543 percent.
- Static quality gates: four of four passed.
- Production source hashes: 55 preserved.
- Historical evidence references: 54 verified.
- HTML coverage files: 63 preserved.
- Benchmark scenarios: seven documented.
- Quickstart workflow: five commands passed.
- FFmpeg capabilities: fourteen verified.
- Windows paths containing spaces: production acceptance passed.
- Requirement traceability: 25 FR, 12 SC and 13 CL entries.

The final acceptance covers the implemented local renderer
within the tested development environment.

The structural JSON Schema and strict runtime validation
have documented differences. Runtime validation remains
authoritative.

Historical cancellation and transcript limitations remain
valid. No OS network sandbox, hostile filesystem guarantee,
concurrent cache writer guarantee or crash-durability
guarantee is established.

Long-film and photorealistic-source performance remain
unverified. AI generation is outside Feature 001.

Technical acceptance evidence:
output/phase-h/t035-technical-acceptance.json
