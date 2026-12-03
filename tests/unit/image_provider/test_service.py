from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from hashlib import sha256

import pytest
from test_requests import creative
from test_storage import png
from test_workflow import profile, request

from ai_film_studio.image_provider.application.service import _generate_locked, generate_shot
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.comfyui import ProviderResult


class FakeSession:
    def __init__(self, events: list[str], failure: str = "") -> None:
        self.events = events
        self.failure = failure

    def generate(self, workflow, reference):
        self.events.append("dispatch")
        if self.failure == "dispatch":
            raise ImageProviderError("uncertain dispatch")
        data = png(workflow)
        return ProviderResult(data, {"status": "success"}, sha256(data).hexdigest())


class FakeRuntime:
    def __init__(self, events: list[str], failure: str = "") -> None:
        self.events = events
        self.failure = failure

    @contextmanager
    def operation(self, attempt_id, request, profile) -> Iterator[FakeSession]:
        self.events.append("lock")
        try:
            yield FakeSession(self.events, self.failure)
        finally:
            self.events.append("cleanup")
            if self.failure == "cleanup":
                raise ImageProviderError("cleanup uncertain")

    def provenance(self) -> dict[str, object]:
        return {"cleanup_verified": True}

    def batch_operation(self, profile):
        return nullcontext()

    @contextmanager
    def project_operation(self):
        self.events.append("project-lock")
        yield


class FakeStore:
    def __init__(self, events: list[str]) -> None:
        self.events = events
        self.record = None

    def publish(self, record, request, workflow, image, history, provenance) -> None:
        assert provenance["cleanup_verified"] is True
        self.events.append("publish")
        self.record = record


def generate_candidate(req, model, runtime, store, reference):
    if req.reference is None and reference is not None:
        raise ImageProviderError("Unexpected reference bytes.")
    with runtime.project_operation():
        return _generate_locked(req, model, runtime, store, reference)


def test_publication_after_cleanup():
    events: list[str] = []
    store = FakeStore(events)
    record = generate_candidate(request(), profile(), FakeRuntime(events), store, None)
    assert record == store.record
    assert record.technical_status == "verified"
    assert events == ["project-lock", "lock", "dispatch", "cleanup", "publish"]


@pytest.mark.parametrize("failure", ["dispatch", "cleanup"])
def test_failed_operation_never_publishes(failure):
    events: list[str] = []
    store = FakeStore(events)
    with pytest.raises(ImageProviderError):
        generate_candidate(request(), profile(), FakeRuntime(events, failure), store, None)
    assert events.count("dispatch") == 1
    assert "publish" not in events
    assert "cleanup" in events


def test_unexpected_reference_rejected():
    events: list[str] = []
    with pytest.raises(ImageProviderError):
        generate_candidate(request(), profile(), FakeRuntime(events), FakeStore(events), b"bad")
    assert not events


class CreativeReader:
    def __init__(self, events, denied=False):
        self.events = events
        self.denied = denied

    def read(self, revision_id, expected_content_sha256):
        assert self.events == ["project-lock"]
        if self.denied:
            raise ImageProviderError("approval required")
        return creative()


def test_public_use_case_verifies_creative_under_lock():
    source = creative()
    events = []
    candidate = generate_shot(
        CreativeReader(events),
        source.approval.revision_id,
        source.approval.content_sha256,
        "shot-1",
        profile(),
        FakeRuntime(events),
        FakeStore(events),
        seed=42,
    )
    assert candidate.content_sha256 == source.approval.content_sha256
    assert events[-1] == "publish"


def test_public_use_case_refuses_unapproved():
    source = creative()
    events = []
    with pytest.raises(ImageProviderError):
        generate_shot(
            CreativeReader(events, True),
            source.approval.revision_id,
            source.approval.content_sha256,
            "shot-1",
            profile(),
            FakeRuntime(events),
            FakeStore(events),
            seed=42,
        )
    assert events == ["project-lock"]
