# CLI, Persistence, Cache and Recovery Contracts

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; design approval pending
**Specification:** Approved v1.0.0
**Baseline:** 39589de

## 1. CP-001 - CLI Integration Boundary

Introduce the storyboard command group inside
the existing Typer application.

Preserve the accepted Feature 001 validate,
render and inspect commands.

Storyboard commands operate on creative documents,
not render-ready storyboard documents.

Importing the CLI must not connect to Ollama,
acquire GPU ownership or start inference.

Construct provider dependencies lazily for commands
that actually require provider operations.

The public CLI prefix is:

    python -m ai_film_studio storyboard

All examples in this document describe proposed
commands that are not yet implemented.

## 2. CP-002 - Generate Command

Proposed syntax:

    storyboard generate BRIEF --project-root ROOT
        [--no-cache]

BRIEF is an authorized local episode brief file.

The project root must be supplied explicitly.

Validate input paths and the complete episode brief
before model inference or resource acquisition.

Create a unique logical generation job and
a unique execution identity.

Persist compatible accepted stages.

Publish a new immutable creative revision only
after complete storyboard validation.

Generation does not approve the resulting revision.

The no-cache option bypasses stage cache reuse.

It must not disable required stage persistence,
provenance or failure evidence.

A new generation must not overwrite an approved
creative revision.

## 3. CP-003 - Validate Command

Proposed syntax:

    storyboard validate DOCUMENT --project-root ROOT

Validate a supported versioned creative document.

For complete creative revisions, resolve the required
authorized source documents and content identities.

Perform strict structural and cross-document
relationship validation.

Validation must not start inference.

Validation must not modify creative content,
approve a revision or repair corruption silently.

Missing required source documents produce an
actionable validation failure.

## 4. CP-004 - Inspect Command

Proposed syntax:

    storyboard inspect IDENTIFIER --project-root ROOT

IDENTIFIER identifies an existing logical job,
execution or creative revision.

Use distinct application-generated ID prefixes
to disambiguate supported object types.

Display document identity, technical state,
stage progress, provenance and approval status.

Inspection must not start inference.

Do not represent incomplete or corrupted artifacts
as valid completed documents.

Inspection must not mutate stored content.

## 5. CP-005 - Edit Command

Proposed syntax:

    storyboard edit REVISION_ID EDITED_DOCUMENT
        --project-root ROOT
        --expected-content-sha256 HASH

Load and validate the source revision.

Require the expected source content identity.

Accept an explicitly supplied edited document
from an authorized local input path.

The initial direct-edit workflow supports visual
prompt, composition and supported camera motion changes.

Preserve authoritative episode, scene, shot,
timing and speech relationships.

Reject timing or speech changes that are inconsistent
with the authoritative source documents.

Upstream timing or speech revisions require a
separate validated planning or generation workflow.

Publish a new immutable unapproved revision.

Never overwrite the source revision.

The edit command must not start inference.

## 6. CP-006 - Approve Command

Proposed syntax:

    storyboard approve REVISION_ID
        --project-root ROOT
        --expected-content-sha256 HASH
        --confirm
        [--note TEXT]

Require an explicit confirmation flag and
the exact reviewed content identity.

Independently verify the revision and all required
source relationships before approval.

Do not approve missing, corrupted or modified content.

Persist an immutable ApprovalRecord.

An identical approval request for an already approved
revision may return the existing valid approval.

A different reviewer note must not silently replace
an existing immutable approval record.

The command must not start inference.

Creative approval does not constitute commercial
model authorization.

## 7. CP-007 - Resume Command

Proposed syntax:

    storyboard resume JOB_ID --project-root ROOT

Require an existing recoverable logical job.

Verify the original brief identity and the
compatible accepted stage artifacts.

Do not silently adopt a changed episode brief.

If the user wants different source content,
require a new generation job.

Create a new execution identity referencing
the previous execution history.

Reuse independently validated compatible stages.

Do not reset or overwrite historical attempt counts.

The new explicitly authorized execution receives
a separate bounded automatic attempt budget.

Reject resume for a fully completed job.

Reject resume while provider resource uncertainty
remains unresolved.

## 8. CP-008 - Regenerate-shot Command

Proposed syntax:

    storyboard regenerate-shot REVISION_ID SHOT_ID
        --project-root ROOT
        --expected-content-sha256 HASH
        [--instruction TEXT]

Require a valid source revision and exact
source content identity.

Require an existing shot identity.

Regenerate the selected visual prompt, composition
and supported camera motion only.

