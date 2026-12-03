from hashlib import sha256
from pathlib import Path

import pytest

from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.runtime_identity import (
    file_digest,
    tree_manifest,
    verify_file,
)


def test_file_digest_and_mismatch(tmp_path: Path) -> None:
    p = tmp_path / "model.safetensors"
    p.write_bytes(b"model")
    digest = sha256(b"model").hexdigest()
    assert file_digest(p) == digest
    verify_file(p, digest)
    p.write_bytes(b"changed")
    with pytest.raises(ImageProviderError):
        verify_file(p, digest)


def test_tree_manifest_tracks_extra_files(tmp_path: Path) -> None:
    (tmp_path / "node.py").write_bytes(b"node")
    assert tree_manifest(tmp_path) == {"node.py": sha256(b"node").hexdigest()}
    (tmp_path / "extra.py").write_bytes(b"extra")
    assert set(tree_manifest(tmp_path)) == {"node.py", "extra.py"}


def test_missing_file_rejected(tmp_path: Path) -> None:
    with pytest.raises(ImageProviderError):
        file_digest(tmp_path / "missing")
