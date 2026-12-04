# ADR 0009 — Resource admission and benchmarks

**Status** Accepted on 2026-12-05.

Use workload-specific admission thresholds and a shared Windows telemetry boundary for benchmark workloads. Capture physical memory, commit headroom and VRAM independently. Use effective thresholds within the existing workload bounds and record overrides in each run report.

Keep GPU dispatch and release under the existing managed runtime and durable resource ownership rules. The benchmark observes those boundaries and records admission and cleanup outcomes. The CPU render comparison uses the existing renderer, media verification and shot cache.

Store versioned benchmark evidence in project output directories. The design uses the existing local tools and Python stack.
