# Feature Specification: Local Video Renderer

**Feature Branch:** 001-local-renderer
**Created:** 2026-11-28
**Status:** Approved
**Version:** 1.2.0

## 1. Overview

The Local Video Renderer converts a structured storyboard and existing local media assets into a playable cinematic MP4 video.

This feature establishes the foundation of the AI Film Studio production engine.

No AI inference is required.

## 2. User Scenarios and Testing

### User Story 1 - Validate a Storyboard (Priority: P1)

As a content creator, I want to validate a storyboard before rendering so that invalid input does not waste production time.

Acceptance scenarios:

- Given a valid storyboard, when validation runs, then the application reports success.
- Given a missing image asset, when validation runs, then the application reports the missing file.
- Given an invalid shot duration, when validation runs, then rendering is rejected.
- Given duplicate shot identifiers, when validation runs, then rendering is rejected.
- Given malformed JSON, when validation runs, then an actionable error is returned.

### User Story 2 - Render Individual Shots (Priority: P1)

As a content creator, I want to render individual images into cinematic video clips.

Acceptance scenarios:

- Given a valid image, when a static shot is rendered, then a playable video clip is produced.
- Given a zoom-in or zoom-out instruction, when a shot is rendered, then the corresponding camera movement is applied.
- Given a horizontal pan instruction, when a shot is rendered, then the corresponding movement is applied.
- Given a valid shot duration, when rendering completes, then its video duration matches the expected frame count.

### User Story 3 - Include Local Audio (Priority: P1)

As a content creator, I want to include narration and dialogue in rendered shots.

Acceptance scenarios:

- Given a shot with a valid audio file, when rendering completes, then the clip contains that audio.
- Given a shot without audio, when rendering completes, then a silent audio track is generated.
- Given audio shorter than the shot duration, when rendering completes, then the remaining duration contains silence.
- Given audio longer than the shot duration, when validation runs, then the application reports a duration mismatch.

### User Story 4 - Compose a Complete Video (Priority: P1)

As a content creator, I want to combine all rendered shots into a single video.

Acceptance scenarios:

- Given multiple valid shots, when composition completes, then the output contains them in storyboard order.
- Given a 60-second storyboard, when rendering completes, then the output is a playable 60-second MP4.
- Given a successful render, when media validation runs, then the expected resolution, frame rate and codecs are verified.

### User Story 5 - Resume Interrupted Rendering (Priority: P2)

As a content creator, I want interrupted rendering to resume without repeating completed work.

Acceptance scenarios:

- Given valid cached clips, when rendering resumes, then those clips are reused.
- Given a corrupted cached clip, when rendering resumes, then only the affected clip is regenerated.
- Given changed shot parameters or assets, when rendering resumes, then the affected cache entry is invalidated.
- Given an interrupted render, completed valid clips remain available for the next run.

### User Story 6 - Protect Existing Files (Priority: P2)

As a content creator, I want the application to protect existing media and project files.

Acceptance scenarios:

- Given an existing output file, when rendering starts without overwrite authorization, then the operation is rejected.
- Given an unsafe output path outside the allowed output directory, when validation runs, then the path is rejected.
- Given a failed final render, any previously valid output must remain unchanged.

## 3. Functional Requirements

- FR-001: Accept a versioned JSON storyboard.
- FR-002: Validate required storyboard and shot fields.
- FR-003: Require unique shot identifiers.
- FR-004: Validate local media assets before rendering.
- FR-005: Support PNG and JPEG image inputs.
- FR-006: Support optional WAV audio inputs.
- FR-007: Support static, zoom-in, zoom-out, pan-left and pan-right camera movements.
- FR-008: Render shots sequentially.
- FR-009: Export video at 1920x1080 resolution.
- FR-010: Export video at 24 FPS.
- FR-011: Produce H.264 video in an MP4 container.
- FR-012: Produce a consistent AAC audio track in the final MP4.
- FR-013: Preserve storyboard shot order.
- FR-014: Preserve completed intermediate artifacts.
- FR-015: Reuse valid cached artifacts.
- FR-016: Invalidate outdated or corrupted cache entries.
- FR-017: Report rendering progress.
- FR-018: Return actionable errors on validation or rendering failure.
- FR-019: Support recovery after interrupted rendering.
- FR-020: Prevent unauthorized output overwrites.
- FR-021: Validate final media metadata.
- FR-022: Execute without external network requests.
- FR-023: Support entirely local CPU-based rendering.
- FR-024: Validate filesystem boundaries.
- FR-025: Produce final output using atomic file operations.

## 4. Domain Constraints

- Shot identifiers must be unique within a storyboard.
- Shot durations must be positive integer frame counts.
- The duration_frames field defines exact timing at 24 FPS.
- Image paths must reference valid local image files within the configured asset root.
- Audio paths must reference valid local WAV files within the configured asset root.
- Relative paths must be resolved against a documented project root.
- Unsupported camera movements must be rejected.
- Missing audio must not prevent rendering.
- The renderer must not distort the original image aspect ratio.

## 5. Edge Cases

- Empty storyboard.
- Malformed JSON.
- Missing required fields.
- Duplicate shot identifiers.
- Zero or negative duration.
- Non-finite duration values.
- Unsupported image format.
- Corrupted image or audio.
- Audio longer than shot duration.
- Missing FFmpeg executable.
- Missing FFprobe executable.
- Insufficient disk space.
- Interrupted subprocess.
- Invalid cache metadata.
- Corrupted intermediate clips.
- Existing output file.
- Unsafe filesystem paths.

