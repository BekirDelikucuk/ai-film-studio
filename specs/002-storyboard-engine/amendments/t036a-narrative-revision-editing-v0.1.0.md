# Feature 002 Amendment — T036A Narrative Revision Editing

**Version:** 0.1.0
**Status:** Proposed. Explicit developer approval required before implementation.
**Baseline:** Feature 002, CP-005, T036–T038, and the existing v1.0 persistence contracts.

## Problem and evidence

The observatory pilot needs source-level continuity corrections. The outline
starts after key prerequisites, the allocation carries that progression into
the opening, and the screenplay shows playback before discovery and discloses
Emma's identity early in dialogue. The planner faithfully preserves source
order and speech. Visual edits cannot repair those source documents. The
supported edit command rejected a scene-action probe with exit 2. See
`output/phase-j/t046-continuity-review/root-cause-and-sdd-proposal.md` and
`six-shot-draft.md` in the same directory.

CP-005 reserves upstream speech changes for a separately validated workflow.
T036's editor keeps the original source chain except for an optional derived
shot plan when retiming. T037 regenerates one shot's visual fields. T038 creates
an independent approval for the exact revision and canonical content hash.
The repository verifies a revision by loading its five hashed sources and
reassembling the creative document. Generated publication has a durable intent
and recovery path, while the current derived publication writes a verified
directory directly. T036A needs an explicit recovery path for its multi-source
write.

## Behavioral contract and CLI

Propose a separate local, inference-free operation:

    storyboard edit-narrative REVISION_ID EDIT_REQUEST
        --project-root ROOT --expected-content-sha256 HASH
        --operation-id edit-<32 lowercase hex digits>

The caller supplies and retains the operation ID for retry. Use existing safe
local input resolution, hash guarding, project locking and error conventions.
The existing `edit`, `regenerate-shot`, `validate`, `inspect`, and
`approve` commands retain their current inputs and behavior. A separate command
makes the broader authoring boundary explicit and keeps CP-005 compatible.

Use a strict, versioned authoring request with five parts:

| Part | Authorable fields |
| --- | --- |
| Outline | Complete replacement logline and synopsis and a phase and summary for every existing beat, keyed by existing beat ID in existing order |
| Scene purposes | Complete replacement purposes keyed by existing scene ID in existing order |
| Screenplay | Complete action, emotional state and ordered speech list for every existing scene |
| Shot visuals | Optional changes to composition, visual prompt and camera motion keyed by existing shot ID |
| Version | Request schema version 1.0 |

Require the full narrative projection so old contradictory prose is visible at
authoring time. Values can be retained explicitly where still correct.
Emotional state can be empty. An empty speech list represents silence.
Use existing speech item fields and rules. Existing line IDs may be retained
within their original scene. Added lines require a unique ID unused by the
parent and removed lines disappear from the child screenplay and plan. The
request never assigns speech directly to shots. Reject extra fields, duplicate,
missing, unknown or reordered required IDs, and edits that leave the canonical creative content hash unchanged.

Preserve the brief, episode ID, title, language, FPS, character and location
inventories, scene/shot/beat IDs and ordering, scene-to-beat bindings, scene and
shot inventory relationships, shot-to-scene assignments, shot count and each
shot duration. No new inventory or scene splitting/merging. Multiple narrative
actions can fall under an existing beat summary, including where several
scenes share a beat. If the desired correction requires changing that topology
or correcting the immutable brief itself, report it as outside T036A.

## Approved inventory correction for Feature 010

The optional `inventory` field on a v1.0 request supplies the full replacement
character and location profiles plus maps from parent IDs to replacement IDs.
Unmapped references keep their IDs. A null character target removes that
character from scene and shot visibility. Multiple references to the same
replacement character collapse in their existing order. A location target
must identify a replacement location. Dialogue speakers remain explicit in
the request's screenplay, and normal speech validation and placement apply.
The operation retains scene and shot structure and all frame counts. Existing
requests that omit the field keep their canonical bytes and retry identities.
The same immutable source manifest and authorship evidence cover the correction.

## Source reconstruction and schemas

1. Load and independently verify the parent and its five source documents.
   Require the supplied parent content hash to match.
2. Construct a replacement outline with the supplied narrative prose and
   preserved inventory and beat identities. Construct scene allocation with
   supplied purposes, unchanged topology, original brief hash and updated
   outline hash. Construct the screenplay with that outline hash, fixed scene
   relationships, and author-supplied scene prose and speech.
3. Seed the shot plan from the parent's exact shot order and timing, update
   its screenplay hash, and call existing speech placement. Verify line
   uniqueness, valid narration/null speaker, known dialogue speakers, presence
   of live speakers in their assigned shot, and existing per-shot word
   capacity. Reject overflow and unplaceable speech. Do not retime, truncate or
   automatically rewrite a line.
