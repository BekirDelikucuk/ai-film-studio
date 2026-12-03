import pytest

from ai_film_studio.audio_subtitles.models import AudioPlan, Caption, render_srt


def test_adjacent_cues_share_exact_millisecond_boundary():
    cues = (
        Caption(speech_id="one", start_frame=0, end_frame=1),
        Caption(speech_id="two", start_frame=1, end_frame=24),
    )
    assert render_srt(cues, {"one": "First.", "two": "Second."}) == (
        "1\n00:00:00,000 --> 00:00:00,041\nFirst.\n\n2\n00:00:00,041 --> 00:00:01,000\nSecond.\n"
    )


def test_overlapping_cues_are_rejected():
    with pytest.raises(ValueError, match="overlap"):
        AudioPlan.model_validate(
            {
                "revision_id": "rev-" + "a" * 32,
                "content_sha256": "b" * 64,
                "speech_job_id": "job-test",
                "duration_frames": 24,
                "tracks": (),
                "captions": (
                    {"speech_id": "one", "start_frame": 0, "end_frame": 10},
                    {"speech_id": "two", "start_frame": 9, "end_frame": 20},
                ),
            }
        )
