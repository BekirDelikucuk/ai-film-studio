# Technical Research: Storyboard Engine

**Feature:** 002-storyboard-engine
**Status:** Research verified; design approval pending
**Version:** 1.0.0
**Baseline:** 39589de
**Dependency:** Feature 001 Local Video Renderer

## 1. Research Objective

Evaluate local language models and structured generation
strategies on the target Windows workstation.

The objective is reliable AI-assisted creative storyboard
generation without paid inference APIs or cloud fallback.

## 2. Verified Environment

- Windows workstation with 16 GB installed system RAM.
- NVIDIA RTX 3050 Ti Laptop GPU with 4096 MiB VRAM.
- Docker Desktop with a Linux Ollama container.
- Ollama version observed during research: 0.40.18.
- Local endpoint: http://127.0.0.1:11434.
- Single parallel request and one loaded model.
- Server default context length: 4096 tokens.
- Local no-cloud configuration enabled.
- Existing HTTPX and Pydantic dependencies.

## 3. Model Evaluation

Two installed language models were evaluated:

- llama3.2:latest, approximately 3.2B parameters, Q4_K_M.
- qwen2.5-coder:3b, approximately 3.1B parameters, Q4_K_M.

Llama passed five of six comparative research scenarios.
Qwen passed two of six comparative research scenarios.

Qwen demonstrated higher token generation throughput
and lower sampled GPU memory consumption.

Llama demonstrated stronger observed creative quality
and instruction compliance for the tested workload.

These results are workload-specific observations rather
than statistical estimates of general model reliability.

## 4. RD-001 - Primary Technical Model

Decision: Recommend Llama 3.2 3B as the primary model.

Model tag: llama3.2:latest

Verified model digest:

a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72

The model tag alone is not a stable identity.
Generation provenance and cache identities must include
the actual installed model digest.

Model-specific configuration must remain outside the
creative domain models.

Commercial use remains subject to separate license review
and approval.

## 5. RD-002 - Model-independent Provider

Decision: Define a language model provider interface.

The Ollama implementation must remain an infrastructure
adapter rather than a dependency of domain models.

No external inference fallback is permitted.

Qwen remains an alternative research candidate.

## 6. RD-003 - Structured Output

Decision: Request JSON Schema structured responses
and apply independent strict runtime validation.

B001 and B002 verified structured response generation.

B003 demonstrated that a syntactically valid JSON response
can violate application-level dialogue constraints.

B004 demonstrated that both models can produce valid JSON
while violating cross-field speaker relationships.

JSON Schema output is not sufficient for semantic
or cross-field correctness.

## 7. RD-004 - Multi-stage Generation

Decision: Prefer smaller sequential creative requests.

The B004 monolithic storyboard approach failed for
both tested models.

B005 demonstrated successful three-stage visual
enrichment using Llama and deterministic metadata.

The proposed pipeline consists of:

1. Episode brief validation.
2. Story outline generation.
3. Structured screenplay generation.
4. Deterministic shot planning.
5. Small visual enrichment requests.
6. Storyboard assembly and validation.
7. Human review and explicit approval.

A fully autonomous general-purpose pipeline has not
yet been implemented or accepted.

## 8. RD-005 - Deterministic Metadata

Decision: Application code owns authoritative metadata.

Model output must not be trusted to calculate exact
frame allocations or establish document identities.

Application code assigns identifiers, ordering, frame
counts and validated relationships.

Speech placement must preserve approved screenplay
content and explicitly identify the speech source.

The pilot benchmark used manually prepared composition
directions, camera motions and dialogue placement.

General-purpose shot planning remains an implementation
and design responsibility.

## 9. RD-006 - Resource Management

Decision: Use sequential workloads and job-level
model residency.

B005 observed a substantial reduction in repeated
model loading overhead.

The model may remain resident during compatible stages
of the same generation job.

Unload verification is required before subsequent
GPU-intensive workloads are authorized.

An empty Ollama loaded-model list is evidence of
model unloading, not proof of complete physical
GPU resource release.

