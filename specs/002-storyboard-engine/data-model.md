# Domain Data Model: Storyboard Engine

**Feature:** 002-storyboard-engine
**Version:** 1.0.0
**Status:** Proposed; design approval pending
**Specification:** Approved v1.0.0
**Baseline:** 39589de

## 1. Design Principles

Use separate creative domain documents.

Do not modify the accepted Feature 001 Shot,
Storyboard or OutputProfile contracts.

Creative documents do not require generated
image or audio files.

Separate creative content from generation jobs,
provider transport details and storage metadata.

Use immutable validated domain objects.

All document-level schemas are explicitly versioned.

## 2. Common Validation Rules

All public creative documents use schema_version
with the literal string value "1.0".

Reject unknown fields.

Use strict integer validation and reject Boolean
values where integer values are required.

Reject duplicate JSON object keys, invalid UTF-8
and non-finite numeric values before domain parsing.

Required strings must be nonempty after trimming
outer whitespace.

Normalize text to Unicode NFC before validation
and canonical content identity calculation.

Reject embedded NUL characters and unsupported
control characters.

Permit meaningful internal whitespace in prose.

Text length limits apply after normalization.

Identifiers use lowercase ASCII letters, digits
and internal hyphens.

Identifiers contain 1 to 64 characters and must
not begin or end with a hyphen.

Use application-owned identifiers for generated
characters, locations, scenes, shots and speech items.

Episode identifiers are supplied by the user.

Identifiers are episode-scoped unless explicitly
defined as execution or revision identities.

## 3. DM-001 - EpisodeBrief

Fields:

| Field | Type | Constraints |
|---|---|---|
| schema_version | Literal string | 1.0 |
| episode_id | String | Safe identifier |
| title | String | 1-160 characters |
| premise | String | 1-2000 characters |
| genre | String | 1-80 characters |
| tone | String | 1-120 characters |
| visual_style | String | 1-240 characters |
| language | Literal string | en |
| target_duration_frames | Strict integer | 120-2880 |
| target_shot_count | Strict integer | 1-24 |
| creative_constraints | Ordered string collection | 0-8 entries |

Each creative constraint contains 1-240 characters.

The default visual_style is photorealistic cinematic.

The default creative_constraints collection is empty.

All remaining fields are required.

The frame budget must be at least 24 times
the requested shot count.

Invalid combinations fail before inference.

English is a required creative-content policy;
language metadata alone cannot prove that prose
is actually written in English.

## 4. DM-002 - CharacterProfile

Fields:

| Field | Type | Constraints |
|---|---|---|
| character_id | String | Safe identifier |
| name | String | 1-100 characters |
| appearance | String | 1-500 characters |
| wardrobe | String | 0-240 characters |
| personality | String | 0-240 characters |
| motivation | String | 0-300 characters |

Appearance is a text description intended
for later visual consistency.

Wardrobe, personality and motivation may be
empty when not relevant.

Character identities are local to an episode.

Persistent cross-episode identity enforcement
is outside Feature 002.

## 5. DM-003 - LocationProfile

Fields:

| Field | Type | Constraints |
|---|---|---|
| location_id | String | Safe identifier |
| name | String | 1-100 characters |
| description | String | 1-500 characters |
| visual_details | String | 0-500 characters |
| lighting | String | 0-240 characters |
| atmosphere | String | 0-240 characters |

Location profiles describe creative environments.

They do not identify required local media paths.

## 6. DM-004 - StoryBeat

Fields:

| Field | Type | Constraints |
|---|---|---|
| beat_id | String | Safe identifier |
| phase | Enum | beginning, development, climax, resolution, cliffhanger |
| summary | String | 1-500 characters |

Story beat order is represented by collection order.

Not every narrative phase is mandatory.

Duplicate beat identifiers are invalid.

## 7. DM-005 - StoryOutline

Fields:

| Field | Type | Constraints |
|---|---|---|
| schema_version | Literal string | 1.0 |
| episode_id | String | Matches brief |
| title | String | 1-160 characters |
| language | Literal string | en |
| logline | String | 1-300 characters |
| synopsis | String | 1-1200 characters |
| characters | Ordered CharacterProfile collection | 0-8 entries |
| locations | Ordered LocationProfile collection | 1-8 entries |
| story_beats | Ordered StoryBeat collection | 1-8 entries |

Character, location and beat identifiers
must be unique within their respective scopes.

A story without visible characters is permitted.

