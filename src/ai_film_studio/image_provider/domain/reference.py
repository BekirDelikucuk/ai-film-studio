"""Explicit reference approval contract and byte verification."""

from hashlib import sha256
from io import BytesIO
from typing import Literal

from PIL import Image

from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import (
    Digest,
    Identifier,
    ImageDocument,
    ReferenceBinding,
    RelativePath,
    ShortText,
)

MAX_REFERENCE_BYTES = 32 * 1024**2
MAX_REFERENCE_SIDE = 4096


class ReferenceApprovalEvidence(ImageDocument):
    schema_version: Literal["1.0"]
    character_id: Identifier
    path: RelativePath
    sha256: Digest
    approval_id: Identifier
    scope: ShortText
    approval_method: Literal["explicit_user_confirmation"]


def verify_reference_bytes(
    binding: ReferenceBinding, approval: ReferenceApprovalEvidence, data: bytes
) -> None:
    if (
        approval.character_id != binding.character_id
        or approval.path != binding.path
        or approval.sha256 != binding.sha256
        or approval.approval_id != binding.approval_id
        or approval.scope != binding.scope
    ):
        raise ImageProviderError("Reference approval does not match the binding.")
    if not 0 < len(data) <= MAX_REFERENCE_BYTES or sha256(data).hexdigest() != binding.sha256:
        raise ImageProviderError("Reference digest or byte size mismatch.")
    try:
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            if (
                image.format != "PNG"
                or image.mode != "RGB"
                or not 0 < image.width <= MAX_REFERENCE_SIDE
                or not 0 < image.height <= MAX_REFERENCE_SIDE
                or getattr(image, "n_frames", 1) != 1
            ):
                raise ImageProviderError("Reference must be a bounded single-frame RGB PNG.")
            image.verify()
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            image.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ImageProviderError("Invalid reference PNG.") from exc
