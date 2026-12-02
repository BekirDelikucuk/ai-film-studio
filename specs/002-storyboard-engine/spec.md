# Feature Specification: Storyboard Engine

**Feature Branch:** 002-storyboard-engine
**Created:** 2026-12-02
**Status:** Approved
**Version:** 1.0.0
**Dependency:** Feature 001 Local Video Renderer

## 1. Overview

The Storyboard Engine converts a user-provided episode
brief into a structured, editable and validated creative
storyboard using a locally hosted language model.

The feature prepares creative production instructions
for future image and speech generation providers.

It does not generate image files, speech files or
final video media.

## 2. Goals

- Generate original English-language story outlines.
- Produce structured screenplay drafts.
- Produce ordered cinematic scene and shot plans.
- Generate English visual prompts for later image generation.
- Generate English narration and dialogue.
- Preserve exact frame-based timing.
- Support human review, editing and explicit approval.
- Operate locally without paid inference services.
- Preserve compatibility with Feature 001.

## 3. User Scenarios and Testing

### User Story 1 - Define an Episode Brief (Priority: P1)

As a creator, I want to provide a structured episode
brief so that the engine can generate a relevant
story and production plan.

Acceptance scenarios:

- A valid brief is accepted.
- An empty or invalid brief is rejected.
- Invalid duration or shot constraints are rejected.
- Validation completes before model inference begins.

### User Story 2 - Generate a Screenplay (Priority: P1)

As a creator, I want to generate an English screenplay
draft using a local language model.

Acceptance scenarios:

- A valid brief produces a structured screenplay draft.
- The selected model and generation settings are recorded.
- Invalid model output is rejected.
- Provider failures return actionable errors.
- External cloud inference is never used.

### User Story 3 - Generate a Creative Storyboard (Priority: P1)

As a creator, I want to convert an accepted screenplay
draft into an ordered cinematic shot plan.

Acceptance scenarios:

- The storyboard contains ordered scenes and shots.
- Each shot includes a visual prompt.
- Shot durations use positive integer frame counts.
- Total frame counts match the requested duration.
- Shot identifiers are unique.
- Supported camera motions match Feature 001.
- Missing dialogue or narration is permitted.

### User Story 4 - Validate Generated Content (Priority: P1)

As a creator, I want AI-generated documents to be
validated before they become production inputs.

Acceptance scenarios:

- Valid structured output passes runtime validation.
- Malformed JSON is rejected.
- Unknown fields are rejected.
- Invalid references and duplicate identifiers are rejected.
- Incorrect frame totals are rejected.
- Invalid output may be retried within a bounded policy.
- Failed validation never creates an approved storyboard.

### User Story 5 - Review and Approve Content (Priority: P1)

As a creator, I want to review and edit generated
content before authorizing downstream production.

Acceptance scenarios:

- Generated drafts are not automatically approved.
- A user can inspect and edit a draft.
- Edited content must pass validation again.
- Approval is explicit and associated with the reviewed content.
- Content changes invalidate previous approval.

### User Story 6 - Recover Interrupted Generation (Priority: P2)

As a creator, I want to preserve completed generation
stages when a later stage fails.

Acceptance scenarios:

- Successfully validated stages are persisted.
- Failed stages do not invalidate unrelated completed stages.
- Compatible completed stages can be reused.
- Changed generation inputs invalidate affected stages.
- Existing approved documents remain protected.

## 4. Functional Requirements

- FR-001: Accept a versioned episode brief.
- FR-002: Validate episode briefs before inference.
- FR-003: Support a local language model provider interface.
- FR-004: Integrate the existing local Ollama service.
- FR-005: Generate structured English screenplay drafts.
- FR-006: Generate ordered scene plans.
- FR-007: Generate ordered cinematic shot plans.
- FR-008: Generate English visual prompts.
- FR-009: Support optional narration and dialogue text.
- FR-010: Use positive integer frame counts at 24 FPS.
- FR-011: Require exact requested storyboard frame totals.
- FR-012: Require unique scene and shot identifiers.
- FR-013: Validate scene and shot relationships.
- FR-014: Reuse the existing CameraMotion vocabulary.
- FR-015: Validate structured model responses locally.
- FR-016: Reject malformed and unsupported model output.
- FR-017: Support bounded generation retry policies.
- FR-018: Apply explicit provider timeouts.
- FR-019: Execute generation stages sequentially.
- FR-020: Record model identity and generation provenance.
- FR-021: Persist validated local generation documents.
- FR-022: Preserve completed valid generation stages.
- FR-023: Invalidate incompatible cached generation results.
- FR-024: Support human inspection and editing.
- FR-025: Require explicit content approval.
- FR-026: Invalidate approval when approved content changes.
- FR-027: Protect existing approved documents from unauthorized replacement.
- FR-028: Report actionable generation and validation errors.
- FR-029: Support offline generation after local installation.
- FR-030: Preserve the accepted Feature 001 rendering contract.

## 5. Domain Constraints

