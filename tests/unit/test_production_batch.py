import pytest
from pydantic import ValidationError

from ai_film_studio.production_workflow.models import BatchPlan, EpisodeInput, Template


def test_batch_identity_includes_template_and_episode_order() -> None:
    template = Template(name="pilot")
    episodes = tuple(
        EpisodeInput(episode_id=f"episode-{n}", revision_id="rev-" + n * 32, content_sha256=n * 64)
        for n in ("1", "2")
    )
    plan = BatchPlan(template_sha256=template.identity(), episodes=episodes)
    assert (
        plan.identity()
        != BatchPlan(template_sha256=plan.template_sha256, episodes=episodes[::-1]).identity()
    )
    with pytest.raises(ValidationError):
        BatchPlan(template_sha256=plan.template_sha256, episodes=(episodes[0], episodes[0]))
