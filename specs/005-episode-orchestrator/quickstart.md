# Local episode assembly

Provide an approved creative project with a Feature 003 image binding export and a completed Feature 004 speech job. Create a project-relative JSON object that maps each source speech ID to its explicitly approved WAV SHA-256. Use an empty object when the approved revision has no speech.

```powershell
uv run --offline --no-sync python -m ai_film_studio episode prepare --project-root ROOT --image-export EXPORT --speech-job JOB --speech-approvals speech-approvals.json
uv run --offline --no-sync python -m ai_film_studio episode render --project-root ROOT --image-export EXPORT --speech-job JOB --speech-approvals speech-approvals.json --output pilot.mp4
```

Preparation produces a renderer project under `.episode/preparations/` with its renderer storyboard and verified asset copies. Running preparation again checks and reuses those copies. Rendering uses the normal local cache, job verification and overwrite protection. To resume an interrupted render, repeat the same episode render command with the same approved artifacts and output path. Published outputs are protected.

The pilot deliverable and its independent full-decode report are under `output/phase-n/`. [Pilot acceptance evidence](acceptance.md)
