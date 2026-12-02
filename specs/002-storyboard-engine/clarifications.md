# Behavioral Clarifications: Storyboard Engine

**Feature:** 002-storyboard-engine
**Status:** Approved
**Version:** 1.0.0
**Baseline:** 39589de

## Purpose

This document resolves the thirteen open behavioral
questions identified in specification draft v0.1.0.

The decisions are based on verified research scenarios
B001 through B007.

The developer has explicitly approved these
behavioral contracts for implementation planning.

## CL-001 - Episode Brief and Input Limits

Accept a versioned strict JSON episode brief.

The initial document version is 1.0.

The brief contains:

- schema_version
- episode_id
- title
- premise
- genre
- tone
- visual_style
- language
- target_duration_frames
- target_shot_count
- creative_constraints

The initial MVP supports English creative content.

The default visual style is photorealistic cinematic.

Titles contain 1 to 160 characters.

Premises contain 1 to 2000 characters.

The target duration is between 120 and 2880 frames
at 24 FPS, equivalent to 5 to 120 seconds.

The target shot count is between 1 and 24.

Every requested shot must receive at least 24 frames.

Invalid combinations are rejected before inference.

Required text must contain non-whitespace content.

Identifiers must be safe, bounded and unambiguous.

Additional field length and document size limits
must be defined in the approved data contracts.

## CL-002 - Creative Document Structures

Define separate versioned domain documents:

- EpisodeBrief
- StoryOutline
- ScreenplayDraft
- CreativeStoryboard
- ApprovalRecord

StoryOutline contains creative story structure,
character descriptions and location descriptions.

ScreenplayDraft contains ordered scenes, actions
and explicit speech content.

CreativeStoryboard contains ordered shots,
visual prompts, frame counts, camera motions,
character references, location references and
speech instructions.

Speech instructions distinguish spoken text,
speaker identity and speech source.

An off-screen speaker does not need to appear
among the visible characters.

Creative references are episode-local metadata.

Persistent cross-episode identity management
remains outside Feature 002.

Feature 001 render contracts remain unchanged.

## CL-003 - Deterministic Timing and Shot Planning

Authoritative timing uses integer frames at 24 FPS.

The initial frame allocation divides the requested
total frame count by the requested shot count.

Remaining frames are assigned individually to
the earliest shots in their established order.

Each shot must receive at least 24 frames.

The sum must match the requested total exactly.

Application code owns identifiers, ordering,
frame counts and reference relationships.

The model may propose creative composition and
scene allocation information.

Validated application logic converts those
proposals into authoritative shot metadata.

General shot planning must not hardcode the
research pilot or its character identities.

Manual timing edits must preserve the total
frame budget and pass validation again.

## CL-004 - Model Selection and Licensing

Select llama3.2:latest as the initial technical
model for Feature 002 implementation.

The verified research model digest is:

a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72

The application must distinguish a model tag
from its actual installed identity.

Model configuration remains independent of
creative domain documents.

A changed model identity must not silently
reuse incompatible generation results.

The language model provider remains replaceable.

Qwen Coder 3B remains an alternative research
candidate within applicable license permissions.

Technical model selection does not constitute
commercial authorization.

Commercial use requires satisfaction of
applicable licensing obligations.

No model download or cloud inference fallback
may occur automatically during generation.

## CL-005 - Structured Output and Validation

Request JSON Schema structured model responses.

Independently validate responses with strict
runtime domain contracts.

Reject malformed JSON, duplicate object keys,
non-finite numbers and invalid UTF-8.

Reject unsupported fields, incorrect field types,
invalid identifiers and invalid references.

Reject incorrect frame totals and inconsistent
speech relationships.

Detect duplicate normalized visual prompt strings.

Keep response and document sizes bounded.

Treat all model output as untrusted data.

Terminal punctuation alone must not determine
whether a visual prompt is acceptable.

Structural validation does not establish
creative quality or factual semantic correctness.

## CL-006 - Generation Stages and Context Budget

Use sequential multi-stage generation.

The proposed workflow is:

1. Validate the episode brief.
2. Generate a story outline.
3. Generate a structured screenplay.
4. Construct a deterministic shot plan.
5. Generate visual enrichment in small groups.
6. Assemble and validate the creative storyboard.
7. Present the result for human review.

Initial engineering defaults:

- Context: 4096 tokens.
- Creative temperature: 0.7.
- Structured temperature: 0.2.
- Story outline output budget: 1024 tokens.
- Screenplay output budget: 1024 tokens.
- Visual enrichment output budget: 512 tokens.
- Initial configurable seed: 42.
- Visual enrichment group size: at most two shots.
- Parallel inference requests: one.

Generation requests must respect a bounded context
budget, including instructions, source documents,
schema overhead and reserved output capacity.

Silent loss of source context is unacceptable.

The implementation plan must define a conservative
context budgeting and oversize-input policy.

The research settings do not establish support
for every permitted brief size.

## CL-007 - Timeout, Retry and Cancellation

