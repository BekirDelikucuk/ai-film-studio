# Feature 007: Audio and Subtitle Engine

**Status:** Developer approved. See [approval.md](approval.md).

**Baseline:** `b77b09cefdb4cf1211ee5cae343286fcbab14c63`

## Objective

Create a deterministic episode audio master and an English SRT from approved speech and explicitly selected local audio assets. The verified Feature 005 pilot remains the original deliverable. Feature 007 can produce separate derivative outputs when their audio and subtitle inputs are explicitly approved.

## Proposed requirements

| ID | Requirement |
|---|---|
| FR-001 | Accept approved narration and dialogue WAVs and optional project-local music, ambience and sound effects with explicit source digest and usage authorization. Verify every asset before composition. |
| FR-002 | Use a versioned audio plan associated with the approved creative revision. Each clip has an explicit start and end in episode frames, role and gain. Preserve source speech text and verified clip identity. |
| FR-003 | Mix approved tracks with deterministic application-owned timing using existing FFmpeg infrastructure. Produce a 48 kHz stereo PCM master covering the exact episode length. Report invalid ranges, excess duration and excessive peak level before final publication. |
| FR-004 | Export UTF-8 SRT for approved speech from explicit planned cue boundaries. Use original English text and chronological order. Validate ranges and SRT timestamp conversion. |
| FR-005 | Bind the master and SRT to the plan and media hashes. Publish verified artifacts atomically under a separate project-local output and preserve prior outputs on retry. |
| FR-006 | Provide a local CLI to validate, assemble and inspect the audio and subtitle plan. Include source hashes, media properties and exact timing in verification evidence. |

## Decisions for approval

1. Use explicit, frame-based placement and user-selected gain. Apply no automatic ducking, normalization, looping or speech stretching in the first implementation.
2. Treat captions as line-level, reviewable timing. Use explicit cue positions tied to approved speech. Word-level alignment, transcription and automatic timing inference are outside this feature.
3. Exercise all audio roles with test fixtures. Real pilot music, ambience or effects require selected assets with checked usage rights. Keep the original pilot MP4 and produce derivative artifacts under new paths.

## Acceptance

- Fixtures mix approved speech, music and effects and produce an exact-length 48 kHz master and valid ordered SRT.
- Tests cover frame and sample boundaries, cue overlap policy, modified assets, malformed ranges, excess peaks and interrupted publication.
- Pilot verification uses the two already approved Emma lines, with any additional real soundtrack and cue timings reviewed separately. The existing MP4 digest remains unchanged.
- Final regression, complete audio decode and human review are recorded before release. Commercial or public distribution remains a separate decision.
