# Feature 013 technical plan

**Status** Approved on 2026-12-04

## Timeline contracts and persistence

Use strict, versioned records with the creative revision ID and content digest, ordered source shot IDs, positive duration in frames, image candidate and approval IDs, and audio approval IDs with placement. The server derives exclusive end frames and the total at 24 fps. The first increment keeps the source shot set intact. Use the existing one-revision storyboard bounds of 24 shots and 2,880 frames.

Keep immutable draft versions in a managed project store. A save supplies the expected previous version digest and succeeds only if it matches the current head under the project write lock. Retry with the same canonical content returns the existing version. On restart a draft can be opened by ID and its saved version history remains readable. Validate selected images through the existing candidate and approval readers.

## Audio and captions

Store dialogue offsets relative to the source shot. Reordering moves its dialogue and captions with it. Tightening a shot below a clip's verified sample budget returns a validation error. Existing approved non-dialogue assets use absolute frame positions and must fit the draft duration. The server resolves approval IDs to local paths and digests, checks source binding and actual WAV length, then computes caption ranges from verified dialogue text and placement. Preview mixing reuses the audio engine's 48 kHz stereo sample plan and clipping check.

## HTTP and dashboard integration

| Route | Purpose |
| --- | --- |
| `POST /v1/timelines` | Create a draft from an approved revision and verified image and optional audio plans. |
| `GET /v1/timelines/{draft_id}` | Open the current version and its edit inputs. |
| `PUT /v1/timelines/{draft_id}` | Validate and save a new version against the supplied base digest. |
| `GET /v1/timelines/{draft_id}/audio-options` | List verified approvals for the specified version with duration and shot anchor. |
| `POST /v1/timelines/{draft_id}/previews` | Submit a preview of the specified immutable version. |
| `GET /v1/timelines/{draft_id}/previews/{job_id}/{artifact}` | Play a verified video or download its aligned captions. |
| `POST /v1/timelines/{draft_id}/regenerations` | Request an alternate for one source shot using the configured local provider. |
| `GET /v1/timelines/{draft_id}/candidates/{candidate_id}` | Read a verified candidate image. |
| `POST /v1/timelines/{draft_id}/image-approvals` | Explicitly approve the exact candidate image. |

Add a Timeline view to the existing React dashboard without new frontend dependencies. Display the shot order and frame ranges, editable durations and audio offsets, keyboard-operable move controls and a current save state. Restore the current draft and preview job after reload. A save conflict keeps unsaved edits visible and lets the operator reopen the saved version.

Preview jobs prepare deterministic renderer inputs in a managed project directory, including the exact audio slices for each shot. They reuse renderer output verification and the existing render status API. Outputs use a preview namespace keyed by draft version. If browser playback is enabled, serve only the verified preview artifact and companion subtitles by managed identity.

Targeted generation uses the existing single-shot image batch and shared GPU lease. The local runtime and model profile are selected through operator configuration. The requested shot is resolved from the approved source revision. A successful job returns a candidate and leaves all draft bindings in place. The candidate can be bound only after its exact image approval. Preserve the pending or uncertain operation record on interruption.

## Verification

Test immutable history, stale saves, duplicate/missing shots, duration and clip budget errors, caption movement, and preview/production path separation before implementation. Verify a reordered, retimed preview with local FFmpeg in a disposable project. Mock single-shot generation and interrupted dispatch. Perform a browser flow covering save, reload, reorder, edit and preview. A live GPU acceptance run remains separately authorized.
