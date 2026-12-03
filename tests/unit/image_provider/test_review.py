import pytest
from test_batch import Source, start
from test_requests import creative
from test_service import FakeRuntime
from test_workflow import profile

from ai_film_studio.image_provider.application.review import approve_candidate, export_bindings
from ai_film_studio.image_provider.application.service import generate_batch
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore


def test_explicit_selection_binds_digest_and_preserves_source_timing(tmp_path):
    store = CandidateStore(tmp_path)
    runtime = FakeRuntime([])
    before = start(runtime, store)
    source = creative()
    revision = source.approval.revision_id
    digest = source.approval.content_sha256
    after = generate_batch(
        Source(),
        revision,
        digest,
        profile(),
        runtime,
        store,
        job_id="alternative",
    )
    first = store.read(before.shots[0].candidate_id)
    second = store.read(after.shots[0].candidate_id)
    with pytest.raises(ImageProviderError, match="digest"):
        approve_candidate(
            store, runtime.project_operation, first.candidate_id, "0" * 64, confirmed=True
        )
    approval = approve_candidate(
        store,
        runtime.project_operation,
        first.candidate_id,
        first.image_sha256,
        confirmed=True,
    )

    def export(selection):
        return export_bindings(
            Source(),
            store,
            runtime.project_operation,
            revision,
            digest,
            selection,
        )

    with pytest.raises(ImageProviderError, match="every shot"):
        export({})
    with pytest.raises(ImageProviderError, match="approval"):
        export({"shot-1": (second.candidate_id, approval.approval_id)})
    manifest = export({"shot-1": (first.candidate_id, approval.approval_id)})
    binding = manifest.shots[0]
    assert binding.candidate_id == first.candidate_id
    assert binding.duration_frames == source.storyboard.shots[0].duration_frames
    assert binding.camera_motion == source.storyboard.shots[0].camera_motion
    assert (tmp_path / ".images" / "exports" / f"{manifest.export_id}.json").is_file()
    assert runtime.events.count("dispatch") == 2
