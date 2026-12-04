# Feature 013 task catalog

**Status** T001–T007 verified on 2026-12-04.

- [x] T001 Verify the tagged Feature 012 baseline and map the existing render, audio, and image approval boundaries.
- [x] T002 Define, test and implement the versioned timeline and immutable save history.
- [x] T003 Validate verified image and audio bindings, exact placement and derived captions.
- [x] T004 Add timeline read and edit routes and integrate the versioned dashboard editor.
- [x] T005 Integrate local preview preparation and rendering with status, playback and recovery checks.
- [x] T006 Connect single-shot regeneration and candidate review to the existing provider workflow. Verify with fakes.
- [x] T007 Verify a disposable browser and FFmpeg workflow, run regression and document local operation.

T002 through T006 were checked with the timeline and local API suites. Seven tests passed. The disposable Chrome run verified shot reordering, duration edit, placement from the approved audio list, save, reload and playback of the 132-frame preview. The FFmpeg integration checked caption timing, byte-range video delivery, alternate approval and saved-version isolation. Candidate generation used the mock runtime.

The full regression passed all 4,433 tests in 527.22 seconds. Ruff, mypy and the Dashboard production build passed. Live GPU candidate generation remains outside this verification.
