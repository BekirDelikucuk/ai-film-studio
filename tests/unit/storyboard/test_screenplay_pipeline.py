"""Exercise partitioned screenplay groups and authoritative speech placement."""

import asyncio
from importlib import import_module

import pytest

from ai_film_studio.storyboard.application.outline_pipeline import OutlineStages
from ai_film_studio.storyboard.application.provider_ports import GenerationOptions
from ai_film_studio.storyboard.application.scene_mapping import map_scene_allocation
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.story_outline import StoryOutline


class FakeStages:
    def options_for(self, stage):
        return GenerationOptions(
            num_ctx=4096, num_predict=1024, temperature=0.2, seed=42, keep_alive_seconds=120
        )

    async def generate(self, stage, transform, **kwargs):
        return transform(
            {
                "scenes": [
                    {
                        "action": "The light turns on.",
                        "emotional_state": "",
                        "speech": [
                            {
                                "kind": "narration",
                                "speaker_index": None,
                                "source": "voiceover",
                                "text": "A signal.",
                            }
                        ],
                    }
                    for _ in kwargs["partition_ids"]
                ]
            }
        )


def outline_fixture() -> OutlineStages:
    brief = EpisodeBrief(
        schema_version="1.0",
        episode_id="pilot",
        title="Signal",
        premise="A door opens.",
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
            "synopsis": "A door opens.",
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
                {"beat_id": f"beat-{i}", "phase": "beginning", "summary": "A light turns on."}
                for i in (1, 2)
            ],
        }
    )
    from ai_film_studio.storyboard.application.content_identity import content_sha256

    allocation = map_scene_allocation(
        {
            "scenes": [
                {
                    "beat_indices": [i],
                    "location_index": 0,
                    "character_indices": [],
                    "scene_purpose": "Reveal a signal.",
                }
                for i in (0, 1)
            ],
        },
        brief,
        outline,
        brief_content_sha256=content_sha256(brief),
        outline_content_sha256=content_sha256(outline),
    )
    return OutlineStages(brief, outline, allocation)


def test_screenplay_builds_ordered_scene_and_unique_speech_ids() -> None:
    module = import_module("ai_film_studio.storyboard.application.screenplay_pipeline")
    result = asyncio.run(module.generate_screenplay_and_plan(outline_fixture(), FakeStages()))
    assert [scene.scene_id for scene in result.screenplay.scenes] == ["scene-001", "scene-002"]
    assert [shot.duration_frames for shot in result.plan.shots] == [60, 60]
    assert len({shot.speech[0].speech_id for shot in result.plan.shots}) == 2


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "must contain only scenes"),
        ({"scenes": [], "title": "Override"}, "must contain only scenes"),
        ({"scenes": {}}, "requested scene count"),
        ({"scenes": []}, "requested scene count"),
        ({"scenes": [None, None]}, "cannot change scene metadata"),
        ({"scenes": [{"scene_id": "override"}] * 2}, "cannot change scene metadata"),
    ],
)
def test_screenplay_rejects_invalid_group_shape(payload: object, message: str) -> None:
    module = import_module("ai_film_studio.storyboard.application.screenplay_pipeline")

    class InvalidStages(FakeStages):
        async def generate(self, stage, transform, **kwargs):
            return transform(payload)

    with pytest.raises(CreativeValidationError, match=message):
        asyncio.run(module.generate_screenplay_and_plan(outline_fixture(), InvalidStages()))


@pytest.mark.parametrize(
    ("speech", "message"),
    [
        ({}, "array of at most eight lines"),
        ([None] * 9, "array of at most eight lines"),
        ([None], "unexpected fields"),
        ([{"text": "A signal."}], "unexpected fields"),
        (True, "outside the character inventory"),
        (0, "outside the character inventory"),
        (None, "requires a character visible"),
    ],
)
def test_screenplay_rejects_invalid_speech(speech: object, message: str) -> None:
    module = import_module("ai_film_studio.storyboard.application.screenplay_pipeline")
    lines = speech
    if speech is None or isinstance(speech, int):
        lines = [
            {
                "kind": "dialogue",
                "speaker_index": speech,
                "source": "live_character",
                "text": "A signal.",
            }
        ]

    class InvalidStages(FakeStages):
        async def generate(self, stage, transform, **kwargs):
            scene = {"action": "The light turns on.", "emotional_state": "", "speech": lines}
            return transform({"scenes": [scene for _ in kwargs["partition_ids"]]})

    with pytest.raises(CreativeValidationError, match=message):
        asyncio.run(module.generate_screenplay_and_plan(outline_fixture(), InvalidStages()))