4. Assemble and independently verify the creative storyboard with the
   resulting source hashes and ordered visuals. Keep the original brief
   reference. Reuse a parent source entry only when its canonical bytes
   match the corresponding verified rebuilt document. Bind changed documents
   to new immutable references. Recompute the child manifest hash and content
   hash. Reuse the existing canonical serializer and hash algorithm.
5. Require human review of the full brief-to-visual chain for semantic
   agreement. Model and schema validation enforce structural consistency.
   They cannot certify chronology or infer whether two prose descriptions
   contradict each other.

Keep existing document schemas and renderer payloads unchanged. Add Draft
2020-12 schemas and typed boundary models for the narrative edit request and
manual publication intent, using the local registry. Use existing local
`GenerationProvenance` shape for changed source stages with provider, model,
options and accepted attempt fields null. Record the source kinds and old/new
canonical hashes in a versioned immutable manual-edit evidence record with
operation ID, parent and child identity, and request hash. Add its schema.
Include that record and changed-stage provenance on the child. Existing
provider evidence remains historical lineage. No change enters provider cache
or job progress, and no provider attempts are synthesized.

## Publication and retry

Use a dedicated operation namespace under `.storyboard/narrative-edits/`.
The edit intent binds the operation ID, parent revision and hash, canonical
request hash, reserved child and source execution identities, output content
and manifest hashes, and stable creation time. The intent is the only mutable
operation record. Restrict updates to its verified reserved-to-published
transition. Borrow the existing reservation and directory-publication
mechanics without manufacturing a generation job or changing job recovery.

Validate the entire candidate in memory before the first durable write.
Under the project lock, reserve identities once, publish changed immutable
source stages and manual evidence, verify the persisted chain, then expose the
complete child through the repository's atomic directory publication. Before
marking the intent published, verify the child and the operation binding.
The child has a new revision ID, the original parent reference, and
`manually_edited` origin. It has no approval record.

A retry with the same operation ID and canonical inputs verifies and reuses
matching staged artifacts, finishing the same child. If the directory already
exists, verify its complete content, manifest, parent and provenance before
finishing or returning it. An incompatible request, output or destination is a
protected conflict. A missing or invalid published directory is a persistence
failure. Prepublication interruption may leave scoped staging evidence, with
no visible partial child. Postpublication interruption is recoverable by
rerunning the same command with the same operation ID. Preserve all evidence
and use the established committed-but-finalization-failed error convention.

## Proposed implementation tasks and test strategy

T036A is an additive task identifier. Keep the approved baseline numbering.
It builds on T036, T037, T038 and the implemented source verification and
publication facilities. On approval, add T036A as a prerequisite for the
corrected-candidate portion of T046. T047 and T048 retain their existing gates.

| Order | Test-first work and required evidence |
| --- | --- |
| A. Request and reconstruction | Red tests for valid action, emotional state, dialogue edits and narration edits/additions/removals. Reject invalid speakers, narration source, invisible live speakers, duplicated speech IDs and capacity overflow. Verify immutable identity and topology guards, per-shot timing and total duration. |
| B. Source verification | Verify parent source snapshot preservation, matching rebuilt outline/allocation/screenplay/plan, ordered speech, canonical child and manifest hashes, unchanged reference reuse and rejection of tampered sources or manual evidence. Check schema and runtime equivalence for each added record. |
| C. Publication and retry | Exercise immutable parent and approved parent, unapproved child, manual provenance and null provider fields. Inject failures at reservation, source publication, manual evidence publication, child directory commit and intent finalization. Restart and retry, assert one verified child, and reject conflicting retries. |
| D. CLI and compatibility | Test expected hash, local scope, operation ID, returned metadata and inspection with provider dispatch guarded. Run T036 visual edits and retiming, T037 regeneration, T038 exact-hash approval, and full Feature 001 regression. Run Ruff lint/format, strict Mypy, schema validation and approved coverage gates. |
| E. Pilot verification | Use the six-shot editorial draft with the compatible single-character parent. Verify source prose and visuals together, six 240-frame shots at 24 FPS, and first identity revelation in shot 06. Present the exact unapproved child hash and English content for explicit human review. |

## Acceptance and limitations

T036A implementation acceptance requires passing A–D evidence and a technically
verified, review-ready pilot from E. Approval of the pilot remains a separate
T046 human action. After explicit approval of the exact child content hash,
complete eligible T046 and remaining T047 verification. T048 integration
requires separate explicit authorization.

The operation expands manual authorship and needs careful crash and provenance
testing. Existing shot capacities may constrain rewritten speech. Broad
semantic enforcement, narrative state tracking, prerequisites, knowledge-state
continuity and automated final-revelation rules remain a separate future SDD
proposal. No dependencies, models, provider prompts, renderer contracts or
approved historical documents change under this amendment.
