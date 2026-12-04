# Feature 015 task catalog

**Status** T001–T006 verified on 2026-12-05.

- [x] T001 Verify the Feature 014 baseline and map Windows telemetry, runtime ownership and renderer cache controls.
- [x] T002 Define and test workload profiles, independent telemetry fields and resource admission outcomes.
- [x] T003 Reuse the managed provider lifecycle and verify deferral, sequential dispatch, release and uncertain cleanup with fakes.
- [x] T004 Implement and verify the local CPU render comparison, media checks and measured report.
- [x] T005 Expose the benchmark commands, document thresholds and record the disposable acceptance run.
- [x] T006 Run the full regression and record verified outcomes and supported comparisons.

T001 used local `main` at `1d3fcdd`. The existing Windows backend reads physical memory and commit headroom separately and samples NVIDIA telemetry. `ResourceSample` checks admission and running limits, `ManagedRuntime` owns image and experimental motion dispatch, and `RenderService` provides a verified reusable shot cache.

Twenty-nine focused resource, runtime and motion tests passed. They covered incomplete telemetry, exact threshold comparison, recorded deferral/interruption/failure, successive verified release, blocked follow-up after uncertain cleanup and explicit live inference opt-in. Ruff and mypy passed.

The CPU comparison rendered 48 frames at 1920×1080 with 96,000 audio presentation samples per channel. Cold render took 10.03 seconds and rendered two shots. Warm render took 5.94 seconds and reused two shots. The MP4 SHA-256 digests matched. The local report is `output/resource-benchmarks/a050664ff98d496082825981303c8536/report.json`. The measured reduction is specific to that fixture and run. No live GPU dispatch was exercised.

A repeat with final code produced the same media dimensions, frame and sample counts, cache counts and matching MP4 hashes. Its cold and warm times were 11.14 and 6.47 seconds. The local report is `output/resource-benchmarks/6a29dcd7a79545c3acc74ff205b590e9/report.json`. A separate telemetry-only invocation read 6,116 MiB of available physical memory, 8,371,130,368 bytes of commit headroom, 3,902 MiB of free VRAM and 46 °C GPU temperature.

The full regression passed all 4,449 tests in 537.24 seconds.
