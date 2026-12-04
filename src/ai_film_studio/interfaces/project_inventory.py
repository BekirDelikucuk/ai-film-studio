"""Read verified records from the dashboard's managed project inventories."""

from collections.abc import Callable
from hashlib import file_digest, sha256
from pathlib import Path
from typing import Literal

from ai_film_studio.audio_subtitles.models import AssetApproval
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
from ai_film_studio.registry.models import Selection
from ai_film_studio.registry.storage import RegistryStore
from ai_film_studio.storyboard.domain.story_outline import CharacterProfile
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_approval import RevisionApproval
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository

InventoryKind = Literal["storyboards", "characters", "media"]
PAGE_SIZE = 25


class ProjectSummary(StoryboardDocument):
    id: str
    name: str


class InventoryEntry(StoryboardDocument):
    id: str
    title: str
    kind: str
    reference: str
    sha256: str
    approved: bool | None = None


class InventoryPage(StoryboardDocument):
    items: tuple[InventoryEntry, ...]
    next_offset: int | None


class ProjectInventory:
    def __init__(self, project: ProjectStorage) -> None:
        self._project = project

    def summary(self) -> ProjectSummary:
        root = self._project.root
        return ProjectSummary(
            id=sha256(str(root).casefold().encode()).hexdigest(), name=root.name or root.drive
        )

    def _entries(self, directory: str, pattern: str) -> list[str]:
        root = self._project.resolve(directory)
        if pattern == "*/*.json":
            files = [
                file
                for child in root.glob("*")
                for file in self._project.resolve(
                    child.relative_to(self._project.root).as_posix()
                ).glob("*.json")
            ]
        else:
            files = list(root.glob(pattern))
        return sorted(item.relative_to(self._project.root).as_posix() for item in files)

    def _storyboard(self, reference: str) -> InventoryEntry:
        path = self._project.resolve(reference)
        record = RevisionRepository(self._project).read_revision(path.name)
        approval = RevisionApproval(self._project, ResourceCoordinator(None)).status(path.name)
        return InventoryEntry(
            id=record.metadata.revision_id,
            title=record.storyboard.title,
            kind="Storyboard",
            reference=record.metadata.content_reference,
            sha256=record.metadata.content_sha256,
            approved=approval is not None,
        )

    def _character(self, reference: str) -> InventoryEntry | None:
        path = self._project.resolve(reference)
        selection = Selection(registry_id=path.parent.name, revision_sha256=path.stem)
        record = RegistryStore(self._project.root).read(selection)
        if not isinstance(record.profile, CharacterProfile):
            return None
        return InventoryEntry(
            id=f"{selection.registry_id}-{selection.revision_sha256}",
            title=record.profile.name,
            kind="Character",
            reference=reference,
            sha256=selection.revision_sha256,
        )

    def _image(self, reference: str) -> InventoryEntry:
        path = self._project.resolve(reference)
        store = CandidateStore(self._project.root)
        approval = store.read_approval(path.stem)
        candidate = store.read(approval.candidate_id)
        if (
            candidate.revision_id,
            candidate.content_sha256,
            candidate.shot_id,
            candidate.image_sha256,
        ) != (
            approval.revision_id,
            approval.content_sha256,
            approval.shot_id,
            approval.image_sha256,
        ):
            raise ValueError("Image approval and candidate differ.")
        return InventoryEntry(
            id=approval.approval_id,
            title=f"{candidate.shot_id} image",
            kind="Image",
            reference=candidate.image_path,
            sha256=candidate.image_sha256,
            approved=True,
        )

    def _audio(self, reference: str) -> InventoryEntry:
        approval = AssetApproval.model_validate(self._project.read_json(reference))
        if Path(reference).stem != approval.approval_id:
            raise ValueError("Audio approval filename and identity differ.")
        path = self._project.resolve(approval.path)
        if not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size > 64 * 1024**2:
            raise ValueError("Audio approval must reference a bounded regular file.")
        with path.open("rb") as stream:
            digest = file_digest(stream, "sha256").hexdigest()
        if digest != approval.sha256:
            raise ValueError("Audio approval digest differs.")
        return InventoryEntry(
            id=f"audio-{approval.approval_id}",
            title=approval.speech_id or path.name,
            kind=approval.role.capitalize(),
            reference=approval.path,
            sha256=digest,
            approved=True,
        )

    def page(self, kind: InventoryKind, offset: int) -> InventoryPage:
        sources: dict[
            InventoryKind, tuple[tuple[str, str, Callable[[str], InventoryEntry | None]], ...]
        ] = {
            "storyboards": (("creative/revisions", "rev-*", self._storyboard),),
            "characters": ((".registry", "*/*.json", self._character),),
            "media": (
                (".images/approvals", "*.json", self._image),
                (".audio-approvals", "*.json", self._audio),
            ),
        }
        rows: list[InventoryEntry] = []
        skipped = 0
        for directory, pattern, read in sources[kind]:
            for reference in self._entries(directory, pattern):
                if kind != "characters" and skipped < offset:
                    skipped += 1
                    continue
                entry = read(reference)
                if entry is None:
                    continue
                if skipped < offset:
                    skipped += 1
                    continue
                if len(rows) == PAGE_SIZE:
                    return InventoryPage(items=tuple(rows), next_offset=offset + PAGE_SIZE)
                rows.append(entry)
        return InventoryPage(items=tuple(rows), next_offset=None)
