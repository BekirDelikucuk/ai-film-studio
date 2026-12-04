import pytest
from pydantic import ValidationError

from ai_film_studio.timeline.models import AudioPlacement, TimelineEdit, TimelineShot


def test_timeline_derives_exact_shot_boundary() -> None:
    source = TimelineShot(shot_id="first", duration_frames=24, image_approval_id="image-a")
    later = TimelineShot(shot_id="later", duration_frames=47, image_approval_id="image-b")
    edit = TimelineEdit(
        shots=(later, source),
        audio=(AudioPlacement(approval_id="spoken", shot_id="first", start_frame=3),),
    )
    assert edit.starts() == {"later": 0, "first": 47}
    assert edit.total_frames == 71
    with pytest.raises(ValidationError, match="unique"):
        TimelineEdit(shots=(source, source))
    with pytest.raises(ValidationError, match="unknown shot"):
        TimelineEdit(shots=(later,), audio=edit.audio)
