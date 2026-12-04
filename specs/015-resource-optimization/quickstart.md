# Run local resource benchmarks

From the repository root, use the existing local tool environment.

```powershell
uv run --offline --no-sync ai-film-studio benchmark resources sample --project-root .
uv run --offline --no-sync ai-film-studio benchmark resources sample --project-root . --gpu
uv run --offline --no-sync ai-film-studio benchmark resources render --project-root .
```

The sample command reports available physical RAM, commit headroom, free disk space and optional NVIDIA telemetry. Fields ending in `_mib` use MiB. Fields ending in `_bytes` use bytes. Missing readings include a reason. CPU render acceptance uses disk admission and records memory at the start and end of the comparison.

The render command stages synthetic local PNG and WAV assets in its own project under `output/resource-benchmarks/`. It verifies both MP4 files and reports frame count, dimensions, audio sample count, elapsed time, rendered shots, cache hits and hashes. Each invocation has a fresh cache for its cold run.

The optional GPU commands require the configured `AI_FILM_IMAGE_*` paths and explicit live opt-in:

```powershell
uv run --offline --no-sync ai-film-studio benchmark resources image REVISION SHOT --profile profile.json --expected-content-sha256 DIGEST --project-root . --live-inference
uv run --offline --no-sync ai-film-studio benchmark resources motion BATCH APPROVAL --motion-base path/to/reviewed-motion-base --project-root . --live-inference
```

The motion command expects the reviewed AnimateDiff extension and checkpoint already staged in the project-relative motion base. It verifies the approved candidate, completed image batch and pinned extension and checkpoint identities. The still image command records the existing image job ID so the established diagnostics and recovery paths remain available.

Use `--min-ram-mib` and `--min-commit-bytes` on the GPU benchmark command to override the start thresholds for that run. The image profile accepts physical RAM thresholds from 5,120 MiB and commit thresholds from 7,808 MiB. The reviewed motion profile accepts commit thresholds from 9,932,111,872 bytes. The current settings and measurements are recorded separately. Required VRAM, temperature and running commit checks remain in force.

Open the reported `report.json` path for admission, runtime and outcome evidence. GPU reports record observed minima or maxima from the samples collected by the managed runtime.