def test_unschedulable_speech_is_rejected_before_group_acceptance() -> None:
    module = import_module("ai_film_studio.storyboard.application.screenplay_pipeline")

    class CorrectedStages(FakeStages):
        rejected = False

        async def generate(self, stage, transform, **kwargs):
            excessive = {
                "action": "The light turns on.",
                "emotional_state": "",
                "speech": [
                    {
                        "kind": "narration",
                        "speaker_index": None,
                        "source": "voiceover",
                        "text": "One two three four five six.",
                    }
                ],
            }
            with pytest.raises(CreativeValidationError, match="5 words per shot"):
                transform({"scenes": [excessive for _ in kwargs["partition_ids"]]})
            self.rejected = True
            return await super().generate(stage, transform, **kwargs)

    stages = CorrectedStages()
    result = asyncio.run(module.generate_screenplay_and_plan(outline_fixture(), stages))
    assert stages.rejected
    assert all(shot.speech[0].text == "A signal." for shot in result.plan.shots)


@pytest.mark.parametrize(
    ("proposal", "message"),
    [
        ({"shots": []}, "must contain only results"),
        ({"results": {}}, "requested shot count"),
        ({"results": []}, "requested shot count"),
        ({"results": [None]}, "cannot change authoritative shot metadata"),
        ({"results": [{"shot_id": "shot-002"}]}, "cannot change authoritative shot metadata"),
    ],
)
def test_visual_mapping_rejects_invalid_provider_shape(proposal: object, message: str) -> None:
    visual = import_module("ai_film_studio.storyboard.application.visual_pipeline")

    with pytest.raises(CreativeValidationError, match=message):
        visual.map_visual_group(proposal, ("shot-001",), set())


def test_cached_visual_group_cannot_change_shot_identity() -> None:
    visual = import_module("ai_film_studio.storyboard.application.visual_pipeline")
    group = visual.map_visual_group(
        {
            "results": [
                {
                    "composition": "Wide shot",
                    "visual_prompt": "A remote radio hut under storm clouds and a bright moon.",
                    "camera_motion": "static",
                }
            ]
        },
        ("shot-001",),
        set(),
    )

    with pytest.raises(CreativeValidationError, match="ordered shot group"):
        visual.validate_distinct_prompts(group, ("shot-002",), set())


def test_visual_pipeline_rejects_cross_group_duplicates_before_acceptance() -> None:
    screenplay = import_module("ai_film_studio.storyboard.application.screenplay_pipeline")
    visual = import_module("ai_film_studio.storyboard.application.visual_pipeline")
    source = outline_fixture()
    planned = asyncio.run(screenplay.generate_screenplay_and_plan(source, FakeStages()))

    class VisualStages(FakeStages):
        rejected = 0

        async def generate(self, stage, transform, **kwargs):
            text = "A remote radio hut under storm clouds and a bright moon."

            def proposal(prompt):
                return {
                    "results": [
                        {
                            "composition": "Wide shot",
                            "visual_prompt": prompt,
                            "camera_motion": "static",
                        }
                    ]
                }

            if kwargs["partition_ids"] == ("shot-002",):
                try:
                    transform(proposal(text.upper().replace(" ", "  ")))
                except CreativeValidationError:
                    self.rejected += 1
                text = "The radio receiver glows against a dark interior wall."
            return transform(proposal(text))

    stages = VisualStages()
    result = asyncio.run(visual.generate_visual_storyboard(source, planned, stages))
    assert stages.rejected == 1
    assert [shot.shot_id for shot in result.shots] == ["shot-001", "shot-002"]
    assert result.total_duration_frames == 120


def test_new_visual_group_has_versioned_persistence_envelope() -> None:
    from ai_film_studio.storyboard.application.visual_pipeline import map_visual_group

    proposal = {
        "results": [
            {
                "visual_prompt": "A photorealistic still of rain crossing the observatory windows.",
                "composition": "Wide shot of the observatory.",
                "camera_motion": "static",
            }
        ]
    }
    content = map_visual_group(proposal, ("shot-001",), set()).model_dump(mode="json")
    assert content["schema_version"] == "1.0"
    assert content["results"][0]["shot_id"] == "shot-001"


@pytest.mark.parametrize("change", [{"schema_version": "2.0"}, {"extra": "no"}, {"results": []}])
def test_versioned_visual_stage_rejects_invalid_envelopes(change: dict[str, object]) -> None:
    from pydantic import ValidationError

    from ai_film_studio.storyboard.application.visual_pipeline import VersionedVisualGroup

    content = {
        "schema_version": "1.0",
        "results": [
            {
                "shot_id": "shot-001",
                "composition": "Wide shot.",
                "camera_motion": "static",
                "visual_prompt": "A photorealistic still of the observatory in the rain.",
            }
        ],
        **change,
    }
    with pytest.raises(ValidationError):
        VersionedVisualGroup.model_validate(content)
