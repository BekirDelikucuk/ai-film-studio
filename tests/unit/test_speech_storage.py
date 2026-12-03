import wave
from io import BytesIO
from pathlib import Path

import pytest

from ai_film_studio.speech_provider.infrastructure.clip_storage import ClipStore


def wav_bytes(samples=1000):
    stream = BytesIO()
    with wave.open(stream, "wb") as writer:
        writer.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        writer.writeframes(b"\x01\x00" * samples)
    return stream.getvalue()


def test_publish_reopen_and_detect_tampered_bytes(tmp_path: Path):
    store = ClipStore(tmp_path)
    clip = store.publish("a" * 64, wav_bytes())
    assert clip.samples == 1000
    assert store.read("a" * 64) == clip
    assert store.publish("a" * 64, wav_bytes()) == clip
    (tmp_path / clip.path).write_bytes(wav_bytes()[:-2] + b"\x00\x00")
    with pytest.raises(ValueError, match="digest"):
        store.read("a" * 64)


def test_truncated_audio_is_rejected(tmp_path: Path):
    store = ClipStore(tmp_path)
    with pytest.raises(ValueError, match="truncated"):
        store.publish("a" * 64, wav_bytes()[:-2])
    assert store.read("a" * 64) is None
