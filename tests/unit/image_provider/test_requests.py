from datetime import UTC, datetime

import pytest
from test_workflow import profile

from ai_film_studio.image_provider.application.ports import VerifiedCreative
from ai_film_studio.image_provider.application.requests import build_request
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import ReferenceBinding
from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.creative_storyboard import ApprovalRecord, CreativeStoryboard


def creative() -> VerifiedCreative:
    board = CreativeStoryboard.model_validate(
        {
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
                    "visual_details": "A telescope",
                    "lighting": "Blue",
                    "atmosphere": "Quiet",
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
            "shots": [
                {
                    "shot_id": "shot-1",
                    "scene_id": "scene-1",
                    "location_id": "station",
                    "character_ids": [],
                    "duration_frames": 120,
                    "camera_motion": "static",
                    "composition": "Wide shot",
                    "visual_prompt": "A remote radio hut illuminated from above.",
                    "speech": [],
                }
            ],
        }
    )
    approval = ApprovalRecord(
        schema_version="1.0",
        approval_id="approval-1",
        episode_id="pilot",
        revision_id="rev-" + "a" * 32,
        content_sha256=content_sha256(board),
        approved_at=datetime.now(UTC),
        approval_method="explicit_user_confirmation",
        reviewer_note="",
    )
    return VerifiedCreative(board, approval)


def test_prompt_preserves_source() -> None:
    source = creative()
    first = build_request(source, "shot-1", profile(), seed=42, reference=None)
    second = build_request(source, "shot-1", profile(), seed=42, reference=None)
    assert first.identity() == second.identity()
    assert source.storyboard.shots[0].visual_prompt in first.positive_prompt
    assert "A telescope" in first.positive_prompt
    assert first.content_sha256 == source.approval.content_sha256


def test_equipment_prompt_keeps_approved_shot_detail_only() -> None:
    source = creative()
    request = build_request(
        source, "shot-1", profile(), seed=42, reference=None, prompt_policy="equipment-1.0"
    )
    assert request.prompt_policy_version == "equipment-1.0"
    assert source.storyboard.shots[0].visual_prompt in request.positive_prompt
    assert "A telescope" not in request.positive_prompt
    assert "room overview" in request.negative_prompt
    assert request.content_sha256 == source.approval.content_sha256


def test_character_prompt_rejects_a_shot_without_a_visible_character() -> None:
    with pytest.raises(ImageProviderError, match="exactly one visible character"):
        build_request(
            creative(),
            "shot-1",
            profile(),
            seed=42,
            reference=None,
            prompt_policy="character-1.0",
        )


def test_reference_rejected_for_empty_cast() -> None:
    ref = ReferenceBinding(
        character_id="emma",
        path="refs/face.png",
        sha256="a" * 64,
        approval_id="approval-1",
        scope="face",
        weight=0.5,
        weight_type="linear",
        combine_embeds="concat",
        embeds_scaling="V only",
        start_at=0,
        end_at=1,
    )
    with pytest.raises(ImageProviderError, match="visible character"):
        build_request(creative(), "shot-1", profile(), seed=42, reference=ref)
