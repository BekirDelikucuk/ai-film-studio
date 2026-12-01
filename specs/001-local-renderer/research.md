# Technical Research: Local Video Renderer

**Feature:** 001-local-renderer
**Status:** Verified for Feature 001 scope
**Version:** 1.0.0

## R-001: Video Rendering Engine

### Decision

Use FFmpeg through Python subprocess calls.

### Alternatives

- MoviePy
- OpenCV
- PyAV

### Rationale

FFmpeg provides image scaling, camera animation, audio processing, encoding and video composition without requiring additional heavy Python dependencies.

### Verification

Verify FFmpeg and FFprobe availability and required encoder support on the target Windows machine.

## R-002: Media Validation

### Decision

Use FFprobe JSON output for media metadata inspection.

Use FFmpeg decoding checks when verifying cached and final artifacts.

### Rationale

Metadata inspection verifies media properties but does not guarantee that the entire file can be decoded.

## R-003: Storyboard Validation

### Decision

Use Pydantic v2 models and a versioned local JSON contract.

### Rationale

Typed models provide structured validation errors and predictable application boundaries.

No external schema resolution is required.

## R-004: Image Validation

### Decision

Use Pillow to verify supported image formats and image integrity.

Preserve aspect ratio through scaling and center cropping.

### Rationale

Pillow provides lightweight image inspection without requiring GPU inference.

## R-005: Camera Movement

### Decision

Use FFmpeg filters for static images, zoom-in, zoom-out and horizontal panning.

### Rationale

Deterministic image animation is computationally cheaper than generative video inference.

### Verification

Use controlled test images to verify movement direction, frame count and output dimensions.

## R-006: Video Output

### Decision

Use the following normalized output profile:

- Container: MP4
- Video codec: H.264
- Encoder: libx264
- Width: 1920
- Height: 1080
- FPS: 24
- Pixel format: yuv420p
- Audio codec: AAC
- Audio sample rate: 48000 Hz
- Audio channels: 2

Use CRF 20 and the fast encoder preset as initial configurable defaults.

### Rationale

A normalized profile simplifies video composition and provides broad playback compatibility.

Encoding quality and speed must be benchmarked before establishing production defaults.

## R-007: Duration Representation

### Decision

Use integer frame counts internally.

Accept positive integer duration_frames in the storyboard.

Avoid accumulated floating-point duration errors.

### Rationale

Frame-based timing provides deterministic shot and episode durations.

A 60-second episode must contain exactly 1440 video frames.

## R-008: Audio Normalization

### Decision

Normalize audio to stereo at 48000 Hz.

Generate silence for missing audio.

Pad short audio to the shot duration.

Reject audio that exceeds the permitted shot duration.

### Rationale

Consistent audio streams simplify clip concatenation and synchronization.

AAC encoder delay and padding must be considered during final audio verification.

## R-009: Artifact Caching

### Decision

Use SHA-256-based cache keys.

Include:

- Source image content hash.
- Source audio content hash, when available.
- Shot duration in frames.
- Camera movement parameters.
- Output profile.
- Renderer version.
- FFmpeg version.

### Rationale

Content-aware caching allows safe reuse of unchanged shots.

Cached clips must also pass media validation.

## R-010: Job Persistence

### Decision

Use local JSON manifests for the initial feature.

### Alternatives

- SQLite
- External job queue
- Distributed task processing

### Rationale

JSON manifests are sufficient for a sequential, single-user rendering workflow.

SQLite may be introduced in a later feature.

## R-011: Atomic Artifact Writes

### Decision

Render to temporary files in the destination filesystem.

Validate temporary artifacts before moving them into their final locations.

Use atomic replacement for authorized output overwrites.

Prevent unauthorized replacement of existing files.

### Rationale

Interrupted renders must not corrupt previously valid artifacts.

## R-012: Process Management

### Decision

Use subprocess argument arrays with shell execution disabled.

Apply explicit execution timeouts.

Capture actionable FFmpeg error messages.

Terminate child processes safely after cancellation or timeout.

### Rationale

This approach improves Windows compatibility, security and failure recovery.

## R-013: Offline Execution

### Decision

Use only installed binaries, local files and local Python dependencies.

Reject network URLs and unauthorized paths.

Restrict FFmpeg inputs to supported local media types and required local protocols.

### Rationale

The complete rendering workflow must operate without external services.

## R-014: Testing Strategy

### Decision

Use pytest with generated image and audio fixtures.

Separate unit, integration and end-to-end tests.

Do not require real AI models.

### Rationale

The renderer can be verified independently from GPU inference and external providers.

## R-015: Hardware Compatibility

### Decision

Use CPU-based FFmpeg encoding as the initial supported rendering mode.

Execute shots sequentially.

### Rationale

The target RTX 3050 Ti GPU is reserved for later AI workloads.

CPU rendering avoids mandatory GPU contention.

