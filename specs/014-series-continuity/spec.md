# Feature 014 — Series Continuity

**Status** Functional scope, technical plan and ADR approved on 2026-12-04.

The product vision supports multiple series, seasons and episodes. This feature covers editorial continuity across those episodes, using the existing character registry and approved episode evidence as references.

| ID | Requirement |
| --- | --- |
| FR-001 | Keep seasons and ordered episode history for each series. The same episode position may be used in distinct series. |
| FR-002 | Link an episode history entry to its approved creative revision and content digest. An editorial reader can identify which source supports the entry. |
| FR-003 | Record explicit canonical facts for recurring characters using existing character identities. Keep the originating episode or editorial decision traceable. |
| FR-004 | Track plot threads as open or resolved and record the episode that introduces or resolves each thread, when applicable. |
| FR-005 | Review a series' episode history, current character facts and open threads locally before planning its next episode. |

## Acceptance

- Two series can keep independent episode histories with overlapping season and episode numbers.
- An episode history entry can be reopened and its approval evidence verified.
- Canonical facts and plot thread decisions can be traced to their recorded source.
- An open plot thread appears in the continuity review. Resolving it preserves its history and removes it from the open list.

## Technical documents

- [Implementation plan](plan.md)
- [Task catalog](tasks.md)
- [Series continuity storage ADR](../../docs/adr/0008-series-continuity-storage.md)

Automatic use of continuity data by episode generation is outside the approved scope.
