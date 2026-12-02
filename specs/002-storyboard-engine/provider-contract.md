# Provider, Context and Resource Contracts

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; design approval pending
**Specification:** Approved v1.0.0
**Baseline:** 39589de

## 1. PC-001 - Provider Boundary

Define a model-independent LanguageModelProvider
application port.

The Ollama adapter implements this port using
the existing local HTTP service.

Domain models must not import HTTPX or depend
on Ollama response structures.

Provider capabilities include model discovery,
identity inspection, structured generation,
loaded-model inspection and controlled unloading.

A provider response is untrusted data until
independently validated.

## 2. PC-002 - Authorized Endpoint

The initial authorized endpoint is:

http://127.0.0.1:11434

Only explicitly authorized local loopback
connections are permitted.

The initial adapter accepts this fixed endpoint.

Reject remote hosts, credentials in URLs,
unexpected paths and unsupported schemes.

Disable HTTP redirects.

Disable environment proxy configuration.

No automatic model download, cloud fallback
or external inference service is permitted.

Model-generated content cannot change the
endpoint or provider configuration.

## 3. PC-003 - Ollama Operations

Authorized API operations:

- GET /api/version
- GET /api/tags
- GET /api/ps
- POST /api/show
- POST /api/chat
- POST /api/generate for controlled unloading

Do not invoke model pull, creation, deletion
or other mutation endpoints automatically.

Discovery and inspection must not implicitly
start inference or load model weights.

Provider protocol behavior must be verified
against the installed local Ollama version.

## 4. PC-004 - Model Identity

The initial primary model is llama3.2:latest.

Quantization: Q4_K_M.

Verified research digest:

a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72

Require the selected installed model to match
the configured expected digest before inference.

Do not silently substitute a different model.

Model identity changes invalidate incompatible
generation identities.

A model tag is not sufficient for cache identity.

Record provider version and relevant model
configuration in accepted generation provenance.

Do not interpret the technical model selection
as commercial authorization.

## 5. PC-005 - Generation Request

A provider-neutral generation request includes:

- stage_id
- execution_id
- expected_model_digest
- prompt_template_version
- ordered messages
- structured output schema
- effective generation options
- response byte limits
- hard request deadline

The application constructs the request.

The provider adapter maps it to the local
Ollama chat API.

Use stream=false initially.

Do not expose arbitrary provider option dictionaries
to user input or model-generated content.

Do not allow model output to request tool execution.

## 6. PC-006 - Generation Options

Initial configuration:

| Option | Default |
|---|---|
| num_ctx | 4096 |
| outline temperature | 0.7 |
| structured temperature | 0.2 |
| outline num_predict | 1024 |
| screenplay num_predict | 1024 |
| visual num_predict | 512 |
| seed | 42 |
| keep_alive | 120 seconds |
| parallel requests | 1 |

Use bounded, explicitly typed configuration.

Temperature is finite and between zero and one.

The initial context is fixed at 4096 tokens.

The initial configurable seed range is
zero through 2147483647.

Output limits must fit the admitted context budget.

Record actual effective options, including options
changed by an explicitly authorized retry policy.

These are initial engineering settings, not
universal model performance guarantees.

## 7. PC-007 - Context Admission

The initial context budget is 4096 tokens.

Reserve 512 tokens as an initial safety margin.

Reserve 1024 output tokens for outline and
screenplay requests.

Reserve 512 output tokens for visual enrichment.

This leaves initial input budgets of:

- Outline: 2560.
- Screenplay: 2560.
- Visual enrichment: 3072.

Account for trusted instructions, message framing,
serialized source data and structured schema.

Do not use character_count divided by four
as a guaranteed token count.

Without a verified compatible tokenizer, use
a conservative UTF-8 byte-based admission estimate.

Count all serialized message content and the
compact structured schema once, plus the
documented template overhead allowance.

The initial safety margin covers estimated
template and special-token overhead.

This estimate is not a formally verified upper
bound for every Ollama template or model.

Reject requests that exceed the admitted budget.

The implementation must verify this policy against
real provider prompt token metrics where available.

Observed prompt token counts cannot retrospectively
prevent truncation that already occurred.

If the selected provider cannot establish safe
context handling, fail closed for uncertain requests.

