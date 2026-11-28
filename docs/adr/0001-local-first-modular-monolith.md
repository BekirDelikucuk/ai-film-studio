# ADR-0001: Local-First Modular Monolith

## Status

Accepted

## Context

AI Film Studio is developed by a single developer.

The target machine runs Windows with an NVIDIA RTX 3050 Ti, 4 GB VRAM and 16 GB RAM.

The project requires zero paid API usage and zero mandatory software subscriptions.

The application integrates multiple local AI models and media processing tools.

## Considered Options

1. Modular monolith.
2. Microservices.
3. Cloud-based distributed architecture.
4. Commercial AI video platform integration.

## Decision

Use a local-first modular monolith with Python 3.11 and uv.

Use explicit provider interfaces for local AI services.

Reuse the existing GPU-enabled Ollama container.

Run the core application directly on Windows.

Begin with a CLI and local filesystem storage.

Introduce SQLite and graphical interfaces only when justified by approved feature requirements.

Use FFmpeg as the canonical rendering engine.

Treat CapCut integration as optional.

## Rationale

- Lower hardware and infrastructure overhead.
- No mandatory recurring software costs.
- Simpler debugging.
- Easier local testing.
- Replaceable AI providers.
- Incremental feature development.
- Reduced architectural complexity.

## Consequences

GPU-intensive workloads must execute sequentially.

Large AI models require hardware benchmarks before adoption.

Local rendering performance may limit episode production throughput.

The initial implementation will not support multi-user distributed execution.

## Reconsideration Conditions

Reconsider implementation details when:

- Measured hardware constraints prevent required workflows.
- Project persistence becomes insufficient.
- A visual interface becomes necessary.
- Local workload coordination becomes unreliable.

Any architectural change must preserve the local-only constitution.