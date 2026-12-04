# Long-episode assembly

Feature 010 keeps the creative segment limits from Feature 002. In the approved scaffold, six segment revisions of 2,400 frames sum to 14,400 frames at 24 fps. The generation briefs and scaffold are stored under ignored `output/phase-s/the-second-signal/`.

Each segment receipt names the slot, approved creative revision/content/approval IDs, exact frames, rendered MP4 path and its digest. Asset paths are relative to the selected project. An assembly input JSON contains the original `plan` plus the full list of `segments` receipts. Receipt order is independent of the ordered slots recorded in the plan.

```powershell
uv run --offline --no-sync python -m ai_film_studio long-episode stage episode-plan.json segment-receipt.json --project-root ROOT
uv run --offline --no-sync python -m ai_film_studio long-episode assemble assembly-input.json --project-root ROOT
```

Staging verifies the creative approval, input bytes and media frame count, and publishes an immutable checkpoint. Repeating the assembly revalidates its checkpoints. The final MP4 and manifest are published together under `.long-episodes/` only after the cumulative video and audio presentation checks and a full decode. To replace a staged selection, use a separately approved plan identity and preserve the original evidence.