The application assigns authoritative identities
after validating provider-generated proposals.

The provider output schema may differ from
the authoritative persisted domain schema.

## 8. DM-006 - SpeechItem

Fields:

| Field | Type | Constraints |
|---|---|---|
| speech_id | String | Safe identifier |
| kind | Enum | dialogue, narration |
| speaker_id | Nullable string | Character reference or null |
| source | SpeechSource enum | See source policy |
| text | String | 1-600 characters |

SpeechSource values:

- live_character
- offscreen_character
- screen_voice
- radio_voice
- voiceover

Dialogue requires a valid character reference.

Narration uses voiceover and a null speaker_id.

Character-based voiceover dialogue is permitted
with a valid character reference.

Live character speech requires the referenced
speaker to be present among visible shot characters.

Offscreen, screen and radio speech do not require
the speaker to appear in the image.

Empty speech text is invalid.

A silent scene or shot uses an empty speech collection.

Speech collections preserve explicit content order.

A source value describes the intended audio origin,
not an existing verified audio asset.

## 9. DM-007 - ScreenplayScene

Fields:

| Field | Type | Constraints |
|---|---|---|
| scene_id | String | Safe identifier |
| beat_ids | Ordered string collection | 1-8 valid beat references |
| location_id | String | Valid location reference |
| character_ids | Ordered string collection | 0-8 valid character references |
| action | String | 1-800 characters |
| emotional_state | String | 0-240 characters |
| speech | Ordered SpeechItem collection | 0-8 entries |

Character and beat references must not contain
duplicate values.

Speech speaker references must resolve to the
outline character inventory.

Off-screen speakers need not appear among
visible scene characters.

The scene does not own an independently generated
authoritative frame budget.

Scene timing is derived from the shot plan.

## 10. DM-008 - ScreenplayDraft

Fields:

| Field | Type | Constraints |
|---|---|---|
| schema_version | Literal string | 1.0 |
| episode_id | String | Matches brief and outline |
| language | Literal string | en |
| outline_content_sha256 | String | SHA-256 identity |
| scenes | Ordered ScreenplayScene collection | 1-24 entries |

Scene identifiers must be unique.

Speech identifiers must be unique across the screenplay.

The number of scenes must not exceed the requested
shot count in the associated EpisodeBrief.

Cross-document validation requires the corresponding
validated brief and outline.

## 11. DM-009 - PlannedShot

Fields:

| Field | Type | Constraints |
|---|---|---|
| shot_id | String | Safe identifier |
| scene_id | String | Valid scene reference |
| location_id | String | Matches scene location |
| character_ids | Ordered string collection | Valid visible character references |
| duration_frames | Strict integer | 24-2880 |
| speech | Ordered SpeechItem collection | 0-8 entries |

PlannedShot is deterministic application metadata.

It contains no generated visual prompt.

Visible characters must be a subset of the
associated scene character inventory.

The planner may initially retain all visible
scene characters for its planned shots.

Each speech item is assigned exactly once.

## 12. DM-010 - ShotPlan

Fields:

| Field | Type | Constraints |
|---|---|---|
| schema_version | Literal string | 1.0 |
| episode_id | String | Matches brief |
| brief_content_sha256 | String | SHA-256 identity |
| screenplay_content_sha256 | String | SHA-256 identity |
| planner_version | String | Versioned algorithm |
| shots | Ordered PlannedShot collection | 1-24 entries |
| total_duration_frames | Strict integer | 120-2880 |

Allocate shots evenly across ordered scenes.

Assign remaining shots to the earliest scenes.

Allocate frames evenly across ordered shots.

Assign remaining frames to the earliest shots.

The number of shots must match the brief exactly.

The total frame count must match the brief exactly.

Every scene must receive at least one shot.

Scene order must remain contiguous in the shot plan.

Application-owned IDs use deterministic sequential
forms such as scene-001 and shot-001.

## 13. DM-011 - VisualEnrichment

Fields:

| Field | Type | Constraints |
|---|---|---|
| shot_id | String | Matches planned shot |
| composition | String | 1-240 characters |
| visual_prompt | String | 40-1200 characters |
| camera_motion | CameraMotion | Existing renderer enum |

Reuse the existing Feature 001 CameraMotion vocabulary:

- static
- zoom_in
- zoom_out
- pan_left
- pan_right

The visual prompt describes a coherent still image.

Camera movement belongs to camera_motion.

