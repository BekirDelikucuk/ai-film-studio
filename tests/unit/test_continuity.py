import pytest
from pydantic import ValidationError

from ai_film_studio.continuity.models import (
    ChangeSet,
    Episode,
    EpisodePosition,
    Series,
    Source,
    Thread,
)
from ai_film_studio.registry.models import SourceRevision


def test_continuity_requires_exact_source_and_positive_positions() -> None:
    with pytest.raises(ValidationError):
        Source()
    with pytest.raises(ValidationError):
        Source(episode_id="episode-1", note="An editorial decision")
    with pytest.raises(ValidationError):
        EpisodePosition(season=0, episode=1)


def test_change_set_has_strict_discriminated_operations() -> None:
    raw = '{"series_id":"series-a","operations":[{"kind":"create_series","title":"Series A"}]}'
    request = ChangeSet.model_validate_json(raw)
    assert request.operations[0].kind == "create_series"
    with pytest.raises(ValidationError):
        ChangeSet.model_validate_json(raw.replace("create_series", "unknown"))


def test_resolution_cannot_precede_the_opening_episode() -> None:
    evidence = SourceRevision(
        revision_id="rev-a", content_sha256="a" * 64, approval_id="approval-a"
    )
    episodes = (
        Episode(season=1, episode=1, episode_id="pilot", title="Pilot", evidence=evidence),
        Episode(season=2, episode=1, episode_id="return", title="Return", evidence=evidence),
    )
    thread = Thread(
        thread_id="signal",
        description="The missing signal",
        opened=Source(episode_id="return"),
        resolution=Source(episode_id="pilot"),
    )
    with pytest.raises(ValidationError, match="before its opening episode"):
        Series(
            series_id="example",
            title="Example",
            seasons=(1, 2),
            episodes=episodes,
            threads=(thread,),
        )
