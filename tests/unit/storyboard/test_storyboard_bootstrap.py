"""Production composition creates providers only for provider-backed operations."""

from importlib import import_module
from pathlib import Path
from unittest.mock import Mock


def test_reads_and_review_do_not_create_a_provider(tmp_path: Path) -> None:
    module = import_module("ai_film_studio.storyboard.bootstrap")
    creator = Mock(side_effect=AssertionError("Provider constructed during review"))
    factory = module.StoryboardFactory(local_appdata=None, provider_factory=creator)
    assert factory.storage(tmp_path).root == tmp_path
    assert factory.revisions(tmp_path) is not None
    assert factory.editor(tmp_path) is not None
    assert factory.approval(tmp_path) is not None
    creator.assert_not_called()


def test_generation_constructs_a_provider_on_demand(tmp_path: Path) -> None:
    module = import_module("ai_film_studio.storyboard.bootstrap")
    state = tmp_path / "appdata"
    project = tmp_path / "project"
    state.mkdir()
    project.mkdir()
    creator = Mock()
    factory = module.StoryboardFactory(local_appdata=str(state), provider_factory=creator)
    creator.assert_not_called()
    assert factory.generation(project) is not None
    creator.assert_called_once()
