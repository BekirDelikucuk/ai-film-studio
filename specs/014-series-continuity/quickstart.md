# Use series continuity locally

From the repository root, use the existing project and CLI environment. Keep each change file inside that project.

```powershell
uv run --offline --no-sync ai-film-studio continuity list --project-root C:/path/to/project
uv run --offline --no-sync ai-film-studio continuity apply continuity-input.json --project-root C:/path/to/project
uv run --offline --no-sync ai-film-studio continuity review second-signal --project-root C:/path/to/project
```

The first change set can create the series and add its first season.

```json
{
  "series_id": "second-signal",
  "operations": [
    {"kind": "create_series", "title": "The Second Signal"},
    {"kind": "add_season", "season": 1}
  ]
}
```

Supply the current `revision_sha256` as `base_sha256` for later edits. Changes run in the listed order and commit together.

| Operation | Fields in addition to `kind` |
| --- | --- |
| `create_series` | `title` |
| `add_season` | `season` |
| `register_episode` | `season`, `episode`, approved `revision_id` and `content_sha256` |
| `set_fact` | `character` with `registry_id` and `revision_sha256`, plus `key`, `value` and `source` |
| `withdraw_fact` | `registry_id`, `key` and `source` |
| `open_thread` | `thread_id`, `description` and `source` |
| `resolve_thread` | `thread_id` and `source` |

A source is either `{"episode_id":"pilot"}` for a registered episode in that series or `{"note":"Editorial decision"}`. Use `set_fact` with the same character registry ID and key to correct a fact. On a conflict, reopen the current revision and reapply the intended changes against its digest.

Default review shows current facts and open threads. Add `--revision DIGEST` to see a full saved snapshot, including its resolved threads and withdrawn facts. Follow `parent_sha256` to inspect earlier states.

The managed database is `.continuity/series.sqlite3`. Reviews verify pinned registry and creative approval evidence, so retain those project records alongside the database.
