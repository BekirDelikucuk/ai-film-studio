# Feature 004 acceptance

## Verified

- Full regression passed 4,397 tests. Ruff lint, canonical LF format and configured strict mypy passed. The studio dependency manifest and lockfile remain unchanged.
- The isolated CPU-only Kokoro runtime produced English speech through the full Misaki pipeline on Windows. The guarded test disabled Python network calls and child-process creation during inference. Plain dialogue fixtures and the two pilot audition clips were generated from pinned local input files.
- The pilot audition used `af_heart` for both Emma lines. Shot 003 produced 37,800 PCM samples and shot 006 produced 35,400. Both WAVs were reread, hash-verified, and passed the existing renderer validator within their respective 240-frame shot budgets. The manifest preserves all six shots. The rights and approval decision for final pilot audio is tracked separately from these technical checks.

See [runtime and verification evidence](research.md).

On 2026-12-05 the developer elected to skip the physical network-disconnection check. A connected smoke rerun with the existing Python network guard exited successfully. CPU Kokoro generated `af_heart` and `am_michael` WAV files of 4.375 and 5.100 seconds, respectively. Both file digests matched the run report at `output/phase-m/t002-kokoro/full-english-20261204T214136696545Z/report.json`.

## Developer acceptance and release scope

- On 2026-12-03 the developer approved the two `af_heart` clips in pilot audition job `job-ac063b85330847f499451eb60d77927c` as Emma's final speech. Shot 003 audio SHA-256 is `d880dac12c3711658d0f168be0d2713fa1fa8dbca9d5991c613765adccdd39c1`. Shot 006 audio SHA-256 is `366b6802513c10849bd7b7e8072f11419e09318d642e61fb93b04624f4f2e637`. This approval is specific to these pilot assets.
- The developer deferred physical network-disconnection verification for release. That check stays unverified. The isolated runtime's successful process-level network guard remains separately documented.
- Local release follows the approved exception. The release tag records the target commit. Feature 005 owns final timeline assembly and the 60-second MP4.
