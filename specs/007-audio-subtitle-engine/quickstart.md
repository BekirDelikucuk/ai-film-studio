# Local master and subtitles

The plan binds an approved creative revision and speech job to exact source WAV digests. Each track has a start and end frame, role, explicit approval ID, optional speech ID and gain in dB. Each speech line has one ordered, nonoverlapping caption cue within its track window. Cue boundaries use floor conversion from frames to milliseconds so adjacent cues share a boundary.

```powershell
uv run --offline --no-sync python -m ai_film_studio audio-subtitles approve approval.json --project-root ROOT --confirm
uv run --offline --no-sync python -m ai_film_studio audio-subtitles validate plan.json --project-root ROOT
uv run --offline --no-sync python -m ai_film_studio audio-subtitles assemble plan.json --project-root ROOT
uv run --offline --no-sync python -m ai_film_studio audio-subtitles inspect PLAN_SHA256 --project-root ROOT
```

An approval document provides `approval_id`, `content_sha256`, `path`, `sha256`, and `role`, plus `speech_id` for dialogue or narration. Use explicit approvals for the exact selected assets and revision. The assembly command publishes `master.wav`, `subtitles.srt`, and `manifest.json` together under `.audio-subtitles/PLAN_SHA256/`. Repeat assembly with the same plan to validate and reuse the published files. The workflow rejects a master that would clip. User-approved gains must be corrected before retrying a clipping plan.
