from pathlib import Path

import pytest
from test_speech_requests import source as source_fixture  # noqa: F401
from test_speech_storage import wav_bytes

from ai_film_studio.infrastructure.audio_validator import WaveAudioValidator
from ai_film_studio.speech_provider.application.jobs import create_job, run_job
from ai_film_studio.speech_provider.domain.models import VoiceAssignments
from ai_film_studio.speech_provider.infrastructure.clip_storage import ClipStore


@pytest.mark.parametrize("samples", [12000, 12001])
def test_resume_reuses_verified_first_clip(tmp_path: Path, source_fixture, samples):  # noqa: F811
    class Runtime:
        def __init__(self):
            self.calls = 0
            self.fail = True

        def identity(self):
            return "b" * 64

        def synthesize(self, text, voice_id):
            self.calls += 1
            if self.fail and self.calls == 2:
                raise ValueError("interrupted")
            return wav_bytes(samples)

    runtime = Runtime()
    store = ClipStore(tmp_path)
    frames = 24
    source_fixture.shots[1].duration_frames = frames
    job = create_job(
        "job-1",
        source_fixture,
        VoiceAssignments(narrator="am_michael", characters={"emma": "af_heart"}),
        {"am_michael", "af_heart"},
        runtime.identity(),
    )
    store.save_job(job)
    with pytest.raises(ValueError, match="interrupted"):
        run_job(job, store, runtime)
    runtime.fail = False
    manifest = run_job(store.load_job(job.job_id), store, runtime)
    assert runtime.calls == 3
    assert [shot.speech_samples for shot in manifest.shots] == [0, samples * 2]
    assert manifest.shots[0].fits
    assert manifest.shots[1].fits is (samples * 2 <= frames * 1000)
    for clip in manifest.shots[1].clips:
        WaveAudioValidator().validate(tmp_path / clip.path, duration_frames=frames)
