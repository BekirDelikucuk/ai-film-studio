"""Tests for screenplay and speech relationships."""

from importlib import import_module

import pytest
from pydantic import ValidationError

from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.story_outline import StoryOutline


def screenplay():
    return import_module("ai_film_studio.storyboard.domain.screenplay")


def speech(**changes: object) -> dict[str, object]:
    return {
        "speech_id": "line-1",
        "kind": "dialogue",
        "speaker_id": "speaker",
        "source": "radio_voice",
        "text": "We hear you.",
        **changes,
    }


def scene(**changes: object) -> dict[str, object]:
    return {
        "scene_id": "scene-1",
        "location_id": "station",
        "character_ids": [],
        "beat_ids": ["signal"],
        "action": "The radio crackles.",
        "emotional_state": "",
        "speech": [],
        **changes,
    }


def draft(*scenes: dict[str, object]):
    return screenplay().ScreenplayDraft.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": "pilot",
            "language": "en",
            "outline_content_sha256": "a" * 64,
            "scenes": list(scenes),
        }
    )


@pytest.fixture
def context() -> tuple[EpisodeBrief, StoryOutline]:
    brief = EpisodeBrief(
        schema_version="1.0",
        episode_id="pilot",
        title="Signal",
        premise="A radio crackles.",
        genre="Drama",
        tone="Tense",
        language="en",
        target_duration_frames=120,
        target_shot_count=1,
    )
    outline = StoryOutline.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": "pilot",
            "title": "Signal",
            "language": "en",
            "logline": "A voice.",
            "synopsis": "A radio crackles.",
            "characters": [
                {
                    "character_id": "speaker",
                    "name": "Morgan",
                    "appearance": "Gray eyes",
                    "wardrobe": "",
                    "personality": "",
                    "motivation": "",
                }
            ],
            "locations": [
                {
                    "location_id": "station",
                    "name": "Station",
                    "description": "A radio hut",
                    "visual_details": "",
                    "lighting": "",
                    "atmosphere": "",
                }
            ],
            "story_beats": [
                {"beat_id": "signal", "phase": "beginning", "summary": "A voice speaks."}
            ],
        }
    )
    return brief, outline


@pytest.mark.parametrize(
    "source", ["offscreen_character", "screen_voice", "radio_voice", "voiceover"]
)
def test_recorded_speaker_can_be_out_of_view(
    context: tuple[EpisodeBrief, StoryOutline], source: str
) -> None:
    result = draft(scene(speech=[speech(source=source)]))
    result.validate_references(*context)
    assert result.scenes[0].speech[0].source == source


def test_narration_and_silence(context: tuple[EpisodeBrief, StoryOutline]) -> None:
    silent = draft(scene())
    silent.validate_references(*context)
    assert silent.scenes[0].speech == ()
    assert silent.model_dump(mode="json")["scenes"][0]["speech"] == []
    narrated = draft(scene(speech=[speech(kind="narration", source="voiceover", speaker_id=None)]))
    narrated.validate_references(*context)


@pytest.mark.parametrize(
    "change",
    [
        {"speaker_id": None},
        {"kind": "narration", "speaker_id": None},
        {"kind": "narration", "source": "voiceover"},
        {"text": " "},
        {"text": "a" * 601},
    ],
)
def test_reject_invalid_speech(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        draft(scene(speech=[speech(**change)]))


@pytest.mark.parametrize(
    "scenes",
    [
        [],
        [scene(), scene()],
        [scene(speech=[speech(), speech()])],
        [scene(speech=[speech()]), scene(scene_id="scene-2", speech=[speech()])],
        [scene(beat_ids=["signal", "signal"])],
        [scene(character_ids=["speaker", "speaker"])],
    ],
)
def test_reject_invalid_structure(scenes: list[dict[str, object]]) -> None:
    with pytest.raises(ValidationError):
        draft(*scenes)


@pytest.mark.parametrize(
    "change",
    [
        {"location_id": "other"},
        {"beat_ids": ["other"]},
        {"character_ids": ["other"]},
        {"speech": [speech(speaker_id="other")]},
    ],
)
def test_reject_unknown_references(
    context: tuple[EpisodeBrief, StoryOutline], change: dict[str, object]
) -> None:
    from ai_film_studio.storyboard.domain.errors import CreativeValidationError

    with pytest.raises(CreativeValidationError):
        draft(scene(**change)).validate_references(*context)


def test_reject_more_scenes_than_shots(context: tuple[EpisodeBrief, StoryOutline]) -> None:
    from ai_film_studio.storyboard.domain.errors import CreativeValidationError

    with pytest.raises(CreativeValidationError):
        draft(scene(), scene(scene_id="scene-2")).validate_references(*context)
