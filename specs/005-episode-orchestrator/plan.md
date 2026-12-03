# Feature 005 implementation plan

**Status:** Developer approved. See [approval.md](approval.md).

Use the existing modular monolith and project-local artifacts. Add an orchestration application service that verifies approved upstream inputs and maps them onto the unchanged renderer storyboard contract. Reuse the renderer's normal validation, job recovery, render and probe paths. The orchestrator acquires its own preparation lock only as needed and releases it before calling a provider or renderer entry point that owns its lock.

1. Verify the creative revision with Feature 002. Validate image approval, candidate data and media via Feature 003. Validate the saved Feature 004 job, matching speech manifest and exact approved WAV digests.
2. Derive the ordered renderer storyboard from the verified creative plan. Map the selected image path and camera motion. Attach the approved local speech WAV for a single-line shot. For an approved multi-line policy, concatenate verified PCM clips and revalidate the resulting duration. Keep silent shots silent.
3. Write a versioned orchestration manifest containing the approved input digests and generated storyboard digest. Publish assembly state atomically under a separate authorized directory. Verify the persisted inputs before reusing any prior preparation.
4. Invoke Feature 001 through its existing application boundary. Link the render job and published MP4 to the orchestration manifest. Use existing FFmpeg and FFprobe capabilities to verify full decode and exact profile, and record final media evidence.
5. Exercise interruption, corrupt assets, output collisions and successful fixture assembly before generating the real pilot. Keep generated artifacts outside release commits.

The Feature 004 acceptance record already binds the approved Emma WAV digests. Feature 003 generated six technically verified image candidates. A complete explicit image approval and selection still needs to be recorded for the chosen pilot frames.