- Creative storyboards are distinct from render storyboards.
- Generated creative documents do not require media files.
- Nonexistent image and audio files must not be represented as verified assets.
- Creative documents must use explicit schema versions.
- Authoritative timing uses integer frame counts at 24 FPS.
- Storyboard ordering is explicit and deterministic.
- Scene and shot identifiers must be unique within their scope.
- Required text fields must contain meaningful non-whitespace content.
- Unknown fields must be rejected by runtime validation.
- Generated documents must begin in an unapproved state.
- Approval must identify the exact reviewed content.
- Existing Feature 001 Shot and Storyboard contracts remain unchanged.
- Episode briefs support 120 to 2880 integer frames.
- Episode briefs support 1 to 24 shots.
- Each shot must receive at least 24 frames.
- Invalid duration and shot-count combinations are rejected before inference.
- Titles contain 1 to 160 characters.
- Premises contain 1 to 2000 characters.
- Creative content uses English.
- The default visual style is photorealistic cinematic.
- Identifiers, ordering and frame allocation are application-owned.
- Narration and dialogue must remain distinct from visual prompts.
- Speech instructions identify spoken content, speaker identity and speech source.
- Off-screen speakers need not appear among visible characters.
- Manual edits require renewed validation.
- Approved revisions must remain protected.
- Approval identifies the canonical content hash.
- Duplicate normalized visual prompt strings must be detected.
- Structural validation does not constitute creative acceptance.

## 6. Provider Constraints

- Use the existing Ollama service on localhost.
- No paid inference APIs.
- No external service fallback.
- No required external API credentials.
- Use finite operation timeouts.
- Bound generation retries and response sizes.
- Execute GPU-intensive workloads sequentially.
- Release model resources after completed workloads when required.
- Record model names, available model digests and relevant options.
- Treat model output as untrusted data.
- Model output must never execute commands or authorize filesystem access.

Technical research scenarios B001 through B007 are complete.

The selected initial technical model is llama3.2:latest,
using Q4_K_M quantization and the verified research digest:

a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72

Model selection is independent of commercial authorization.

The language model provider must remain replaceable.

The initial generation architecture uses sequential,
small structured requests with deterministic metadata
assembly.

Initial engineering defaults are:

- Context length: 4096 tokens.
- Story generation temperature: 0.7.
- Structured generation temperature: 0.2.
- Story and screenplay output budgets: 1024 tokens.
- Visual enrichment output budget: 512 tokens.
- Visual enrichment group size: at most two shots.
- Initial configurable seed: 42.
- Maximum attempts per stage: three.
- Initial HTTP timeout setting: 120 seconds.
- Parallel inference requests: one.

These defaults are subject to bounded configuration
and context budget validation.

Repeated identical rejected content must terminate
ineffective retry cycles early.

Provider failures with uncertain server-side state
must not trigger automatic inference retries.

Compatible stages may retain the model during a job.

Model unloading must be verified before subsequent
GPU-intensive application workloads are authorized.

No automatic model download or cloud fallback is allowed.

The full engine still requires implementation and
offline acceptance testing.

## 7. Edge Cases

- Empty episode brief.
- Invalid target duration.
- Unsupported shot count.
- Malformed model JSON.
- Duplicate JSON object keys.
- Unknown document fields.
- Missing required fields.
- Duplicate scene or shot identifiers.
- Invalid scene references.
- Invalid camera motions.
- Incorrect frame totals.
- Empty required visual prompts.
- Provider unavailable.
- Model unavailable.
- Model identity changed.
- Provider timeout.
- Interrupted generation.
- Insufficient memory.
- Insufficient disk space.
- Corrupted persisted stage documents.
- Existing protected output.
- Approval invalidated by document editing.
- Episode duration too short for the requested shot count.
- Invalid or duplicate character and location references.
- Inconsistent dialogue, narration or speaker relationships.
- Duplicate normalized visual prompts.
- Non-finite JSON numbers and invalid UTF-8.
- Oversized generation input or response.
- Insufficient context capacity.
- Repeated identical rejected model responses.
- Retry budget exhausted.
- Provider state uncertain after timeout or cancellation.
- Externally owned model already loaded.
- Model unloading cannot be verified.
- Selected shot regeneration invalidates content approval.
- Structurally valid but semantically unsuitable content.

## 8. Success Criteria

- SC-001: A valid local episode brief produces a structured English screenplay draft.
- SC-002: A screenplay produces a valid creative storyboard.
- SC-003: The pilot storyboard contains exactly 1440 frames.
- SC-004: The initial pilot contains six 240-frame shots.
- SC-005: Every pilot shot has a nonempty visual prompt.
- SC-006: Camera motions match the existing renderer vocabulary.
- SC-007: Invalid structured output is rejected.
- SC-008: Generation retries remain within configured bounds.
- SC-009: Completed valid stages can be recovered and reused.
- SC-010: Generation provenance is recorded.
- SC-011: Generated content requires explicit human approval.
- SC-012: Existing approved documents are protected.
- SC-013: Real disconnected local generation succeeds.
- SC-014: The feature operates on the target Windows hardware.
- SC-015: Ordinary automated tests require no real AI inference.
- SC-016: Existing Feature 001 regression tests remain successful.
- SC-017: A human reviewer accepts the pilot's story and shot-plan quality.

