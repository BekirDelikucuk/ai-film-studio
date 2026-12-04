"""Read and publish managed production workflow records."""

from typing import TypeVar

from ai_film_studio.production_workflow.models import BatchPlan, BatchState, EpisodeState, Template
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.domain.json_codec import decode_json
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    _mkdir,
    archive_shared_payload,
    replace_shared_json,
)

Document = TypeVar("Document", bound=StoryboardDocument)


class ProductionStore:
    def __init__(self, project: ProjectStorage) -> None:
        self.project = project

    def _publish(self, parent: str, filename: str, document: StoryboardDocument) -> None:
        directory = self.project.resolve(parent)
        payload = canonical_json(document)
        if self.project.resolve(f"{parent}/{filename}").exists():
            if self.project.read_bytes(f"{parent}/{filename}") != payload:
                raise ValueError("Stored immutable production document changed.")
            return
        _mkdir(directory)
        archive_shared_payload(directory, filename, payload)

    def _read(self, reference: str, model: type[Document]) -> Document:
        raw = self.project.read_bytes(reference)
        record = model.model_validate_json(raw)
        if canonical_json(record) != raw:
            raise ValueError("Stored production record is outside its canonical format.")
        return record

    def publish_template(self, template: Template) -> str:
        digest = template.identity()
        self._publish(".production/templates", f"{digest}.json", template)
        return digest

    def template(self, digest: str) -> Template:
        template = self._read(f".production/templates/{digest}.json", Template)
        if template.identity() != digest:
            raise ValueError("Production template digest mismatch.")
        return template

    def create(self, plan: BatchPlan) -> BatchState:
        digest = plan.identity()
        self._publish(f".production/batches/{digest}", "plan.json", plan)
        try:
            return self.state(plan)
        except FileNotFoundError:
            state = BatchState(
                batch_sha256=digest,
                episodes=tuple(
                    EpisodeState(episode_id=episode.episode_id, binding=episode.binding)
                    for episode in plan.episodes
                ),
            )
            self.save(state)
            return state

    def plan(self, digest: str) -> BatchPlan:
        plan = self._read(f".production/batches/{digest}/plan.json", BatchPlan)
        if plan.identity() != digest:
            raise ValueError("Production batch digest mismatch.")
        return plan

    def state(self, plan: BatchPlan) -> BatchState:
        digest = plan.identity()
        # Checkpoints use the shared storage serializer rather than canonical key sorting.
        reference = f".production/batches/{digest}/checkpoint.json"
        raw = self.project.read_bytes(reference)
        decode_json(raw)
        state = BatchState.model_validate_json(raw)
        if state.batch_sha256 != digest or (
            [record.episode_id for record in state.episodes]
            != [record.episode_id for record in plan.episodes]
        ):
            raise ValueError("Batch checkpoint does not match its plan.")
        if any(
            entry.binding is not None and entry.binding != record.binding
            for entry, record in zip(plan.episodes, state.episodes, strict=True)
        ):
            raise ValueError("Batch checkpoint changed an initial binding.")
        return state

    def save(self, state: BatchState) -> None:
        folder = self.project.resolve(f".production/batches/{state.batch_sha256}")
        replace_shared_json(folder, "checkpoint.json", state.model_dump(mode="json"))