## 10. RD-007 - Context and Generation Options

Recommended starting configuration:

- Context length: 4096 tokens.
- Story outline temperature: 0.7.
- Structured generation temperature: 0.2.
- Story and screenplay output budget: 1024 tokens.
- Visual enrichment output budget: 512 tokens per request.
- Parallel generation requests: 1.
- Research seed: 42.

Configuration must respect the context budget and
must not silently rely on provider truncation.

The tested options are initial engineering defaults,
not universal model requirements.

## 11. RD-008 - Bounded Retry

Decision: Allow at most three attempts per stage.

B006 verified the retry budget and controlled failure.

Repeated identical rejected outputs were observed
during Qwen correction attempts.

Production design should detect repeated rejected
outputs and terminate ineffective retry cycles early.

Provider transport failures with uncertain server
state must not trigger automatic inference retries.

Completed valid stages should remain recoverable.

## 12. RD-009 - Persistence and Provenance

Decision: Persist validated generation stages locally.

Cache identities should include the relevant input,
model digest, prompt version, schema version,
generation options and application algorithm version.

Generation output must be treated as untrusted data.

Atomic publication, corruption handling and recovery
require implementation and dedicated acceptance tests.

Repeated inference is not a substitute for storing
previously validated content.

## 13. RD-010 - Creative Quality

Decision: Separate structural validation from
creative quality assessment.

Observed defects included:

- Repeated visual compositions.
- Camera movement conflicting with prompt text.
- Speech embedded in visual descriptions.
- Dialogue exceeding the requested limits.
- Incomplete sentences.
- Story events unsuitable for the target duration.
- A final image describing a reflection rather than
  the required image of the character on a monitor.

Terminal punctuation alone does not establish
semantic completeness.

Explicit human review remains mandatory.

## 14. RD-011 - Offline Execution

Decision: Support local inference using installed
model weights and local dependencies.

B007 verified disconnected visual enrichment
with three completed stages and six visual prompts.

The original execution recorded complete native
stdout but did not capture a process exit code.

An independent supplementary disconnected execution
captured exit code zero, native stdout and empty stderr.

Both original and supplementary evidence are preserved.

The full Storyboard Engine still requires an offline
acceptance test after implementation.

## 15. RD-012 - Licensing

The installed Llama model includes the Llama 3.2
Community License and related usage requirements.

The installed Qwen Coder 3B model includes a Qwen
Research License with commercial-use restrictions.

Technical model selection is separate from commercial
authorization.

Qwen may remain a research candidate within applicable
license permissions.

The creator has expressed willingness to obtain
necessary commercial licenses if a model provides
sufficient production advantages.

Commercial use must not be authorized before applicable
license obligations have been satisfied.

## 16. RD-013 - Existing Renderer Compatibility

Decision: Preserve the accepted Feature 001 contract.

Creative storyboards are distinct from render storyboards.

Feature 002 must not represent ungenerated images
or speech as existing validated media files.

Future image and speech providers and the episode
orchestrator will prepare render-compatible assets.

## 17. Remaining Design and Acceptance Work

- Finalize behavioral clarifications CL-001 through CL-013.
- Obtain explicit specification approval.
- Define application and domain contracts.
- Define provider timeout and cancellation semantics.
- Define deterministic planning for general episode briefs.
- Implement stage persistence and recovery.
- Implement human editing and approval lifecycle.
- Verify semantic pilot quality through human review.
- Verify the complete offline engine after implementation.
- Complete existing renderer regression checks.
- Complete commercial license compliance review.

## 18. Evidence

Primary research evidence:

- output/phase-i/feature-002-research-audit.json
- output/phase-i/b007-final-acceptance.json
- specs/002-storyboard-engine/benchmark.md

The research audit verifies 35 source references.

## 19. Governance

This document records verified research and proposed
engineering decisions.

It does not authorize production implementation.

The feature specification must be explicitly approved
before implementation planning is finalized.