Never silently discard essential creative context.

## 8. PC-008 - Stage Partitioning

Outline generation receives the relevant
validated episode brief.

Screenplay generation uses the accepted outline
and relevant episode constraints.

For larger screenplays, partition generation
into bounded ordered scene groups.

Define a validated scene allocation proposal
before generating individual scene content.

Preserve relevant story beats, identities,
continuity facts and the scene capacity budget.

Visual enrichment uses one or two ordered shots
from the same scene.

Include only relevant scene action, composition
requirements, visible character descriptions,
location details and essential continuity facts.

Do not repeatedly include the complete storyboard
when it is unnecessary.

If a two-shot group does not fit, partition
it into single-shot requests.

If a necessary single-shot request does not fit,
return an actionable context-capacity error.

Partitioning must not omit essential facts.

The complete admitted input range does not
guarantee successful stochastic generation.

Exact generation-stage schemas and partition
identities require dedicated contract tests.

## 9. PC-009 - Provider Output Schemas

Provider response schemas are separate from
authoritative persisted domain schemas.

Prefer compact, self-contained generation schemas
without remote reference dependencies.

Do not submit the complete persisted creative
storyboard schema for every generation request.

Provider output may propose creative descriptions,
scene composition and supported camera motions.

Application code owns authoritative identifiers,
frame allocations, document references and approval.

Validate every provider proposal before mapping
it into an accepted domain document.

Provider-generated references must be constrained
to explicitly supplied allowed identities.

## 10. PC-010 - Response Limits and Parsing

Maximum HTTP response: 1048576 bytes.

Maximum extracted structured content:
32768 UTF-8 bytes.

Enforce limits on bytes actually received,
not only a declared Content-Length.

Bound decoded response content.

Read response content incrementally when
enforcing the outer response limit.

Reject malformed UTF-8, duplicate JSON keys,
non-finite numbers and invalid JSON.

Validate the outer provider response envelope.

Validate the extracted structured response
independently.

Reject missing completion indicators and
incomplete or unsupported termination reasons.

An output-length termination is not accepted
as a completed creative response.

A successful HTTP status does not establish
valid creative content.

## 11. PC-011 - Provider Metrics

Record available provider metrics:

- total_duration
- load_duration
- prompt_eval_count
- prompt_eval_duration
- eval_count
- eval_duration
- done_reason

Provider duration metrics must have explicit units.

Ollama nanosecond duration values must not be
interpreted directly as seconds.

Measure application wall-clock duration separately
using a monotonic clock.

Missing optional metrics must remain absent or null.

Never invent measurements.

Provider metrics do not establish creative quality.

## 12. PC-012 - Timeouts and Deadlines

Initial timeout configuration:

- Connection timeout: 10 seconds.
- Read timeout: 120 seconds.
- Write timeout: 30 seconds.
- Pool timeout: 10 seconds.
- Hard inference request deadline: 180 seconds.
- Discovery operation deadline: 30 seconds.
- Unloading verification deadline: 30 seconds.

HTTP phase timeouts do not establish a hard
total operation deadline.

Use monotonic deadline tracking.

The implementation must provide a bounded,
interruptible transport execution mechanism.

A cancellable asynchronous transport with a
deadline is the preferred initial design.

Do not implement a hard deadline solely by
waiting on an uninterruptible synchronous call.

The deadline includes response reading.

A client deadline does not prove server-side
inference termination.

## 13. PC-013 - Retry Classification

Allow at most three automatic attempts per
logical stage in one execution.

Retry may be permitted for a completed provider
response that fails structured output validation.

An incomplete but definitively terminated output
may be classified as recoverable.

Do not retry automatically after:

- Uncertain transport failure.
- Hard deadline expiry.
- Cancellation.
- Model identity mismatch.
- Resource ownership failure.
- Context admission failure.
- Persistence failure.
- Unresolved provider execution state.

Retry must not increase the configured context
or output limits silently.

Use bounded correction feedback.

Correction feedback must fit the request's
context admission budget.

Stop when repeated rejected structured content
produces an identical rejection identity.

Preserve prior attempts across recovery.

Explicit recovery may start a new bounded
execution budget, with historical evidence retained.

## 14. PC-014 - Cancellation

Support cooperative application cancellation.

