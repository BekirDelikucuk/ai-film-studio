# Storyboard Engine Benchmark

**Feature:** 002-storyboard-engine
**Status:** Verified research evidence
**Version:** 1.0.0
**Baseline:** 39589de

## 1. Test Scope

Seven research scenarios were completed.
Twelve comparative model runs were evaluated.

Failed experiments remain part of the evidence.

## 2. Comparative Results

| Case | Model | Result | Seconds | Tokens/s | Peak GPU MiB |
|---|---|---|---:|---:|---:|
| B001 | llama3.2:latest | PASS | 13.298 | 46.008 | 2632 |
| B001 | qwen2.5-coder:3b | PASS | 9.498 | 68.292 | 2466 |
| B002 | llama3.2:latest | PASS | 15.040 | 44.493 | 2642 |
| B002 | qwen2.5-coder:3b | PASS | 10.744 | 64.805 | 2468 |
| B003 | llama3.2:latest | PASS | 17.215 | 38.178 | 2642 |
| B003 | qwen2.5-coder:3b | FAIL | 10.797 | 64.564 | 2459 |
| B004 | llama3.2:latest | FAIL | 22.157 | 41.422 | 2645 |
| B004 | qwen2.5-coder:3b | FAIL | 15.963 | 58.931 | 2459 |
| B005 | llama3.2:latest | PASS | 9.035 | 45.448 | 2643 |
| B005 | qwen2.5-coder:3b | FAIL | 5.221 | 67.840 | 2457 |
| B006 | llama3.2:latest | PASS | 10.820 | N/A | 2643 |
| B006 | qwen2.5-coder:3b | FAIL | 13.888 | N/A | 2457 |

Seconds refer to each benchmark's recorded timing scope.
B006 generation time excludes final cleanup time.
N/A indicates a metric not recorded in the source report.
Failed or partial jobs are not equivalent to completed jobs.

## 3. Comparative Acceptance

- Llama comparative passes: 5/6.
- Qwen comparative passes: 2/6.
- Recommended technical model: llama3.2:latest.
- Commercial model approval: pending.

## 4. Failure Analysis

| Case | Model | Observed failure |
|---|---|---|
| B003 | Qwen | Dialogue exceeded the word limit. |
| B004 | Llama | Invalid dialogue/speaker relationships. |
| B004 | Qwen | Invalid dialogue/speaker relationships. |
| B005 | Qwen | Missing required terminal punctuation. |
| B006 | Qwen | Repeated invalid output; retry budget exhausted. |

Punctuation was an experimental validator requirement.
It is not sufficient evidence of creative completeness.

## 5. Multi-stage Generation

Llama B004: 22.157 seconds; rejected.
Llama B005: 9.035 seconds; accepted structurally.

B005 used three sequential visual enrichment requests
and deterministic metadata assembly.

The experiments differ in task complexity and residency
policy, so the timing difference cannot be attributed
to a single optimization.

B005 model load durations:

- Initial load: 3.568599 seconds.
- Second stage: 0.001550 seconds.
- Third stage: 0.001144 seconds.

## 6. Reliability and Retry

- Llama completed three stages on the first attempt.
- Llama generation time: 10.820 seconds.
- Llama total time: 11.081 seconds.
- Llama output matched the B005 storyboard.
- Qwen exhausted three attempts on its first stage.
- Qwen performed two retries.
- Qwen total time: 14.078 seconds.

## 7. Offline Acceptance

- Original generation: 9.192 seconds.
- Supplementary generation: 12.306 seconds.
- Supplementary process: 13.007 seconds.
- Original exit code: not recorded.
- Supplementary exit code: 0.
- Native stdout: verified.
- Native stderr: empty.
- Network evidence: verified.
- Completed stages: 3.
- Creative shots: 6.
- Total frames: 1440.
- Matching storyboard runs: 4.
- Model unloading: verified.

## 8. Creative Quality Findings

Structural acceptance does not imply creative acceptance.

The repeated final visual prompt contains a semantic
difference from the intended screen-based revelation.

Human creative acceptance remains pending.

## 9. Known Limitations

- Original execution exit code was not recorded.
- Supplementary execution independently captured exit code zero.
- Network isolation was observed before and after execution.
- No continuous packet capture or OS network sandbox was used.
- Offline test covered visual enrichment, not the full engine.
- Matching outputs do not guarantee universal deterministic inference.
- Pilot shot compositions and metadata were manually designed.
- The final visual prompt still has an unresolved semantic issue.
- Commercial model approval remains pending.
- Comparative benchmarks are not statistical reliability estimates.
- B004 and B005 differ in task scope and residency policy.
- Prompt punctuation does not prove semantic completeness.
- Qwen was not tested in B007.
- The full autonomous storyboard pipeline has not been implemented.
- No production implementation is authorized by this audit.
- Sampled GPU memory may not capture instantaneous peaks.
- Model timing varies with system and loading conditions.
- Benchmarks do not establish actual generated-image quality.
- Speech duration has not been validated with actual TTS.

## 10. Evidence Inventory

All 35 references in the research audit were verified
before this document was generated.

