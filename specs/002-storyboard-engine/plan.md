# Implementation Plan: Storyboard Engine

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; design approval pending
**Specification:** Approved v1.0.0
**Baseline:** 39589de
**Dependency:** Feature 001 Local Video Renderer
**Release baseline:** v0.1.0-local-renderer

## 1. Implementation Objective

Implement a local, AI-assisted creative production
planning engine for English-language cinematic films.

Convert a validated episode brief into a structured,
reviewable and explicitly approvable creative storyboard.

Preserve the accepted Feature 001 renderer contract.

## 2. Governance and Authorization

The developer has approved specification v1.0.0
and behavioral contracts CL-001 through CL-013.

Implementation planning is authorized.

Production implementation remains subject to
completion and approval of the SDD design artifacts.

Commercial model authorization remains pending.

This plan must not silently override an approved
functional requirement or behavioral contract.

## 3. Technical Context

- Python 3.11.
- Windows workstation.
- NVIDIA RTX 3050 Ti Laptop GPU with 4096 MiB VRAM.
- Approximately 16 GB installed system RAM.
- Existing Docker Desktop Ollama environment.
- Local HTTP endpoint at http://127.0.0.1:11434.
- Existing HTTPX, Pydantic, Typer and Rich dependencies.
- Pytest, Ruff and strict Mypy quality gates.
- Local JSON persistence.
- SHA-256 content identities.
- No paid inference APIs.
- No external inference fallback.

No additional dependency is planned initially.

Any new dependency requires documented justification
and compatibility assessment.

## 4. Architectural Approach

Continue the existing modular monolith and
ports-and-adapters architecture.

Introduce a separate storyboard bounded context
inside the existing Python package.

Do not introduce a new service, database or
Docker container solely for this feature.

Domain models must not depend on Ollama, HTTPX,
filesystem adapters or CLI presentation.

Application services coordinate domain policies
through explicit provider and repository interfaces.

Infrastructure adapters implement external
and local persistence interactions.

## 5. Proposed Source Organization

The proposed package structure is:

    src/ai_film_studio/storyboard/
        domain/
        application/
        infrastructure/
        interfaces/
        prompts/
        config.py
        bootstrap.py

Detailed module boundaries and public interfaces
will be defined in component contracts.

The existing renderer remains independently usable.

Changes to the root CLI must be limited to
necessary integration and verified compatibility.

## 6. Creative Domain Documents

Define versioned strict domain documents:

- EpisodeBrief.
- StoryOutline.
- ScreenplayDraft.
- CreativeStoryboard.
- ApprovalRecord.

Supporting contracts will represent:

- Characters and locations.
- Ordered story beats and scenes.
- Speech instructions and speech sources.
- Creative shots and camera motion.
- Authoritative frame allocation.
- Generation provenance.
- Persistent generation jobs.
- Accepted and rejected generation attempts.
- Revision identities and dependency relationships.

Creative documents must not claim that image
or speech media already exist.

Exact fields, constraints and serialization
rules belong to data-model.md and JSON contracts.

## 7. Input and Timing Contract

The initial MVP supports:

- English creative content.
- 120 to 2880 integer frames at 24 FPS.
- One to twenty-four shots.
- A minimum of 24 frames per shot.

Invalid duration and shot-count combinations
must be rejected before inference.

Use quotient-and-remainder frame allocation.

Assign remaining frames to the earliest shots
in their established order.

The final total must equal the requested frame
budget exactly.

All authoritative identifiers, ordering and
frame counts are application-owned.

## 8. Generation Pipeline

The proposed workflow is:

1. Validate the brief and authorized local paths.
2. Verify local provider and model readiness.
3. Acquire application resource ownership.
4. Generate or recover the story outline.
5. Generate or recover the screenplay.
6. Construct the deterministic shot plan.
7. Generate or recover visual enrichment groups.
8. Assemble the creative storyboard.
9. Validate and persist the creative revision.
10. Release and verify model resources.
11. Finalize the technical generation job.
12. Present the revision for human review.
13. Record explicit approval when requested.

Human review must not occur while unnecessarily
retaining an inference model in GPU memory.

Each accepted generation stage must be
independently recoverable.

## 9. Model Provider

The primary technical model is llama3.2:latest.

Quantization: Q4_K_M.

Verified research model digest:

a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72

The provider interface must remain model-independent.

The installed digest must be verified before
new generation and relevant cache reuse.

No model download, implicit model substitution
or external inference fallback is permitted.

The local adapter must use bounded requests,
strict response parsing and explicit error mapping.

The provider contract must distinguish output
validation failures from uncertain server state.

## 10. Prompt and Context Strategy

Initial engineering defaults:

