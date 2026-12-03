# T001–T002 runtime preflight

## Verified local baseline

- Local `main` and the Feature 003 release tag resolve to `f82eb88`. The project interpreter reports Python 3.11.9. `pyproject.toml` and `uv.lock` have no local changes.
- Feature 002 exposes approved revision verification via `RevisionRepository.read_revision` and `RevisionApproval.status`. Each ordered creative shot carries bounded `SpeechItem` records. Narration has a null character ID and voiceover source. Dialogue has a character ID and a declared source.
- Feature 001 accepts mono PCM WAV at 24 kHz. Its validator compares exact PCM duration with 24 fps shot duration.
- The existing project environment contains no importable `kokoro`, `torch`, `misaki`, `soundfile`, or `huggingface_hub`. `espeak-ng` was not found on PATH. The inspected `C:/AI/tools` and `C:/AI/models` directories show the existing ComfyUI and Stable Diffusion installations. A separate speech runtime has not been verified.

## T002 setup proposed for separate approval

1. Use a dedicated Python 3.11.9 environment under the ignored local acceptance output, with `kokoro==0.9.4`, a Windows CPU PyTorch wheel and the required Kokoro dependencies from their primary registries. Resolve and record the full dependency versions and hashes independently of the production project's lockfile before executing the runtime. Render audition WAVs with the standard library.
2. Fetch only the pinned upstream Kokoro-82M config, `kokoro-v1_0.pth`, relevant license and voice metadata, and two English audition files, `voices/af_heart.pt` and `voices/am_michael.pt`. The candidate snapshot is `f3ff3571791e39611d31c381e3a41a3af07b4987`. Verify and record file digests before loading. Confirm actual voice identities against the pinned manifest. These choices are for runtime evaluation and carry no creative approval.
3. Check whether the resolved English phonemizer works entirely within the isolated environment. If execution requires a system-wide eSpeak NG installation, request separate approval with the required Windows artifact. Review runtime and model inputs, including tensor loading, before executing inference.
4. Run a non-production English audition on CPU, record actual elapsed time, WAV properties and resource consumption, then verify disconnected execution against the pinned artifact set. Use a small fixture, with pilot voice casting and publication subject to separate review.

The upstream Kokoro wheel supports Python 3.11 according to its published Python version constraint. The publisher lists Apache-2.0 on the model card. Target-host runtime behavior and the complete dependency and voice license inventory remain unverified. [Kokoro wheel](https://pypi.org/project/kokoro/0.9.4/) · [Kokoro dependency metadata](https://github.com/hexgrad/kokoro/blob/main/pyproject.toml) · [Pinned Kokoro model snapshot](https://huggingface.co/hexgrad/Kokoro-82M/tree/f3ff3571791e39611d31c381e3a41a3af07b4987)

## Execution evidence

The developer approved the isolated installation and pinned Kokoro artifacts on 2026-12-03. The ignored `output/phase-m/t002-kokoro/` directory contains the separate 94-package hash-locked environment, verified model and voice inventory, two smoke WAVs and `cpu-smoke.json`. Selected versions are Kokoro 0.9.4, PyTorch 2.15.0+cpu, Misaki 0.9.4 and spaCy 3.8.18. The code was inspected for tensor loading before inference. It uses `weights_only=True` for checkpoint and voice deserialization.

The lower-level Windows CPU smoke used the bundled eSpeak NG fallback to phonemize a fixture sentence and synthesized it with both pinned voices. Python socket operations and subprocess starts were blocked during synthesis. The `af_heart` clip contained 44,400 samples (1.850 s) and elapsed 1.047 s. The `am_michael` clip contained 50,400 samples (2.100 s) and elapsed 1.062 s. Both outputs were mono PCM16 at 24 kHz. The first smoke invocation blocked Python's Windows platform query too early. A retry reached the model but used the phonemizer's wrong argument shape. The successful run cached the platform query before installing the guard and passed the expected token shape.

The full standard English pipeline remains pending. Installed Misaki source requires the separate spaCy model package `en_core_web_sm` and calls an implicit download when it is absent. Proposed candidate `en_core_web_sm==3.8.0` supports spaCy 3.8 according to its publisher. Explicit approval is required for this additional model artifact. The next check is to pin and verify the wheel independently, confirm the full pipeline under a network guard, then perform acceptance with external network isolation. [spaCy model metadata](https://github.com/explosion/spacy-models/blob/master/meta/en_core_web_sm-3.8.0.json)

The developer approved the additional language model and continued execution. The official 3.8.0 wheel was installed without dependency changes in the isolated environment. Its SHA-256 is `1932429db727d4bff3deed6b34cfc05df17794f4a52eeb26cf8928f7c1a0fb85`. The first GitHub API connection reset. The publisher's Hugging Face mirror was checked and rejected because its wheel identified as 3.7.1. The official GitHub release download succeeded.

The full Windows English pipeline generated a 4.375-second narration clip and a 5.100-second dialogue clip on CPU. Their synthesis and WAV write times were 2.297 and 2.563 seconds, respectively, using two PyTorch threads. The probe used explicit local model/config and voice paths with socket and subprocess operations blocked. The 95-package isolated environment passed `uv pip check`. These are test fixtures, with physical network isolation and human listening review still tracked under T010. Evidence is in `output/phase-m/t002-kokoro/full-english-20261203T203750636642Z/report.json`.

## Studio entry-point verification

The approved pilot input resolved to six shots and two existing speech lines. The production CLI generated both audition clips in `job-ac063b85330847f499451eb60d77927c` against the isolated runtime. Shot 003 has 37,800 samples (1.575 s), and shot 006 has 35,400 samples (1.475 s). The four silent shots appear in the manifest. All six source shot durations stayed at 240 frames. The production resume command returned the same two verified clips, and inspection succeeded with two clips. The fixture choices were `af_heart` for Emma and `am_michael` for any narration. A voice is approved for the final pilot only after human listening review.

The focused regression passed 150 tests across speech, CLI runtime and Feature 003 image tests. Ruff lint and configured mypy passed for the current production sources. A dedicated job interruption test verifies reuse. Exact-fit and one-sample-over budget cases are tested, and each fitting fixture WAV is validated by the existing renderer audio validator.

Full regression passed 4,397 tests in 472.53 seconds. Canonical LF format verification covered 299 Python files. Configured mypy checked 147 source files. The local dependency metadata inventory covers all 95 installed distributions. This inventory does not constitute commercial clearance.

For T010, `uv run --offline --no-sync python output/phase-m/t002-kokoro/check_disconnected.py` runs the full probe while sampling Windows physical adapters and relevant active routes. Its connected-network guard was verified. Successful physically disconnected synthesis and human listening review remain pending.
