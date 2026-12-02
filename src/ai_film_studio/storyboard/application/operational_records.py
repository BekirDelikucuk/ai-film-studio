"""Typed records for generation identity, evidence, and repository metadata."""

from enum import StrEnum
from functools import partial
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BeforeValidator,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    model_serializer,
    model_validator,
)

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.provider_ports import (
    ExecutionId,
    GenerationOptions,
    ModelName,
    ShortLabel,
)
from ai_film_studio.storyboard.domain.creative_storyboard import (
    DocumentReference,
    RevisionId,
    UtcTimestamp,
)
from ai_film_studio.storyboard.domain.enums import (
    AttemptOutcome,
    JobStatus,
    ResourceState,
    StageKind,
)
from ai_film_studio.storyboard.domain.validation import (
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
    freeze_array,
)

JobId = Annotated[
    str, StringConstraints(pattern=r"^job-[a-f0-9]{32}$", min_length=36, max_length=36)
]
AttemptId = Annotated[
    str, StringConstraints(pattern=r"^attempt-[a-f0-9]{32}$", min_length=40, max_length=40)
]
DependencyHashes = Annotated[
    tuple[Sha256, ...], Field(max_length=128), BeforeValidator(freeze_array)
]
MediumLabel = Annotated[str, StringConstraints(min_length=1, max_length=80, pattern=r"\S")]


def _parse_enum(enum_type: type[StrEnum], value: object) -> object:
    return enum_type(value) if isinstance(value, str) else value


def _bound_diagnostic(value: object) -> object:
    if isinstance(value, str):
        if not value.strip() or len(value.encode("utf-8")) > 2048:
            raise ValueError("Diagnostic must be nonblank and at most 2048 UTF-8 bytes.")
    return value


Diagnostic = Annotated[str, BeforeValidator(_bound_diagnostic)]
Stage = Annotated[StageKind, BeforeValidator(partial(_parse_enum, StageKind))]
_GENERATED_STAGES = {
    StageKind.STORY_OUTLINE,
    StageKind.SCENE_ALLOCATION,
    StageKind.SCREENPLAY_GROUP,
    StageKind.VISUAL_ENRICHMENT,
}


def is_provider_stage(kind: StageKind) -> bool:
    """Return whether acceptance requires a provider attempt."""
    return kind in _GENERATED_STAGES


class GenerationIdentity(StoryboardDocument):
    """Reusable generation intent independent of any particular attempt."""

    schema_version: Literal["1.0"]
    canonicalization_version: Literal["1.0"]
    stage_kind: Stage
    stage_schema_version: ShortLabel
    input_content_sha256: Sha256
    dependency_content_sha256: DependencyHashes
    provider_name: ShortLabel | None
    provider_version: ShortLabel | None
    model_digest: Sha256 | None
    prompt_version: ShortLabel | None
    prompt_template_sha256: Sha256 | None
    output_schema_sha256: Sha256 | None
    effective_options: GenerationOptions | None
    partition_ids: Annotated[
        tuple[SafeIdentifier, ...], Field(max_length=24), BeforeValidator(freeze_array)
    ]
    algorithm_version: ShortLabel

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        provider_fields = (
            self.provider_name,
            self.provider_version,
            self.model_digest,
            self.prompt_version,
            self.prompt_template_sha256,
            self.output_schema_sha256,
            self.effective_options,
        )
        if is_provider_stage(self.stage_kind):
            if any(value is None for value in provider_fields):
                raise ValueError(
                    "Provider stages require all model, prompt, schema and option identities."
                )
        elif any(value is not None for value in provider_fields):
            raise ValueError("Deterministic stages require null provider identity fields.")
        if len(set(self.partition_ids)) != len(self.partition_ids):
            raise ValueError("Partition identities must be unique.")
        return self

    def generation_key(self) -> str:
        """Return the reusable canonical generation key."""
        return content_sha256(self)


DurationNs = Annotated[int, Field(ge=0, le=1_000_000_000_000_000)]
TokenCount = Annotated[int, Field(ge=0, le=1_000_000)]


