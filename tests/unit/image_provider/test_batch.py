import pytest
from test_requests import creative
from test_service import FakeRuntime
from test_workflow import profile

from ai_film_studio.image_provider.application.service import generate_batch, resume_batch
from ai_film_studio.image_provider.domain.errors import GenerationNotStarted, ImageProviderError
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore


class Source:
    def read(self, revision_id, expected_hash):
        return creative()


def start(runtime, store):
    approval = creative().approval
    return generate_batch(
        Source(),
        approval.revision_id,
        approval.content_sha256,
        profile(),
        runtime,
        store,
        job_id="job-test",
    )


def test_resume_reconciles_published_candidate_after_checkpoint_failure(tmp_path, monkeypatch):
    store = CandidateStore(tmp_path)
    events = []
    runtime = FakeRuntime(events)
    save = store.save_batch

    def fail_complete(batch, *, create=False):
        if any(shot.status == "complete" for shot in batch.shots):
            raise ImageProviderError("checkpoint write interrupted")
        save(batch, create=create)

    monkeypatch.setattr(store, "save_batch", fail_complete)
    with pytest.raises(ImageProviderError, match="interrupted"):
        start(runtime, store)
    monkeypatch.setattr(store, "save_batch", save)
    result = resume_batch(Source(), "job-test", runtime, store)
    assert all(shot.status == "complete" for shot in result.shots)
    assert events.count("dispatch") == len(result.shots)


def test_resume_refuses_uncertain_dispatch(tmp_path):
    store = CandidateStore(tmp_path)
    events = []
    with pytest.raises(ImageProviderError, match="uncertain dispatch"):
        start(FakeRuntime(events, "dispatch"), store)
    with pytest.raises(ImageProviderError, match="uncertain"):
        resume_batch(Source(), "job-test", FakeRuntime(events), store)
    assert events.count("dispatch") == 1


def test_targeted_regeneration_uses_new_operation_and_preserves_prior_candidate(tmp_path):
    store = CandidateStore(tmp_path)
    events = []
    runtime = FakeRuntime(events)
    original = start(runtime, store)
    approval = creative().approval

    def regenerate():
        return generate_batch(
            Source(),
            approval.revision_id,
            approval.content_sha256,
            profile(),
            runtime,
            store,
            job_id="regenerate-test",
            shot_id="shot-1",
        )

    regenerated = regenerate()
    first, second = original.shots[0], regenerated.shots[0]
    assert first.attempt_id != second.attempt_id
    assert first.candidate_id != second.candidate_id
    assert store.read(first.candidate_id).request_sha256 == second.request.identity()
    with pytest.raises(ImageProviderError, match="checkpoint"):
        regenerate()
    assert events.count("dispatch") == 2


def test_resume_refuses_tampered_completed_candidate(tmp_path):
    store = CandidateStore(tmp_path)
    events = []
    runtime = FakeRuntime(events)
    completed = start(runtime, store)
    candidate = store.read(completed.shots[0].candidate_id)
    (tmp_path / candidate.image_path).write_bytes(b"corrupt")
    with pytest.raises(ImageProviderError, match="Candidate identity or media mismatch"):
        resume_batch(Source(), "job-test", runtime, store)
    assert events.count("dispatch") == 1


def test_resume_can_retry_an_admission_refused_before_dispatch(tmp_path):
    class BusyRuntime(FakeRuntime):
        def operation(self, attempt_id, request, profile):
            raise GenerationNotStarted("resource admission refused")

    store = CandidateStore(tmp_path)
    events = []
    with pytest.raises(GenerationNotStarted):
        start(BusyRuntime(events), store)
    failed = store.load_batch("job-test")
    assert failed.shots[0].status == "failed"
    assert "dispatch" not in events
    completed = resume_batch(Source(), "job-test", FakeRuntime(events), store)
    assert completed.shots[0].attempt_id == failed.shots[0].attempt_id
    assert events.count("dispatch") == 1
