"""Check ordered requests against the existing creative speech contract."""

from types import SimpleNamespace

import pytest

from ai_film_studio.speech_provider.application.requests import build_requests
from ai_film_studio.speech_provider.domain.models import SpeechInputError, VoiceAssignments
from ai_film_studio.storyboard.domain.screenplay import SpeechItem


@pytest.fixture
def source():
    narration = SpeechItem.model_validate(
        {
            "speech_id": "narration-1",
            "kind": "narration",
            "speaker_id": None,
            "source": "voiceover",
            "text": "A signal arrived.",
        }
    )
    dialogue = SpeechItem.model_validate(
        {
            "speech_id": "dialogue-1",
            "kind": "dialogue",
            "speaker_id": "emma",
            "source": "radio_voice",
            "text": "Can you hear me?",
        }
    )
    return SimpleNamespace(
        revision_id="rev-" + "0" * 32,
        content_sha256="a" * 64,
        approval_id="approval-1",
        shots=(
            SimpleNamespace(shot_id="silent", duration_frames=24, speech=()),
            SimpleNamespace(shot_id="spoken", duration_frames=120, speech=(narration, dialogue)),
        ),
    )


def test_preserves_order_and_uses_explicit_voice_assignments(source):
    requests = build_requests(
        source,
        VoiceAssignments(narrator="am_michael", characters={"emma": "af_heart"}),
        {"am_michael", "af_heart"},
        "b" * 64,
    )
    assert [(r.speech_id, r.voice_id) for r in requests] == [
        ("narration-1", "am_michael"),
        ("dialogue-1", "af_heart"),
    ]
    assert requests[1].text == "Can you hear me?"
    assert requests[1].source == "radio_voice"
    assert requests[1].shot_duration_frames == 120
    assert requests[0].identity() != requests[1].identity()


@pytest.mark.parametrize(
    "assignments",
    [
        VoiceAssignments(narrator="am_michael", characters={}),
        VoiceAssignments(narrator="am_michael", characters={"emma": "unknown"}),
    ],
)
def test_missing_or_unverified_voice_is_rejected(source, assignments):
    with pytest.raises(SpeechInputError, match="voice"):
        build_requests(source, assignments, {"am_michael"}, "b" * 64)