## Final Verification Items

- [x] Confirm libx264 encoder availability. Evidence: T035 capability verification.
- [x] Confirm AAC encoder availability. Evidence: T035 capability verification.
- [x] Confirm zoompan filter availability. Evidence: T035 capability verification.
- [x] Confirm concat demuxer availability. Evidence: T035 capability verification.
- [x] Verify Windows paths containing spaces. Evidence: T035 production spaced-path acceptance.
- [x] Benchmark rendering speed. Evidence: T032-T035 benchmark evidence.
- [x] Verify frame accuracy and audio synchronization. Evidence: T019-T022 and T032 media acceptance.
- [x] Verify interruption recovery. Evidence: T033 recovery acceptance.
- [x] Verify offline execution. Evidence: T034 disconnected execution.

All nine research verification items are complete within the tested Feature 001 scope.

Historical research decisions below are retained as implementation history.

## Phase E: T020 Composition Research Decision

Status: Selected for production implementation.
Production implementation and acceptance remain pending.

### Evaluated approaches

1. Automatic-duration concat demuxer.
2. Explicit-duration concat demuxer.
3. Combined timestamp and H.264 metadata bitstream filtering.
4. Isolated timestamp correction.
5. MP4 container color signalling.
6. Combined timestamp correction and container color signalling.

### Observations

- Initial experiments encountered a PCM stereo layout warning.
- The known warning was handled without suppressing other warnings.
- Original stream-copy experiments preserved decoded video
  content and exact frame counts in all ten cases.
- Automatic duration accumulated timestamp rounding errors.
- Explicit cumulative durations reduced timestamp errors.
- Explicit duration alone did not produce exact CFR timestamps.
- H.264 metadata filtering produced an AVCC header warning.
- Isolated timestamp correction passed all five timing cases.
- Container color signalling successfully exposed limited range.
- Applying color signalling alone altered track timing
  in the independent remux experiment.

### Selected approach

Use a two-stage video-only stream-copy composition pipeline.

Stage 1:

- Stage compatible local MKV clips under generated safe names.
- Generate a safe FFconcat manifest in storyboard order.
- Compute explicit durations from cumulative integer frame counts.
- Use rounded cumulative microsecond boundaries.
- Copy only the H.264 video stream into a temporary MP4.
- Set video and movie timescales to 24000.

Stage 2:

- Correct PTS and DTS using the setts bitstream filter.
- Preserve presentation and decoding order.
- Set packet duration to exactly 1000 timestamp units.
- Use MP4 container color signalling.
- Set color range to tv.
- Enable faststart and write_colr.
- Preserve negative decoding timestamps where required.
- Do not use the h264_metadata bitstream filter.
- Do not re-encode the video.

Timestamp filter:

    setts=pts=round(PTS/1000)*1000:dts=round(DTS/1000)*1000:duration=1000

### Benchmark V6 evidence

All five experiments passed strict verification.

| Case | Frames | Correction time | Verification time |
| --- | ---: | ---: | ---: |
| standard | 360 | 0.7872 s | 4.125 s |
| mixed-fractional | 256 | 0.5391 s | 3.138 s |
| single-frame-stress | 24 | 0.1649 s | 0.405 s |
| fractional-repetition | 128 | 0.4781 s | 1.801 s |
| long-sequence | 1680 | 3.6419 s | 22.592 s |


Verified properties:

- Exact source-derived frame counts.
- Identical decoded video frame SHA-256 sequences.
- Exact 24 FPS average frame rate.
- Strictly increasing DTS.
- Exact CFR presentation timestamps.
- Exact packet durations.
- Exact video track duration.
- Limited video color range.
- Square pixels and YUV420P pixel format.
- Zero measured PTS error.
- Unchanged input files.

### Limitations

- Synthetic sources and the tested encoder settings only.
- Decoded frame equality does not imply identical encoded packets.
- Arbitrary H.264 bitstreams are not supported by this evidence.
- Production must reject unsafe timestamp or profile inputs.
- Additional B-frame and clip-boundary cases require testing.
- Long storyboard resource usage remains to be measured.
- Final audiovisual muxing requires independent verification.

## Phase E: T021 Audio Composition Research Decision

Status: Implemented and verified in production.

### Accepted research evidence

- PCM extraction: 11/11 passed.
- Lossless PCM composition: 8/8 passed.
- Strict AAC V2 verification: 8/8 passed.
- Controlled signal and audiovisual remux: 5/5 passed.
- Exact decoded audio sample counts.
- Exact presentation durations.
- Zero measured signal lag in sampled windows.
- Stereo channel identity preserved.
- AAC and H.264 packet hashes preserved during remux.
- Source media integrity preserved.

### Selected PCM composition approach

