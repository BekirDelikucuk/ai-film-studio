# Local motion benchmark

The released renderer provides the deterministic still-motion baseline. The verified shot-005 baseline project is under `output/phase-q/t002-motion-baseline/`. It uses an approved PNG and a three-second zoom-in storyboard.

The optional AnimateDiff runner uses a fresh owned ComfyUI session, the verified input candidate and an isolated base directory. Configure the exact node commit, model SHA-256 and profile described in [benchmark evidence](research.md). The local fixture driver is `output/phase-q/t003-animatediff/run-benchmark.py`. Its configured retry resources apply to that approved test only.

Start the experimental driver only after verifying its runtime and obtaining the specific live GPU authorization. It records workflow, terminal API history, frame hashes and resource results under the attempt. An unresolved shared session blocks new inference and requires explicit resource recovery before a new operation.

The experimental input and preview are held separately from production output. The visual comparison links are `output/phase-q/t002-motion-baseline/output/baseline.mp4` and `output/phase-q/t003-animatediff/animate-diff-shot-005-verified.mp4`.
