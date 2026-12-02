"""Contracts for creative content and separate revision and approval records."""

from importlib import import_module

import pytest
from pydantic import ValidationError


def models():
    return import_module("ai_film_studio.storyboard.domain.creative_storyboard")


def content(**changes: object) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "episode_id": "pilot",
        "title": "Signal",
        "language": "en",
        "fps": 24,
        "total_duration_frames": 120,
        "outline_content_sha256": "a" * 64,
        "screenplay_content_sha256": "b" * 64,
        "shot_plan_content_sha256": "c" * 64,
        "characters": [],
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
        "scenes": [
            {
                "scene_id": "scene-1",
                "location_id": "station",
                "beat_ids": ["signal"],
                "character_ids": [],
                "action": "Light floods the hut.",
                "emotional_state": "",
                "speech": [],
            }
        ],
        "shots": [shot()],
        **changes,
    }


def shot(**changes: object) -> dict[str, object]:
    return {
        "shot_id": "shot-1",
        "scene_id": "scene-1",
        "location_id": "station",
        "character_ids": [],
        "duration_frames": 120,
        "camera_motion": "static",
        "composition": "Wide shot",
        "visual_prompt": "A remote radio hut illuminated from above.",
        "speech": [],
        **changes,
    }


def test_creative_content_requires_no_assets_or_approval() -> None:
    document = models().CreativeStoryboard.model_validate(content())
    assert document.model_dump(mode="json") == content()


@pytest.mark.parametrize(
    "change",
    [
        {"fps": 24.0},
        {"approval": True},
        {"total_duration_frames": 121},
        {"shots": [shot(scene_id="missing")]},
        {"shots": [shot(location_id="missing")]},
        {"shots": [shot(character_ids=["missing"])]},
        {"locations": []},
        {
            "shots": [
                shot(duration_frames=60),
                shot(
                    shot_id="shot-2",
                    duration_frames=60,
                    visual_prompt="A REMOTE RADIO HUT  illuminated from above.",
                ),
            ]
        },
        {
            "shots": [
                shot(
                    speech=[
                        {
                            "speech_id": "line",
                            "kind": "narration",
                            "speaker_id": None,
                            "source": "voiceover",
                            "text": "Hello.",
                        }
                    ]
                )
            ]
        },
    ],
)
def test_reject_invalid_creative_content(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        models().CreativeStoryboard.model_validate(content(**change))


@pytest.mark.parametrize(
    ("location_id", "character_ids", "speech", "message"),
    [
        ("unknown", [], [], "references an unknown location"),
        ("station", ["unknown"], [], "references an unknown character"),
        (
            "station",
            [],
            [
                {
                    "speech_id": "line",
                    "kind": "dialogue",
                    "speaker_id": "unknown",
                    "source": "screen_voice",
                    "text": "Attention.",
                }
            ],
            "references an unknown speaker",
        ),
    ],
)
def test_creative_scenes_must_reference_storyboard_inventory(
    location_id: str, character_ids: list[str], speech: list[object], message: str
) -> None:
    payload = content()
    scene = {
        "scene_id": "scene-1",
        "location_id": location_id,
        "beat_ids": ["signal"],
        "character_ids": character_ids,
        "action": "Light floods the hut.",
        "emotional_state": "",
        "speech": speech,
    }
    payload["scenes"] = [scene]
    with pytest.raises(ValidationError, match=message):
        models().CreativeStoryboard.model_validate(payload)


def revision(**changes: object) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "revision_id": "rev-" + "a" * 32,
        "episode_id": "pilot",
        "parent_revision_id": None,
        "content_sha256": "a" * 64,
        "source_manifest_sha256": "b" * 64,
        "content_reference": "creative-storyboard.json",
        "provenance_references": [],
        "origin": "generated",
        "created_at": "2026-12-02T12:00:00Z",
        **changes,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"approved": True},
        {"created_at": "2026-12-02T12:00:00"},
        {"content_reference": "creative/../other.json"},
        {"provenance_references": ["entry.json", "entry.json"]},
        {"parent_revision_id": "rev-" + "a" * 32},
    ],
)
def test_reject_invalid_revision(change: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        models().CreativeRevision.model_validate(revision(**change))


def test_approval_remains_a_separate_immutable_document() -> None:
    revision_record = models().CreativeRevision.model_validate(revision())
    approval = models().ApprovalRecord.model_validate(
        {
            "schema_version": "1.0",
            "approval_id": "approval-" + "a" * 32,
            "episode_id": "pilot",
            "revision_id": revision_record.revision_id,
            "content_sha256": revision_record.content_sha256,
            "approved_at": "2026-12-02T15:00:00+03:00",
            "approval_method": "explicit_user_confirmation",
            "reviewer_note": "  Reviewed.  ",
        }
    )
    assert approval.model_dump(mode="json")["approved_at"] == "2026-12-02T12:00:00Z"
    assert approval.reviewer_note == "Reviewed."
    assert "approved" not in revision_record.model_dump()
    with pytest.raises(ValidationError):
        approval.reviewer_note = ""