- Extract normalized PCM from local Matroska intermediates.
- Use audio stream copy without resampling.
- Validate 48000 Hz stereo signed 16-bit PCM.
- Require exactly 2000 samples per channel per video frame.
- Concatenate PCM data using bounded chunks and Python wave.
- Preserve source sequence and exact sample boundaries.
- Verify the composed PCM master using SHA-256.
- Enforce the classic RIFF/WAV size ceiling.

### Selected AAC encoding approach

- Native FFmpeg AAC encoder.
- AAC-LC profile.
- Target bitrate: 192 kbps.
- Sample rate: 48000 Hz.
- Stereo channels.
- Encode the complete PCM master exactly once.
- MP4 container with movie timescale 48000.
- Enable edit lists and faststart.
- Disable automatic negative timestamp shifting.
- Use audio-only MP4 as the production intermediate.
- Reuse existing MP4-aware media adapters.

### AAC timing contract

For N expected PCM samples per channel:

- AAC block size: 1024 samples.
- Expected priming: 1024 samples.
- Expected trailing padding: (-N) modulo 1024.
- Expected packet count: 1 + ceil(N / 1024).
- First packet PTS and DTS: -1024.
- Packet duration: 1024 ticks.
- Audio time base: 1/48000.
- Presentation start: zero.
- Presentation duration: N samples.
- Final packet end minus trailing padding: N.
- Total packet samples minus priming and padding: N.
- Decoded sample count: exactly N.

Validate skip and discard metadata at the expected packet
positions. Reject unexpected encoder timing behavior.

### Limitations

- Evidence applies to the tested local FFmpeg configuration.
- AAC encoding is lossy.
- Signal correlation is not a general perceptual quality metric.
- Signal alignment was measured in selected windows.
- Arbitrary player and FFmpeg version compatibility is unproven.
- Final audiovisual production publication belongs to T022.

### Production confirmation

- Production smoke test: 3/3 passed.
- Permanent unit tests: 269/269 passed.
- Real FFmpeg integration: 20/20 passed.
- Full regression: 1660 passed.
- Project coverage: 97%.
- Production benchmark: 70 seconds.
- Audio composition processing time: 4.056 seconds.
- Exact decoded samples: 3360000 per channel.
- Independent decoded PCM reference matched.
- Strict packet and presentation timing verified.
- Source and reference media remained unchanged.

## Phase E: T022 Final Media and Atomic Publication Decision

Status: Implemented and verified in production.

Accepted prerequisite evidence:

- T020 video composition completed and verified.
- T021 audio composition completed and verified.
- T021 controlled signal and audiovisual remux: 5/5 passed.
- Production video and audio source hashes independently verified.
- Production source duration: exactly 70 seconds per track.
- Production video frame count: 1680.
- Production audio sample count: 3360000 per channel.
- Exact source audiovisual duration difference: zero.

Selected remux approach:

- Copy H.264 and AAC streams without additional encoding.
- Preserve exact presentation timestamps.
- Preserve compressed packet payloads.
- Preserve codec configuration and trimming metadata.
- Use the previously verified local FFmpeg remux configuration.

Windows filesystem capability evidence:

- Atomic no-overwrite publication: passed.
- Published output survives staging cleanup: passed.
- Existing destination protection: passed.
- Authorized atomic replacement: passed.
- Old hard-link content preservation: passed.
- Safe directory replacement failure: passed.
- Missing source preserves existing output: passed.
- Existing media integrity: passed.
- Temporary workspace cleanup: passed.
- Capability acceptance: 9/9.

Selected publication approach:

- Validate media before publishing.
- Use os.link for atomic no-replace publication.
- Use os.replace for explicitly authorized replacement.
- Recheck source and target safety at publication time.
- Reject source and target aliases.
- Do not fall back to deleting or copying over existing outputs.

The capability experiment used isolated synthetic files.
It does not establish crash durability or protection against
hostile concurrent filesystem modification.

Production implementation and all planned T022 acceptance tests completed.

### Production confirmation

- Final 70-second MP4 composition: passed.
- Processing time: 13.991 seconds.
- Video frames: 1680.
- Audio samples per channel: 3360000.
- Audiovisual track duration difference: zero.
- Compressed packet integrity: verified.
- Codec extradata integrity: verified.
- Full audiovisual decoding: passed.
- Atomic publication and source protection: verified.
- Permanent unit and security tests: 213 passed.
- Real audiovisual integration: 12 passed.
- Full regression: 1885 passed.
- Overall coverage: 97%.

### Audio continuity confirmation

- Source and final 70-second silence events matched.
- Human playback confirmed the same source audio pattern.
- Independent 30-second continuous stereo test passed.
- Source and final decoded PCM were byte-identical.
- All 600 channel windows passed the RMS threshold.
- Both shot boundaries passed.
- Minimum measured RMS: 4943.378.
- Human playback confirmed uninterrupted sound.

These experiments validate the tested local media composition
configuration. They do not establish speech synthesis quality,
cinematic quality, crash durability or ten-minute throughput.