## 6. Success Criteria

- SC-001: A valid 60-second storyboard produces a playable MP4.
- SC-002: Final resolution is exactly 1920x1080.
- SC-003: Final frame rate is 24 FPS.
- SC-004: Final video contains exactly 1440 frames for a 60-second storyboard.
- SC-005: Final video uses H.264 and AAC.
- SC-006: Invalid input is rejected before rendering begins.
- SC-007: Valid cached clips are reused during recovery.
- SC-008: Corrupted clips are regenerated.
- SC-009: Existing output files are protected by default.
- SC-010: No external network calls occur during rendering.
- SC-011: All mandatory acceptance tests pass.
- SC-012: The renderer operates on the target Windows environment.

## 7. Assumptions

- FFmpeg and FFprobe are installed and accessible through PATH.
- The user provides local media assets.
- Sufficient disk space is available for intermediate artifacts.
- The initial feature does not require GPU inference.
- Final cinematic quality is subject to human review.

## 8. Out of Scope

- Ollama integration.
- AI screenplay generation.
- AI storyboard generation.
- ComfyUI integration.
- AI image generation.
- Text-to-speech generation.
- Character consistency.
- AI-generated full-motion video.
- CapCut integration.
- REST API.
- Graphical user interface.
- YouTube publishing.

## 9. Clarifications and Behavioral Decisions

### CL-001: Local Schema Validation

Storyboard JSON and schema validation must execute locally.

Schema versions must be explicitly supported by the application.

Unsupported schema versions must be rejected.

No remote schema resolution or external network requests are permitted.

### CL-002: Shot Duration

The duration_frames field must be a positive integer.

The fixed output frame rate is 24 FPS.

Reject zero, negative, fractional, boolean and string frame counts.

Invalid frame counts must be rejected before rendering begins.

Durations must not be silently rounded.

### CL-003: Duplicate Shot Identifiers

Duplicate shot identifiers must cause storyboard validation to fail.

Storyboard order is determined by the order of items in the shots array, not by sorting shot identifiers.

### CL-004: Image Aspect Ratio

Images must preserve their original aspect ratio.

Images that do not match the output aspect ratio must be scaled and center-cropped to fill the 1920x1080 output.

Images must never be stretched or distorted.

Camera movement may require additional overscan.

### CL-005: Audio Behavior

Intermediate clips must use PCM audio.

The final MP4 must use AAC audio.

Audio must be normalized to stereo channels and a 48000 Hz sample rate.

Missing audio must be replaced with silence.

Audio shorter than the shot duration must be padded with silence.

Audio longer than the shot duration must be rejected during validation.

Each video frame corresponds to exactly 2000 audio samples per channel.

AAC encoding must occur during final composition.

### CL-006: Rendering Failure

When a shot fails to render:

- Stop the current render job.
- Report the failed shot identifier.
- Preserve previously completed and validated clips.
- Do not mark incomplete artifacts as valid.
- Allow rendering to resume after the failure is resolved.

### CL-007: Artifact Reuse

Cached clips must be reused only when their input hashes, render settings and renderer version match the current request.

Cached artifacts must also pass integrity and media validation.

Invalid or corrupted cached clips must be regenerated individually.

### CL-008: Output Protection

Existing final output files must not be overwritten unless explicitly authorized.

Temporary output must be validated before replacing an existing final output.

Failed rendering must not damage previously valid output files.

### CL-009: Filesystem Boundaries

All input asset paths must be relative to the configured project root.

Resolved paths must remain within the authorized asset root.

Reject path traversal, unauthorized absolute paths and network URLs.

Symbolic links and Windows junctions must not allow filesystem boundary restrictions to be bypassed.

### CL-010: Resource Limits

Render only one shot at a time.

CPU-based rendering must be supported.

GPU acceleration is not required for this feature.

Rendering must terminate with an actionable error if sufficient resources are unavailable.

### CL-011: Media Verification

Final video validation must verify:

- MP4 container.
- H.264 video codec.
- AAC audio codec.
- 1920x1080 resolution.
- 24 FPS.
- Expected video frame count.
- Stereo audio at 48000 Hz.

Intermediate media validation must use the intermediate MKV and PCM profile.

A successful metadata inspection alone is not sufficient to establish full playability.

Acceptance verification must also include a successful decoding check.

### CL-012: Feature Boundaries

This feature does not generate images, speech or screenplays.

This feature must not communicate with Ollama, ComfyUI, CapCut or external APIs.

Scene transitions, advanced color grading and AI-generated character movement remain outside the current scope.

### CL-013: Shot Model Validation

- Shot identifiers and image paths must contain non-whitespace characters.
- An audio path must contain non-whitespace characters when provided.
- The duration_frames field must be a positive integer.
- Floating-point values, numeric strings and booleans must be rejected as frame counts.
- Unknown input fields must be rejected.
- Valid camera motion strings must be converted to CameraMotion enumeration values.
- Missing camera_motion defaults to static.
- Missing audio_path defaults to null.
- Shot models must be immutable.
- File existence, media integrity and filesystem security checks belong to the application validation stage.
- Derived properties must not become authoritative serialized storyboard fields.