# Feature 001 - Local Renderer Benchmark

Status: Verified benchmark evidence.

## Scope

This report documents measured production renderer
performance on the development workstation.

The benchmark uses deterministic synthetic local
PNG and WAV fixtures. AI image generation, speech
synthesis, generative video and upscaling are excluded.

## Test Environment

- Operating system: Windows.
- Python: 3.11.9.
- FFmpeg and FFprobe: 9.1.
- Rendering encoder: CPU libx264.
- GPU: NVIDIA GeForce RTX 3050 Ti Laptop GPU, 4 GB.
- System memory: 16 GB.
- GPU acceleration is not required by this renderer.

## Pilot Profile

- Storyboard: pilot-001.
- Title: The Last Signal.
- Shot count: 6.
- Duration per shot: 240 frames.
- Total duration: 60 seconds.
- Total frames: 1440.
- Source image resolution: 960x540.
- Final resolution: 1920x1080.
- Frame rate: 24 FPS.
- Video: H.264, yuv420p.
- Audio: AAC stereo, 48000 Hz.
- Audio presentation samples per channel: 2880000.

## Measured Wall-Clock Benchmark

| Scenario | Seconds | Cache hits | New renders | Speedup | Time reduction | Byte-identical |
|---|---:|---:|---:|---:|---:|---|
| Original cold render | 110.783 | 0 | 6 | 1.000x | 0.00% | Yes |
| Warm cache | 75.037 | 6 | 0 | 1.476x | 32.27% | Yes |
| Selective invalidation | 76.949 | 5 | 1 | 1.440x | 30.54% | No |
| Corruption recovery | 76.354 | 5 | 1 | 1.451x | 31.08% | Yes |
| Interrupted job recovery | 98.300 | 2 | 4 | 1.127x | 11.27% | Yes |
| Authorized overwrite | 93.140 | 5 | 1 | 1.189x | 15.93% | No |
| Offline cold render | 113.997 | 0 | 6 | 0.972x | -2.90% | Yes |

Speedup and time reduction use the original
110.783-second cold render as the baseline.

Byte-identical means the final MP4 SHA-256 hash
matches the original T032 pilot film.

Source-changing scenarios are expected to produce
a different final output.

## Final Regression

- Collected tests: 3668.
- Passed tests: 3668.
- Failed tests: 0.
- Errors: 0.
- Skipped tests: 0.
- Wall-clock duration: 482.145 seconds.
- Statement coverage: 97.5316%.
- Branch coverage: 93.5578%.
- Combined coverage: 96.6543%.
- Ruff lint: passed.
- Ruff formatting: passed.
- Strict Mypy: passed.
- Git diff check: passed.

## Interpretation

The warm-cache scenario avoids all shot rendering,
but still performs cache validation, composition,
final verification and atomic publication.

Selective invalidation regenerates only the shot
whose content identity changed.

Corruption recovery quarantines the invalid cache
entry and regenerates the affected artifact.

Interrupted recovery reuses completed cached shots
and creates a new render job.

The offline cold render demonstrates successful
production rendering under the observed disconnected
network conditions.

## Limitations

- These are individual measured benchmark runs.
- The benchmark does not establish performance variance.
- Long-film scaling has not been measured.
- Interrupted recovery timing excludes the earlier attempt.
- The first T033 cancellation exit code remains unknown.
- A separate actual cancellation test captured exit code 130.
- T034 native CLI stdout was absent from the transcript.
- T034 cache statistics are operator-reported.
- T034 offline network observations were taken before and after execution.
- No continuous network packet capture was performed.
- No operating-system network sandbox is established.
- No forced-termination or power-loss guarantee is established.
- Concurrent cache writers are outside the accepted scope.
- AI image generation, TTS and upscaling are not included.
- Coverage is reported without excluding the entrypoint module.
- Subprocess coverage instrumentation requires separate investigation.

## Source Evidence

- `output/phase-h/t032-acceptance.json`
- `output/phase-h/t033-final-acceptance.json`
- `output/phase-h/t034-acceptance.json`
- `output/phase-h/t035-quality-audit.json`

Machine-readable acceptance evidence is retained
locally under output/phase-h and is not committed
as generated media or execution output.
