# Architecture and Component Contracts

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; design approval pending
**Specification:** Approved v1.0.0
**Baseline:** 39589de

## 1. Architectural Objectives

Implement the Storyboard Engine as a separate bounded
context within the existing modular monolith.

Preserve the accepted Feature 001 rendering behavior.

Keep creative generation independent of concrete
language model implementations.

Separate stochastic creative generation from
deterministic application control.

Avoid unnecessary services, databases and dependencies.

## 2. Dependency Rules

The storyboard domain must not depend on application,
infrastructure or interface modules.

Application services depend on the domain and
explicit application ports.

Infrastructure adapters implement application ports.

CLI handlers depend on application interfaces and
the production dependency factory.

The composition root constructs concrete adapters.

Dependencies must not form circular imports.

Reuse the existing CameraMotion vocabulary without
modifying the accepted renderer contract.

Feature 001 must remain usable independently of
Ollama availability.

Importing the application must not initiate inference
or connect to an external service.

## 3. Component Inventory

### CMP-001 - LanguageModelProvider

Defines model-independent structured generation,
model discovery and controlled session capabilities.

Accepts bounded, validated generation requests.

Returns structured provider responses and metadata.

Does not approve creative documents.

### CMP-002 - OllamaProvider

Implements the local language model provider port.

Uses HTTPX and the authorized loopback endpoint.

Verifies installed model identity.

Applies request and response size limits.

Disables redirect following and environment proxy use.

Must not automatically download model weights.

Maps transport, protocol and provider failures into
explicit application-understandable error categories.

### CMP-003 - GenerationService

Coordinates the sequential generation workflow.

Validates inputs before inference.

Obtains resource ownership before model operations.

Persists accepted stages before reporting recoverable
progress.

Coordinates final assembly and technical job completion.

Does not automatically approve creative output.

### CMP-004 - ShotPlanner

Constructs authoritative scene and shot metadata.

Assigns deterministic identifiers and ordering.

Allocates exact integer frame budgets.

Validates scene capacity and speech relationships.

Must not hardcode the research pilot.

### CMP-005 - ContextBudgetPolicy

Determines whether a generation request is admissible.

Accounts for prompt instructions, serialized inputs,
schema overhead and output reserve.

Rejects or safely partitions oversized requests.

Must not silently truncate essential story information.

Exact model-specific accounting and conservative
admission rules require a detailed provider contract.

### CMP-006 - RetryPolicy

Classifies recoverable output failures.

Permits at most three attempts per logical stage
within a generation execution.

Detects repeated rejected output hashes.

Produces bounded correction feedback.

Does not automatically retry uncertain transport
or server-state failures.

### CMP-007 - ModelSession

Coordinates model identity and job-level residency.

Allows sequential compatible inference requests.

Requests unloading of application-owned model resources.

Verifies post-job provider state.

Does not unload externally owned models without
authorization.

### CMP-008 - ResourceCoordinator

Provides cooperative local resource ownership.

Prevents overlapping application-owned inference jobs.

Records unresolved provider-state uncertainty.

Must not silently treat a stale local lock as proof
that remote inference has stopped.

### CMP-009 - StageRepository

Stores validated stage results with content identities.

Supports compatible stage lookup and verification.

Rejects corrupted or incompatible persisted artifacts.

Must not expose incomplete writes as valid cache hits.

### CMP-010 - JobRepository

Persists technical generation job state.

Records progress, errors and stage references.

Supports independently validated recovery.

Does not represent technical completion as creative
approval.

### CMP-011 - RevisionRepository

Persists creative document revisions.

Protects approved revisions from replacement.

Provides exact content lookup for validation and approval.

Does not grant approval itself.

### CMP-012 - RecoveryService

Inspects incomplete or failed jobs.

Revalidates compatible accepted stages.

Determines which work can safely be reused.

Requires resolved provider state before new inference.

Recovery must not silently reset retry budgets or
erase previous failure evidence.

### CMP-013 - ApprovalService

Validates the exact revision submitted for approval.

Requires an explicit user authorization.

Creates a content-bound approval record.

Does not start inference.

Rejects mismatched or stale revision identities.

### CMP-014 - RegenerationService

Creates a new unapproved creative revision.

Regenerates only the explicitly selected shot content.

Preserves unaffected valid content and metadata.

Uses the same provider, validation, retry and resource
ownership contracts as ordinary generation.

Does not overwrite approved revisions.

### CMP-015 - ContentIdentity

Calculates versioned canonical content identities.

Separates content hashes from generation cache keys.

Uses SHA-256.

Canonicalization must not depend on formatting,
filesystem location or transient runtime metadata.

