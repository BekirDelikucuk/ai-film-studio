# Feature 013 — Timeline Editor

**Status** Functional scope and technical plan approved on 2026-12-04.

**Baseline** Feature 012, `a257fbc951d8cea585967c721903ce7fc93d39b1`

The roadmap calls for shot ordering, duration editing, audio placement, preview and targeted regeneration. The dashboard will expose these operations over the existing local project and render services.

## Approved scope

| ID | Requirement |
| --- | --- |
| FR-001 | Open a timeline draft from a verified source revision. Display ordered shots, frame ranges, total duration and available approved assets. |
| FR-002 | Reorder existing shots and edit positive integer frame durations. Recalculate frame ranges and validate the result on the server. Offer keyboard controls for reordering. |
| FR-003 | Place existing approved audio on the draft timeline with frame-accurate start and end positions. Check actual clip duration and report placement conflicts before preview. |
| FR-004 | Save a versioned draft with its source revision, chosen asset identities and frame positions. Reopen it after a browser reload and keep a recoverable record of previous saves. |
| FR-005 | Request a locally rendered preview using the current draft and selected assets. Track the job through the existing status interface and show its exact duration. |
| FR-006 | Request an alternate for one selected shot through the existing image provider and shared resource checks. Present the candidate for explicit selection while preserving all other draft bindings. |

## Boundaries

The timeline is an editorial draft linked to its source creative revision. Existing creative and asset approvals remain revision-bound. Any use of the draft as production input must verify the corresponding approvals. The technical plan must specify how reordered audio and captions stay aligned and how preview identity is isolated from production output. The first increment uses the current frame rate and local render profile.

## Acceptance

- A disposable fixture can be reopened after saving a reordered and retimed draft. The dashboard and backend agree on exact shot boundaries and total frames.
- Audio placement beyond the timeline or beyond the applicable clip budget is rejected before render. A valid draft produces a preview with the expected frame count and audio duration.
- A mocked single-shot regeneration yields one candidate and leaves the other draft bindings intact. Any live GPU acceptance requires its own authorization.
- Existing dashboard, CLI and production workflows pass regression.

## Technical decision

- [Versioned timeline drafts](../../docs/adr/0007-versioned-timeline-drafts.md)
