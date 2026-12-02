"""Tests for exact deterministic and manual frame allocation."""

from importlib import import_module

import pytest

from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft


def planner():
    return import_module("ai_film_studio.storyboard.application.shot_planner")


def build(frames: int, shots: int, scenes: int):
    brief = EpisodeBrief(
        schema_version="1.0",
        episode_id="pilot",
        title="Signal",
        premise="A light turns on.",
        genre="Drama",
        tone="Tense",
        language="en",
        target_duration_frames=frames,
        target_shot_count=shots,
    )
    screenplay = ScreenplayDraft.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": "pilot",
            "language": "en",
            "outline_content_sha256": "a" * 64,
            "scenes": [
                {
                    "scene_id": f"scene-{i:03d}",
                    "beat_ids": ["beat"],
                    "location_id": "hut",
                    "character_ids": [],
                    "action": "A light turns on.",
                    "emotional_state": "",
                    "speech": [],
                }
                for i in range(1, scenes + 1)
            ],
        }
    )
    return planner().build_shot_plan(
        brief,
        screenplay,
        brief_content_sha256="b" * 64,
        screenplay_content_sha256="c" * 64,
    )


@pytest.mark.parametrize("shots", range(1, 25))
def test_allocates_supported_shot_counts(shots: int) -> None:
    frames = max(120, shots * 24) + 1
    result = build(frames, shots, shots)
    assert len(result.shots) == shots
    assert sum(shot.duration_frames for shot in result.shots) == frames
    assert min(shot.duration_frames for shot in result.shots) >= 24
    assert result.shots[-1].shot_id == f"shot-{shots:03d}"


def test_quotient_and_remainder_go_to_earliest_items() -> None:
    result = build(123, 5, 2)
    assert [shot.duration_frames for shot in result.shots] == [25, 25, 25, 24, 24]
    assert [shot.scene_id for shot in result.shots] == ["scene-001"] * 3 + ["scene-002"] * 2


def test_pilot_and_determinism() -> None:
    result = build(1440, 6, 1)
    assert [shot.duration_frames for shot in result.shots] == [240] * 6
    assert result == build(1440, 6, 1)


def test_rejects_more_scenes_than_shots() -> None:
    with pytest.raises(CreativeValidationError):
        build(120, 1, 2)


def test_manual_timing_preserves_total_identities_and_scene_order() -> None:
    original = build(120, 2, 2)
    manual = planner().retime_shot_plan(original, [("shot-001", 50), ("shot-002", 70)])
    assert [(shot.shot_id, shot.scene_id) for shot in manual.shots] == [
        (shot.shot_id, shot.scene_id) for shot in original.shots
    ]
    assert [shot.duration_frames for shot in manual.shots] == [50, 70]
    assert manual.total_duration_frames == original.total_duration_frames
    assert manual.planner_version != original.planner_version


@pytest.mark.parametrize(
    "edits",
    [
        [("shot-001", 120)],
        [("shot-002", 50), ("shot-001", 70)],
        [("shot-001", 23), ("shot-002", 97)],
        [("shot-001", 50.0), ("shot-002", 70)],
        [("shot-001", 50), ("shot-002", 71)],
    ],
)
def test_rejects_invalid_manual_timing(edits: list[tuple[str, object]]) -> None:
    with pytest.raises(CreativeValidationError):
        planner().retime_shot_plan(build(120, 2, 2), edits)
