# T001 release and constraint audit

- Local main and the Feature 009 release tag resolve to `7b7bb81`. The original pilot remains at SHA-256 `38b8c323ce91e58ef1e5e1cfc1f427ec92aa05444c589f7c213d44c6fab2f53f`.
- The Feature 002 episode brief permits 120–2,880 frames and 1–24 shots. Its approved creative storyboard also caps duration at 2,880 frames. At 24 fps, each proposed 2,400-frame segment runs for 100 seconds and fits the released contract.
- Feature 001 uses 1920×1080, 24 fps H.264 video and 48 kHz stereo AAC. Its PCM work uses exactly 2,000 samples per video frame. A 14,400-frame episode implies 28,800,000 samples per channel and ten minutes of intended playback. Verify the final profile and frame count rather than inferring them from segment duration metadata.
- Feature 003 owns the shared GPU admission, unresolved dispatch evidence and process cleanup. Feature 004 synthesis uses a pinned Windows CPU environment. Feature 006 stores explicit versioned reuse grants and snapshots. Existing approvals are bound to their own scope. Production of the new episode requires its own approvals.
- The 60-second pilot is a verified release artifact. A longer episode throughput estimate still requires measurement. No model or dependency addition is authorized by the technical audit.