Preserve authoritative shot metadata, dialogue,
timing, references and ordering.

Preserve every unaffected creative shot verbatim
at the validated content level.

The optional user instruction must be bounded
and treated as untrusted creative data.

Apply normal provider ownership, context admission,
validation and retry requirements.

Do not return a cached result as newly generated
selected-shot content.

Record whether newly generated content is identical
to the original content.

Publish a new unapproved revision even when
generated content happens to match the source.

Do not transfer the old revision approval.

## 9. CP-009 - Recover-resources Command

Proposed syntax:

    storyboard recover-resources
        --confirm-provider-restarted

This command operates on shared application
resource state, not on one project.

Require an explicit operator assertion that the
authorized local Ollama provider was restarted
after the uncertain execution ended.

The operator must ensure external clients
remain quiescent during recovery.

Verify provider availability, installed identity,
empty loaded-model state and local lock conditions.

Record the operator assertion and observed
recovery evidence.

The application must not claim that these checks
independently prove a restart occurred.

The command must not restart Ollama automatically.

Do not clear uncertainty when any required
recovery condition fails.

This is an explicitly operator-assisted recovery
procedure, not automatic proof of server quiescence.

## 10. CP-010 - CLI Exit Codes

Preserve the established Feature 001 exit-code
numeric vocabulary.

Use the following storyboard mappings:

| Exit code | Meaning |
|---|---|
| 0 | Operation completed successfully |
| 1 | Generation, persistence or internal failure |
| 2 | Invalid input, reference or validation |
| 3 | Provider or model dependency unavailable |
| 4 | Protected output or identity conflict |
| 5 | Operation deadline exceeded |
| 6 | Creative revision committed but later operation failed |
| 130 | User cancellation |

Resource busy and unresolved resource uncertainty
use exit code 1 with a distinct diagnostic category.

A committed creative revision must not be deleted
merely to simulate a failed transaction rollback.

Exit code 6 requires a recoverable committed
revision and an actionable follow-up message.

Cancellation after publication must preserve
the committed revision and report its identity.

Machine-readable error categories must distinguish
resource errors from ordinary generation failures.

## 11. CP-011 - Project Path Policy

Require an explicitly authorized existing local
project root for project-specific operations.

Resolve and validate all accessed paths.

Reject unsafe traversal, unexpected absolute
references, UNC paths and unauthorized reparse points.

Use safe application-generated relative storage
references.

User-supplied source file paths must remain within
the authorized project root.

Model-generated strings must never become
filesystem authorization or arbitrary paths.

Reuse applicable Feature 001 path safety policies
without changing accepted renderer behavior.

Document remaining hostile local concurrency
and filesystem race limitations.

## 12. CP-012 - Project Storage Layout

The proposed project structure is:

    PROJECT_ROOT/
        episode-brief.json
        creative/
            revisions/
                REVISION_ID/
                    creative-storyboard.json
                    revision.json
            approvals/
                APPROVAL_ID.json
        .storyboard/
            jobs/
            executions/
            stages/
            attempts/
            provenance/
            cache/
            quarantine/
            locks/

The episode brief filename shown above is
a conventional default, not a required filename.

All managed references remain project-relative.

Generated creative content and operational evidence
must remain separate from production source code.

No fake media files or verified asset paths
may be created by Feature 002.

## 13. CP-013 - Shared Resource State

Use a shared per-user application state directory
outside individual project roots.

For the initial Windows installation, use:

    %LOCALAPPDATA%/AI Film Studio/storyboard/

Shared state includes the resource lock,
active-session record, uncertainty marker
and recovery evidence.

Resolve and validate the state directory.

A missing or invalid LOCALAPPDATA configuration
must produce an actionable error.

Do not silently fall back to the current project.

All participating Feature 002 processes must use
the same shared resource state.

Different Windows user accounts and unrelated
external clients are outside this cooperative
ownership guarantee.

## 14. CP-014 - Application Identity Rules

Use stable lowercase safe identifiers.

Generate job, execution, revision, approval
and attempt identities using UUID4 values
with explicit type prefixes.

Examples of identity prefixes:

- job-
- exec-
- rev-
- approval-
- attempt-

Use UUID hexadecimal strings without embedded
braces or filesystem separators.

Stage identities must be unique within
their execution scope.

Persist the exact upstream identity associated
with every generated stage.

Reject identity collisions instead of replacing
an existing unrelated record.

## 15. CP-015 - Canonical Serialization

Normalize validated creative text according
to the domain data model.

Materialize documented defaults before hashing.

Serialize normalized domain content using:

