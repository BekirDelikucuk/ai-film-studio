# Local speech quickstart

Use the existing project environment for the studio. The approved T002 Kokoro environment uses a separate Python interpreter and model directory. A project-local runtime profile JSON supplies the absolute `python` and `assets` paths, the `digests` mapping from project-relative model-directory filenames to SHA-256 values, the `voices` mapping from voice IDs to verified filenames, and the `packages` mapping from runtime package names to pinned versions. The profile filenames passed to the CLI are relative to the creative project root.

Use a project-local voice assignments document with a `narrator` voice ID where applicable and a `characters` mapping from character IDs to voice IDs.

```powershell
uv run --offline --no-sync python -m ai_film_studio speech generate REV --project-root ROOT --expected-content-sha256 HASH --profile profile.json --assignments assignments.json
uv run --offline --no-sync python -m ai_film_studio speech resume JOB --project-root ROOT --profile profile.json
uv run --offline --no-sync python -m ai_film_studio speech inspect JOB --project-root ROOT
```

Generation prints the job ID to stderr before synthesizing. Completed clips are published and checked during resume. A manifest appears under `.speech/exports/JOB/manifest.json` when every clip has been verified. Review the `fits` field for each shot before timeline assembly. The sample budget covers only speech duration.

For local audition, the T002 execution evidence links the two source fixtures and measures the full English pipeline. The pilot audition uses provisional voices for the two existing lines. Review their pronunciation, intelligibility and consistency before approving them for Feature 005.
