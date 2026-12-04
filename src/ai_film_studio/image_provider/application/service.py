"""Single-shot application orchestration over explicit owned-runtime ports."""

from collections.abc import Mapping
from contextlib import AbstractContextManager
from hashlib import sha256
from typing import Protocol
from uuid import uuid4

from ai_film_studio.image_provider.application.ports import CreativeInput
from ai_film_studio.image_provider.application.requests import build_request
from ai_film_studio.image_provider.application.workflow import Workflow, build_workflow
from ai_film_studio.image_provider.domain.batch import BatchShot, BatchStatus, ImageBatch
from ai_film_studio.image_provider.domain.errors import GenerationNotStarted, ImageProviderError
from ai_film_studio.image_provider.domain.models import (
    ImageCandidate,
    ImageRequest,
    ReferenceBinding,
)
from ai_film_studio.image_provider.domain.profile import ModelProfile
from ai_film_studio.storyboard.application.content_identity import content_sha256


class GeneratedImage(Protocol):
    @property
    def image(self) -> bytes: ...

    @property
    def history(self) -> dict[str, object]: ...

    @property
    def image_sha256(self) -> str: ...


class OwnedSession(Protocol):
    def generate(self, workflow: Workflow, reference: bytes | None) -> GeneratedImage: ...


class GenerationRuntime(Protocol):
    def project_operation(self) -> AbstractContextManager[None]: ...

    def batch_operation(self, profile: ModelProfile) -> AbstractContextManager[None]: ...

    def operation(
        self, attempt_id: str, request: ImageRequest, profile: ModelProfile
    ) -> AbstractContextManager[OwnedSession]: ...

    def provenance(self) -> dict[str, object]: ...


class CandidatePublisher(Protocol):
    def publish(
        self,
        record: ImageCandidate,
        request: ImageRequest,
        workflow: Workflow,
        image: bytes,
        history: object,
        provenance: object,
    ) -> None: ...


def _generate_locked(
    request: ImageRequest,
    profile: ModelProfile,
    runtime: GenerationRuntime,
    store: CandidatePublisher,
    reference: bytes | None,
    *,
    attempt_id: str | None = None,
    candidate_id: str | None = None,
) -> ImageCandidate:
    """Internal use case: inputs must be verified against creative approval under the lock.

    Concrete runtime must persist dispatch intent before POST, verify provider output
    and cleanup, and never auto-retry. Publication occurs under the project lock.
    This function does not constitute a public admission/approval boundary.
    """
    request = ImageRequest.model_validate(request)
    profile = ModelProfile.model_validate(profile)
    if request.reference is None:
        if reference is not None:
            raise ImageProviderError("Unexpected reference bytes.")
    elif reference is None or sha256(reference).hexdigest() != request.reference.sha256:
        raise ImageProviderError("Reference digest mismatch.")
    attempt = attempt_id or f"attempt-{uuid4().hex}"
    candidate = candidate_id or f"candidate-{uuid4().hex}"
    workflow = build_workflow(request, profile, attempt)
    with runtime.operation(attempt, request, profile) as session:
        result = session.generate(workflow, reference)
    provenance = runtime.provenance()
    if provenance.get("cleanup_verified") is not True:
        raise ImageProviderError("Runtime cleanup is not verified.")
    if sha256(result.image).hexdigest() != result.image_sha256:
        raise ImageProviderError("Provider image digest mismatch.")
    prefix = f".images/candidates/{candidate}/"
    record = ImageCandidate(
        schema_version="1.0",
        revision_id=request.revision_id,
        content_sha256=request.content_sha256,
        shot_id=request.shot_id,
        candidate_id=candidate,
        attempt_id=attempt,
        request_sha256=request.identity(),
        workflow_sha256=content_sha256(workflow),
        image_path=prefix + "image.png",
        image_sha256=result.image_sha256,
        size_bytes=len(result.image),
        width=1024,
        height=576,
        mode="RGB",
        provenance_reference=prefix + "provenance.json",
        technical_status="verified",
    )
    store.publish(record, request, workflow, result.image, result.history, provenance)
    return record


class ReferenceReader(Protocol):
    def read_reference(self, binding: ReferenceBinding, approval_path: str) -> bytes: ...


def generate_shot(
    creative_input: CreativeInput,
    revision_id: str,
    expected_content_sha256: str,
    shot_id: str,
    profile: ModelProfile,
    runtime: GenerationRuntime,
    store: CandidatePublisher,
    *,
    seed: int,
    reference: ReferenceBinding | None = None,
    reference_reader: ReferenceReader | None = None,
    reference_approval_path: str | None = None,
) -> ImageCandidate:
    """Public use case. Verify approval and reference while holding the project lock."""
    with runtime.project_operation():
        creative = creative_input.read(revision_id, expected_content_sha256)
        if (
            creative.approval.revision_id != revision_id
            or creative.approval.content_sha256 != expected_content_sha256
        ):
            raise ImageProviderError("Unexpected creative identity.")
        request = build_request(creative, shot_id, profile, seed=seed, reference=reference)
        data = None
        if reference is not None:
            if reference_reader is None or reference_approval_path is None:
                raise ImageProviderError("Explicit reference approval is required.")
            data = reference_reader.read_reference(reference, reference_approval_path)
        elif reference_approval_path is not None:
            raise ImageProviderError("Reference approval supplied without a binding.")
        return _generate_locked(request, profile, runtime, store, data)


class BatchStore(CandidatePublisher, Protocol):
    def load_batch(self, job_id: str) -> ImageBatch: ...

    def save_batch(self, batch: ImageBatch, *, create: bool = False) -> None: ...

    def find_candidate(self, candidate_id: str) -> ImageCandidate | None: ...


