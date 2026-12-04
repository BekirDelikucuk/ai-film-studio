# Feature 010 implementation plan

**Status:** Approved and verified

The released Feature 002 brief and creative storyboard cap a revision at 2,880 frames. Reuse this released boundary by introducing an explicit long-episode assembly plan over independently approved segment revisions, rather than changing the creative storyboard contract. Preserve module boundaries and reuse local provider and renderer entry points.

1. Verify the Feature 009 baseline and enumerate upstream duration, profile and recovery limits. Obtain approval of the long-episode premise, continuity and segment frame allocations.
2. Define strict long-episode and segment records with stable identities, explicit approvals and cumulative frame ranges. Add rejected cases for missing, duplicated, reordered or tampered segment evidence as appropriate to the contract.
3. Implement checkpointed segment preparation and assembly through the existing service boundaries. Record resource data across compute, disk and elapsed time, and avoid simultaneous GPU workloads.
4. Validate segment outputs and compose the long episode. Reuse FFmpeg and the exact audio/sample verification patterns. Measure segment joins and complete decode before publication.
5. Exercise a fixture end to end, then run the authorized real production pipeline. Record output and creative review separately. Do not stage generated media.

No new dependencies, model downloads, experimental motion requirement, or cloud service are proposed. A concrete Windows benchmark will establish attainable throughput on the 4 GB GPU.
