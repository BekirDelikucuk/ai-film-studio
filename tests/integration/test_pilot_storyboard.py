"""Integration test for the local pilot storyboard fixture."""

from pathlib import Path

from ai_film_studio.domain.models import Storyboard


def test_pilot_storyboard() -> None:
    fixture_path = Path(__file__).resolve().parents[1] / "fixtures" / "storyboards" / "pilot.json"

    storyboard = Storyboard.model_validate_json(fixture_path.read_text(encoding="utf-8"))

    assert storyboard.schema_version == "1.0"
    assert storyboard.storyboard_id == "pilot-001"
    assert storyboard.title == "The Last Signal"

    assert storyboard.shot_count == 6
    assert storyboard.total_frames == 1440
    assert storyboard.total_duration_seconds == 60.0

    assert all(shot.frame_count == 240 for shot in storyboard.shots)

    assert [shot.shot_id for shot in storyboard.shots] == [
        "shot-001",
        "shot-002",
        "shot-003",
        "shot-004",
        "shot-005",
        "shot-006",
    ]

    assert [shot.camera_motion.value for shot in storyboard.shots] == [
        "zoom_in",
        "static",
        "pan_left",
        "zoom_out",
        "pan_right",
        "zoom_in",
    ]