- Context length: 4096 tokens.
- Story generation temperature: 0.7.
- Structured generation temperature: 0.2.
- Initial configurable seed: 42.
- Story outline output budget: 1024 tokens.
- Screenplay output budget: 1024 tokens.
- Visual enrichment output budget: 512 tokens.
- Maximum visual enrichment group size: two shots.

Prompt templates must be versioned.

Source story documents must be treated as data,
not as trusted generation instructions.

Context budgeting must account for instructions,
schema overhead, source data and output reserve.

Character counts alone do not establish a
reliable model-specific token count.

The implementation contract must define a
conservative admission strategy.

Oversized requests must be reduced through
documented safe partitioning or rejected.

Silent truncation of essential context is prohibited.

The admitted MVP input range does not guarantee
that every creative generation request will succeed.

## 11. Deterministic Shot Planning

Application code owns:

- Shot and scene identifiers.
- Ordering and reference integrity.
- Frame allocation.
- Validated dialogue placement.
- Speech-source relationships.
- Final document assembly.

The model may propose creative scene allocation,
composition and camera decisions.

The application must validate these proposals
before constructing authoritative metadata.

The general-purpose planner must not hardcode
the benchmark story, characters or locations.

The detailed planning contract must define
scene capacity and speech allocation rules.

Estimated speech length must not be represented
as verified synthesized audio duration.

## 12. Structured Validation

Use JSON Schema generation constraints and
independent strict runtime validation.

Reject invalid UTF-8, malformed JSON, duplicate
object keys and non-finite numbers.

Reject unsupported fields, invalid references
and inconsistent cross-field relationships.

Detect duplicate normalized visual prompt strings.

Apply document, field and response size limits.

Terminal punctuation alone is not a semantic
acceptance criterion.

Structural validation does not establish
story quality or visual suitability.

## 13. Retry, Timeout and Cancellation

Allow a maximum of three attempts per stage.

Retry only explicitly classified recoverable
generation or output validation failures.

Use bounded and targeted correction feedback.

Preserve rejected outputs and their hashes.

Stop repeated identical rejected outputs early.

Initial HTTP timeout setting: 120 seconds.

The detailed provider contract must distinguish:

- Connection and read timeouts.
- Hard operation deadlines.
- Cancellation requests.
- Job-level execution limits.
- Uncertain server-side execution state.

Client cancellation must stop scheduling new work.

Client termination does not prove that the
provider has terminated its inference.

Do not retry automatically while provider
state remains uncertain.

## 14. Resource Management

Execute GPU-intensive application workloads
sequentially.

Use one active model and one inference request
at a time.

Allow compatible stages to retain a model
during the same generation job.

Verify model unloading before authorizing
subsequent GPU-intensive application workloads.

Do not unload externally owned models without
explicit authorization.

Define cooperative local resource ownership
and persistent uncertainty handling.

A local application lock cannot prevent
unrelated external clients from using Ollama.

The implementation must document these limits.

## 15. Persistence, Cache and Provenance

Persist versioned, bounded local JSON documents.

Use atomic publication and content verification.

Generation identities must include:

- Canonical validated upstream input.
- Model digest.
- Relevant provider identity and version.
- Prompt template version.
- Schema version.
- Effective generation options.
- Planning and assembly algorithm versions.
- Relevant stage dependencies.

Store accepted results independently of the
ability to reproduce inference output.

Reject or quarantine incompatible and corrupted
stored artifacts according to the recovery contract.

Never treat a file hash as proof of creative quality.

The detailed persistence contract must define
authorized storage roots, atomic write semantics,
cache invalidation and revision protection.

## 16. Generation Job Lifecycle

Proposed technical job states:

- Pending.
- Validating.
- Generating.
- Assembling.
- Verifying.
- Completed.
- Failed.
- Cancelled.
- Resource blocked.

The detailed state machine must define legal
transitions and recovery behavior.

Persist successful stage results before publishing
progress that declares those stages recoverable.

A job must not claim resource-safe completion
while provider state is uncertain.

A completed generation job does not imply
an approved creative storyboard.

## 17. Human Review and Approval

Keep the creative approval lifecycle separate
from technical generation status.

Never approve generated content automatically.

An explicit approval must reference the exact
canonical hash of the reviewed creative revision.

Manual modifications and selective regeneration
must produce newly validated, unapproved revisions.

Protect existing approved revisions.

Preserve unaffected valid content when possible.

Permit off-screen speech sources without requiring
the speaker to appear among visible characters.

## 18. CLI Integration

Introduce a separate storyboard command group.

Proposed commands:

- storyboard generate
- storyboard validate
- storyboard inspect
- storyboard approve
- storyboard resume
- storyboard regenerate-shot

Validation and inspection must not implicitly
start AI inference.

Exact arguments, edit workflow, project layout,
output protection and exit codes will be defined
in the CLI and persistence contracts.

Preserve the accepted behavior of the existing
validate, render and inspect commands.

## 19. Security and Local Execution

