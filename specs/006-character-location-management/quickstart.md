# Reuse profiles across episodes

The registry uses project-local records. An import copies descriptive metadata and records its approved creative source. Use explicit reusable reference and voice grants when creating or revising a character. A reference grant points to an existing approved local image and its approval document. A voice grant identifies the voice and the pinned runtime profile digest. The `--confirm-reuse` flag records the operator's authorization to use those grants across episodes.

```powershell
uv run --offline --no-sync python -m ai_film_studio registry import-profile emma character-001 REV --project-root ROOT --kind character --expected-content-sha256 HASH
uv run --offline --no-sync python -m ai_film_studio registry inspect emma --project-root ROOT
uv run --offline --no-sync python -m ai_film_studio registry inspect emma --project-root ROOT --revision DIGEST
uv run --offline --no-sync python -m ai_film_studio registry create record.json --project-root ROOT
uv run --offline --no-sync python -m ai_film_studio registry revise record.json --project-root ROOT --base DIGEST --confirm-reuse
uv run --offline --no-sync python -m ai_film_studio registry snapshot selection.json --project-root ROOT
```

The selection JSON contains `characters` and `locations` maps. Keys are the new episode's local IDs. Each value names a `registry_id` and its exact `revision_sha256`. Set `voice_runtime_sha256` to the digest of the selected speech runtime profile when using a reusable voice. Compare this digest and verify the selected voice is on that runtime's supported voice list before synthesis.

The snapshot includes projected creative profiles, speech voice assignments and approved image reference evidence indexed by episode character. For an image job, select the relevant character's reference for each eligible shot. The image provider still checks character visibility and each selected reference's current bytes. Redistributing a snapshot without its project-relative approval and media files does not carry the reference asset with it.
