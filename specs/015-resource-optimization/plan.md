# Feature 015 technical plan

**Status** Approved on 2026-12-05.

## Workloads and admission

Use three workload profiles. The CPU renderer profile uses the existing FFmpeg render path. The still image profile uses the existing local ComfyUI model and shot controls. The AnimateDiff profile describes only the existing reviewed experimental workflow. Keep the current production defaults and validated workload minimums. A scoped run may use a lower explicit threshold within that workload's supported range. Record both the threshold and the measured value in the report. A reading of 9.91 GiB of commit headroom can pass an applicable threshold below that value when the other required checks pass. Keep byte comparisons exact and round only for display.

Reuse the Windows memory and NVIDIA queries behind a shared telemetry boundary. Report available physical RAM, commit headroom calculated as commit limit minus current commit, free VRAM and GPU temperature independently. Collect free disk space for paths the selected workload uses. Record unavailable metrics with a reason. The CPU workload needs no NVIDIA reading. Image and motion retain their required start and in-flight checks. A busy or uncertain GPU lease defers the benchmark before dispatch.

The benchmark uses the existing managed runtime to own GPU dispatch and release. Failed or interrupted runs retain the existing provider checkpoints and completed artifacts. Cleanup uncertainty is recorded separately from the benchmark outcome and continues to block another GPU dispatch through the existing resource coordinator. Production CLI and API entry points retain their current settings and lease behavior.

## Benchmark command and evidence

Expose a Typer `benchmark resources` command family. Provide read-only sampling and a local render comparison. Expose image and motion benchmark dispatch only through their existing managed workflows, with an explicit workload selection and live-inference opt-in. Ordinary tests exercise those workflows with fakes.

For the render acceptance, use a disposable deterministic project with two or more static and moving shots and a bounded local PCM fixture. Compare cold and warm runs using the same storyboard, assets, render profile and tool versions. Use distinct outputs under the benchmark run directory. Populate the cache in the cold run and reuse it in the warm run. Verify both exports through the existing renderer and media inspection routines. Compare exact frame count, dimensions and audio presentation sample count. Record timings and cache counts and report whether the comparison demonstrated a reduction. Changes to renderer defaults require measured evidence.

Keep a versioned report per run under the project's ignored output directory. Record the workload, fixture or input identity, runtime/tool identity, effective thresholds, start/end and observed resource samples, elapsed time, artifacts, outcome and cleanup evidence. Write the report atomically. Deferred, interrupted and failed runs remain distinguishable from a successful verified output. Samples report observed minima or maxima within the measured interval.

## Verification

Use fake telemetry and providers to cover missing measurements, scoped thresholds near the measured boundary, lease contention, sequential release and cleanup uncertainty. Validate cold and warm render output with local FFmpeg and FFprobe and capture the report. The default acceptance run uses CPU only. Live image and motion benchmarks require explicit opt-in and the existing configured local runtimes. Run Ruff, mypy and the full pytest regression.