class ProviderMetrics(StoryboardDocument):
    """Optional observed counts and nanosecond durations."""

    total_duration: DurationNs | None = None
    load_duration: DurationNs | None = None
    prompt_eval_count: TokenCount | None = None
    prompt_eval_duration: DurationNs | None = None
    eval_count: TokenCount | None = None
    eval_duration: DurationNs | None = None
    done_reason: MediumLabel | None = None
    wall_seconds: float | None = Field(default=None, ge=0, le=86400, allow_inf_nan=False)

    @model_serializer(mode="wrap")
    def omit_unobserved_metrics(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        return {name: value for name, value in handler(self).items() if value is not None}


class GenerationAttempt(StoryboardDocument):
    """Immutable evidence for an actual provider request."""

    attempt_id: AttemptId
    execution_id: ExecutionId
    stage_id: SafeIdentifier
    attempt_number: int = Field(ge=1, le=3)
    started_at: UtcTimestamp
    completed_at: UtcTimestamp
    outcome: Annotated[AttemptOutcome, BeforeValidator(partial(_parse_enum, AttemptOutcome))]
    effective_options: GenerationOptions
    response_sha256: Sha256 | None
    response_byte_count: int | None = Field(ge=0, le=1_048_577)
    validation_errors: Annotated[
        tuple[Diagnostic, ...], Field(max_length=32), BeforeValidator(freeze_array)
    ]
    provider_metrics: ProviderMetrics
    provider_state_uncertain: bool
    request_identity_sha256: Sha256
    diagnostic_reference: DocumentReference | None
    diagnostic_truncated: bool

    @model_validator(mode="after")
    def validate_attempt(self) -> Self:
        if self.completed_at < self.started_at:
            raise ValueError("Attempt completion must not precede its start.")
        if self.outcome is AttemptOutcome.ACCEPTED and (
            self.provider_state_uncertain or self.validation_errors or self.response_sha256 is None
        ):
            raise ValueError(
                "Accepted attempts require a verified response without rejection evidence."
            )
        return self


class GenerationProvenance(StoryboardDocument):
    """Source and provider evidence for an accepted stage result."""

    schema_version: Literal["1.0"]
    stage_id: SafeIdentifier
    execution_id: ExecutionId
    provider_name: ShortLabel | None
    provider_version: ShortLabel | None
    model_name: ModelName | None
    model_digest: Sha256 | None
    prompt_version: ShortLabel | None
    output_schema_version: ShortLabel
    algorithm_version: ShortLabel
    effective_options: GenerationOptions | None
    input_content_sha256: Sha256
    dependency_content_sha256: DependencyHashes
    generation_key_sha256: Sha256
    output_content_sha256: Sha256
    accepted_attempt_id: AttemptId | None
    created_at: UtcTimestamp

    @model_validator(mode="after")
    def validate_provider_evidence(self) -> Self:
        fields = (
            self.provider_name,
            self.provider_version,
            self.model_name,
            self.model_digest,
            self.prompt_version,
            self.effective_options,
        )
        if any((field is None) != (self.accepted_attempt_id is None) for field in fields):
            raise ValueError("Provider provenance and accepted attempt must be present together.")
        return self


class StageArtifact(StoryboardDocument):
    """References and hashes required for a recoverable stage artifact."""

    schema_version: Literal["1.0"]
    stage_id: SafeIdentifier
    stage_kind: Stage
    generation_key_sha256: Sha256
    content_sha256: Sha256
    dependency_content_sha256: DependencyHashes
    provenance_reference: DocumentReference
    document_reference: DocumentReference
    created_at: UtcTimestamp


class CacheIndex(StoryboardDocument):
    """A reusable generation intent and the request that produced its accepted result."""

    schema_version: Literal["1.0"]
    generation_key_sha256: Sha256
    artifact_reference: DocumentReference
    artifact_content_sha256: Sha256
    provenance_reference: DocumentReference
    accepted_request_sha256: Sha256 | None
    created_at: UtcTimestamp
    updated_at: UtcTimestamp


class JobError(StoryboardDocument):
    category: MediumLabel
    message: Diagnostic
    stage_id: SafeIdentifier | None
    provider_state_uncertain: bool


class GenerationJob(StoryboardDocument):
    """A single immutable identity within a logical job history."""

    schema_version: Literal["1.0"]
    job_id: JobId
    episode_id: SafeIdentifier
    execution_id: ExecutionId
    prior_execution_id: ExecutionId | None
    brief_content_sha256: Sha256
    status: Annotated[JobStatus, BeforeValidator(partial(_parse_enum, JobStatus))]
    accepted_stage_ids: Annotated[
        tuple[SafeIdentifier, ...], Field(max_length=256), BeforeValidator(freeze_array)
    ]
    attempt_ids: Annotated[
        tuple[AttemptId, ...], Field(max_length=1024), BeforeValidator(freeze_array)
    ]
    resource_state: Annotated[ResourceState, BeforeValidator(partial(_parse_enum, ResourceState))]
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
    error: JobError | None
    committed_revision_id: RevisionId | None

    @model_validator(mode="after")
    def validate_job(self) -> Self:
        if self.updated_at < self.created_at or self.execution_id == self.prior_execution_id:
            raise ValueError("Invalid execution chronology.")
        if len(set(self.accepted_stage_ids)) != len(self.accepted_stage_ids):
            raise ValueError("Accepted stage identities must be unique.")
        if len(set(self.attempt_ids)) != len(self.attempt_ids):
            raise ValueError("Attempt identities must be unique.")
        if self.status is JobStatus.COMPLETED and (
            self.committed_revision_id is None
            or self.error is not None
            or self.resource_state not in {ResourceState.RELEASED, ResourceState.NOT_ACQUIRED}
        ):
            raise ValueError(
                "Completed executions require a committed revision and resolved resources."
            )
        return self


class JobExecutionReference(StoryboardDocument):
    execution_id: ExecutionId
    record_reference: DocumentReference


class JobHistory(StoryboardDocument):
    """Ordered execution references for a logical job and its immutable source brief."""

    schema_version: Literal["1.0"]
    job_id: JobId
    episode_id: SafeIdentifier
    brief_content_sha256: Sha256
    brief_reference: DocumentReference
    executions: Annotated[
        tuple[JobExecutionReference, ...],
        Field(min_length=1, max_length=256),
        BeforeValidator(freeze_array),
    ]
    latest_execution_id: ExecutionId
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @model_validator(mode="after")
    def validate_history(self) -> Self:
        ids = tuple(entry.execution_id for entry in self.executions)
        if len(set(ids)) != len(ids) or ids[-1] != self.latest_execution_id:
            raise ValueError(
                "Execution history requires unique entries and the correct latest execution."
            )
        return self


SourceKind = Literal[
    "episode_brief", "story_outline", "scene_allocation", "screenplay", "shot_plan"
]


class RevisionSource(StoryboardDocument):
    kind: SourceKind
    document_reference: DocumentReference
    content_sha256: Sha256


class SourceManifest(StoryboardDocument):
    """Immutable source bindings for a creative revision."""

    schema_version: Literal["1.0"]
    revision_id: RevisionId
    episode_id: SafeIdentifier
    sources: Annotated[
        tuple[RevisionSource, ...], Field(min_length=5, max_length=5), BeforeValidator(freeze_array)
    ]

    @model_validator(mode="after")
    def validate_source_order(self) -> Self:
        if tuple(source.kind for source in self.sources) != (
            "episode_brief",
            "story_outline",
            "scene_allocation",
            "screenplay",
            "shot_plan",
        ):
            raise ValueError("The source manifest must contain the five sources in contract order.")
        return self


class AcceptedStage(StoryboardDocument):
    stage_id: SafeIdentifier
    source_execution_id: ExecutionId
    artifact_reference: DocumentReference
    generation_key_sha256: Sha256
    content_sha256: Sha256


class AcceptedStages(StoryboardDocument):
    """Authoritative cross-execution bindings for accepted stage artifacts."""

    schema_version: Literal["1.0"]
    execution_id: ExecutionId
    stages: Annotated[
        tuple[AcceptedStage, ...], Field(max_length=256), BeforeValidator(freeze_array)
    ]

    @model_validator(mode="after")
    def validate_stage_ids(self) -> Self:
        if len({stage.stage_id for stage in self.stages}) != len(self.stages):
            raise ValueError("Accepted stage identities must be unique within an execution.")
        return self


class PublicationIntent(StoryboardDocument):
    """Durable reservation that makes revision publication idempotent."""

    schema_version: Literal["1.0"]
    job_id: JobId
    execution_id: ExecutionId
    revision_id: RevisionId
    content_sha256: Sha256
    source_manifest_sha256: Sha256
    status: Literal["reserved", "published"]
    created_at: UtcTimestamp
    updated_at: UtcTimestamp


RecoveryId = Annotated[
    str, StringConstraints(pattern=r"^recovery-[a-f0-9]{32}$", min_length=41, max_length=41)
]
SessionId = Annotated[
    str, StringConstraints(pattern=r"^session-[a-f0-9]{32}$", min_length=40, max_length=40)
]


class ResourceRecovery(StoryboardDocument):
    """Complete operator assertions and verified provider observations."""

    schema_version: Literal["1.0"]
    recovery_id: RecoveryId
    prior_session_id: SessionId
    prior_execution_id: ExecutionId
    provider_endpoint: Literal["http://127.0.0.1:11434"]
    provider_version: ShortLabel
    model_name: ModelName
    expected_model_digest: Sha256
    observed_model_digest: Sha256
    operator_confirmed_restart: Literal[True]
    operator_confirmed_clients_quiescent: Literal[True]
    loaded_models_count: int = Field(ge=0, le=128)
    shared_lock_acquired: Literal[True]
    prior_session_sha256: Sha256
    outcome: Literal["resolved", "rejected"]
    diagnostic: str = Field(max_length=2048)
    created_at: UtcTimestamp

    @model_validator(mode="after")
    def validate_resolved_observations(self) -> Self:
        if self.outcome == "resolved" and (
            self.loaded_models_count != 0
            or self.expected_model_digest != self.observed_model_digest
        ):
            raise ValueError(
                "Resolved recovery requires matching model identity and zero residency."
            )
        return self


class FailedResourceRecovery(StoryboardDocument):
    """Incomplete recovery evidence with explicit unavailable observations."""

    schema_version: Literal["1.0"]
    recovery_id: RecoveryId
    prior_session_id: SessionId | None
    prior_execution_id: ExecutionId | None
    expected_model_digest: Sha256 | None
    observed_model_digest: Sha256 | None
    provider_version: ShortLabel | None
    loaded_models_count: int | None = Field(ge=0, le=128)
    shared_lock_acquired: bool
    operator_confirmed_restart: bool
    operator_confirmed_clients_quiescent: bool
    error_category: Diagnostic
    diagnostic: str = Field(max_length=2048)
    created_at: UtcTimestamp
