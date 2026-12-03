"""Use a fake subprocess at the owned Kokoro boundary."""

import subprocess
from hashlib import sha256

import pytest

from ai_film_studio.speech_provider.infrastructure.kokoro_runtime import KokoroRuntime


@pytest.fixture
def runtime(tmp_path):
    assets = tmp_path / "assets"
    assets.mkdir()
    files = {"config.json": b"config", "kokoro-v1_0.pth": b"model", "voice.pt": b"voice"}
    for name, payload in files.items():
        (assets / name).write_bytes(payload)
    return KokoroRuntime(
        tmp_path / "python.exe",
        assets,
        {name: sha256(p).hexdigest() for name, p in files.items()},
        {"af_heart": "voice.pt"},
        {},
        timeout_seconds=2,
    )


def test_uses_isolated_bounded_child_and_local_assets(runtime, monkeypatch):
    def execute(args, **kwargs):
        assert args[1] == "-I"
        assert kwargs["timeout"] == 2
        assert kwargs["env"]["HF_HUB_OFFLINE"] == "1"
        assert "https://" not in str(kwargs["input"])
        from pathlib import Path

        (Path(kwargs["cwd"]) / "speech.wav").write_bytes(b"worker output")
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(subprocess, "run", execute)
    assert runtime.synthesize("The signal is clear.", "af_heart") == b"worker output"


def test_refuses_tampered_voice_before_starting_child(runtime, monkeypatch):
    (runtime.assets / "voice.pt").write_bytes(b"tampered")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kw: pytest.fail("worker was started"))
    with pytest.raises(ValueError, match="digest"):
        runtime.synthesize("Hi.", "af_heart")
