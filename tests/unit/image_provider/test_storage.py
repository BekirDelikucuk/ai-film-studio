import json
import os
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from test_workflow import profile, request

from ai_film_studio.image_provider.application.workflow import build_workflow
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore, verify_png


def png(workflow: object, size: tuple[int, int] = (1024, 576)) -> bytes:
    buf = BytesIO()
    info = PngInfo()
    info.add_text("prompt", json.dumps(workflow))
    Image.new("RGB", size).save(buf, format="PNG", pnginfo=info)
    return buf.getvalue()


def test_png_validation() -> None:
    w = build_workflow(request(), profile(), "attempt-1")
    data = png(w)
    assert verify_png(data, w, None) == sha256(data).hexdigest()
    for bad in (b"not png", png(w, (512, 512)), png({})):
        with pytest.raises(ImageProviderError):
            verify_png(bad, w, None)


@pytest.mark.parametrize("name", ["../escape", "a/b", "con", "a\\b"])
def test_unsafe_candidate(tmp_path: Path, name: str) -> None:
    with pytest.raises(ImageProviderError):
        CandidateStore(tmp_path).read(name)


def test_symlink(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.mkdir()
    try:
        (tmp_path / ".images").symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    with pytest.raises(ImageProviderError):
        CandidateStore(tmp_path).read("candidate-1")


def test_hardlink(tmp_path: Path) -> None:
    folder = tmp_path / ".images/candidates/candidate-1"
    folder.mkdir(parents=True)
    other = tmp_path / "other.json"
    other.write_text("{}")
    os.link(other, folder / "candidate.json")
    with pytest.raises(ImageProviderError):
        CandidateStore(tmp_path).read("candidate-1")


@pytest.mark.skipif(os.name != "nt", reason="Windows exclusive directory rename")
def test_publish_read_and_corruption(tmp_path: Path) -> None:
    from ai_film_studio.image_provider.domain.models import ImageCandidate
    from ai_film_studio.storyboard.application.content_identity import content_sha256

    req = request()
    workflow = build_workflow(req, profile(), "attempt-1")
    data = png(workflow)
    record = ImageCandidate(
        schema_version="1.0",
        revision_id=req.revision_id,
        content_sha256=req.content_sha256,
        shot_id=req.shot_id,
        candidate_id="candidate-1",
        attempt_id="attempt-1",
        request_sha256=req.identity(),
        workflow_sha256=content_sha256(workflow),
        image_path=".images/candidates/candidate-1/image.png",
        image_sha256=sha256(data).hexdigest(),
        size_bytes=len(data),
        width=1024,
        height=576,
        mode="RGB",
        provenance_reference=".images/candidates/candidate-1/provenance.json",
        technical_status="verified",
    )
    store = CandidateStore(tmp_path)
    with pytest.raises(ImageProviderError, match="cleanup evidence"):
        store.publish(record, req, workflow, data, {}, {})
    store.publish(record, req, workflow, data, {}, {"cleanup_verified": True})
    assert store.read("candidate-1") == record
    with pytest.raises(ImageProviderError):
        store.publish(record, req, workflow, data, {}, {"cleanup_verified": True})
    (tmp_path / record.image_path).write_bytes(b"corrupt")
    with pytest.raises(ImageProviderError):
        store.read("candidate-1")
