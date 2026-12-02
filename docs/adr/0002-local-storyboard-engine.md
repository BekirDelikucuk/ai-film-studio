# ADR-0002: Local Storyboard Engine and Resource Ownership

## Status

Accepted

Explicit developer architecture approval granted.

Approval ID: design-approval-feceae98f1aa4fc1879fba603d8ea6ca

## Context

Feature 001 provides an accepted local video renderer.

Feature 002 introduces structured English screenplay
and cinematic storyboard generation using Ollama.

The target workstation has an NVIDIA RTX 3050 Ti
Laptop GPU with 4 GB VRAM and 16 GB RAM.

The application must preserve local-only inference,
offline operation, explicit human creative control
and zero required paid API usage.

This decision extends ADR-0001.

The approved specification and behavioral contracts
remain authoritative.

## Considered Options

1. Extend the renderer domain directly with AI generation.

2. Introduce a separate storyboard bounded context
   inside the existing modular monolith.

3. Introduce an independent generation microservice.

4. Ask the model to generate complete authoritative
   render-ready storyboard documents in one request.

5. Use staged creative proposals with deterministic
   application-owned validation and planning.

## Decision

Use options 2 and 5 together.

### AD-001 - Bounded Context

Introduce the storyboard bounded context under:

    src/ai_film_studio/storyboard/

Preserve domain, application, infrastructure and
interface dependency boundaries.

Do not couple creative generation documents directly
to the existing render-ready storyboard model.

Reuse the accepted CameraMotion vocabulary.

### AD-002 - Local Provider

Use an explicit model-independent LanguageModelProvider
application interface.

The initial adapter communicates with the existing
local Ollama container through:

    http://127.0.0.1:11434

No external inference fallback or automatic model
download is permitted.

The technically selected primary model is
llama3.2:latest with the approved research digest.

Commercial model authorization remains separate.

### AD-003 - Staged Generation

Generate structured creative proposals through
bounded sequential stages:

- Episode brief validation.
- Story outline generation.
- Scene allocation generation.
- Partitioned screenplay generation.
- Deterministic shot planning.
- Partitioned visual enrichment.
- Deterministic creative assembly.
- Immutable revision publication.

Provider proposals are not authoritative domain
documents until independently validated.

Application code owns identifiers, frame counts,
relationships and storage references.

### AD-004 - Context and Timing

Retain the initial 4096-token context setting.

Use compact request-specific provider schemas,
bounded output reservations and explicit admission.

Do not silently truncate essential story context.

Perform early controlled hardware calibration
before completing T020.

Application code determines exact shot and frame
allocation at 24 FPS.

Manual timing adjustments preserve the original
total duration and revalidate speech placement.

### AD-005 - Local Persistence

Use bounded versioned JSON records and local files.

Do not introduce SQLite or a database service
for this feature unless a separately approved
requirement justifies it.

Persist validated stage content, provenance,
execution history and immutable creative revisions.

Use content-aware generation identities.

Use atomic replacement for mutable indexes and
no-overwrite publication for immutable content.

Preserve source-document references needed to
validate historical creative revisions.

### AD-006 - Resource Ownership

Use cooperative cross-process application locking.

Use one owned inference request at a time.

Persist active-session and request-in-flight
evidence before inference dispatch.

Unresolved provider execution uncertainty blocks
subsequent inference.

Verify controlled unloading during normal cleanup.

Do not unload unrelated externally owned models.

Operator-assisted recovery does not independently
prove server-side restart or physical GPU release.

Existing renderer processes and unrelated Ollama
clients are outside the initial lock protocol.

The operator must execute incompatible rendering
and inference workloads sequentially.

A common scheduler remains a future integration
responsibility.

### AD-007 - Human Creative Control

Generated creative revisions are unapproved.

Explicit approval binds the revision identity and
canonical creative content SHA-256.

Manual edits and selective regeneration produce
new unapproved revisions.

Preserve original historical revisions and
their matching approval evidence.

The initial Feature 002 pipeline does not require
a mandatory intermediate screenplay approval
before storyboard generation.

Screenplay content remains available for inspection.

This feature-specific decision refines the separate
screenplay and storyboard review sequence described
in the general system architecture.

The developer explicitly approved this refinement
as part of the final design approval.

Human approval remains mandatory before accepted
creative content is used for downstream production.

This decision does not authorize automatic publishing.

### AD-008 - CLI Integration

Introduce a separate storyboard command group
inside the existing Typer application.

Preserve the accepted renderer commands and
numeric exit-code vocabulary.

Provider dependencies must be initialized lazily.

Inspection, validation, editing and approval must
not start inference.

### AD-009 - Testing and Dependencies

Use the existing approved Python application stack.

Mock AI providers in ordinary automated tests.

Real hardware tests require explicit opt-in.

Use the 48-task implementation plan and the
184 planned verification obligations.

Materialize the four supplemental record schemas
during T003.

Verify all 28 minimum schema resources locally.

The proposed development-only jsonschema dependency
requires separate review and approval.

This ADR does not authorize dependency installation.

### AD-010 - Feature Boundary

Feature 002 produces validated creative documents.

It does not generate actual image, speech,
motion or final video assets.

It does not implement long-episode orchestration,
REST APIs, a studio dashboard or CapCut integration.

Those capabilities remain governed by the
approved development roadmap.

## Rationale

A separate bounded context preserves the accepted
renderer contract and isolates stochastic generation
from deterministic media production.

Staged proposals reduce the amount of authoritative
metadata assigned to the language model.

Explicit provenance and immutable revisions improve
recovery, traceability and human creative control.

Cooperative resource ownership provides a practical
initial coordination mechanism within the target
single-user workstation constraints.

## Consequences

The implementation requires multiple bounded
provider requests for a complete episode.

Context admission may reject structurally valid
large requests.

The complete pipeline has not yet demonstrated
required generation quality or throughput.

Local artifacts require storage management.

Cooperative locking cannot prevent interference
from non-participating external clients.

Atomic publication does not guarantee multi-file
transaction semantics or sudden power-loss durability.

The selected model can produce structurally valid
but semantically unsuitable content.

Full provider compatibility, disconnected operation
and human creative acceptance require actual tests.

## Reconsideration Conditions

Reconsider implementation details if:

- The mandatory pilot cannot fit the context policy.
- Real model behavior cannot satisfy required output
  validation and generation quality.
- Resource ownership cannot be safely maintained.
- The approved manual editing workflow is insufficient.
- Persistent artifacts exceed practical local limits.
- Renderer compatibility cannot be preserved.
- Model licensing prevents intended future use.

Do not change approved behavioral requirements
without the required specification amendment.

## Related Documents

- ADR-0001.
- Approved project constitution.
- Approved product vision.
- Approved system architecture.
- Approved development roadmap.
- Feature 002 specification and clarifications.
- Feature 002 implementation plan and architecture.
- Feature 002 detailed contracts and reconciliation.
- Feature 002 test strategy and traceability.
- Feature 002 implementation tasks.
- Feature 002 design resolution and test ownership.

## Authorization

Specification approval: Granted.

Architecture decision approval: Granted.

Final implementation design approval: Granted.

Production implementation authorization:
Not granted.

Commercial model authorization: Pending.