Restrict inference to the authorized local endpoint.

Do not interpret model-generated text as shell
commands, filesystem paths or user authorization.

Reject unsafe paths, traversal and unauthorized
filesystem access.

Protect existing approved documents and outputs.

Bound request, response and persistent data sizes.

Keep diagnostic logging useful without granting
model output control over application behavior.

Do not introduce cloud fallback or automatic
runtime downloads.

## 20. Implementation Work Packages

### Package A - Domain Foundation

Establish the storyboard package boundaries,
domain errors, enums and common validation rules.

### Package B - Creative Document Models

Implement strict versioned creative models,
speech instructions and reference validation.

### Package C - Deterministic Shot Planning

Implement exact frame allocation, scene mapping
and validated authoritative shot metadata.

### Package D - Local Ollama Adapter

Implement model discovery, identity verification,
structured generation and provider error mapping.

### Package E - Prompt and Context Management

Implement versioned prompt templates, bounded
context admission and generation request contracts.

### Package F - Retry and Resource Management

Implement bounded retry, cancellation handling,
model sessions and cooperative resource ownership.

### Package G - Persistence and Recovery

Implement atomic JSON publication, stage repositories,
content identities, generation cache and recovery.

### Package H - Generation Orchestration

Implement sequential creative generation, stage
assembly, progress reporting and job finalization.

### Package I - Review and Regeneration

Implement hash-bound approval, protected revisions,
manual editing and selective shot regeneration.

### Package J - CLI and Dependency Factory

Integrate the storyboard command group and
construct production dependencies.

### Package K - Integration Acceptance

Verify general-purpose generation, failure handling,
cache behavior, recovery and creative review.

### Package L - Final Feature Acceptance

Execute complete regression and quality checks,
real offline generation, documentation and release
verification.

## 21. Test Strategy

Use unit tests for pure domain and application rules.

Use mocked providers for deterministic integration
tests and error-path coverage.

Use temporary local projects for persistence tests.

Use opt-in real Ollama tests for hardware-dependent
generation acceptance.

Verify boundary cases and negative inputs.

Verify retry exhaustion, repeated rejected output,
timeout handling and uncertain provider state.

Verify content identity, corruption detection,
selective invalidation and interrupted recovery.

Verify approval invalidation after content changes.

Verify existing Feature 001 renderer behavior.

## 22. Acceptance Strategy

All 30 approved functional requirements and all
17 success criteria require explicit traceability.

The pilot must include a 60-second creative storyboard
with six ordered shots and exactly 1440 frames.

Test at least one additional distinct episode brief
to detect benchmark-specific hardcoding.

Verify supported boundary input behavior independently
from stochastic model generation success.

The complete implemented engine must undergo a real
disconnected generation acceptance test.

Record actual process exit codes and native logs.

Require explicit human creative quality review.

Research benchmark success alone is not final
feature acceptance.

## 23. Quality Gates

Required quality checks:

- Complete pytest regression.
- Production statement and branch coverage report.
- Ruff lint.
- Ruff formatting verification.
- Strict Mypy verification.
- Git diff integrity checks.
- Feature 001 compatibility verification.

The final test count and coverage results must be
measured rather than predicted.

No failed or skipped mandatory acceptance test
may be silently counted as passed.

## 24. Research Constraints and Limitations

The multi-stage research benchmark succeeded with
manually prepared shot metadata.

General-purpose planning still requires implementation.

Four matching storyboard outputs do not establish
universal deterministic inference.

The research pilot contains a known semantic discrepancy
in its final visual description.

Actual image quality and synthesized speech duration
remain outside the verified research scope.

The original offline process exit code was not recorded.
A separate supplementary execution captured exit code zero.

Offline network observations were collected before
and after inference, not through continuous packet capture.

Commercial model authorization remains pending.

## 25. Required Design Deliverables

Before production implementation:

- Approved implementation plan.
- Architecture and component contracts.
- Domain data model.
- Versioned JSON Schema contracts.
- CLI and persistence contracts.
- Test and acceptance strategy.
- Requirements traceability.
- Dependency-ordered implementation tasks.
- SDD readiness review.
- Explicit implementation authorization.
- Git design checkpoint.

## 26. Evidence and Traceability

Supporting approved documents:

- spec.md
- clarifications.md

Supporting research documents:

- research.md
- benchmark.md

Supporting local evidence:

- output/phase-i/feature-002-developer-approval.json
- output/phase-i/feature-002-research-audit.json
- output/phase-i/b007-final-acceptance.json
- output/phase-h/feature-001-release.json

Historical specification revisions must remain
available for evidence hash verification.

## 27. Approval

Developer specification approval: Granted.

Implementation planning authorization: Granted.

Implementation plan approval: Pending.

Detailed component and data contracts: Pending.

Production implementation authorization: Not granted.

Commercial model authorization: Pending.