- UTF-8 without BOM.
- Unicode NFC text.
- Sorted object keys.
- Compact JSON separators.
- Preserved collection order.
- Explicit JSON null values where applicable.
- Enum values represented as strings.
- No NaN or infinite numbers.

Use lowercase hexadecimal SHA-256 digests.

Canonical bytes used for hashing contain no
trailing newline.

Human-readable stored JSON may use indentation
and a trailing newline.

Content verification parses and validates stored
content before recomputing canonical identity.

Raw file hashes and canonical content hashes
must not be confused.

Strict integer representation is independently
validated before canonicalization.

Define canonicalization version 1.0.

The floating-point representation of operational
generation options requires explicit test vectors.

## 16. CP-016 - Generation Cache Identity

Use a canonical versioned identity envelope.

For stochastic stages, include:

- Stage kind and schema version.
- Canonical effective input content.
- Provider identity and relevant version.
- Expected and verified model digest.
- Prompt template identity.
- Effective generation options.
- Partition identity.
- Applicable algorithm versions.
- Required upstream content identities.

For deterministic stages, include the relevant
algorithm identity and validated upstream inputs.

Do not include irrelevant execution timestamps
or random job identifiers in reusable cache keys.

A retry with changed effective request content
or options must retain its own request identity.

An accepted stage cache entry must distinguish
the original generation intent from the actual
accepted attempt and its provenance.

Do not claim that cached output is equivalent
to a guaranteed future inference result.

## 17. CP-017 - Cache Reuse and Invalidation

Before reuse, verify the cache identity,
referenced artifact, content hash, domain schema,
provenance and required dependency relationships.

A changed model digest must invalidate incompatible
model-dependent generation identities.

A changed upstream input invalidates dependent
stages when their effective input identity changes.

Unchanged compatible content may remain reusable.

A cache index is not authoritative evidence
that its referenced artifact is valid.

A cache miss must not delete historical evidence.

Corrupted cache artifacts must be rejected.

When safe, copy corrupted bounded evidence to
quarantine before rebuilding affected cache entries.

Do not move or delete protected revision content
as an automatic cache repair operation.

## 18. CP-018 - Atomic Publication

For mutable job records and cache indexes:

1. Validate destination authorization.
2. Serialize complete bounded content.
3. Create an exclusive temporary file in the
   destination directory.
4. Write, flush and fsync the temporary file.
5. Verify the expected content.
6. Publish using atomic same-filesystem replacement.
7. Handle publication errors explicitly.

For immutable accepted artifacts and revisions,
require a no-overwrite publication policy.

Use the appropriate Windows filesystem primitive
and cooperative locking to prevent replacement
of existing immutable destinations.

Do not implement immutable publication using
an unconditional os.replace operation.

Atomic visibility does not establish guaranteed
durability after sudden power loss.

Multi-file publication is not a single
filesystem transaction.

The implementation must account for crashes
between individual publication steps.

## 19. CP-019 - Stage Publication Ordering

Use the following logical write ordering:

1. Persist bounded attempt evidence.
2. Validate accepted stage content.
3. Publish accepted content.
4. Publish accepted provenance.
5. Publish the complete stage artifact reference.
6. Update the execution progress record.
7. Update reusable cache indexes when applicable.

A stage is recoverable only when its required
content and provenance can be independently verified.

A partially published record must not be returned
as a valid stage cache hit.

A crash may leave unreferenced immutable artifacts.

Recovery must inspect and classify such artifacts
without blindly treating them as accepted.

Cache index publication failure must not erase
previously committed valid stage content.

## 20. CP-020 - Revision Publication and Protection

Creative content and revision metadata are immutable
after successful publication.

Prepare the complete revision in a unique temporary
directory on the destination filesystem.

Validate content identity, metadata and required
source references before publication.

Publish the completed revision directory without
replacing an existing revision.

Protect approved and unapproved historical revisions.

Manual edits and selective regeneration create
new revision identities.

Approval records are published independently.

A revision cannot become approved solely because
its document declares an approved Boolean field.

Approval status is derived from a valid matching
immutable ApprovalRecord.

Do not delete historical revisions automatically.

## 21. CP-021 - Job and Execution Lifecycle

A logical job may contain multiple execution attempts.

Each execution uses a unique execution identity.

Normal state transitions:

    pending
        -> validating
        -> generating
        -> assembling
        -> verifying
        -> completed

Nonterminal states may enter failed, cancelled
or resource_blocked according to the failure context.

A completed execution requires:

