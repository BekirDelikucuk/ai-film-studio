"""Feature 003 strict boundary and identity tests."""

import pytest
from pydantic import ValidationError

from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.image_provider.domain.models import ImageRequest, ReferenceBinding


def request_data() -> dict[str, object]:
    return dict(
        schema_version="1.0",
        revision_id="rev-" + "a" * 32,
        content_sha256="a" * 64,
        shot_id="shot-001",
        creative_approval_id="approval-1",
        model_profile_sha256="b" * 64,
        prompt_policy_version="1.0",
        workflow_version="1.0",
        positive_prompt="Emma at the observatory",
        negative_prompt="",
        seed=783302,
        width=1024,
        height=576,
        steps=20,
        cfg=7.0,
        sampler="dpmpp_2m",
        scheduler="karras",
        denoise=1.0,
        reference=None,
    )


def test_request_identity() -> None:
    data = request_data()
    first = ImageRequest.model_validate(data)
    reordered = ImageRequest.model_validate(dict(reversed(list(data.items()))))
    assert first.identity() == reordered.identity()
    data["seed"] = 1
    assert first.identity() != ImageRequest.model_validate(data).identity()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("seed", True),
        ("seed", -1),
        ("width", 768),
        ("steps", 51),
        ("cfg", float("nan")),
        ("positive_prompt", " "),
        ("content_sha256", "bad"),
        ("unexpected", 1),
        ("denoise", True),
    ],
)
def test_invalid_request(key: str, value: object) -> None:
    data = request_data()
    data[key] = value
    with pytest.raises(ValidationError):
        ImageRequest.model_validate(data)


@pytest.mark.parametrize(
    "path", ["../a.png", "C:/a.png", "a\\b.png", "a/CON.png", "a//b.png", "a/b."]
)
def test_unsafe_reference(path: str) -> None:
    with pytest.raises(ValidationError):
        ReferenceBinding(
            character_id="emma",
            path=path,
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


def test_settings() -> None:
    assert ImageSettings().endpoint == "http://127.0.0.1:8188"
    assert ImageSettings(port=8189).endpoint == "http://127.0.0.1:8189"
    with pytest.raises(ValidationError):
        ImageSettings(port=0)
    with pytest.raises(ValidationError):
        ImageSettings(min_ram_mib=4096)
