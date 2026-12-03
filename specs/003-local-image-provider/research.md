# Research — completed technical investigation

Baseline 786: 4283 pytest passes, Ruff pass, strict Mypy 109 files pass. Research evidence verified on target machine during baseline. Source context SHA256 9512e088bd4144b09bcc17a434f96a70aa71ae641eda6099eaedffda884aafb2.

| Evidence | SHA256 |
|---|---|
| output/phase-l/pilot-storyboard-batch-001.json | f1936dd8961a7c55cdba4a9ef34a321cc3303bb1623c85aee2337257bb63e969 |
| output/phase-l/pilot-offline-shot-001.json | b24904e04ff3892755107926c52d414cde8a240c96097ec16ca6da4435a128e2 |
| output/phase-l/research-closure-785.json | bae48a602ecf0e105f94fe1a7af0ba26fc3805c6322cd4691f2f1b794404b643 |

Technical research: 6/6 pilot frames generated; offline still generated while physical adapters disabled and no default routes observed in samples. Not a packet-level audit. 4 GB GPU demonstrated single-image production, not long-episode throughput. Reference reproduction pixel-exact for one text-only workflow only; no universal determinism promise. IP-Adapter smoke original report failed metadata check; corrective validation passed, original final live queue/history checks not executed. Subsequent conditioned runs passed those checks. Weight 0.5 is provisional, not an optimized production selection. Pilot visual acceptance failed; character consistency partial. Commercial authorization false.

## Pinned research model profile (proposed configuration values)
- ComfyUI commit 4ff9e8438fef74e5953a852e9ce22b738f0c837a, version 0.47.0.
- IPAdapter source commit a0f451a5113cf9becb0847b92884cb10cbdec0ef.
- Research config SHA256 d3c15763c9cbac1c382d5942dc40c443e6d80be559820ea871066f2d9a9b5070.
- Realistic_Vision_V5.1_fp16-no-ema.safetensors: 99a75a901f4fec732056930a89fa34cf360f6f72d75ce5bf333ddf82adf8dd2a.
- vae-ft-mse-840000-ema-pruned.safetensors: 735e4c3a447a3255760d7f86845f09f937809baa529c17370d83e4c3758f3c75.
- ip-adapter-plus-face_sd15.safetensors: 1c9edc21af6f737dc1d6e0e734190e976cfacf802d6b024b77aa3be922f7569b.
- CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors: 6ca9667da1ca9e0b0f75e46bb030f7e011f44f86cbfb8d5a36590fcd7507b030.
- REF-004: 2ee259a86fdcc76d3cd1de5a4ce888b4e600bfcf38e4bb203ba5506ac2505b29; approval report cee97250a5ffb34da796aecc9a6acb6269c01d9a8d9dfe6126625d621e4c6db2. Research face-only approval is limited, not full character or production image approval. Import/bind explicitly, preserving source evidence.

Approved creative pilot: observatory-signal, rev-bf8062fd201f4ebaa347f8bc9ec4cf21, content ff2f11a3c9d5a4fd4aa36ca8e1ae6148b1afb416993abb6a7975b2c9a0dd93fa, approval-c551d074bf6b4e49b78ca02f3a36a2a9, 1440 frames at 24 FPS. Do not alter revision.

## Deferred work
Face-only crop, canonical wardrobe, expression control, screen overlays/final reveal compositing, environment continuity, 1080p video and throughput verification. Final reveal must not be exposed in earlier shots. These remain limitations, not passed criteria. No fresh model/license research required for noncommercial technical development; license review remains mandatory before commercial use.
