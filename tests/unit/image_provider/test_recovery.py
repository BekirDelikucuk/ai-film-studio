import pytest

from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.resources import (
    IMAGE_ACTIVE,
    IMAGE_UNCERTAINTY,
    recover_image_resources,
    require_image_idle,
)


class State:
    def __init__(self):
        self.records = {
            IMAGE_ACTIVE: {
                "schema_version": "1.0",
                "session_id": "session-test",
                "attempt_id": "attempt-test",
                "request_sha256": "a" * 64,
                "owner_pid": 123,
                "port": 8188,
                "status": "uncertain",
                "cleanup_verified": False,
            },
            IMAGE_UNCERTAINTY: {
                "schema_version": "1.0",
                "attempt_id": "attempt-test",
                "session_id": "session-test",
                "reason": "interrupted",
            },
        }
        self.archive = {}

    def read(self, name):
        return self.records.get(name)

    def write(self, name, value):
        self.records[name] = value

    def archive_recovery(self, name, value):
        self.archive[name] = value

    def clear(self, name):
        del self.records[name]


@pytest.mark.parametrize("confirmed", [False, True])
def test_recovery_archives_before_allowing_admission(confirmed):
    state = State()
    if not confirmed:
        with pytest.raises(ImageProviderError, match="confirmation"):
            recover_image_resources(state, lambda session: None, confirmed=confirmed)
        assert not state.archive
        with pytest.raises(ImageProviderError):
            require_image_idle(state.read)
        return
    previous = state.records.copy()
    recover_image_resources(state, lambda session: None, confirmed=confirmed)
    assert next(iter(state.archive.values()))["previous"] == previous
    require_image_idle(state.read)


def test_live_or_unknown_pid_blocks_recovery():
    state = State()
    before = state.records.copy()

    def refuse(session):
        assert session.owner_pid == 123
        raise ImageProviderError("Cannot establish process absence.")

    with pytest.raises(ImageProviderError, match="process absence"):
        recover_image_resources(state, refuse, confirmed=True)
    assert before == state.records
    assert not state.archive
