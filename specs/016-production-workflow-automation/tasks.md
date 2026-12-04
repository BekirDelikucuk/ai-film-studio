# Feature 016 task catalog

**Status** T001–T006 verified on 2026-12-05.

- [x] T001 Verify the Feature 015 baseline and map episode preparation, approval and recovery boundaries.
- [x] T002 Implement and test immutable template, batch and episode binding contracts.
- [x] T003 Implement checkpoint persistence and verify conflict, interruption and retry behavior.
- [x] T004 Integrate existing approval gates and the episode preparer. Verify prepared artifact reuse and per-episode failure reporting.
- [x] T005 Expose local Typer commands and verify resumable two-episode preparation in a disposable project.
- [x] T006 Document operation, run the full regression and record acceptance results.

T001 used local `main` at `84128be`. `prepare_episode` verifies creative approval, image binding and speech evidence, then publishes a content-addressed preparation. Existing provider workflows manage their own GPU ownership and interrupted jobs.

Six focused tests passed. A disposable project with two distinct creative revisions and fake provider assets exercised the CLI from fresh processes. It demonstrated waiting for creative approval, idempotent binding, refusal to replace a binding, restart after publication, reuse of both prepared packages, rejection of a corrupted package and isolation of one episode's failure. Ruff and mypy passed. The approved Feature 010 master also retained its recorded SHA-256.

The full regression passed all 4,451 tests in 578.91 seconds.
