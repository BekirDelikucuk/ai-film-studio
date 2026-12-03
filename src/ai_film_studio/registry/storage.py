"""Exclusive immutable registry publication and verified reads."""

from pathlib import Path

from pydantic import TypeAdapter

from ai_film_studio.registry.models import EpisodeSnapshot, RegistryRecord, Selection
from ai_film_studio.storyboard.application.content_identity import canonical_json, content_sha256
from ai_film_studio.storyboard.domain.validation import SafeIdentifier
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    _mkdir,
    archive_shared_payload,
)


class RegistryStore:
    def __init__(self, root: Path) -> None:
        self.project = ProjectStorage(root)

    def publish(self, record: RegistryRecord) -> str:
        record = RegistryRecord.model_validate(record)
        digest = record.identity()
        self._publish(f".registry/{record.registry_id}/{digest}.json", record)
        return digest

    def read(self, selection: Selection) -> RegistryRecord:
        selection = Selection.model_validate(selection)
        reference = f".registry/{selection.registry_id}/{selection.revision_sha256}.json"
        record = RegistryRecord.model_validate(self.project.read_json(reference))
        if (
            record.registry_id != selection.registry_id
            or record.identity() != selection.revision_sha256
        ):
            raise ValueError("Registry revision digest or identity mismatch.")
        return record

    def publish_snapshot(self, snapshot: EpisodeSnapshot) -> str:
        snapshot = EpisodeSnapshot.model_validate(snapshot)
        digest = content_sha256(snapshot)
        reference = f".registry-snapshots/{digest}.json"
        self._publish(reference, snapshot)
        return reference

    def publish_reference(self, evidence: object) -> str:
        reference = f".registry-evidence/{content_sha256(evidence)}.json"
        self._publish(reference, evidence)
        return reference

    def _publish(self, reference: str, value: object) -> None:
        payload = canonical_json(value)
        path = self.project.resolve(reference)
        if path.exists():
            if self.project.read_bytes(reference) != payload:
                raise ValueError("Existing registry artifact bytes differ.")
            return
        _mkdir(path.parent)
        archive_shared_payload(path.parent, path.name, payload)

    def revisions(self, registry_id: str) -> list[str]:
        key = TypeAdapter(SafeIdentifier).validate_python(registry_id, strict=True)
        directory = self.project.resolve(f".registry/{key}")
        return sorted(path.stem for path in directory.glob("*.json"))