def generate_batch(
    creative_input: CreativeInput,
    revision_id: str,
    expected_content_sha256: str,
    profile: ModelProfile,
    runtime: GenerationRuntime,
    store: BatchStore,
    *,
    job_id: str,
    seed: int = 783302,
    prompt_policy: str = "1.0",
    shot_id: str | None = None,
    references: Mapping[str, tuple[ReferenceBinding, str]] | None = None,
    reference_reader: ReferenceReader | None = None,
) -> ImageBatch:
    """Start a new batch or an explicitly identified single-shot operation."""
    with runtime.project_operation():
        creative = creative_input.read(revision_id, expected_content_sha256)
        if (
            creative.approval.revision_id != revision_id
            or creative.approval.content_sha256 != expected_content_sha256
        ):
            raise ImageProviderError("Unexpected creative identity.")
        shot_ids = [shot.shot_id for shot in creative.storyboard.shots]
        if shot_id is not None:
            if shot_id not in shot_ids:
                raise ImageProviderError("Unknown shot.")
            shot_ids = [shot_id]
        refs = references or {}
        if set(refs) - set(shot_ids):
            raise ImageProviderError("Reference supplied for a shot outside the batch.")
        shots = []
        for selected in shot_ids:
            binding, path = refs[selected] if selected in refs else (None, None)
            request = build_request(
                creative,
                selected,
                profile,
                seed=seed,
                reference=binding,
                prompt_policy=prompt_policy,
            )
            shots.append(
                BatchShot(
                    request=request,
                    reference_approval_path=path,
                    attempt_id=f"attempt-{uuid4().hex}",
                    candidate_id=f"candidate-{uuid4().hex}",
                )
            )
        batch = ImageBatch(job_id=job_id, profile=profile, shots=shots)
        with runtime.batch_operation(profile):
            store.save_batch(batch, create=True)
            return _dispatch_pending(batch, runtime, store, reference_reader)


def _read_batch_reference(shot: BatchShot, reader: ReferenceReader | None) -> bytes | None:
    binding = shot.request.reference
    if binding is None:
        return None
    if reader is None or shot.reference_approval_path is None:
        raise ImageProviderError("Explicit reference approval is required.")
    data = reader.read_reference(binding, shot.reference_approval_path)
    if sha256(data).hexdigest() != binding.sha256:
        raise ImageProviderError("Reference digest mismatch.")
    return data


def _save_status(
    batch: ImageBatch,
    index: int,
    status: BatchStatus,
    store: BatchStore,
) -> None:
    shot = batch.shots[index]
    batch.shots[index] = BatchShot.model_validate({**shot.model_dump(), "status": status})
    store.save_batch(batch)


def _dispatch_pending(
    batch: ImageBatch,
    runtime: GenerationRuntime,
    store: BatchStore,
    reference_reader: ReferenceReader | None,
) -> ImageBatch:
    for index, shot in enumerate(batch.shots):
        if shot.status in ("pending", "failed"):
            reference = _read_batch_reference(shot, reference_reader)
            _save_status(batch, index, "running", store)
            try:
                _generate_locked(
                    shot.request,
                    batch.profile,
                    runtime,
                    store,
                    reference,
                    attempt_id=shot.attempt_id,
                    candidate_id=shot.candidate_id,
                )
            except GenerationNotStarted:
                _save_status(batch, index, "failed", store)
                raise
            except ImageProviderError:
                _save_status(batch, index, "uncertain", store)
                raise
            _save_status(batch, index, "complete", store)
    return batch


def resume_batch(
    creative_input: CreativeInput,
    job_id: str,
    runtime: GenerationRuntime,
    store: BatchStore,
    *,
    reference_reader: ReferenceReader | None = None,
) -> ImageBatch:
    with runtime.project_operation():
        batch = store.load_batch(job_id)
        first = batch.shots[0].request
        creative = creative_input.read(first.revision_id, first.content_sha256)
        ordered = [shot.shot_id for shot in creative.storyboard.shots]
        selected = [shot.request.shot_id for shot in batch.shots]
        if selected != ordered and not (len(selected) == 1 and selected[0] in ordered):
            raise ImageProviderError("Batch shot selection or order mismatch.")
        for index, shot in enumerate(batch.shots):
            expected = build_request(
                creative,
                shot.request.shot_id,
                batch.profile,
                seed=shot.request.seed,
                reference=shot.request.reference,
                prompt_policy=shot.request.prompt_policy_version,
            )
            if expected != shot.request:
                raise ImageProviderError("Batch request differs from verified creative input.")
            candidate = store.find_candidate(shot.candidate_id)
            if candidate is None:
                if shot.status == "complete":
                    raise ImageProviderError("Completed candidate is missing.")
                if shot.status in ("running", "uncertain"):
                    raise ImageProviderError(
                        "Batch dispatch is uncertain. Preserve the original attempt."
                    )
            else:
                if (
                    shot.status in ("pending", "failed")
                    or candidate.attempt_id != shot.attempt_id
                    or candidate.request_sha256 != expected.identity()
                    or candidate.workflow_sha256
                    != content_sha256(build_workflow(expected, batch.profile, shot.attempt_id))
                ):
                    raise ImageProviderError("Candidate conflicts with batch checkpoint.")
                if shot.status in ("running", "uncertain"):
                    _save_status(batch, index, "complete", store)
        with runtime.batch_operation(batch.profile):
            return _dispatch_pending(batch, runtime, store, reference_reader)
