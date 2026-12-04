# Feature 014 task catalog

**Status** T001–T006 verified on 2026-12-04.

- [x] T001 Verify the Feature 013 baseline and map the existing registry, creative revision and approval readers.
- [x] T002 Define and test strict domain models for series, seasons, episodes, character facts, provenance and plot thread transitions.
- [x] T003 Implement and test project-scoped SQLite initialization, immutable revisions, optimistic concurrency and rollback.
- [x] T004 Integrate existing evidence readers and implement verified writes, canonical fact corrections and plot thread resolution.
- [x] T005 Expose the Typer commands and verify saved history and review output from a fresh process.
- [x] T006 Document local operation, run acceptance and regression, and record the verified results.

T001 was checked against local `main` at `8d4f4c9`. The existing `RegistryStore.read` verifies an immutable registry selection. `RevisionRepository` and `RevisionApproval` provide the episode identity and approval evidence needed for continuity.

Seven focused tests passed. Fixtures verified a fresh CLI process, overlapping episode positions across series, approval and character evidence, fact withdrawal, historical review, closed threads, out-of-order resolution, stale writes, concurrent writes, rollback and unsupported schema handling. Ruff and mypy also passed.

The full regression passed all 4,440 tests in 530.32 seconds. The acceptance run used disposable projects and local SQLite. No model inference was required.
