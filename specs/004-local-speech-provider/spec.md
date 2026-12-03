# Feature 004: Local Speech Provider

**Status:** Developer approved. See [approval.md](approval.md).

**Baseline:** `f82eb88f1663ee694c25a4db5ad39b1866e9e0d0`

## Scope

Generate English narration and dialogue from an explicitly approved Feature 002 creative revision using a pinned local Kokoro runtime. Deliver verifiable speech clips with the identities and timing measurements that the Feature 005 episode orchestrator will consume.

The proposed scope covers per-line speech assets and an ordered manifest. Mixing, sound effects, radio filters, subtitles, changes to approved text, changes to shot timing, voice cloning, and rendering the pilot belong outside this feature.

## Requirements proposed for approval

| ID | Requirement |
|---|---|
| FR-001 | Verify the creative revision, source manifest and explicit approval before synthesis. Bind requests to the revision ID, content digest and approval ID. Preserve existing storyboard and renderer contracts. |
| FR-002 | Read speech in creative shot and line order. Preserve speech ID, shot ID, kind, source, speaker, approved text and original shot frame budget. Omit clips for shots without speech. |
| FR-003 | Require explicit episode-local assignments for the narrator and every speaking character. Reuse each assigned voice consistently across dialogue sources. Reject unknown profiles and missing assignments before synthesis. |
| FR-004 | Use a pinned, CPU-only local Kokoro runtime with bounded execution. Check runtime, model and voice artifact identity. Production synthesis works offline after setup. Missing assets cause a controlled failure. |
| FR-005 | Validate and atomically publish one mono PCM WAV per spoken line with exact sample rate, sample count, content digest and provenance. The proposed asset format is 24 kHz, 16-bit PCM. |
| FR-006 | Publish a versioned manifest in source order. Report speech duration against each shot's budget at 24 fps. Retain over-budget clips for review and identify affected shots explicitly. The consumer receives the original timing and a fit result. |
| FR-007 | Resume interrupted jobs by validating completed clip bytes and request identity before reuse. Preserve previous evidence and use a new request identity when effective synthesis inputs change. |
| FR-008 | Expose local CLI generation, resume and inspect operations with bounded, safe project paths and actionable errors. Inspect works without initializing Kokoro. |

## Acceptance

- A mocked approved revision containing narration, dialogue and silent shots produces correctly bound assets. Missing approvals, unknown voices, invalid audio and identity drift cause controlled failures.
- A deliberately interrupted batch resumes without repeating verified completed clips. A separate case rejects corrupted audio before reuse.
- A fixture tests exactly fitting and over-budget speech, preserves original shot frame counts, and establishes that a fitting WAV passes the existing renderer validator when assigned to a shot.
- On the target Windows laptop, the approved local runtime generates representative English narration and dialogue on CPU. A disconnected run verifies local execution with the selected pinned configuration. Record timings, audio measurements and resource use from actual execution.
- The developer reviews pronunciation, voice consistency and intelligibility on representative clips. Document technical execution and creative review separately.

## Approval decisions

1. Approve the proposed asset format and one clip per spoken line, with shot-level timing assessment in the manifest.
2. Approve explicit narrator and character assignments. Choose the actual voices only after local audition.
3. Approve the runtime evaluation plan. Package installation, model downloads and commercial-use decisions require separate approval once the exact candidates are identified.

The six Feature 003 image candidates retain their own visual approval boundary. Feature 004 consumes approved narrative text. Feature 005 owns conversion into the final playable pilot.
