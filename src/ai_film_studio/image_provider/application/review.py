"""Explicit image approval and ordered image binding export."""

from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from ai_film_studio.image_provider.application.ports import CreativeInput
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import (
    ImageApproval,
    ImageBinding,
    ImageBindingManifest,
    ImageCandidate,
)

ProjectLock = Callable[[], AbstractContextManager[None]]


class ReviewStore(Protocol):
    def read(self, candidate_id: str) -> ImageCandidate: ...
    def read_approval(self, approval_id: str) -> ImageApproval: ...
    def publish_approval(self, approval: ImageApproval) -> None: ...
    def publish_export(self, manifest: ImageBindingManifest) -> None: ...


def _identity(candidate: ImageCandidate | ImageApproval) -> tuple[str, str, str, str, str]:
    return (
        candidate.revision_id,
        candidate.content_sha256,
        candidate.shot_id,
        candidate.candidate_id,
        candidate.image_sha256,
    )


def approve_candidate(
    store: ReviewStore,
    project_lock: ProjectLock,
    candidate_id: str,
    expected_image_sha256: str,
    *,
    confirmed: bool,
    note: str = "",
) -> ImageApproval:
    if confirmed is not True:
        raise ImageProviderError("Explicit image confirmation is required.")
    with project_lock():
        candidate = store.read(candidate_id)
        if candidate.image_sha256 != expected_image_sha256:
            raise ImageProviderError("Candidate image digest mismatch.")
        approval = ImageApproval(
            schema_version="1.0",
            revision_id=candidate.revision_id,
            content_sha256=candidate.content_sha256,
            shot_id=candidate.shot_id,
            approval_id=f"approval-{uuid4().hex}",
            candidate_id=candidate.candidate_id,
            image_sha256=candidate.image_sha256,
            approval_method="explicit_user_confirmation",
            approved_at=datetime.now(UTC),
            reviewer_note=note,
        )
        store.publish_approval(approval)
        return approval


def export_bindings(
    creative_input: CreativeInput,
    store: ReviewStore,
    project_lock: ProjectLock,
    revision_id: str,
    expected_content_sha256: str,
    selection: Mapping[str, tuple[str, str]],
) -> ImageBindingManifest:
    with project_lock():
        creative = creative_input.read(revision_id, expected_content_sha256)
        if (
            creative.approval.revision_id != revision_id
            or creative.approval.content_sha256 != expected_content_sha256
        ):
            raise ImageProviderError("Unexpected creative identity.")
        if set(selection) != {shot.shot_id for shot in creative.storyboard.shots}:
            raise ImageProviderError("Explicit selection is required for every shot.")
        bindings = []
        for shot in creative.storyboard.shots:
            candidate_id, approval_id = selection[shot.shot_id]
            candidate = store.read(candidate_id)
            approval = store.read_approval(approval_id)
            if (
                _identity(candidate) != _identity(approval)
                or candidate.revision_id != revision_id
                or candidate.content_sha256 != expected_content_sha256
                or candidate.shot_id != shot.shot_id
            ):
                raise ImageProviderError("Selected image approval does not match this shot.")
            bindings.append(
                ImageBinding(
                    shot_id=shot.shot_id,
                    duration_frames=shot.duration_frames,
                    camera_motion=shot.camera_motion.value,
                    candidate_id=candidate.candidate_id,
                    approval_id=approval.approval_id,
                    image_path=candidate.image_path,
                    image_sha256=candidate.image_sha256,
                )
            )
        manifest = ImageBindingManifest(
            schema_version="1.0",
            revision_id=revision_id,
            content_sha256=expected_content_sha256,
            creative_approval_id=creative.approval.approval_id,
            export_id=f"export-{uuid4().hex}",
            shots=tuple(bindings),
        )
        store.publish_export(manifest)
        return manifest
