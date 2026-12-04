"""Resume episode preparation from pinned approvals and verified artifacts."""

from hashlib import file_digest, sha256
from pathlib import Path
from typing import TypeVar

from pydantic import TypeAdapter

from ai_film_studio.domain.errors import FilmStudioError
from ai_film_studio.domain.models import Storyboard
from ai_film_studio.episode_orchestrator.prepare import preparation_identity, prepare_episode
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import ImageBindingManifest
from ai_film_studio.production_workflow.models import (
    BatchPlan,
    BatchState,
    Binding,
    EpisodeInput,
    EpisodeState,
    Preparation,
    Template,
)
from ai_film_studio.production_workflow.storage import ProductionStore
from ai_film_studio.speech_provider.domain.models import SpeechManifest
from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.json_codec import decode_json
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_approval import RevisionApproval
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository

_SPEECH_APPROVALS = TypeAdapter(dict[str, str])
_Record = TypeVar("_Record", EpisodeState, BatchState)


def _update(record: _Record, **changes: object) -> _Record:
    return type(record).model_validate(record.model_copy(update=changes))


class PrerequisiteMissing(ValueError):
    """Expected upstream evidence has yet to be supplied."""


class ProductionService:
    def __init__(self, root: Path) -> None:
        self.project = ProjectStorage(root)
        self.store = ProductionStore(self.project)
        self.coordinator = ResourceCoordinator(None)
        self.revisions = RevisionRepository(self.project)
        self.approvals = RevisionApproval(self.project, self.coordinator)

    def publish_template(self, template: Template) -> str:
        with self.coordinator.project_lock(self.project.root):
            return self.store.publish_template(template)

    def _verify_revision(self, episode: EpisodeInput) -> None:
        revision = self.revisions.read_revision(episode.revision_id)
        if (revision.metadata.episode_id, revision.metadata.content_sha256) != (
            episode.episode_id,
            episode.content_sha256,
        ):
            raise ValueError("Creative revision does not belong to the planned episode.")

    def create(self, plan: BatchPlan) -> BatchState:
        with self.coordinator.project_lock(self.project.root):
            self.store.template(plan.template_sha256)
            for episode in plan.episodes:
                self._verify_revision(episode)
            return self.store.create(plan)

    def status(self, digest: str) -> tuple[BatchPlan, BatchState]:
        plan = self.store.plan(digest)
        self.store.template(plan.template_sha256)
        return plan, self.store.state(plan)

    def _set(self, state: BatchState, index: int, episode: EpisodeState) -> BatchState:
        episodes = (*state.episodes[:index], episode, *state.episodes[index + 1 :])
        saved = _update(state, episodes=episodes)
        self.store.save(saved)
        return saved

    def bind(
        self, digest: str, episode_id: str, image_export: str, speech_job: str, approvals_path: str
    ) -> BatchState:
        with self.coordinator.project_lock(self.project.root):
            _, state = self.status(digest)
            for index, episode in enumerate(state.episodes):
                if episode.episode_id == episode_id:
                    matched = index
                    break
            else:
                raise ValueError("Episode is outside the batch.")
            raw = self.project.read_bytes(approvals_path)
            _SPEECH_APPROVALS.validate_python(decode_json(raw), strict=True)
            binding = Binding(
                image_export_id=image_export,
                speech_job_id=speech_job,
                speech_approvals_path=approvals_path,
                speech_approvals_sha256=sha256(raw).hexdigest(),
            )
            if episode.binding is not None:
                if episode.binding != binding:
                    raise ValueError("Episode evidence is pinned. Create a new batch plan.")
                return state
            return self._set(
                state, matched, _update(episode, status="pending", reason=None, binding=binding)
            )

    def _gate(self, episode: EpisodeInput, state: EpisodeState) -> tuple[Binding, str, str]:
        self._verify_revision(episode)
        approval = self.approvals.status(episode.revision_id)
        if approval is None:
            raise PrerequisiteMissing("creative-approval")
        binding = state.binding
        if binding is None:
            raise PrerequisiteMissing("asset-binding")
        image_reference = f".images/exports/{binding.image_export_id}.json"
        speech_reference = f".speech/exports/{binding.speech_job_id}/manifest.json"
        try:
            images = ImageBindingManifest.model_validate(self.project.read_json(image_reference))
            speech_raw = self.project.read_bytes(speech_reference)
            decode_json(speech_raw)
            speech = SpeechManifest.model_validate_json(speech_raw)
            raw = self.project.read_bytes(binding.speech_approvals_path)
            approved = _SPEECH_APPROVALS.validate_python(decode_json(raw), strict=True)
            self.project.resolve(f".speech/jobs/{binding.speech_job_id}/job.json").stat()
        except FileNotFoundError as exc:
            raise PrerequisiteMissing("asset-evidence") from exc
        expected = episode.revision_id, episode.content_sha256, approval.approval_id
        if (
            (images.revision_id, images.content_sha256, images.creative_approval_id) != expected
            or (speech.revision_id, speech.content_sha256, speech.approval_id) != expected
            or images.export_id != binding.image_export_id
            or speech.job_id != binding.speech_job_id
            or sha256(raw).hexdigest() != binding.speech_approvals_sha256
        ):
            raise ValueError("Pinned asset evidence does not match the episode.")
        return binding, preparation_identity(images, speech, approved), approval.approval_id

    def _receipt(
        self, episode: EpisodeInput, binding: Binding, identity: str, approval_id: str
    ) -> Preparation:
        prefix = f".episode/preparations/{identity}"
        assembly = self.project.read_json(f"{prefix}/assembly.json")
        board = Storyboard.model_validate_json(self.project.read_bytes(f"{prefix}/storyboard.json"))
        board_digest = content_sha256(board)
        expected = {
            "schema_version": "1.0",
            "assembly_sha256": identity,
            "revision_id": episode.revision_id,
            "creative_approval_id": approval_id,
            "content_sha256": episode.content_sha256,
            "image_export_id": binding.image_export_id,
            "speech_job_id": binding.speech_job_id,
            "storyboard_sha256": board_digest,
            "approved_speech": self.project.read_json(binding.speech_approvals_path),
        }
        if assembly != expected or board.storyboard_id != episode.episode_id:
            raise ValueError("Preparation manifest does not match the planned episode.")
        assets = {}
        for shot in board.shots:
            for reference in (shot.image_path, shot.audio_path):
                if reference is None:
                    continue
                if not reference.startswith("assets/"):
                    raise ValueError("Prepared media must be inside the package assets.")
                path = self.project.resolve(f"{prefix}/{reference}")
                if not path.is_file() or path.stat().st_size > 32 * 1024**2:
                    raise ValueError("Prepared media is missing or exceeds the supported size.")
                with path.open("rb") as handle:
                    assets[reference] = file_digest(handle, "sha256").hexdigest()
        return Preparation(
            assembly_sha256=identity,
            assembly_document_sha256=content_sha256(assembly),
            storyboard_sha256=board_digest,
            asset_sha256=assets,
        )

    def resume(self, digest: str) -> BatchState:
        with self.coordinator.project_lock(self.project.root):
            plan = self.store.plan(digest)
            self.store.template(plan.template_sha256)
            state = self.store.create(plan)
            for index, episode in enumerate(plan.episodes):
                record = state.episodes[index]
                try:
                    binding, identity, approval_id = self._gate(episode, record)
                    if record.preparation is None:
                        record = _update(record, status="preparing", reason=None)
                        state = self._set(state, index, record)
                        output = prepare_episode(
                            self.project.root,
                            binding.image_export_id,
                            binding.speech_job_id,
                            binding.speech_approvals_path,
                        )
                        expected = self.project.resolve(
                            f".episode/preparations/{identity}/storyboard.json"
                        )
                        if output != expected:
                            raise ValueError("Episode preparation returned a different package.")
                    receipt = self._receipt(episode, binding, identity, approval_id)
                    if record.preparation is not None and receipt != record.preparation:
                        raise ValueError("Previously prepared package changed.")
                    result = _update(record, status="prepared", reason=None, preparation=receipt)
                except PrerequisiteMissing as exc:
                    result = _update(
                        record,
                        status="failed" if record.preparation else "waiting",
                        reason=str(exc),
                    )
                except (FilmStudioError, ImageProviderError, OSError, ValueError):
                    reason = (
                        "prepared-package-invalid" if record.preparation else "verification-failed"
                    )
                    result = _update(record, status="failed", reason=reason)
                if result != state.episodes[index]:
                    state = self._set(state, index, result)
            return state