Speech content belongs to SpeechItem.

The model must not modify authoritative shot IDs,
frame allocation or assigned speech.

A visual enrichment group contains one or two
ordered results for the explicitly requested shots.

## 14. DM-012 - CreativeShot

Fields:

| Field | Type | Constraints |
|---|---|---|
| shot_id | String | Unique shot identity |
| scene_id | String | Valid scene reference |
| location_id | String | Valid location reference |
| character_ids | Ordered string collection | Valid visible character references |
| duration_frames | Strict integer | 24-2880 |
| camera_motion | CameraMotion | Existing renderer enum |
| composition | String | 1-240 characters |
| visual_prompt | String | 40-1200 characters |
| speech | Ordered SpeechItem collection | 0-8 entries |

Combine the validated PlannedShot and the
corresponding validated VisualEnrichment.

Do not accept changes to authoritative metadata
from visual enrichment responses.

Detect duplicate visual prompts across a storyboard
using NFC, case folding and collapsed whitespace
for comparison purposes.

Do not rewrite the stored prompt merely to perform
duplicate detection.

Terminal punctuation alone is not required.

## 15. DM-013 - CreativeStoryboard

Fields:

| Field | Type | Constraints |
|---|---|---|
| schema_version | Literal string | 1.0 |
| episode_id | String | Matches brief |
| title | String | 1-160 characters |
| language | Literal string | en |
| fps | Literal integer | 24 |
| total_duration_frames | Strict integer | 120-2880 |
| outline_content_sha256 | String | SHA-256 identity |
| screenplay_content_sha256 | String | SHA-256 identity |
| shot_plan_content_sha256 | String | SHA-256 identity |
| characters | Ordered CharacterProfile collection | 0-8 entries |
| locations | Ordered LocationProfile collection | 1-8 entries |
| scenes | Ordered ScreenplayScene collection | 1-24 entries |
| shots | Ordered CreativeShot collection | 1-24 entries |

CreativeStoryboard is a self-contained creative
production document with source content references.

Require unique scene and shot identifiers.

All character, scene, location and speech references
must resolve within the associated document set.

Every scene must contain at least one shot.

Shot scene order must match screenplay order.

The sum of shot durations must equal the declared
total duration and the requested brief duration.

Speech content and ordering must match the
validated screenplay.

Existing media asset paths are not required.

Approval status is not part of creative content.

## 16. DM-014 - ApprovalRecord

Fields:

| Field | Type | Constraints |
|---|---|---|
| schema_version | Literal string | 1.0 |
| approval_id | String | Unique application identity |
| episode_id | String | Matches reviewed revision |
| revision_id | String | Immutable revision identity |
| content_sha256 | String | Exact creative content hash |
| approved_at | UTC timestamp | Timezone-aware |
| approval_method | Literal string | explicit_user_confirmation |
| reviewer_note | String | 0-1000 characters |

Approval requires independently validated content.

Approval must be explicitly requested by the user.

Approval records are immutable.

A modified revision does not inherit approval.

An older approved revision remains protected.

A content hash is not cryptographic proof of
reviewer identity or authorship.

## 17. DM-015 - GenerationProvenance

Fields:

- schema_version
- stage_id
- execution_id
- provider_name
- provider_version
- model_name
- model_digest
- prompt_version
- output_schema_version
- algorithm_version
- effective_options
- input_content_sha256
- dependency_content_sha256
- generation_key_sha256
- output_content_sha256
- accepted_attempt_id
- created_at

Model-related fields are required for stochastic
inference stages and absent or null for purely
deterministic application stages.

Effective options must use a bounded explicit
generation options contract.

Do not allow arbitrary unvalidated provider options.

Provenance remains separate from creative content.

## 18. DM-016 - GenerationAttempt

Fields:

- attempt_id
- execution_id
- stage_id
- attempt_number
- started_at
- completed_at
- outcome
- effective_options
- response_sha256
- response_byte_count
- validation_errors
- provider_metrics
- provider_state_uncertain

Attempt numbers start at one.

Automatic attempts are limited to three per
logical stage in an execution.

Preserve prior attempts across authorized recovery.

Attempt outcomes distinguish accepted output,
rejected output, transport failure, timeout
and cancellation.

Rejected responses are stored as bounded,
untrusted diagnostic data.

## 19. DM-017 - StageArtifact

Fields:

