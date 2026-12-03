import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from ai_film_studio.image_provider.domain.errors import ImageProviderError

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows storage adapter")


def reader_for(tmp_path: Path):
    from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput

    return LocalCreativeInput(tmp_path)


def test_unapproved_revision(tmp_path: Path) -> None:
    reader = reader_for(tmp_path)
    published = Mock()
    published.metadata.content_sha256 = "a" * 64
    reader.revisions = Mock()
    reader.revisions.read_revision.return_value = published
    reader.approvals = Mock()
    reader.approvals.status.return_value = None
    with pytest.raises(ImageProviderError, match="approval"):
        reader.read("rev-" + "a" * 32, "a" * 64)


def test_wrong_hash(tmp_path: Path) -> None:
    reader = reader_for(tmp_path)
    published = Mock()
    published.metadata.content_sha256 = "b" * 64
    reader.revisions = Mock()
    reader.revisions.read_revision.return_value = published
    with pytest.raises(ImageProviderError, match="hash"):
        reader.read("rev-" + "a" * 32, "a" * 64)
