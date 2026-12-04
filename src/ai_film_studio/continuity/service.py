"""Apply editorial operations and verify the evidence behind continuity."""

import sqlite3
from pathlib import Path

from ai_film_studio.continuity.models import (
    AddSeason,
    ChangeSet,
    CreateSeries,
    Episode,
    Fact,
    OpenThread,
    Operation,
    RegisterEpisode,
    ResolveThread,
    Series,
    SetFact,
    Thread,
    WithdrawFact,
)
from ai_film_studio.continuity.storage import ContinuityConflict, ContinuityStore
from ai_film_studio.registry.models import SourceRevision
from ai_film_studio.registry.storage import RegistryStore
from ai_film_studio.storyboard.domain.story_outline import CharacterProfile
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_approval import RevisionApproval
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository


class ContinuityService:
    def __init__(self, root: Path) -> None:
        self.project = ProjectStorage(root)
        self.store = ContinuityStore(self.project)
        self.coordinator = ResourceCoordinator(None)
        self.revisions = RevisionRepository(self.project)
        self.approvals = RevisionApproval(self.project, self.coordinator)
        self.registry = RegistryStore(self.project.root)

    def _episode(self, request: RegisterEpisode) -> Episode:
        revision = self.revisions.read_revision(request.revision_id)
        approval = self.approvals.status(request.revision_id)
        if (
            approval is None
            or revision.metadata.content_sha256 != request.content_sha256
            or approval.content_sha256 != request.content_sha256
            or approval.episode_id != revision.storyboard.episode_id
        ):
            raise ValueError("Episode requires matching creative approval evidence.")
        return Episode(
            season=request.season,
            episode=request.episode,
            episode_id=approval.episode_id,
            title=revision.storyboard.title,
            evidence=SourceRevision(
                revision_id=request.revision_id,
                content_sha256=request.content_sha256,
                approval_id=approval.approval_id,
            ),
        )

    def _verify(self, series: Series) -> None:
        for episode in series.episodes:
            verified = self._episode(
                RegisterEpisode(
                    kind="register_episode",
                    season=episode.season,
                    episode=episode.episode,
                    revision_id=episode.evidence.revision_id,
                    content_sha256=episode.evidence.content_sha256,
                )
            )
            if episode != verified:
                raise ValueError("Stored episode evidence differs from its creative approval.")
        for selection in {fact.character for fact in series.facts}:
            if not isinstance(self.registry.read(selection).profile, CharacterProfile):
                raise ValueError("A canonical fact requires a character registry profile.")

    def _change(self, series: Series, operation: Operation) -> Series:
        update: dict[str, object]
        if isinstance(operation, CreateSeries):
            raise ValueError("The series already exists.")
        if isinstance(operation, AddSeason):
            update = {"seasons": tuple(sorted((*series.seasons, operation.season)))}
        elif isinstance(operation, RegisterEpisode):
            episode = self._episode(operation)
            update = {"episodes": tuple(sorted((*series.episodes, episode), key=Episode.sort_key))}
        elif isinstance(operation, (SetFact, WithdrawFact)):
            facts = {fact.sort_key(): fact for fact in series.facts}
            if isinstance(operation, SetFact):
                fact = Fact(
                    character=operation.character,
                    key=operation.key,
                    value=operation.value,
                    source=operation.source,
                )
                facts[fact.sort_key()] = fact
            else:
                key = operation.registry_id, operation.key
                previous = facts.get(key)
                if previous is None or previous.withdrawal is not None:
                    raise ValueError("Only an active character fact can be withdrawn.")
                facts[key] = previous.model_copy(update={"withdrawal": operation.source})
            update = {"facts": tuple(facts[key] for key in sorted(facts))}
        else:
            threads = {thread.thread_id: thread for thread in series.threads}
            if isinstance(operation, OpenThread):
                if operation.thread_id in threads:
                    raise ValueError("Plot thread already exists.")
                threads[operation.thread_id] = Thread(
                    thread_id=operation.thread_id,
                    description=operation.description,
                    opened=operation.source,
                )
            elif isinstance(operation, ResolveThread):
                thread = threads.get(operation.thread_id)
                if thread is None or thread.resolution is not None:
                    raise ValueError("Only an open plot thread can be resolved.")
                threads[operation.thread_id] = thread.model_copy(
                    update={"resolution": operation.source}
                )
            update = {"threads": tuple(threads[key] for key in sorted(threads))}
        return Series.model_validate(series.model_copy(update=update))

    def _edit(self, base: Series | None, request: ChangeSet) -> Series:
        first, *operations = request.operations
        if base is None:
            if not isinstance(first, CreateSeries):
                raise ValueError("A new series requires create_series as the first operation.")
            edited = Series(series_id=request.series_id, title=first.title)
        else:
            edited = base
            operations.insert(0, first)
        for operation in operations:
            edited = self._change(edited, operation)
        if edited == base:
            return edited
        return Series.model_validate(
            edited.model_copy(update={"parent_sha256": request.base_sha256})
        )

    def _apply(self, connection: sqlite3.Connection, request: ChangeSet) -> Series:
        head = self.store.head(connection, request.series_id)
        if head != request.base_sha256:
            if head is not None:
                current = self.store.read(connection, request.series_id, head)
                if current.parent_sha256 == request.base_sha256:
                    base = (
                        self.store.read(connection, request.series_id, request.base_sha256)
                        if request.base_sha256 is not None
                        else None
                    )
                    self._verify(current)
                    try:
                        if self._edit(base, request) == current:
                            return current
                    except ValueError:
                        pass
            raise ContinuityConflict("The series changed since this revision was opened.")
        base = self.store.read(connection, request.series_id, head) if head is not None else None
        result = self._edit(base, request)
        self._verify(result)
        if result != base:
            self.store.publish(connection, head, result)
        return result

    def apply(self, request: ChangeSet) -> Series:
        with self.coordinator.project_lock(self.project.root), self.store.connect(write=True) as db:
            assert db is not None
            return self._apply(db, request)

    def list(self) -> list[dict[str, str]]:
        with self.store.connect() as db:
            if db is None:
                return []
            rows = db.execute("SELECT series_id, digest FROM heads ORDER BY series_id")
            return [
                {
                    "series_id": series_id,
                    "title": self.store.read(db, series_id, digest).title,
                    "revision_sha256": digest,
                }
                for series_id, digest in rows
            ]

    def review(self, series_id: str, revision_sha256: str | None = None) -> dict[str, object]:
        with self.store.connect() as db:
            digest = (revision_sha256 or self.store.head(db, series_id)) if db is not None else None
            if db is None or digest is None:
                raise ValueError("Series was not found.")
            series = self.store.read(db, series_id, digest)
            self._verify(series)
            data = series.model_dump(mode="json")
            if revision_sha256 is None:
                data["facts"] = [
                    fact.model_dump(mode="json") for fact in series.facts if fact.withdrawal is None
                ]
                data["threads"] = [
                    thread.model_dump(mode="json")
                    for thread in series.threads
                    if thread.resolution is None
                ]
            return {"revision_sha256": digest, **data}
