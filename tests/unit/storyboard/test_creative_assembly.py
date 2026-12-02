"""Tests for deterministic assembly from validated source documents."""

from importlib import import_module

import pytest

from ai_film_studio.storyboard.application.scene_mapping import map_scene_allocation
from ai_film_studio.storyboard.application.shot_planner import build_shot_plan
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft
from ai_film_studio.storyboard.domain.shot_plan import VisualEnrichment
from ai_film_studio.storyboard.domain.story_outline import StoryOutline

BRIEF_HASH, OUTLINE_HASH, SCREENPLAY_HASH, PLAN_HASH = (letter * 64 for letter in "abcd")


def assemble(case: str = "valid"):
    brief = EpisodeBrief(
        schema_version="1.0",
        episode_id="pilot",
        title="Signal",
        premise="A signal arrives.",
        genre="Drama",
        tone="Tense",
        language="en",
        target_duration_frames=120,
        target_shot_count=2,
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
                    "description": "A radio hut",
                    "visual_details": "",
                    "lighting": "",
                    "atmosphere": "",
                }
            ],
            "story_beats": [
                {"beat_id": "beat", "phase": "beginning", "summary": "A light turns on."}
            ],
        }
    )
    allocation = map_scene_allocation(
        {
            "scenes": [
                {
                    "beat_indices": [0],
                    "location_index": 0,
                    "character_indices": [],
                    "scene_purpose": "Reveal a signal.",
                }
            ]
        },
        brief,
        outline,
        brief_content_sha256=BRIEF_HASH,
        outline_content_sha256=OUTLINE_HASH,
    )
    screenplay = ScreenplayDraft.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": "pilot",
            "language": "en",
            "outline_content_sha256": OUTLINE_HASH,
            "scenes": [
                {
                    "scene_id": "scene-001",
                    "location_id": "hut",
                    "beat_ids": ["beat"],
                    "character_ids": [],
                    "action": "A light flashes.",
                    "emotional_state": "",
                    "speech": [],
                }
            ],
        }
    )
    plan = build_shot_plan(
        brief,
        screenplay,
        brief_content_sha256=BRIEF_HASH,
        screenplay_content_sha256=SCREENPLAY_HASH,
    )
    prompts = [
        "A remote radio hut illuminated by moonlight.",
        "A close view of an illuminated radio receiver.",
    ]
    if case == "duplicate":
        prompts[1] = prompts[0].upper().replace(" ", "  ")
    visuals = [
        VisualEnrichment.model_validate(
            {
                "shot_id": f"shot-{ordinal:03d}",
                "visual_prompt": prompt,
                "composition": "Wide shot",
                "camera_motion": "static",
            }
        )
        for ordinal, prompt in enumerate(prompts, 1)
    ]
    if case == "missing":
        visuals.pop()
    if case == "reordered":
        visuals.reverse()
    if case == "allocation":
        allocation = allocation.model_copy(
            update={"scenes": (allocation.scenes[0].model_copy(update={"beat_ids": ("other",)}),)}
        )
    module = import_module("ai_film_studio.storyboard.application.creative_assembly")
    return module.assemble_creative_storyboard(
        brief,
        outline,
        allocation,
        screenplay,
        plan,
        visuals,
        brief_content_sha256=BRIEF_HASH,
        outline_content_sha256=OUTLINE_HASH,
        screenplay_content_sha256=SCREENPLAY_HASH if case != "digest" else "e" * 64,
        shot_plan_content_sha256=PLAN_HASH,
    )


def test_assembly_is_deterministic_and_preserves_plan_metadata() -> None:
    storyboard = assemble()
    assert storyboard.model_dump_json() == assemble().model_dump_json()
    assert [shot.duration_frames for shot in storyboard.shots] == [60, 60]
    assert storyboard.shot_plan_content_sha256 == PLAN_HASH
    assert storyboard.locations[0].location_id == "hut"


@pytest.mark.parametrize("case", ["duplicate", "missing", "reordered", "allocation", "digest"])
def test_assembly_rejects_inconsistent_sources(case: str) -> None:
    with pytest.raises(CreativeValidationError):
        assemble(case)