Exact canonicalization rules require a data contract.

### CMP-016 - PromptRegistry

Provides versioned generation prompt templates.

Separates trusted instructions from untrusted
episode and model-generated content.

Makes prompt identity available to provenance
and cache key construction.

## 4. Application Port Contracts

Proposed application ports:

- LanguageModelProvider.
- StageRepository.
- JobRepository.
- RevisionRepository.
- ResourceCoordinator.

Supporting policies and pure functions should remain
direct domain or application dependencies where
an interface does not provide meaningful isolation.

Do not create unnecessary abstraction layers.

The provider must not return unvalidated content
as an accepted creative domain document.

Repository ports must distinguish missing,
incompatible and corrupted stored content.

Exact method signatures and return models will be
defined alongside the data and persistence contracts.

## 5. Generation Stage Graph

The logical stage dependency graph is:

    EpisodeBrief
        -> StoryOutline
        -> ScreenplayDraft
        -> ShotPlan
        -> VisualEnrichmentGroups
        -> CreativeStoryboard

StoryOutline and ScreenplayDraft are stochastic
creative generation stages.

ShotPlan and final assembly are deterministic
application stages.

Visual enrichment is performed in ordered groups
of at most two shots.

Each accepted stage has its own provenance and
dependency identity.

Stages must execute sequentially.

Human review and approval are separate operations.

## 6. General-purpose Shot Planning

Validate the requested frame and shot budgets.

The screenplay must contain at least one scene
and no more scenes than requested shots.

Assign every scene at least one shot.

The proposed initial scene allocation divides the
requested shot count evenly across ordered scenes.

Any remaining shots are assigned to the earliest
scenes in their established order.

The proposed algorithm is:

    base_shots, remainder = divmod(
        target_shot_count,
        scene_count,
    )

Each scene receives base_shots plus one when its
zero-based index is smaller than remainder.

Construct globally ordered shots from the scene
allocation.

Allocate frames using:

    base_frames, remainder = divmod(
        target_duration_frames,
        target_shot_count,
    )

Each shot receives base_frames plus one when its
zero-based index is smaller than remainder.

Every shot receives at least 24 frames.

The total must match the requested budget exactly.

Scene duration is derived from its assigned shots.

Creative composition, visual framing and camera
motion proposals must respect the planned scene.

The application assigns authoritative identifiers,
frame counts and validated reference relationships.

## 7. Speech Placement Policy

Screenplay speech remains distinct from scene
action and visual instructions.

Each accepted speech item must have an explicit
speech source and appropriate speaker identity.

The initial planner preserves screenplay speech
ordering within each scene.

It must not silently truncate, omit or rewrite
accepted dialogue to fit shot timing.

An off-screen speaker need not be visually present.

A silent shot must not contain an inconsistent
speech identity.

The detailed speech allocation contract must
define capacity, assignment and overflow behavior.

Estimated speech duration is not verified audio
duration.

Actual synthesized speech timing remains outside
Feature 002.

## 8. Model Session Lifecycle

The proposed session lifecycle is:

1. Acquire cooperative resource ownership.
2. Verify provider availability and installed identity.
3. Verify the initial loaded-model state.
4. Start sequential authorized inference requests.
5. Retain the model between compatible stages.
6. Request unloading when the session ends.
7. Verify the resulting provider state.
8. Release ownership when safe.

A provider failure may leave model execution uncertain.

In that case, retain a persistent resource-blocked
state until a documented recovery action resolves it.

Client timeout alone does not prove server termination.

An empty loaded-model list alone may not establish
that all outstanding provider requests have ended.

Resource recovery must account for this limitation.

## 9. Retry and Failure Classification

Proposed error categories:

- InvalidInput.
- InvalidModelOutput.
- ContextBudgetExceeded.
- ProviderUnavailable.
- ModelUnavailable.
- ModelIdentityMismatch.
- ProviderProtocolError.
- ProviderTimeout.
- ProviderStateUncertain.
- ResourceBusy.
- PersistenceFailure.
- CorruptedArtifact.
- ApprovalConflict.
- Cancelled.

Names are provisional until the domain error
and CLI contracts are finalized.

Retry is permitted only for explicitly classified
recoverable generation failures.

Record each attempt and effective generation options.

At most three attempts are allowed for the initial
execution of a logical stage.

An identical rejected output must stop ineffective
automatic correction attempts early.

An explicitly authorized recovery execution may
require a separate documented attempt budget.

Previous attempts and failure evidence must be retained.

## 10. Technical Job State Model

Proposed technical states:

