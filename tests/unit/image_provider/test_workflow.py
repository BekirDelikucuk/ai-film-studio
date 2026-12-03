import pytest
from pydantic import ValidationError

from ai_film_studio.image_provider.application.workflow import build_workflow
from ai_film_studio.image_provider.domain.models import ImageRequest, ReferenceBinding
from ai_film_studio.image_provider.domain.profile import ModelFile, ModelProfile


def profile() -> ModelProfile:
    model = ModelFile(name="model.safetensors", sha256="a" * 64)
    return ModelProfile(
        schema_version="1.0",
        profile_id="research",
        runtime_commit="a" * 40,
        runtime_config_sha256="b" * 64,
        package_inventory_sha256="c" * 64,
        adapter_commit="d" * 40,
        adapter_source_sha256="e" * 64,
        checkpoint=model,
        vae=model,
        adapter=model,
        encoder=model,
    )


def request(ref: ReferenceBinding | None = None) -> ImageRequest:
    return ImageRequest(
        schema_version="1.0",
        revision_id="rev-" + "a" * 32,
        content_sha256="a" * 64,
        shot_id="shot-001",
        creative_approval_id="approval-1",
        model_profile_sha256=profile().identity(),
        prompt_policy_version="1.0",
        workflow_version="1.0",
        positive_prompt="Observatory",
        negative_prompt="cartoon",
        seed=783302,
        width=1024,
        height=576,
        steps=20,
        cfg=7.0,
        sampler="dpmpp_2m",
        scheduler="karras",
        denoise=1,
        reference=ref,
    )


def test_text_workflow() -> None:
    w = build_workflow(request(), profile(), "attempt-1")
    assert set(w) == {str(i) for i in range(1, 9)}
    assert w["6"]["inputs"]["model"] == ["1", 0]
    assert w["5"]["inputs"]["batch_size"] == 1
    assert w["8"]["inputs"]["filename_prefix"] == "attempt-1"
    assert type(w["6"]["inputs"]["denoise"]) is float


def test_conditioned_workflow() -> None:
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
    w = build_workflow(request(ref), profile(), "attempt-1")
    assert set(w) == {str(i) for i in range(1, 13)}
    assert w["6"]["inputs"]["model"] == ["12", 0]
    assert w["12"]["inputs"]["weight"] == 0.5
    assert w["9"]["inputs"]["image"] == "attempt-1-reference.png"
    assert type(w["12"]["inputs"]["start_at"]) is float
    assert type(w["12"]["inputs"]["end_at"]) is float


def test_unsafe_model_name() -> None:
    with pytest.raises(ValidationError):
        ModelFile(name="../bad.safetensors", sha256="a" * 64)


@pytest.mark.parametrize("attempt", ["../bad", "a/b", "a\\b", ""])
def test_unsafe_attempt(attempt: str) -> None:
    with pytest.raises(ValueError):
        build_workflow(request(), profile(), attempt)


def test_profile_mismatch() -> None:
    other = profile().model_copy(update={"profile_id": "other"})
    with pytest.raises(ValueError, match="identity"):
        build_workflow(request(), other, "attempt-1")