- A valid committed creative revision.
- Required provenance and stage references.
- Resolved provider resource state.
- Successful technical finalization.

Terminal execution records must not be reset
to pending by a resume operation.

An authorized resume creates a new execution
referencing the previous execution.

Unexpected process interruption may leave an
active persisted execution state.

Recovery must classify interrupted executions
without inventing a missing exit code.

## 22. CP-022 - Recovery Procedure

Recovery verifies:

- Logical job identity.
- Original validated brief identity.
- Execution history.
- Accepted stage content and provenance.
- Current generation configuration.
- Required dependency identities.
- Shared resource ownership and uncertainty state.

Reuse only compatible independently verified stages.

Rebuild missing or invalid stages when permitted.

Preserve earlier failure and attempt evidence.

A changed model identity must not be silently
accepted as the same generation configuration.

A failed or interrupted execution does not imply
that its previously committed stages are invalid.

Do not infer safe provider termination from
a stale process identifier.

Require explicit recovery when server execution
state remains uncertain.

## 23. CP-023 - Cooperative Cross-process Locking

Use operating-system-backed local file locking
for independent Windows CLI processes.

A process-local mutex is insufficient.

Use a shared resource lock for provider ownership.

Use a project-scoped write lock for mutation
of managed project records.

Acquire the project write lock before the shared
resource lock when both are required.

Do not wait indefinitely for a lock.

Use nonblocking acquisition or a bounded timeout.

Never delete a lock file merely because its
associated process identifier appears stale.

Operating-system lock release after process exit
does not establish safe provider termination.

The resource uncertainty policy remains independent
of the operating-system lock lifetime.

Read-only operations must tolerate atomic
record replacement and reject inconsistent snapshots.

## 24. CP-024 - Active Session and Uncertainty Record

After resource acquisition and before inference,
publish a durable active-session record.

Include execution identity, provider identity,
model identity and session creation timestamp.

Record a potentially active request before
dispatching it to the provider.

Do not begin inference if required session
evidence cannot be persisted.

Normal successful cleanup must verify the
provider's expected loaded-model state.

Then record safe session completion before
releasing the shared resource lock.

A later process encountering an abandoned active
session must treat provider state as uncertain.

An unresolved marker blocks new inference.

Resource recovery must retain historical records
rather than silently erasing the evidence.

The implementation must test interruption between
session creation, dispatch, cleanup and release.

## 25. CP-025 - Storage and Diagnostic Limits

Initial proposed byte limits:

- Creative document: 262144 bytes.
- Structured provider response: 32768 bytes.
- Outer provider HTTP response: 1048576 bytes.
- Operational JSON record: 262144 bytes.
- Individual error message: 2048 UTF-8 bytes.
- Error entries per attempt: 32.
- User regeneration instruction: 1000 characters.

Apply limits independently to decoded data,
serialized records and diagnostic output.

Do not persist unlimited provider response bodies.

Preserve bounded rejected content and record
whether diagnostic truncation occurred.

Never present truncated diagnostic content as
the complete original response.

No automatic deletion of approved revisions,
jobs or historical attempts is permitted.

Detect disk write failures and provide an
actionable persistence error.

An explicit retention and cleanup command
may be designed in a later feature.

## 26. CP-026 - Required Verification

Test CLI argument validation and exit codes.

Test existing renderer CLI compatibility.

Test path authorization and traversal rejection.

Test immutable revision publication.

Test canonical serialization reference vectors.

Test cache corruption and identity mismatch.

Test selective cache invalidation.

Test interruption at individual publication steps.

Test concurrent process lock acquisition.

Test abandoned active-session recovery.

Test approval identity conflicts.

Test persistence failure after revision publication.

Test recovery without deleting historical evidence.

Real provider acceptance remains opt-in.

The complete engine requires real disconnected
generation and human creative review.

## 27. Known Limitations

The persistence and recovery contracts have not
yet been implemented or accepted.

Application locking is cooperative and does not
prevent unrelated external Ollama clients.

Operator-assisted resource recovery relies on
a recorded operator assertion plus observable
provider checks.

Atomic file publication does not establish
multi-document transaction semantics or guaranteed
power-loss durability.

Hashes establish content integrity under the
documented trust model, not hostile local authenticity.

Feature 002 does not generate actual image,
speech or final video assets.

Commercial model authorization remains pending.

## 28. Approval

Specification approval: Granted.

CLI and persistence contract approval: Pending.

Operational metadata schemas: Pending.

Implementation plan approval: Pending.

Production implementation authorization:
Not granted.

Commercial model authorization: Pending.