| File | SHA-256 |
|---|---|
| `output/phase-i/b007-final-acceptance.json` | `2be8a7426cb1f44fc2a73b54ac9055f965dfd4682f5069544945fdaedcdf7d12` |
| `output/phase-i/b007-offline-execution.json` | `4a51fae42cd0ce583cca11cab74de946741740cc58331d2046c666bd42c47a22` |
| `output/phase-i/b007-offline-network.txt` | `4578592b404afc2075aa1accf62e0ce2b74c6270e4ca16a31eed23db592b2ed8` |
| `output/phase-i/b007-offline-stderr.log` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `output/phase-i/b007-offline-stdout.log` | `eed42899f177e993a0d92357768d6431a749e5dd6f1707c7ccd1b77e53bf2045` |
| `output/phase-i/b007-process-capture-test.json` | `46a0d986a4dd907e7f9cf09a277c0a9a23623e6b8b1a4d927624618ef67da939` |
| `output/phase-i/b007-supplementary-execution.json` | `554505102df8be6c440a85d97dc1f58b4872649126e2b1d3174d9ebf3dc994b0` |
| `output/phase-i/b007-supplementary-network.json` | `551f1b797b7ab3cda3cadbac3d1853d5a1aa4e7c8c60a0fecf9cae005794a135` |
| `output/phase-i/b007-supplementary-readiness.json` | `334ab3ad68750f0c3013a7a6dde54097a7537619e8b138bac5a473443b8f876b` |
| `output/phase-i/b007-supplementary-stderr.log` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `output/phase-i/b007-supplementary-stdout.log` | `6674fd1ab3e1e0045dac2150cbb5ebffd9bc512e538324032a630403075c54b3` |
| `output/phase-i/execute-b007-supplementary.py` | `4206eca99619efa5153ce34c29e357a5d8cb53be9f11c58d548da042e672725d` |
| `output/phase-i/llama-reliability-benchmark-006.json` | `1fad3756e9ef292132b9df50ffba65333cd99c156d2d6e328cfdb67ab9d76244` |
| `output/phase-i/llama32-multistage-benchmark-005.json` | `e776d36336901f9b5f758bade59711fa2f52f7283ccec3f1f1ddedde9fd9b531` |
| `output/phase-i/llama32-offline-benchmark-007-supplementary.json` | `b17469f5d26e4355cf4cd1e23f11d3212f7864853a0833798d1015fb07d16cdd` |
| `output/phase-i/llama32-offline-benchmark-007.json` | `05e11f9a6781e289b599255ba31a43aa6776935125ae0e3b4d6850ba95bc66e5` |
| `output/phase-i/llama32-screenplay-benchmark-003.json` | `cefab3b2a99d6695a8008bf566e602006ee8cb0a18c067a86e6a6a9f2cd00ac7` |
| `output/phase-i/llama32-story-outline-benchmark-002.json` | `bca04747454fa210b7f5f07de615eee3289367e8746391759f211834429548c2` |
| `output/phase-i/llama32-storyboard-benchmark-004.json` | `d8a82cfefdf4874ab111c5f466fb3270a93fc845c79119c2b07a2f9a9f4ef3ab` |
| `output/phase-i/llama32-structured-benchmark-001.json` | `f3ca3bdc7791a545c17112a415f6c0eaf682b1a3d884b5fb78205f47ba620556` |
| `output/phase-i/model-comparison-b001-b002.json` | `a305654e550cdc791e926dd194042b224bea0a5ab4b9b3d0ccbe64cb6e8fd244` |
| `output/phase-i/model-comparison-b003.json` | `5465fc11570417af9feead0ddfc0ccb21c626b6c934472fced12e1c9364f8d24` |
| `output/phase-i/model-comparison-b004.json` | `30e0b197b8740d069e9938bf8b3e700089040c793dbb38c287dfce733470071d` |
| `output/phase-i/model-comparison-b005.json` | `c89842cbeb051dbd948481162c5ed959f09f8691ef275d513400ff94b69ffb8b` |
| `output/phase-i/model-comparison-b006.json` | `df4ec5d69084a67b495e44402d7dc2279124a182032990f9cfe19643d3132552` |
| `output/phase-i/model-license-discovery.json` | `7f97839aab544df8e8942857e1ec23977ce7b6d79a4062e3919c8d91d269eced` |
| `output/phase-i/qwen-reliability-benchmark-006.json` | `14ab21525c8312d7245160a7883359d407fbd3b50eb7e8f45d5574bcd9058c7a` |
| `output/phase-i/qwen25coder-multistage-benchmark-005.json` | `bdcb7a15387895ab3b77a29ba5ffcc880d6b8612c77ad7886df54b9d34f90f28` |
| `output/phase-i/qwen25coder-screenplay-benchmark-003.json` | `1623f801f81fe65c256a66fcb2a41a11f2971ca9566da9fb9d068128478b9a19` |
| `output/phase-i/qwen25coder-story-outline-benchmark-002.json` | `0f9543055ad4eb0b2f7e08fc0c67287b5ba44f9d48aefaf70cc6805737a244a1` |
| `output/phase-i/qwen25coder-storyboard-benchmark-004.json` | `a46d6568a70b3106ce42cd0630a30fa91c11f9a99e9e221b1eb289c11b14c797` |
| `output/phase-i/qwen25coder-structured-benchmark-001.json` | `fce641ff11fa810bcb48adb9f7df1c671df423f994622728ddf9de774995ad9c` |
| `output/phase-i/run-b007-offline.py` | `85bbe3d5ae987302e578c88ca50445b036bfc8d9f15669c2757e014d1057d376` |
| `output/phase-i/run-b007-supplementary.py` | `2bdc301816a733df69e4ab47d2600adb7fcabdc3041b2fd1fc6fbee91d16175a` |
| `specs/002-storyboard-engine/spec.md` | `02260d6bfeb0f7460d709d7d16b80a0897e29bc367a554bfbd46cf55024e0ed7` |
