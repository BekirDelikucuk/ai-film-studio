import pytest

from ai_film_studio.interfaces.cli_runtime import run_cli
from ai_film_studio.long_episode.models import EpisodePlan, Segment, SegmentSlot


def test_segment_order_comes_from_approved_scaffold():
    plan = EpisodePlan(
        episode_id="long-pilot",
        title="Long Pilot",
        target_frames=4800,
        slots=(
            SegmentSlot(segment_id="part-one", frames=2400),
            SegmentSlot(segment_id="part-two", frames=2400),
        ),
    )
    second = Segment(
        segment_id="part-two",
        revision_id="rev-example",
        content_sha256="a" * 64,
        approval_id="approval-1",
        frames=2400,
        path="segments/two.mp4",
        sha256="b" * 64,
    )
    with pytest.raises(ValueError, match="all planned segments"):
        plan.ordered((second,))
    first = second.model_copy(update={"segment_id": "part-one", "revision_id": "rev-first"})
    assert plan.ordered((second, first)) == (first, second)


def test_plan_rejects_invalid_total_and_duplicate_ids():
    slot = SegmentSlot(segment_id="part", frames=2400)
    with pytest.raises(ValueError, match="unique"):
        EpisodePlan(episode_id="test", title="Test", target_frames=4800, slots=(slot, slot))
    with pytest.raises(ValueError, match="target"):
        EpisodePlan(
            episode_id="test",
            title="Test",
            target_frames=14400,
            slots=(slot, slot.model_copy(update={"segment_id": "part-two"})),
        )


def test_long_episode_cli_rejects_missing_plan(tmp_path):
    assert run_cli(["long-episode", "--help"]) == 0
    assert (
        run_cli(["long-episode", "assemble", "missing.json", "--project-root", str(tmp_path)]) == 1
    )
