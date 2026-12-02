"""Test whole-item speech planning and retiming recovery."""

from importlib import import_module

import pytest

from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft
from ai_film_studio.storyboard.domain.shot_plan import ShotPlan


def line(number: int, text: str, *, live: bool = False) -> dict[str, object]:
    return {
        "speech_id": f"line-{number}",
        "kind": "dialogue",
        "speaker_id": "actor",
        "source": "live_character" if live else "radio_voice",
        "text": text,
    }


def fixture(
    lines: list[dict[str, object]], assigned: list[list[dict[str, object]]] | None = None
) -> tuple[ShotPlan, ScreenplayDraft]:
    common = {"schema_version": "1.0", "episode_id": "pilot"}
    screenplay = ScreenplayDraft.model_validate(
        {
            **common,
            "language": "en",
            "outline_content_sha256": "a" * 64,
            "scenes": [
                {
                    "scene_id": "scene-1",
                    "beat_ids": ["beat"],
                    "location_id": "hut",
                    "character_ids": ["actor"],
                    "action": "A signal arrives.",
                    "emotional_state": "",
                    "speech": lines,
                }
            ],
        }
    )
    plan = ShotPlan.model_validate(
        {
            **common,
            "brief_content_sha256": "b" * 64,
            "screenplay_content_sha256": "c" * 64,
            "total_duration_frames": 120,
            "planner_version": "manual-timing-1.0",
            "shots": [
                {
                    "shot_id": f"shot-{i + 1}",
                    "scene_id": "scene-1",
                    "location_id": "hut",
                    "character_ids": ["actor"] if i else [],
                    "duration_frames": 60,
                    "speech": assigned[i] if assigned else [],
                }
                for i in range(2)
            ],
        }
    )
    return plan, screenplay


def place(plan: ShotPlan, screenplay: ScreenplayDraft):
    module = import_module("ai_film_studio.storyboard.application.speech_placement")
    return module.place_speech(plan, screenplay)


def test_fits_exact_budget_and_preserves_items() -> None:
    plan, screenplay = fixture([line(1, "One two three four five."), line(2, "Six.")])
    result = place(plan, screenplay)
    assert [len(shot.speech) for shot in result.shots] == [1, 1]
    assert (
        tuple(item for shot in result.shots for item in shot.speech) == screenplay.scenes[0].speech
    )


def test_live_visibility_does_not_break_order() -> None:
    plan, screenplay = fixture([line(1, "Over.", live=True), line(2, "Roger.")])
    assert [len(shot.speech) for shot in place(plan, screenplay).shots] == [0, 2]


def test_rejects_an_item_larger_than_any_shot() -> None:
    plan, screenplay = fixture([line(1, "One two three four five six.")])
    with pytest.raises(CreativeValidationError, match="line-1"):
        place(plan, screenplay)


def test_preserves_valid_existing_assignment() -> None:
    item = line(1, "Over.")
    plan, screenplay = fixture([item], [[], [item]])
    assert place(plan, screenplay) == plan


def test_reassigns_over_capacity_existing_assignment() -> None:
    items = [line(1, "One two three four five."), line(2, "Six.")]
    plan, screenplay = fixture(items, [items, []])
    assert [len(shot.speech) for shot in place(plan, screenplay).shots] == [1, 1]
