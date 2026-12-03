from pathlib import Path

import pytest
from test_workflow import profile

from ai_film_studio.image_provider.application.workflow import node
from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.resources import ImageResourceSession
from ai_film_studio.image_provider.infrastructure.runtime_identity import RuntimePaths
from ai_film_studio.image_provider.infrastructure.windows_backend import (
    WindowsBackend,
    launch_args,
    validate_node,
)


def test_launch_args_are_local_and_isolated(tmp_path: Path) -> None:
    paths = RuntimePaths(
        tmp_path / "python.exe", tmp_path / "ComfyUI", tmp_path / "source", tmp_path / "models"
    )
    args = launch_args(paths, ImageSettings(port=8189), tmp_path / "attempt")
    assert args[0] == str(paths.python)
    assert args[args.index("--listen") + 1] == "127.0.0.1"
    assert args[args.index("--port") + 1] == "8189"
    assert "--offline" in args
    assert "--disable-all-custom-nodes" in args
    assert args[args.index("--input-directory") + 1] == str(tmp_path / "attempt" / "input")


def test_node_validation_rejects_unknown_fields_and_unlisted_models() -> None:
    info = {"input": {"required": {"ckpt_name": [["known.safetensors"]]}}}
    validate_node(node("CheckpointLoaderSimple", ckpt_name="known.safetensors"), info)
    for invalid in (
        node("CheckpointLoaderSimple", ckpt_name="unknown.safetensors"),
        node("CheckpointLoaderSimple", ckpt_name="known.safetensors", extra=1),
        node("CheckpointLoaderSimple"),
    ):
        with pytest.raises(ImageProviderError):
            validate_node(invalid, info)


def test_batch_rehashes_models_and_refuses_changed_file_identity(tmp_path, monkeypatch):
    backend = WindowsBackend(tmp_path, RuntimePaths(*([tmp_path] * 4)), ImageSettings())
    stats = {tmp_path: (1, 1, 1, 1)}
    hashes = []
    monkeypatch.setattr(RuntimePaths, "model_stats", lambda self, profile: stats.copy())
    monkeypatch.setattr(RuntimePaths, "verify_models", lambda self, profile: hashes.append(profile))
    pin = profile()
    with pytest.raises(ImageProviderError, match="model identity changed"):
        with backend.verify_batch(pin):
            stats[tmp_path] = (1, 2, 1, 1)
            backend._verify_identity(pin)
    assert hashes == [pin, pin]


def test_recovery_refuses_live_owner_with_unknown_executable(tmp_path, monkeypatch):
    backend = WindowsBackend(tmp_path, RuntimePaths(*([tmp_path] * 4)), ImageSettings())
    session = ImageResourceSession(
        session_id="session-test",
        attempt_id="attempt-test",
        request_sha256="a" * 64,
        owner_pid=123,
        port=8188,
        status="uncertain",
    )
    monkeypatch.setattr(backend, "listeners", lambda: [])
    monkeypatch.setattr(
        backend,
        "processes",
        lambda: [{"ProcessId": 123, "ExecutablePath": None}],
    )
    with pytest.raises(ImageProviderError, match="previous owner"):
        backend.verify_recovery_idle(session)
