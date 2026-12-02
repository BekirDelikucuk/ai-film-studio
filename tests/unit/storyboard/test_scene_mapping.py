"""Boundary tests for mapping provider indices to authoritative scenes."""

from importlib import import_module

import pytest
from pydantic import ValidationError

from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.story_outline import StoryOutline


def proposal(beats: list[int], **changes: object) -> dict[str, object]:
    return {
        "beat_indices": beats,
        "location_index": 0,
        "character_indices": [],
        "scene_purpose": "Reveal the signal.",
        **changes,
    }


def map_scenes(scenes: list[dict[str, object]], shots: int, beats: int):
    brief = EpisodeBrief(
        schema_version="1.0",
        episode_id="pilot",
        title="Signal",
        premise="A signal arrives.",
        genre="Drama",
        tone="Tense",
        language="en",
        target_duration_frames=120,
        target_shot_count=shots,
    )
    outline = StoryOutline.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": "pilot",
            "title": "Signal",
            "language": "en",
            "logline": "A signal.",
            "synopsis": "A signal arrives.",
            "characters": [],
            "locations": [
                {
                    "location_id": "hut",
                    "name": "Hut",
                    "description": "An empty hut",
                    "visual_details": "",
                    "lighting": "",
                    "atmosphere": "",
                }
            ],
            "story_beats": [
                {"beat_id": f"beat-{i}", "phase": "beginning", "summary": "A signal arrives."}
                for i in range(beats)
            ],
        }
    )
    module = import_module("ai_film_studio.storyboard.application.scene_mapping")
    return module.map_scene_allocation(
        {"scenes": scenes},
        brief,
        outline,
        brief_content_sha256="a" * 64,
        outline_content_sha256="b" * 64,
    )


def test_one_shot_one_scene() -> None:
    result = map_scenes([proposal([0])], shots=1, beats=1)
    assert result.scenes[0].scene_id == "scene-001"
    assert result.scenes[0].beat_ids == ("beat-0",)
    assert result.scenes[0].location_id == "hut"


def test_adjacent_beat_repetition_is_allowed() -> None:
    result = map_scenes([proposal([0]), proposal([0, 1])], shots=3, beats=2)
    assert [scene.scene_id for scene in result.scenes] == ["scene-001", "scene-002"]
    assert [scene.beat_ids for scene in result.scenes] == [("beat-0",), ("beat-0", "beat-1")]


@pytest.mark.parametrize(
    ("scenes", "shots"),
    [
        ([proposal([0])], 2),
        ([proposal([1, 0])], 2),
        ([proposal([0, 1]), proposal([0])], 2),
        ([proposal([0, 1]), proposal([1])], 1),
        ([proposal([0, 2])], 2),
        ([proposal([0, 1], location_index=1)], 2),
        ([proposal([0, 1], character_indices=[0])], 2),
        ([proposal([0, 1], location_index=True)], 2),
        ([proposal([0, 1], location_index=0.0)], 2),
        ([proposal([0, 0, 1])], 2),
        ([proposal([0, 1], scene_id="invented")], 2),
    ],
)
def test_reject_invalid_provider_allocation(scenes: list[dict[str, object]], shots: int) -> None:
    with pytest.raises((CreativeValidationError, ValidationError)):
        map_scenes(scenes, shots=shots, beats=2)
