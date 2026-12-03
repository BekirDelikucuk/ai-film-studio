# Feature 005 pilot acceptance

The developer approved the six proposed images. Feature 003 stored six immutable approvals and exported `export-55479426f03a4cb3b636055ddd2ec837`. The authorized Feature 004 speech job is `job-ac063b85330847f499451eb60d77927c`. The explicit audio approvals bind `manual-line-003` and `manual-line-006` to their released Emma WAV digests.

Assembly verified creative approval, selected image approvals, source speech, media digests and exact shot timing. It staged verified assets in a dedicated renderer project. During preflight, one render attempt exposed the missing renderer assets directory and a second exposed the required project-relative `assets/` prefix. Both failed before rendering. The corrected layout preserves all approved media and permits reruns of preparation without changing staged bytes.

The successful Feature 001 render job was `job-ab8e196f973c49c1bdc4f332ae6bc7b0`. All six shots were rendered with no cache hits, and verified publication took 95.417 seconds. Independent FFprobe frame counting found exactly 1,440 H.264 frames at 1920×1080 and 24 fps. The container is 60.000 seconds long and includes stereo 48 kHz AAC. A complete FFmpeg video-and-audio decode succeeded.

The playable MP4 is `output/phase-n/signal-from-tomorrow.mp4`. The SHA-256 is `38b8c323ce91e58ef1e5e1cfc1f427ec92aa05444c589f7c213d44c6fab2f53f`. The release-independent media report is `output/phase-n/signal-from-tomorrow-verification.json`.

Decoded audio contained audible segments within the two intended shot windows, around 20.38–21.10 and 50.38–50.98 seconds at a −45 dB silence threshold. The source clips were placed at their respective shot starts. The short delay before each audible segment comes from the approved WAV clips.

The full regression passed 4,401 tests in 478.03 seconds. Ruff lint passed, canonical LF formatting checked 303 Python files, and strict mypy checked 150 source files.

On 2026-12-04 the developer approved the completed film identified by the SHA-256 above and authorized the Feature 005 local release. Commercial distribution remains a separate decision. Previously deferred upstream physical network-disconnection checks remain unverified.
