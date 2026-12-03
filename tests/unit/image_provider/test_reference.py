from hashlib import sha256
from io import BytesIO

import pytest
from PIL import Image

from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import ReferenceBinding
from ai_film_studio.image_provider.domain.reference import (
    ReferenceApprovalEvidence,
    verify_reference_bytes,
)


def inputs() -> tuple[ReferenceBinding, ReferenceApprovalEvidence, bytes]:
    buffer = BytesIO()
    Image.new("RGB", (32, 32), "blue").save(buffer, format="PNG")
    data = buffer.getvalue()
    binding = ReferenceBinding(
        character_id="emma",
        path="refs/face.png",
        sha256=sha256(data).hexdigest(),
        approval_id="approval-1",
        scope="face",
        weight=0.5,
        weight_type="linear",
        combine_embeds="concat",
        embeds_scaling="V only",
        start_at=0,
        end_at=1,
    )
    approval = ReferenceApprovalEvidence(
        schema_version="1.0",
        character_id=binding.character_id,
        path=binding.path,
        sha256=binding.sha256,
        approval_id=binding.approval_id,
        scope=binding.scope,
        approval_method="explicit_user_confirmation",
    )
    return binding, approval, data


def test_reference_bytes_and_approval() -> None:
    binding, approval, data = inputs()
    verify_reference_bytes(binding, approval, data)


@pytest.mark.parametrize("field", ["character_id", "path", "sha256", "approval_id", "scope"])
def test_wrong_reference_approval(field: str) -> None:
    binding, approval, data = inputs()
    replacement = {"path": "refs/other.png", "sha256": "b" * 64}.get(field, "other")
    with pytest.raises(ImageProviderError, match="approval"):
        verify_reference_bytes(binding, approval.model_copy(update={field: replacement}), data)


def test_reference_tampering() -> None:
    binding, approval, data = inputs()
    with pytest.raises(ImageProviderError, match="digest"):
        verify_reference_bytes(binding, approval, data + b"changed")


def test_reference_invalid_image() -> None:
    binding, approval, _ = inputs()
    data = b"not a PNG"
    digest = sha256(data).hexdigest()
    with pytest.raises(ImageProviderError, match="PNG"):
        verify_reference_bytes(
            binding.model_copy(update={"sha256": digest}),
            approval.model_copy(update={"sha256": digest}),
            data,
        )
