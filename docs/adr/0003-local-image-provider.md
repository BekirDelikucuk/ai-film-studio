# ADR-0003: Local Image Provider and Cross-Provider Resource Ownership

## Status
Proposed — explicit developer approval required. Extends ADR-0001/0002; does not supersede creative or renderer contracts.

## Decision
Add `ai_film_studio.image_provider` as a bounded context with explicit ports, approved creative input adapter, deterministic workflow construction, separate candidate storage and human image approval. Use existing reviewed ComfyUI SD 1.5 research profile provisionally. Local numeric loopback only, owned fresh server, no automatic downloads or cloud fallback. Reuse the existing project/shared lock ordering and shared state directory; extend both provider admission paths to reject unresolved image sessions. Distinct image session/recovery records rather than pretending Ollama unload semantics apply to ComfyUI. Add lazy CLI group. Export image bindings, not a render-ready storyboard or episode. See Feature 003 plan and contracts for details.

## Alternatives
Embedding image generation in renderer would couple deterministic rendering to stochastic providers. A separate service or database adds unnecessary overhead. Attaching to arbitrary running ComfyUI makes ownership and cleanup ambiguous. Reusing storyboard write authorization for images violates its existing boundary. These are rejected for MVP.

## Consequences
Fresh process per shot adds startup overhead but makes ownership and evidence simpler. Cooperative locks cannot control external clients or renderer; operator sequencing remains required. Cross-provider guard needs a small backward-compatible Feature 002 infrastructure change and regression coverage. Technical readiness does not imply visual acceptance or commercial rights. No dependency additions authorized. Image quality improvements are deferred to the roadmap; monitor compositing is proposed for Feature 005, subject to its own specification.

## Approval
Pending. No implementation or release authorized by this draft alone.
