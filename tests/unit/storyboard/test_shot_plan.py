"""Tests for allocation, shot planning, and visual contract models."""

from importlib import import_module

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft


def models():
    return import_module("ai_film_studio.storyboard.domain.shot_plan")


def shot(**changes: object) -> dict[str, object]:
    return {
        "shot_id": "shot-001",
        "scene_id": "scene-001",
        "location_id": "station",
        "character_ids": [],
        "duration_frames": 120,
        "speech": [],
        **changes,
    }


def plan(*shots: dict[str, object], total: object = 120):
    return models().ShotPlan.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": "pilot",
            "brief_content_sha256": "a" * 64,
            "screenplay_content_sha256": "b" * 64,
            "planner_version": "1.0",
            "shots": list(shots),
            "total_duration_frames": total,
        }
    )


def test_plan_preserves_order_and_silence() -> None:
    result = plan(shot(duration_frames=61), shot(shot_id="shot-002", duration_frames=59))
    assert tuple(item.duration_frames for item in result.shots) == (61, 59)
    assert result.shots[0].speech == ()
    assert result.model_dump(mode="json")["shots"][0]["speech"] == []


@pytest.mark.parametrize(
    "change",
    [
        {"duration_frames": 23},
        {"duration_frames": 2881},
        {"duration_frames": 120.0},
        {"duration_frames": True},
        {"character_ids": ["speaker", "speaker"]},
        {"scene_id": "../scene"},
        {"location_id": ""},
    ],
)
def test_invalid_planned_shot(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        models().PlannedShot.model_validate(shot(**change))


@pytest.mark.parametrize("total", [119, 121, 2881, 120.0])
def test_plan_rejects_wrong_totals(total: object) -> None:
    with pytest.raises(ValidationError):
        plan(shot(), total=total)


def test_plan_rejects_duplicate_shot_ids() -> None:
    with pytest.raises(ValidationError, match="duplicate"):
        plan(shot(duration_frames=60), shot(duration_frames=60))


def test_plan_rejects_noncontiguous_scenes() -> None:
    with pytest.raises(ValidationError, match="contiguous"):
        plan(
            shot(duration_frames=40),
            shot(shot_id="shot-002", scene_id="scene-002", duration_frames=40),
            shot(shot_id="shot-003", duration_frames=40),
        )


def test_plan_rejects_reused_speech_identity_across_shots() -> None:
    line = {
        "speech_id": "line",
        "kind": "narration",
        "source": "voiceover",
        "speaker_id": None,
        "text": "Over.",
    }
    with pytest.raises(ValidationError, match="duplicate speech identifiers"):
        plan(
            shot(duration_frames=60, speech=[line]),
            shot(shot_id="shot-002", duration_frames=60, speech=[line]),
        )


@pytest.mark.parametrize("motion", list(CameraMotion))
def test_visual_uses_renderer_camera_motion(motion: CameraMotion) -> None:
    item = models().VisualEnrichment.model_validate(
        {
            "shot_id": "shot-001",
            "composition": "  Wide shot  ",
            "visual_prompt": "A remote station in an approaching thunderstorm.",
            "camera_motion": motion.value,
        }
    )
    assert item.camera_motion is motion
    assert item.composition == "Wide shot"


@pytest.mark.parametrize(
    "change",
    [
        {"camera_motion": "dolly_in"},
        {"camera_motion": b"static"},
        {"visual_prompt": "short"},
        {"visual_prompt": "a" * 1201},
    ],
)
def test_visual_rejects_unsupported_values(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        models().VisualEnrichment.model_validate(
            {
                "shot_id": "shot-001",
                "composition": "Wide shot",
                "visual_prompt": "A remote station in an approaching thunderstorm.",
                "camera_motion": "static",
                **change,
            }
        )


@pytest.mark.parametrize("duplicate", [False, True])
def test_validate_scene_allocation(duplicate: bool) -> None:
    scene = {
        "scene_id": "scene-001",
        "beat_ids": ["signal"],
        "location_id": "station",
        "character_ids": [],
        "scene_purpose": "Introduce the radio signal.",
    }
    payload = {
        "schema_version": "1.0",
        "episode_id": "pilot",
        "brief_content_sha256": "a" * 64,
        "outline_content_sha256": "b" * 64,
        "scenes": [scene, scene] if duplicate else [scene],
    }
    if duplicate:
        with pytest.raises(ValidationError, match="duplicate"):
            models().SceneAllocation.model_validate(payload)
    else:
        assert models().SceneAllocation.model_validate(payload).scenes[0].beat_ids == ("signal",)


@pytest.mark.parametrize("field", ["beat_ids", "character_ids"])
def test_allocation_rejects_repeated_inventory_references(field: str) -> None:
    scene = {
        "scene_id": "scene-001",
        "beat_ids": ["signal"],
        "location_id": "station",
        "character_ids": [],
        "scene_purpose": "Introduce the radio signal.",
        field: ["repeated", "repeated"],
    }
    with pytest.raises(ValidationError, match=f"{field} contains duplicate"):
        models().AllocatedScene.model_validate(scene)


@pytest.mark.parametrize(
    ("change", "brief_change", "error"),
    [
        ({}, {}, None),
        ({"scene_id": "other"}, {}, "scenes in order"),
        ({"location_id": "other"}, {}, "location must match"),
        ({"character_ids": ["other"]}, {}, "outside its scene"),
        ({}, {"episode_id": "other"}, "episode IDs must match"),
        ({}, {"target_shot_count": 2}, "Shot count must match"),
        ({}, {"target_duration_frames": 240}, "Total duration must match"),
    ],
)
def test_shot_plan_references(
    change: dict[str, object], brief_change: dict[str, object], error: str | None
) -> None:
    brief = EpisodeBrief(
        schema_version="1.0",
        episode_id="pilot",
        title="Pilot",
        premise="A light flashes.",
        genre="Drama",
        tone="Tense",
        language="en",
        target_duration_frames=120,
        target_shot_count=1,
    )
    screenplay = ScreenplayDraft.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": "pilot",
            "language": "en",
            "outline_content_sha256": "a" * 64,
            "scenes": [
                {
                    "scene_id": "scene-001",
                    "location_id": "station",
                    "beat_ids": ["beat"],
                    "character_ids": [],
                    "action": "A light flashes.",
                    "emotional_state": "",
                    "speech": [],
                }
            ],
        }
    )
    brief = EpisodeBrief.model_validate({**brief.model_dump(), **brief_change})
    result = plan(shot(**change))
    if error is None:
        result.validate_references(brief, screenplay)
    else:
        with pytest.raises(CreativeValidationError, match=error):
            result.validate_references(brief, screenplay)


def test_live_speech_requires_a_visible_speaker() -> None:
    speech = [
        {
            "speech_id": "line",
            "kind": "dialogue",
            "source": "live_character",
            "speaker_id": "operator",
            "text": "Over.",
        }
    ]
    with pytest.raises(ValidationError, match="visible speaker"):
        models().PlannedShot.model_validate(shot(speech=speech))
    assert (
        models()
        .PlannedShot.model_validate(shot(speech=speech, character_ids=["operator"]))
        .speech[0]
        .speaker_id
        == "operator"
    )
