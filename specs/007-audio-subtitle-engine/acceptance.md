# Feature 007 verification

- The full input audit used the Feature 006 release and the published pilot. The Feature 001 normalizer and composer use 48 kHz PCM and 2,000 samples per frame at the renderer boundary. The new mixer keeps those sample and channel conventions.
- The plan uses half-open frame ranges. SRT timestamps are `floor(frame * 1000 / 24)` milliseconds. Audio tracks may overlap. Subtitle cues must be ordered, nonoverlapping and inside their approved speech track windows. The mix stays floating point until peak validation. Values greater than full scale fail before quantization and publication.
- Fixture tests exercised dialogue, music and effects, exact sample placement, silence and excess peaks, plus interrupted atomic publication and tampered derived artifacts. Ruff and strict mypy passed in the focused run.
- The pilot master used the previously approved two Emma WAVs, bound to the exact speech IDs and digests. Caption timings derive from each existing clip duration rounded up to the next frame while retaining its original shot start. The delivered SRT has cues at 20.000–21.583 s and 50.000–51.500 s. No other production audio asset was selected.
- The master at `output/phase-p/signal-from-tomorrow-master.wav` has 2,880,000 samples per channel at 48 kHz, stereo PCM16 and a pre-quantization peak of approximately 0.3324. FFmpeg decoded it end to end. The English sidecar is `output/phase-p/signal-from-tomorrow.en.srt`. Exact output hashes and the plan are in `output/phase-p/verification.json`. The approved pilot MP4 retains SHA-256 `38b8c323ce91e58ef1e5e1cfc1f427ec92aa05444c589f7c213d44c6fab2f53f`.

The developer approved the master and subtitle timing on 2026-12-04 and authorized local release conditional on a passing full regression. Approval binds master SHA-256 `d4cdba9fc71630ff087d2d5ef27da2a3f2bbee0a2ae3a6376b7afde2747a5627` and SRT SHA-256 `c0aef415df79e56d95c0f2fe78798f4b427bc34471cc081bdf8c85961d5f4b5b`.

Final regression passed 4,411 tests in 494.20 seconds. Ruff lint passed, canonical LF formatting covered 316 Python files, and strict mypy checked 160 source files. The annotated tag records the local release target.