Cancellation prevents scheduling additional stages.

Cancel the active client operation where supported.

Persist cancellation status and completed
recoverable stage references.

Do not infer server-side cancellation success
solely from client cancellation.

If an inference request may still be executing,
record provider state uncertainty.

Do not start another inference or GPU job
while that uncertainty remains unresolved.

## 15. PC-015 - Resource Ownership

Use one cooperative application resource lock
shared by all Feature 002 inference executions.

Scope ownership to the authorized local provider
and GPU-intensive application workload.

Acquire ownership before model operations.

Hold ownership until normal resource cleanup
or durable uncertainty recording is complete.

The detailed local persistence contract must define
the cross-process locking mechanism.

An in-process mutex alone is insufficient for
independent CLI invocations.

A stale lock must not be interpreted as proof
that provider inference has terminated.

Application locks cannot prevent requests from
unrelated external Ollama clients.

## 16. PC-016 - Model Session and Residency

Verify the initial loaded-model state.

The default exclusive-session policy rejects
pre-existing loaded models.

Do not unload an externally loaded model
without explicit authorization.

Permit compatible requests to retain the
application-owned model during a job.

Use sequential requests only.

Revalidate selected model identity when required
by the session and generation identity contracts.

At the end of a known-safe session, request
unloading of the application-owned model.

The Ollama unloading operation uses the selected
model with keep_alive equal to zero.

Verify the resulting loaded-model state.

Do not represent an empty loaded-model list
as proof of complete physical GPU resource release.

## 17. PC-017 - Persistent Resource Uncertainty

Persist a resource uncertainty marker whenever
an owned session cannot establish safe completion.

The marker must survive process termination
and subsequent CLI invocations.

An abandoned active session must be treated
as potentially uncertain.

The marker records execution identity,
provider identity, reason and timestamp.

A later execution must inspect the marker
before starting new inference.

A stale process identifier, expired lease or
empty loaded-model list is insufficient on its
own to resolve uncertain server execution.

Require explicit recovery and documented
provider quiescence evidence.

For the initial controlled local installation,
a verified operator-controlled Ollama restart,
with external clients quiescent, is an available
recovery procedure.

Do not restart Ollama automatically.

Do not clear the uncertainty marker merely
because a user requests another generation.

If safe recovery cannot be established,
continue blocking new application inference.

## 18. PC-018 - Error Mapping

Expose explicit error categories for:

- Invalid request.
- Context budget exceeded.
- Provider unavailable.
- Model unavailable.
- Model identity mismatch.
- Provider protocol error.
- Response size exceeded.
- Invalid structured output.
- Incomplete generation.
- Retry exhausted.
- Provider timeout.
- Provider state uncertain.
- Resource busy.
- Resource cleanup failure.
- Cancelled.

Error classification must distinguish a known
completed response from uncertain execution.

Errors must contain actionable diagnostic
information without executing response content.

Bound diagnostic message and error list sizes.

Exact domain exception names and CLI exit codes
belong to the final interface contract.

## 19. PC-019 - Testing Requirements

Use fake providers for ordinary automated tests.

Test local endpoint restrictions and proxy isolation.

Test redirect rejection and response byte limits.

Test strict response envelope and JSON parsing.

Test model digest mismatch and model absence.

Test context admission and deterministic partitioning.

Test bounded retries and duplicate rejection hashes.

Test deadline expiration and cancellation.

Test lock contention and externally loaded models.

Test persistent uncertainty after interrupted sessions.

Test normal unloading and failed cleanup.

Real provider tests must be opt-in.

The complete engine must undergo disconnected
acceptance on the target workstation.

## 20. Research Limitations

B007 verified disconnected visual enrichment.

It did not verify the full generation engine.

The context admission policy described here
has not been fully implemented or calibrated.

The proposed timeout and cancellation strategy
has not yet passed production acceptance.

The provider does not expose complete reliable
server-side request ownership information.

External clients can interfere with cooperative
application resource ownership.

The selected model may produce structurally valid
but semantically unsuitable creative output.

Commercial model authorization remains pending.

## 21. Approval

Specification approval: Granted.

Provider and resource contract approval: Pending.

Operational metadata schemas: Pending.

Production implementation authorization:
Not granted.

Commercial model authorization: Pending.
