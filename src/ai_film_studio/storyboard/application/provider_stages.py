"""Run admitted provider stages, retain attempt evidence, and accept verified results."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from time import monotonic
from typing import Protocol, TypeVar
from uuid import uuid4

from pydantic import JsonValue, ValidationError

from ai_film_studio.storyboard.application.content_identity import content_sha256, request_sha256
from ai_film_studio.storyboard.application.context_budget import assess_context
from ai_film_studio.storyboard.application.operational_records import (
    GenerationAttempt,
    GenerationIdentity,
    GenerationProvenance,
    ProviderMetrics,
)
from ai_film_studio.storyboard.application.provider_ports import (
    GenerationOptions,
    GenerationRequest,
    GenerationResponse,
    ModelIdentity,
)
from ai_film_studio.storyboard.application.retry_policy import RetryPolicy
from ai_film_studio.storyboard.application.visual_pipeline import VISUAL_VERSIONED_ALGORITHM
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.enums import AttemptOutcome, StageKind
from ai_film_studio.storyboard.domain.errors import (
    CreativeValidationError,
    GenerationCancelled,
    InvalidStructuredOutput,
    ProviderStateUncertain,
    ProviderTimeout,
    ProviderUnavailable,
    RejectedProviderOutput,
    ResponseTooLarge,
)
from ai_film_studio.storyboard.domain.json_codec import decode_json
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.prompts.registry import get_prompt

Document = TypeVar("Document", bound=StoryboardDocument)


class OwnedModel(Protocol):
    @property
    def identity(self) -> ModelIdentity: ...

    async def dispatch(
        self, request: GenerationRequest, *, attempt_id: str
    ) -> GenerationResponse: ...


class StageStore(Protocol):
    def reuse(
        self, stage_id: str, identity: GenerationIdentity, model_type: type[Document]
    ) -> Document | None: ...

    def record_attempt(self, attempt: GenerationAttempt, *, diagnostic: bytes | None) -> None: ...

    def accept(
        self,
        identity: GenerationIdentity,
        content: StoryboardDocument,
        provenance: GenerationProvenance,
    ) -> None: ...


class ProviderStageRunner:
    """Coordinate one provider operation and its durable stage acceptance."""

    def __init__(
        self,
        session: OwnedModel,
        store: StageStore,
        settings: StoryboardSettings,
        *,
        execution_id: str,
    ) -> None:
        self._session = session
        self._store = store
        self._settings = StoryboardSettings.model_validate(settings)
        self._execution_id = execution_id

    def options_for(self, stage: StageKind) -> GenerationOptions:
        settings = self._settings
        outline = stage is StageKind.STORY_OUTLINE
        reserve = (
            settings.outline_num_predict
            if outline
            else settings.visual_num_predict
            if stage is StageKind.VISUAL_ENRICHMENT
            else settings.screenplay_num_predict
        )
        return GenerationOptions(
            num_ctx=settings.num_ctx,
            num_predict=reserve,
            temperature=settings.outline_temperature
            if outline
            else settings.structured_temperature,
            seed=settings.seed,
            keep_alive_seconds=settings.keep_alive_seconds,
        )

    async def generate(
        self,
        stage: StageKind,
        transform: Callable[[object], Document],
        *,
        model_type: type[Document],
        source: dict[str, JsonValue],
        schema: dict[str, JsonValue],
        dependencies: tuple[str, ...],
        partition_ids: tuple[str, ...] = (),
        stage_id: str | None = None,
    ) -> Document:
        label = stage_id or stage.value.replace("_", "-")
        prompt = get_prompt(stage)
        messages = prompt.messages(source)
        options = self.options_for(stage)
        model = self._session.identity
        identity = GenerationIdentity(
            schema_version="1.0",
            canonicalization_version="1.0",
            stage_kind=stage,
            stage_schema_version="1.0",
            input_content_sha256=content_sha256(source),
            dependency_content_sha256=dependencies,
            provider_name=model.provider_name,
            provider_version=model.provider_version,
            model_digest=model.model_digest,
            prompt_version=prompt.version,
            prompt_template_sha256=content_sha256(messages[0].content),
            output_schema_sha256=content_sha256(schema),
            effective_options=options,
            partition_ids=partition_ids,
            algorithm_version=(
                VISUAL_VERSIONED_ALGORITHM if stage is StageKind.VISUAL_ENRICHMENT else "1.0"
            ),
        )
        cached = self._store.reuse(label, identity, model_type)
        if cached is not None:
            return cached

        retry = RetryPolicy(max_attempts=self._settings.max_attempts)
        correction: str | None = None
        attempt_number = 1
        while True:
            effective = (
                messages
                if correction is None
                else prompt.messages({**source, "correction": correction})
            )
            assess_context(
                effective, schema, options, safety_margin=self._settings.context_safety_margin
            )
            request = GenerationRequest(
                stage_id=label,
                execution_id=self._execution_id,
                model_name=model.model_name,
                expected_model_digest=model.model_digest,
                prompt_template_version=prompt.version,
                messages=effective,
                output_schema=schema,
                options=options,
                deadline_seconds=self._settings.request_deadline_seconds,
            )
            attempt_id = f"attempt-{uuid4().hex}"
            started = datetime.now(UTC)
            start = monotonic()
            response: GenerationResponse | None = None
            content: bytes | None = None
            try:
                response = await self._session.dispatch(request, attempt_id=attempt_id)
                content = response.content
                try:
                    document = transform(decode_json(content, max_bytes=request.max_output_bytes))
                except (CreativeValidationError, ValidationError) as exc:
                    detail = _validation_feedback(exc)
                    raise InvalidStructuredOutput(detail, content=content) from exc
            except (Exception, asyncio.CancelledError) as exc:
                if isinstance(exc, RejectedProviderOutput):
                    content = exc.content
                self._record(
                    request,
                    attempt_id,
                    attempt_number,
                    started,
                    monotonic() - start,
                    response=response,
                    content=content,
                    failure=exc,
                )
                if not isinstance(exc, RejectedProviderOutput):
                    raise
                next_attempt = retry.correction(exc, exc.content)
                correction = next_attempt.feedback
                attempt_number = next_attempt.attempt_number
                continue

            self._record(
                request,
                attempt_id,
                attempt_number,
                started,
                monotonic() - start,
                response=response,
                content=content,
                failure=None,
            )
            provenance = GenerationProvenance(
                schema_version="1.0",
                stage_id=label,
                execution_id=self._execution_id,
                provider_name=model.provider_name,
                provider_version=model.provider_version,
                model_name=model.model_name,
                model_digest=model.model_digest,
                prompt_version=prompt.version,
                output_schema_version=identity.stage_schema_version,
                algorithm_version=identity.algorithm_version,
                effective_options=options,
                input_content_sha256=identity.input_content_sha256,
                dependency_content_sha256=dependencies,
                generation_key_sha256=identity.generation_key(),
                output_content_sha256=content_sha256(document),
                accepted_attempt_id=attempt_id,
                created_at=datetime.now(UTC),
            )
            self._store.accept(identity, document, provenance)
            return document

    def _record(
        self,
        request: GenerationRequest,
        attempt_id: str,
        attempt_number: int,
        started: datetime,
        wall_seconds: float,
        *,
        response: GenerationResponse | None,
        content: bytes | None,
        failure: BaseException | None,
    ) -> None:
        category, uncertain = _outcome(failure)
        metrics = ProviderMetrics(
            total_duration=response.total_duration_ns if response else None,
            load_duration=response.load_duration_ns if response else None,
            prompt_eval_count=response.prompt_eval_count if response else None,
            prompt_eval_duration=response.prompt_eval_duration_ns if response else None,
            eval_count=response.eval_count if response else None,
            eval_duration=response.eval_duration_ns if response else None,
            done_reason=response.done_reason if response else None,
            wall_seconds=wall_seconds,
        )
        diagnostic = (
            str(failure)
            .strip()
            .encode("utf-8", errors="replace")[:2048]
            .decode("utf-8", errors="ignore")
            if failure is not None
            else ""
        )
        attempt = GenerationAttempt(
            attempt_id=attempt_id,
            execution_id=request.execution_id,
            stage_id=request.stage_id,
            attempt_number=attempt_number,
            started_at=started,
            completed_at=datetime.now(UTC),
            outcome=category,
            effective_options=request.options,
            response_sha256=sha256(content).hexdigest() if content is not None else None,
            response_byte_count=len(content) if content is not None else None,
            validation_errors=(diagnostic,) if diagnostic else (),
            provider_metrics=metrics,
            provider_state_uncertain=uncertain,
            request_identity_sha256=request_sha256(request),
            diagnostic_reference=None,
            diagnostic_truncated=False,
        )
        self._store.record_attempt(attempt, diagnostic=content if failure is not None else None)


def _validation_feedback(failure: CreativeValidationError | ValidationError) -> str:
    if isinstance(failure, ValidationError):
        messages = []
        for entry in failure.errors(include_input=False, include_url=False, include_context=False)[
            :3
        ]:
            field = ".".join(map(str, entry["loc"])) or "document"
            messages.append(f"{field}: {entry['msg']}")
        return "; ".join(messages)
    return str(failure).splitlines()[0]


def _outcome(failure: BaseException | None) -> tuple[AttemptOutcome, bool]:
    if failure is None:
        return AttemptOutcome.ACCEPTED, False
    if isinstance(failure, RejectedProviderOutput):
        return AttemptOutcome.REJECTED, False
    if isinstance(failure, (asyncio.CancelledError, GenerationCancelled)):
        return AttemptOutcome.CANCELLED, True
    cause = failure.__cause__ if isinstance(failure, ProviderStateUncertain) else failure
    if isinstance(cause, ProviderTimeout):
        return AttemptOutcome.TIMEOUT, True
    if isinstance(cause, ResponseTooLarge):
        return AttemptOutcome.RESPONSE_TOO_LARGE, isinstance(failure, ProviderStateUncertain)
    if isinstance(cause, ProviderUnavailable):
        return AttemptOutcome.TRANSPORT_FAILURE, True
    return AttemptOutcome.PROTOCOL_FAILURE, isinstance(failure, ProviderStateUncertain)
