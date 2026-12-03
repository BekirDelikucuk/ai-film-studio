import shutil
import wave
from hashlib import sha256
from pathlib import Path

import pytest

from ai_film_studio.audio_subtitles import service
from ai_film_studio.audio_subtitles.mix import mix
from ai_film_studio.audio_subtitles.models import AudioPlan, AudioTrack


def _track(role, path, start, end, gain=0):
    return AudioTrack(
        path=path,
        role=role,
        start_frame=start,
        end_frame=end,
        gain_db=gain,
        sha256="a" * 64,
        approval_id="approval-1",
        speech_id="line-1" if role == "dialogue" else None,
    )


def _sample(path, amplitude=1000):
    with wave.open(str(path), "wb") as writer:
        writer.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
        writer.writeframes(amplitude.to_bytes(2, "little", signed=True) * 4000)


@pytest.fixture
def ffmpeg():
    executable = shutil.which("ffmpeg")
    if executable is None:
        pytest.skip("FFmpeg unavailable")
    return Path(executable)


def test_mixed_roles_and_exact_sample_placement(tmp_path, ffmpeg):
    inputs = [tmp_path / f"{role}.wav" for role in ("dialogue", "music", "effect")]
    for source in inputs:
        _sample(source)
    tracks = [
        _track(role, path.name, index + 1, index + 2)
        for index, (role, path) in enumerate(
            zip(("dialogue", "music", "effect"), inputs, strict=True)
        )
    ]
    assert mix(ffmpeg, tracks, inputs, 5, tmp_path) > 0
    with wave.open(str(tmp_path / "master.wav"), "rb") as master:
        assert (master.getnframes(), master.getframerate(), master.getnchannels()) == (
            10000,
            48000,
            2,
        )
        assert master.readframes(2000) == bytes(8000)
        assert master.readframes(1) != bytes(4)


def test_float_mix_rejects_excess_peak_before_publication(tmp_path, ffmpeg):
    source = tmp_path / "loud.wav"
    _sample(source, 30000)
    tracks = [_track("music", source.name, 0, 1, 6)]
    with pytest.raises(ValueError, match="clip"):
        mix(ffmpeg, tracks, [source], 1, tmp_path)


def test_assembly_retries_failed_publication_and_detects_changed_output(
    tmp_path, ffmpeg, monkeypatch
):
    source = tmp_path / "music.wav"
    _sample(source)
    track = _track("music", source.name, 0, 1).model_copy(
        update={"sha256": sha256(source.read_bytes()).hexdigest()}
    )
    plan = AudioPlan(
        revision_id="rev-test",
        content_sha256="a" * 64,
        speech_job_id="job-test",
        duration_frames=1,
        tracks=(track,),
        captions=(),
    )
    monkeypatch.setattr(service, "_verified_inputs", lambda *_: ([source], {}))

    def interrupt(*_args):
        raise OSError("simulated publication failure")

    with monkeypatch.context() as attempt:
        attempt.setattr(service.os, "rename", interrupt)
        with pytest.raises(OSError, match="simulated"):
            service.assemble(tmp_path, plan, ffmpeg)
    output = service.assemble(tmp_path, plan, ffmpeg)
    assert service.assemble(tmp_path, plan, ffmpeg) == output
    (output / "subtitles.srt").write_text("changed", encoding="utf-8")
    with pytest.raises(ValueError, match="digest"):
        service.assemble(tmp_path, plan, ffmpeg)
