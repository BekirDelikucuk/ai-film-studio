"""Continuity records and typed editorial operations."""

from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from ai_film_studio.registry.models import Selection, SourceRevision
from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.validation import (
    Prose,
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
)

Number = Annotated[int, Field(gt=0, le=2**63 - 1)]
Title = Annotated[Prose, Field(min_length=1, max_length=160)]
Text = Annotated[Prose, Field(min_length=1, max_length=2000)]


class Source(StoryboardDocument):
    episode_id: SafeIdentifier | None = None
    note: Text | None = None

    @model_validator(mode="after")
    def require_one_source(self) -> Self:
        if (self.episode_id is None) == (self.note is None):
            raise ValueError("Supply one episode reference or editorial note.")
        return self


class EpisodePosition(StoryboardDocument):
    season: Number
    episode: Number

    def sort_key(self) -> tuple[int, int]:
        return self.season, self.episode


class Episode(EpisodePosition):
    episode_id: SafeIdentifier
    title: Title
    evidence: SourceRevision


class Fact(StoryboardDocument):
    character: Selection
    key: SafeIdentifier
    value: Text
    source: Source
    withdrawal: Source | None = None

    def sort_key(self) -> tuple[str, str]:
        return self.character.registry_id, self.key


class Thread(StoryboardDocument):
    thread_id: SafeIdentifier
    description: Text
    opened: Source
    resolution: Source | None = None


class Series(StoryboardDocument):
    schema_version: Literal["1.0"] = "1.0"
    series_id: SafeIdentifier
    title: Title
    parent_sha256: Sha256 | None = None
    seasons: tuple[Number, ...] = ()
    episodes: tuple[Episode, ...] = ()
    facts: tuple[Fact, ...] = ()
    threads: tuple[Thread, ...] = ()

    @model_validator(mode="after")
    def validate_relationships(self) -> Self:
        seasons = set(self.seasons)
        episodes = {item.episode_id: item.sort_key() for item in self.episodes}
        if len(seasons) != len(self.seasons):
            raise ValueError("Duplicate season.")
        if len(episodes) != len(self.episodes) or len(set(episodes.values())) != len(episodes):
            raise ValueError("Duplicate episode identity or position.")
        if any(item.season not in seasons for item in self.episodes):
            raise ValueError("Episode references an unknown season.")
        if len({item.sort_key() for item in self.facts}) != len(self.facts):
            raise ValueError("Duplicate character fact key.")
        if len({item.thread_id for item in self.threads}) != len(self.threads):
            raise ValueError("Duplicate plot thread.")
        sources = [source for item in self.facts for source in (item.source, item.withdrawal)]
        sources.extend(source for item in self.threads for source in (item.opened, item.resolution))
        if any(
            item is not None and item.episode_id is not None and item.episode_id not in episodes
            for item in sources
        ):
            raise ValueError("Source episode is outside this series.")
        for thread in self.threads:
            opened, resolved = (
                thread.opened.episode_id,
                (thread.resolution.episode_id if thread.resolution else None),
            )
            if opened and resolved and episodes[resolved] < episodes[opened]:
                raise ValueError("A thread cannot resolve before its opening episode.")
        return self

    def identity(self) -> str:
        return content_sha256(self)


class CreateSeries(StoryboardDocument):
    kind: Literal["create_series"]
    title: Title


class AddSeason(StoryboardDocument):
    kind: Literal["add_season"]
    season: Number


class RegisterEpisode(EpisodePosition):
    kind: Literal["register_episode"]
    revision_id: SafeIdentifier
    content_sha256: Sha256


class SetFact(StoryboardDocument):
    kind: Literal["set_fact"]
    character: Selection
    key: SafeIdentifier
    value: Text
    source: Source


class WithdrawFact(StoryboardDocument):
    kind: Literal["withdraw_fact"]
    registry_id: SafeIdentifier
    key: SafeIdentifier
    source: Source


class OpenThread(StoryboardDocument):
    kind: Literal["open_thread"]
    thread_id: SafeIdentifier
    description: Text
    source: Source


class ResolveThread(StoryboardDocument):
    kind: Literal["resolve_thread"]
    thread_id: SafeIdentifier
    source: Source


Operation = Annotated[
    CreateSeries
    | AddSeason
    | RegisterEpisode
    | SetFact
    | WithdrawFact
    | OpenThread
    | ResolveThread,
    Field(discriminator="kind"),
]


class ChangeSet(StoryboardDocument):
    series_id: SafeIdentifier
    base_sha256: Sha256 | None = None
    operations: tuple[Operation, ...] = Field(min_length=1, max_length=128)