## 9. Assumptions

- Ollama is installed locally and available.
- Compatible model weights are installed before offline operation.
- The target workstation has 4 GB VRAM and 16 GB RAM.
- Initial model configuration is informed by measured experiments.
- Permitted input limits still require implementation acceptance tests.
- Creative approval does not imply verified image or audio assets.
- Commercial model authorization remains a separate requirement.
- The user reviews generated creative content.
- Future providers will generate image and speech assets.
- Feature 001 remains the authoritative rendering implementation.

## 10. Out of Scope

- ComfyUI integration.
- AI image generation.
- Kokoro integration.
- Speech synthesis.
- Character reference image generation.
- Persistent character identity enforcement.
- AI-generated video motion.
- Media upscaling.
- Automatic conversion of ungenerated assets into render inputs.
- Final episode orchestration.
- CapCut integration.
- REST API and GUI.
- Automatic publishing.
- Mandatory ten-minute episode generation.
- Cloud inference or paid services.

## 11. Behavioral Contracts

The following behavioral contracts define the
proposed Feature 002 implementation baseline.

Full normative details are recorded in clarifications.md
and remain subject to explicit developer approval.

- CL-001: Episode brief fields and accepted limits.
- CL-002: Versioned creative document structures.
- CL-003: Deterministic shot timing and frame allocation.
- CL-004: Model selection and separate license authorization.
- CL-005: Structured output and strict runtime validation.
- CL-006: Sequential generation and bounded context budgeting.
- CL-007: Bounded retry, timeout and cancellation semantics.
- CL-008: Generation provenance and content-based identity.
- CL-009: Human editing and hash-bound explicit approval.
- CL-010: Atomic local persistence and compatible stage recovery.
- CL-011: Sequential GPU ownership and verified model unloading.
- CL-012: Separate storyboard CLI and protected publication.
- CL-013: Human creative quality review and selective regeneration.

The initial generation workflow is:

1. Validate the episode brief.
2. Generate a story outline.
3. Generate a structured screenplay.
4. Construct an authoritative shot plan.
5. Generate visual enrichment in small groups.
6. Assemble and validate the creative storyboard.
7. Present the content for human review.
8. Record explicit approval of the reviewed revision.

The application must not hardcode research pilot
characters, locations or shot compositions.

Creative documents remain separate from Feature 001
render-ready documents.

The existing validate, render and inspect commands
must remain compatible.

The new storyboard command group is intended to support
generation, validation, inspection, approval, recovery
and selective shot regeneration.

Exact arguments and exit code mappings will be defined
in the implementation plan.

## 12. Governance

This specification has received explicit developer approval.

No production implementation is authorized until the
developer approves this specification and the associated
behavioral contracts.

Technical research and measured model experiments have
been completed within their documented research scope.

Implementation planning, data contracts and task
decomposition must precede production implementation.

The specification's requirements are not considered
implemented merely because research experiments passed.

Feature 001 release v0.1.0-local-renderer remains the
accepted baseline.

Commercial model approval remains pending.

## 13. Research Evidence and Limitations

Supporting documents:

- research.md
- benchmark.md
- clarifications.md

Research scenarios B001 through B007 are complete.

Llama passed five of six comparative model scenarios.
Qwen passed two of six comparative model scenarios.

The multi-stage visual enrichment experiment succeeded
using Llama and manually prepared pilot shot metadata.

The disconnected visual enrichment experiment succeeded.

The original offline process exit code was not recorded.
An independent supplementary execution captured exit
code zero with native stdout and empty stderr.

Network isolation was observed before and after execution.
Continuous packet capture and OS-level network isolation
were not established.

Four matching storyboard outputs do not guarantee
universal deterministic model behavior.

The research pilot retains a semantic discrepancy in
its final visual prompt.

Human creative acceptance remains pending.

The full autonomous Storyboard Engine has not yet
been implemented or accepted.

Actual image quality and synthesized speech timing
remain outside the verified research scope.

## 14. Approval

Developer specification approval: Granted.

Behavioral contract approval: Granted.

Commercial model authorization: Pending.

Implementation planning authorization: Granted.

Production implementation authorization: Pending
completion and approval of the SDD implementation plan,
data contracts and task decomposition.

## 15. Developer Approval Record

Approval received at: 2026-12-01T23:54:07.109800+00:00

Approved specification version: 1.0.0.

Approved behavioral contracts: CL-001 through CL-013.

Reviewed specification SHA-256:

898088e7f092d8a615689f4975ddfaff11c2540f6c57be161d92d91b2ef8b0bd

Reviewed behavioral contracts SHA-256:

f784d248ff1ba7c6bdbf00f03b8cba1df72420d75729d8061a3e4c174f2a158f

The developer explicitly authorized progression to
SDD implementation planning.

This approval does not authorize commercial model use
or represent final feature acceptance.
