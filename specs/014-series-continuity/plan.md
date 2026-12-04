# Feature 014 technical plan

**Status** Approved on 2026-12-04.

## Domain and evidence

Model a series by its stable ID and title. Identify seasons by positive number and episodes by positive number within a season. Retain the creative episode ID, revision ID, content SHA-256 and approval ID when registering an episode. The application will derive the approval and episode IDs from verified production evidence. A creative episode may occupy one position within a series.

Identify a canonical fact by a character registry ID and a fact key. Pin the registry revision used for each fact and require its profile to be a character. Record the fact value and either a registered episode reference or an explicit editorial note. Corrections and withdrawals preserve the earlier value and its source in revision history.

Identify a plot thread by its series and thread ID. Record its description and the source that opened it. Resolution records its own source and retains the opening evidence. Episode references must resolve within the same series. If both opening and resolution cite episodes, the resolving episode cannot precede the opening episode.

Reuse `RevisionRepository`, `RevisionApproval` and `RegistryStore.read` at the application boundary. Verify exact identity on writes and on reads that present linked evidence as verified. Keep review output ordered by season and episode number. Report unreadable or changed evidence explicitly.

## Persistence and editing

Use one managed project database at `.continuity/series.sqlite3`, with Python's standard-library `sqlite3`. Store a current revision per series and immutable snapshots keyed by series and revision. Use the existing canonical JSON and digest routines for snapshot payloads. Use one transaction to compare the expected head, store the new snapshot and advance the head. A retried identical edit against the immediately preceding head returns the committed version. A stale edit that would change content fails with a conflict.

Use a schema version and reject unsupported databases. Read the database through the existing project path boundary. For writes, acquire the existing project write lock before checking external approval evidence and opening the write transaction. Reads of a missing continuity store leave the project filesystem untouched.

Expose a Typer `continuity` group with `list`, `review`, and `apply`. The apply command takes a project-relative UTF-8 JSON file with an expected revision and explicitly typed operations. A new series has no base revision. Review accepts a series ID and optional historical revision digest. Default review shows ordered episode history, current character facts and open threads. Historical revisions retain corrections and resolutions. Return stable JSON suitable for local review and automation.

## Verification

Use disposable projects with creative approvals and character registry fixtures. Cover overlapping episode numbers across series, wrong or missing evidence, character-only facts, same-series provenance, resolution order, idempotent retry, stale edits and rollback. Verify review output and reopen it through a fresh CLI process. Exercise concurrent saves against one base revision. Run Ruff, mypy and the full pytest regression. This feature uses local storage and consumes no GPU resources.