Allow at most three attempts per generation stage,
including the first attempt.

Retry only explicitly classified recoverable
generation or output validation failures.

Provide bounded and targeted correction feedback.

Record rejected attempts and their content hashes.

Stop ineffective retries when the same rejected
content is produced again.

An initial request timeout setting of 120 seconds
is proposed.

The implementation plan must distinguish HTTP
timeouts from hard operation and job deadlines.

Provider transport failures with uncertain server
state must not trigger automatic inference retries.

Cancellation must stop scheduling additional work.

Client cancellation does not prove that server-side
inference has stopped.

An uncertain provider state must block subsequent
GPU-intensive jobs until explicitly resolved.

## CL-008 - Provenance and Generation Identity

Record generation provenance for each accepted stage.

Relevant identity inputs include:

- Canonical validated input content.
- Actual installed model digest.
- Provider identity and relevant version.
- Prompt template version.
- Output schema version.
- Generation options.
- Planning and assembly algorithm version.
- Stage-specific upstream dependencies.

Store SHA-256 content identities.

A changed identity invalidates incompatible
generation results.

Store successful validated content instead of
assuming that repeated inference is deterministic.

Retry attempts and their effective options must
remain traceable.

## CL-009 - Human Approval and Editing

Generated content is never approved automatically.

Distinguish draft, structurally validated and
explicitly approved creative documents.

Approval references the exact canonical content hash.

A user must explicitly approve reviewed content.

Any content modification invalidates the previous
approval for the modified document.

Edited content must pass validation again.

Preserve existing approved revisions.

Regenerated content becomes a new unapproved revision.

An approval record must not claim that image or
speech media have already been produced.

## CL-010 - Persistence and Recovery

Persist successfully validated generation stages.

Use bounded local JSON documents and atomic publication.

Verify stored content identities before reuse.

Reject or quarantine corrupted persisted content
according to the implementation's recovery policy.

Resume only compatible and independently validated
completed stages.

Preserve completed work when a later stage fails.

Changed upstream content invalidates dependent stages.

Incomplete generation must not create an approved
creative storyboard.

Existing approved documents must remain protected
from unauthorized replacement.

Exact storage layout, atomic write behavior and
failure recovery rules require implementation contracts.

## CL-011 - GPU Resource Management

Execute GPU-intensive application workloads sequentially.

Use a single active model and one inference request
at a time.

Allow compatible stages within a job to retain
the selected model in memory.

Attempt controlled model unloading when the job
completes or encounters a recoverable failure.

Verify the loaded-model state before permitting
the next GPU-intensive workload.

An empty loaded-model list is not proof of total
physical GPU resource release.

Do not unload unrelated externally owned models
without authorization.

The application must document the limits of
cooperation with external Ollama clients.

Provider state uncertainty must prevent unsafe
automatic continuation.

## CL-012 - CLI and Document Publication

Add a separate storyboard command group.

Proposed command names:

- storyboard generate
- storyboard validate
- storyboard inspect
- storyboard approve
- storyboard resume
- storyboard regenerate-shot

Existing validate, render and inspect commands
remain compatible with Feature 001.

All generated files must remain within authorized
local storage locations.

Do not interpret model-generated text as commands,
filesystem paths or authorization.

Validation and inspection must not implicitly
start AI inference.

Output replacement must require explicit authorization.

Exact command arguments and exit code mapping
will be defined in the implementation plan.

## CL-013 - Creative Quality Acceptance

Require human review before final creative approval.

Review must consider:

- English language quality.
- Story coherence and originality.
- Scene and shot continuity.
- Character and location consistency.
- Suitability for the requested duration.
- Photorealistic cinematic composition.
- Compatibility with still-image generation.
- Correct separation of speech and visual instructions.
- Preservation of important narrative revelations.

Permit manual correction and selective shot regeneration.

Preserve unaffected valid content when a shot is edited
or regenerated.

Invalidate only affected dependent results and
the approval of the changed document.

A visual prompt must describe a coherent still image.

Do not require readable screen text for essential
story communication when avoidable.

Speech length limits are planning estimates.

Actual synthesized speech duration must be verified
by later audio and episode orchestration features.

## Research Limitations

The B004 monolithic approach failed for both models.

B005 and B006 verified controlled multi-stage visual
enrichment using manually prepared pilot metadata.

B007 verified disconnected visual enrichment, not
the complete autonomous Storyboard Engine.

The original offline exit code was not recorded.

An independent supplementary run captured exit code zero.

Four matching storyboard outputs do not establish
universal deterministic inference.

The final research visual prompt retains a known
semantic discrepancy requiring creative correction.

Commercial model approval remains pending.

## Governance

This document records approved behavioral decisions.

The specification and behavioral contracts have
received explicit developer approval.

Implementation planning is authorized.

Production implementation requires completion and
approval of the remaining SDD design artifacts.

The original research evidence and specification
draft must remain preserved.

Developer approval received at: 2026-12-01T23:54:07.109800+00:00