- PENDING
- VALIDATING
- GENERATING
- ASSEMBLING
- VERIFYING
- COMPLETED
- FAILED
- CANCELLED
- RESOURCE_BLOCKED

The normal successful transition sequence is:

    PENDING
        -> VALIDATING
        -> GENERATING
        -> ASSEMBLING
        -> VERIFYING
        -> COMPLETED

Active states may transition to an appropriate
failure, cancellation or resource-blocked state.

COMPLETED is terminal for a generation execution.

Recovery uses an explicitly authorized new execution
attempt referencing compatible completed stages.

The job contract must preserve prior attempt history.

Detailed transition and crash recovery rules must
be finalized before implementation.

A job cannot claim resource-safe completion while
provider state remains uncertain.

## 11. Creative Revision Lifecycle

A generated revision begins unapproved.

Structural validation establishes document validity,
not creative acceptance.

Explicit approval references the exact canonical
content identity.

Review does not authorize production unless an
approval operation has been completed.

A content edit or selective regeneration creates
a new validated but unapproved revision.

The original approved revision remains unchanged.

An approval record is not transferable to modified
creative content.

Technical generation status and creative revision
approval must remain independent.

## 12. Stage Identity and Invalidation

Use stage-specific generation identities.

Identity inputs include validated source content,
model digest, provider version, prompt version,
schema version and effective generation options.

Deterministic stages include the relevant algorithm
version and upstream content identities.

Changes to upstream content invalidate dependent
stages when their effective inputs change.

Changes to the episode brief must not blindly
reuse incompatible downstream results.

A local edit to one visual prompt should not require
regenerating unrelated story documents.

The final assembled creative revision must always
be validated after any content change.

Approval identities are separate from stage cache keys.

## 13. Persistence Boundaries

Store only bounded local documents under authorized
project storage roots.

Publish accepted stage results atomically before
recording them as recoverable.

Use explicit integrity verification before reuse.

Preserve failure and recovery evidence.

Reject unsafe paths and unauthorized replacement.

Protect approved creative revisions.

The persistence contract must specify write ordering,
concurrency limitations, recovery and failure semantics.

Atomic single-file replacement does not establish
a multi-document transaction.

## 14. Security and Trust Boundaries

User input and model output are untrusted data.

Neither may become executable shell commands.

Model-generated content must not authorize
filesystem access or change provider destinations.

The Ollama adapter may contact only its authorized
local endpoint.

No automatic remote download or cloud fallback
is permitted.

Validate identifiers before using them in paths.

Bound serialized input, response and diagnostic sizes.

Do not trust persisted JSON solely because its
filename or metadata declares it valid.

A content hash provides integrity checking,
not authenticity against a hostile local actor.

## 15. Resource Ownership Limitations

Application locking is cooperative.

It cannot prevent independent Ollama clients from
starting model requests.

GPU memory observations do not establish ownership.

Loaded-model discovery does not provide complete
server request tracking.

External clients must not interfere during
controlled generation acceptance tests.

The detailed resource contract must describe how
uncertain or abandoned application sessions block
new work until resolved.

## 16. Renderer Integration Boundary

Creative storyboard documents are not render-ready
Feature 001 storyboard documents.

Do not introduce fake image or audio paths.

Do not modify the accepted Shot and Storyboard models.

Reuse the existing camera motion vocabulary.

Future media providers and the episode orchestrator
will prepare verified renderer inputs.

Feature 001 regression acceptance remains mandatory.

## 17. Testing Boundaries

Domain rules must be testable without real AI.

Application services use fake or mocked ports.

Infrastructure tests verify local HTTP behavior,
strict parsing and persistence semantics.

Resource tests cover contention, cancellation
and uncertain provider state.

Integration tests cover stage reuse, corruption,
recovery and revision protection.

Real hardware inference tests remain opt-in.

The complete engine requires disconnected
acceptance and human creative review.

## 18. Remaining Design Contracts

Before implementation, finalize:

- Domain field definitions and limits.
- Strict JSON document schemas.
- Provider request and response contracts.
- Context admission and partitioning policy.
- Hard operation deadlines and cancellation.
- Speech assignment and overflow policy.
- Job state transitions and attempt history.
- Canonical serialization and content identities.
- Repository layout and atomic publication rules.
- Resource ownership and recovery rules.
- CLI arguments and exit code mappings.
- Requirements traceability and acceptance tests.

Unresolved design details must not be silently
invented during production implementation.

## 19. Approval

Specification approval: Granted.

Architecture and component design approval: Pending.

Implementation plan approval: Pending.

Production implementation authorization: Not granted.

Commercial model authorization: Pending.