- schema_version
- stage_id
- stage_kind
- generation_key_sha256
- content_sha256
- dependency_content_sha256
- provenance_reference
- document_reference
- created_at

A stage artifact refers to an independently
validated persisted stage result.

Storage references are application-generated
authorized relative paths or stable artifact IDs.

A stage artifact cannot be accepted solely
because a manifest declares it complete.

Verify referenced content before reuse.

## 20. DM-018 - GenerationJob

Fields:

- schema_version
- job_id
- episode_id
- execution_id
- prior_execution_id
- brief_content_sha256
- status
- accepted_stage_ids
- attempt_ids
- resource_state
- created_at
- updated_at
- error

Technical states:

- pending
- validating
- generating
- assembling
- verifying
- completed
- failed
- cancelled
- resource_blocked

Resource states:

- not_acquired
- owned
- released
- uncertain

A completed execution must not have uncertain
resource state.

Exact legal transitions and recovery publication
rules belong to the persistence and job contracts.

## 21. DM-019 - CreativeRevision

Fields:

- schema_version
- revision_id
- episode_id
- parent_revision_id
- content_sha256
- content_reference
- provenance_references
- origin
- created_at

Revision origins:

- generated
- manually_edited
- selectively_regenerated

Creative content is stored separately from revision
and approval metadata.

Edits create new revisions rather than modifying
an existing approved revision.

Revision approval is derived from a valid matching
ApprovalRecord, not a mutable Boolean field.

## 22. Deterministic Speech Allocation

Use a proposed planning budget of 120 words per minute.

For a shot at 24 FPS:

    word_capacity = duration_frames // 12

Count words using normalized nonempty
whitespace-separated tokens.

The capacity is a planning heuristic, not verified
speech synthesis timing.

Assign whole speech items to shots in screenplay
order within the same scene.

Start with the earliest compatible shot that has
sufficient remaining word capacity.

Preserve speech ordering across assignments.

Do not move an item into a different scene.

Do not split, truncate, omit or rewrite speech
automatically to satisfy capacity.

Reject impossible placement with an actionable
speech-capacity validation error.

Live character dialogue requires a compatible
visible character assignment.

Real speech timing will be verified by later
speech and orchestration features.

## 23. Canonical Content Identity

Use a versioned canonical JSON serialization policy.

Serialize validated domain content using UTF-8,
Unicode NFC text, sorted object keys and compact
JSON separators.

Preserve array ordering.

Reject non-finite numbers.

Serialize enum values as their string values.

Serialize nullable fields consistently.

Materialize documented defaults before hashing.

Use SHA-256 lowercase hexadecimal digests.

Creative identity excludes approval records,
filesystem locations, execution timestamps
and transient provider metrics.

Generation identity includes the effective
generation configuration and upstream inputs.

Canonicalization rules and reference test vectors
must be finalized before implementation.

## 24. Document Size and Collection Limits

Proposed maximum local creative document size:
262144 UTF-8 bytes.

Proposed maximum provider HTTP response size:
1048576 bytes.

Proposed maximum extracted structured response:
32768 UTF-8 bytes.

Apply limits before expensive parsing where possible.

All collection and string limits remain independently
enforced after decoding.

Operational metadata and diagnostic retention limits
require a dedicated persistence contract.

These limits do not imply that every accepted
document fits into one model context.

Context admission is a separate provider concern.

## 25. Cross-document Validation and Editing

Validate identities and relationships across
brief, outline, screenplay and shot plan.

Independent JSON Schema validation is necessary
but does not establish cross-document correctness.

A complete creative revision requires both
structural and semantic relationship validation.

Manual visual prompt and composition edits
create a new creative revision.

Timing, scene or speech changes must also update
affected authoritative source documents and
dependent content identities.

Reject inconsistent edits rather than silently
repairing them.

Selective shot regeneration preserves unaffected
content and authoritative metadata.

Human review remains mandatory.

## 26. Research and Implementation Limitations

The proposed field limits extend beyond the
small research pilot and require testing.

The research pilot used manually prepared metadata.

The general-purpose planner remains unimplemented.

Speech capacity is a conservative engineering
heuristic that requires later audio verification.

English language quality is not proven by a
language field or JSON Schema.

The full engine has not yet passed offline
production acceptance.

Commercial model approval remains pending.

## 27. Approval

Specification approval: Granted.

Data model approval: Pending.

JSON Schema contracts: Pending.

Production implementation authorization: Not granted.

Commercial model authorization: Pending.
