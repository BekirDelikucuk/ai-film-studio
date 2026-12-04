from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from test_service import FakeSession, FakeStore, generate_candidate
from test_workflow import profile, request

from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.resources import IMAGE_ACTIVE, IMAGE_UNCERTAINTY
from ai_film_studio.image_provider.infrastructure.runtime import ManagedRuntime


class State:
    def __init__(self):
        self.records = {}
        self.events = []
        self.locked = False

    @contextmanager
    def project_lock(self):
        self.events.append("project")
        yield

    @contextmanager
    def shared_lock(self):
        self.events.append("shared")
        self.locked = True
        try:
            yield
        finally:
            self.locked = False

    def read(self, name):
        assert self.locked
        return self.records.get(name)

    def write(self, name, value):
        assert self.locked
        self.records[name] = value

    def event(self, attempt_id, value):
        self.events.append(value["status"])

    def require_ollama_idle(self):
        assert self.locked


class Backend:
    def __init__(self, state, failure=""):
        self.state = state
        self.failure = failure

    def preflight(self, profile):
        assert self.state.locked

    @contextmanager
    def open(self, attempt_id, request, profile) -> Iterator[FakeSession]:
        assert self.state.records[IMAGE_ACTIVE]["status"] == "starting"
        try:
            yield FakeSession(self.state.events, self.failure)
        finally:
            self.state.events.append("backend-cleanup")

    def cleanup_evidence(self):
        return {"cleanup_verified": self.failure != "cleanup"}


def test_managed_runtime_success():
    state = State()
    runtime = ManagedRuntime(state, Backend(state), ImageSettings())
    generate_candidate(request(), profile(), runtime, FakeStore(state.events), None)
    assert state.events == [
        "project",
        "shared",
        "starting",
        "active",
        "request_in_flight",
        "dispatch",
        "cleaning_up",
        "backend-cleanup",
        "released",
        "publish",
    ]
    assert state.records[IMAGE_ACTIVE]["cleanup_verified"] is True
    assert runtime.last_session is not None and runtime.last_session.cleanup_verified
    generate_candidate(request(), profile(), runtime, FakeStore(state.events), None)
    assert state.events.count("released") == 2


@pytest.mark.parametrize("failure", ["dispatch", "cleanup"])
def test_managed_runtime_blocks_followup(failure):
    state = State()
    runtime = ManagedRuntime(state, Backend(state, failure), ImageSettings())
    for _ in range(2):
        with pytest.raises(ImageProviderError):
            generate_candidate(request(), profile(), runtime, FakeStore(state.events), None)
    assert state.events.count("dispatch") == 1
    assert "publish" not in state.events
    assert IMAGE_UNCERTAINTY in state.records
    assert runtime.last_session is None


def test_missing_project_lock():
    state = State()
    runtime = ManagedRuntime(state, Backend(state), ImageSettings())
    with pytest.raises(ImageProviderError):
        with runtime.operation("attempt-1", request(), profile()):
            pytest.fail("Unexpected admission")
