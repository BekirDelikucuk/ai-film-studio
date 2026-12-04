# Feature 004 task catalog

**Status:** T001–T009 verified. T010 CPU and listening criteria accepted. The developer deferred physical network isolation, which remains unverified. The annotated release tag records T011. See [acceptance evidence](acceptance.md).

- [x] T001 Verify the released baseline and review the Feature 002 speech and approval contracts, Feature 001 WAV validator and existing CLI/storage conventions.
- [x] T002 Obtain approval for the exact Kokoro runtime and artifacts. Verify Windows CPU execution, phonemizer availability, model/voice hashes, upstream license metadata and process-level offline behavior. Record actual execution evidence.
- [x] T003 Finalize versioned request, voice assignment, clip, manifest and checkpoint contracts. Record the architecture decision and obtain approval for any changes introduced by runtime evaluation.
- [x] T004 Test and implement approved creative input verification, ordered speech extraction and explicit voice assignment (FR-001–003).
- [x] T005 Test and implement the owned local Kokoro adapter with bounded execution and artifact identity checks (FR-004).
- [x] T006 Test and implement strict WAV validation, immutable publication, verified reuse and checkpoint recovery (FR-005/007).
- [x] T007 Test and implement ordered manifest export, precise timing and over-budget reporting (FR-006).
- [x] T008 Test and implement the lazy speech CLI and verification with the existing renderer WAV contract (FR-008).
- [x] T009 Run mocked integration and full regression. Verify lint, canonical formatting and the configured strict type-checking scope.
- [ ] T010 Verify representative Windows CPU synthesis, disconnected execution and listening review with separate technical and creative results.
- [x] T011 Record acceptance evidence and limitations. Obtain separate developer approval for release.
