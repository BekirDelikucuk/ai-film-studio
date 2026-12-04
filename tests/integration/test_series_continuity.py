import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from test_image_provider_integration import approved_revision

from ai_film_studio.continuity.models import ChangeSet
from ai_film_studio.continuity.service import ContinuityService
from ai_film_studio.continuity.storage import ContinuityConflict
from ai_film_studio.registry.models import RegistryRecord
from ai_film_studio.registry.storage import RegistryStore
from ai_film_studio.storyboard.domain.errors import ResourceBusyError
from ai_film_studio.storyboard.domain.story_outline import CharacterProfile, LocationProfile


def changes(series_id, *operations, base=None):
    return ChangeSet.model_validate_json(
        json.dumps({"series_id": series_id, "base_sha256": base, "operations": operations})
    )


def test_series_continuity_evidence_history_and_cli(tmp_path: Path) -> None:
    service = ContinuityService(tmp_path)
    assert service.list() == []
    assert not (tmp_path / ".continuity").exists()
    approval = approved_revision(tmp_path, frames=120, shots=2)
    registry = RegistryStore(tmp_path)
    character = RegistryRecord(
        registry_id="emma",
        profile=CharacterProfile(
            character_id="emma",
            name="Emma",
            appearance="Dark hair",
            wardrobe="",
            personality="",
            motivation="",
        ),
    )
    location = RegistryRecord(
        registry_id="hut",
        profile=LocationProfile(
            location_id="hut",
            name="Hut",
            description="Radio hut",
            visual_details="",
            lighting="",
            atmosphere="",
        ),
    )
    registry.publish(character)
    registry.publish(location)
    create = {"kind": "create_series", "title": "Signal"}
    season = {"kind": "add_season", "season": 1}
    episode = {
        "kind": "register_episode",
        "season": 1,
        "episode": 1,
        "revision_id": approval.revision_id,
        "content_sha256": approval.content_sha256,
    }
    source = {"episode_id": approval.episode_id}
    fact = {
        "kind": "set_fact",
        "key": "job",
        "value": "Operator",
        "source": source,
        "character": {"registry_id": "emma", "revision_sha256": character.identity()},
    }
    thread = {
        "kind": "open_thread",
        "thread_id": "signal",
        "description": "Who sent the signal?",
        "source": source,
    }
    initial = changes("first", create, season, episode, fact, thread)
    change_file = tmp_path / "continuity-input.json"
    change_file.write_text(initial.model_dump_json(), encoding="utf-8")

    def cli(*args: str):
        output = subprocess.run(
            [
                sys.executable,
                "-m",
                "ai_film_studio",
                "continuity",
                *args,
                "--project-root",
                str(tmp_path),
            ],
            check=True,
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )
        return json.loads(output.stdout)

    first = cli("apply", change_file.name)["revision_sha256"]
    assert service.apply(initial).identity() == first
    before = cli("review", "first")
    assert before["episodes"][0]["evidence"]["approval_id"] == approval.approval_id
    assert before["facts"][0]["value"] == "Operator"
    assert before["threads"][0]["opened"] == {"episode_id": "pilot", "note": None}
    second = service.apply(changes("second", create, season, episode))
    assert second.episodes[0].sort_key() == (1, 1)
    assert [item["series_id"] for item in cli("list")] == ["first", "second"]

    foreign = {**thread, "thread_id": "foreign", "source": {"episode_id": "unregistered"}}
    with pytest.raises(ValueError, match="outside this series"):
        service.apply(changes("first", {"kind": "add_season", "season": 2}, foreign, base=first))
    with pytest.raises(ValueError, match="character registry"):
        service.apply(
            changes(
                "first",
                {
                    **fact,
                    "character": {"registry_id": "hut", "revision_sha256": location.identity()},
                },
                base=first,
            )
        )
    with pytest.raises(ValueError, match="matching creative approval"):
        service.apply(changes("third", create, season, {**episode, "content_sha256": "1" * 64}))
    assert service.review("first")["seasons"] == [1]
    assert len(service.list()) == 2

    resolve = {
        "kind": "resolve_thread",
        "thread_id": "signal",
        "source": {"note": "Editorial resolution"},
    }
    correction = {**fact, "value": "Radio operator", "source": {"note": "Corrected occupation"}}
    revision = changes("first", resolve, correction, base=first)
    updated = service.apply(revision)
    assert service.apply(revision) == updated
    with pytest.raises(ContinuityConflict):
        service.apply(changes("first", {"kind": "add_season", "season": 3}, base=first))
    latest = cli("review", "first")
    assert latest["threads"] == []
    assert latest["facts"][0]["value"] == "Radio operator"
    assert cli("review", "first", "--revision", first) == before
    historic = cli("review", "first", "--revision", updated.identity())
    assert historic["threads"][0]["resolution"]["note"] == "Editorial resolution"
    assert historic["parent_sha256"] == first
    withdrawal = {
        "kind": "withdraw_fact",
        "registry_id": "emma",
        "key": "job",
        "source": {"note": "Removed during review"},
    }
    withdrawn = service.apply(changes("first", withdrawal, base=updated.identity()))
    assert withdrawn.facts[0].withdrawal is not None
    assert service.review("first")["facts"] == []

    evidence = tmp_path / "creative" / "approvals" / f"{approval.approval_id}.json"
    evidence.unlink()
    with pytest.raises(ValueError, match="matching creative approval"):
        service.review("first")


def test_concurrent_writes_from_one_base_publish_one_revision(tmp_path: Path) -> None:
    service = ContinuityService(tmp_path)
    first = service.apply(changes("signal", {"kind": "create_series", "title": "Signal"}))
    barrier = Barrier(2)

    def write(season: int) -> str | None:
        barrier.wait(timeout=10)
        try:
            return (
                ContinuityService(tmp_path)
                .apply(
                    changes(
                        "signal", {"kind": "add_season", "season": season}, base=first.identity()
                    )
                )
                .identity()
            )
        except (ContinuityConflict, ResourceBusyError):
            return None

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(write, (1, 2)))
    assert results.count(None) == 1
    assert service.review("signal")["revision_sha256"] in results
    assert len(service.review("signal")["seasons"]) == 1


def test_failed_initial_write_leaves_no_visible_series(tmp_path: Path) -> None:
    service = ContinuityService(tmp_path)
    invalid = changes(
        "signal",
        {"kind": "create_series", "title": "Signal"},
        {"kind": "resolve_thread", "thread_id": "absent", "source": {"note": "Review"}},
    )
    with pytest.raises(ValueError, match="Only an open plot thread"):
        service.apply(invalid)
    assert service.list() == []
    valid = changes("signal", {"kind": "create_series", "title": "Signal"})
    assert service.apply(valid).series_id == "signal"


def test_unsupported_database_version_is_rejected(tmp_path: Path) -> None:
    import sqlite3
    from contextlib import closing

    folder = tmp_path / ".continuity"
    folder.mkdir()
    with closing(sqlite3.connect(folder / "series.sqlite3")) as connection:
        connection.execute("PRAGMA user_version = 99")
    with pytest.raises(ValueError, match="Unsupported"):
        ContinuityService(tmp_path).list()
