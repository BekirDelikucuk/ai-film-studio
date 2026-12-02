"""End-to-end fake generation of an authoritative outline and scene allocation."""

import asyncio
import json
from importlib import import_module
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from ai_film_studio.storyboard.application.execution_budget import ExecutionBudget
from ai_film_studio.storyboard.application.provider_ports import GenerationResponse, ModelIdentity
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.enums import JobStatus, StageKind
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief

BRIEF = {
    "schema_version": "1.0",
    "episode_id": "pilot",
    "title": "Signal",
    "premise": "A door opens.",
    "genre": "Drama",
    "tone": "Tense",
    "language": "en",
    "target_duration_frames": 120,
    "target_shot_count": 1,
}


class FakeStages:
    def __init__(self):
        self.kinds = []

    async def generate(self, stage, transform, **kwargs):
        self.kinds.append(stage)
        if stage == StageKind.STORY_OUTLINE:
            return transform(
                {
                    "title": "Signal",
                    "logline": "A door opens.",
                    "synopsis": "The room lights up.",
                    "characters": [],
                    "locations": [
                        {
                            "name": "Hut",
                            "description": "A radio hut",
                            "visual_details": "",
                            "lighting": "",
                            "atmosphere": "",
                        }
                    ],
                    "story_beats": [{"phase": "beginning", "summary": "A door opens."}],
                }
            )
        assert all(
            location.keys() == {"name", "description"}
            for location in kwargs.get("source", {}).get("locations", ())
        )
        return transform(
            {
                "scenes": [
                    {
                        "beat_indices": [0],
                        "location_index": 0,
                        "character_indices": [],
                        "scene_purpose": "Reveal the radio hut.",
                    }
                ],
            }
        )


def test_outline_pipeline_constructs_authoritative_inventories_and_scene_mapping() -> None:
    module = import_module("ai_film_studio.storyboard.application.outline_pipeline")
    stages = FakeStages()
    result = asyncio.run(module.generate_outline_and_allocation(BRIEF, stages))
    assert stages.kinds == [StageKind.STORY_OUTLINE, StageKind.SCENE_ALLOCATION]
    assert result.outline.locations[0].location_id == "location-001"
    assert result.allocation.scenes[0].beat_ids == ("beat-001",)


def test_invalid_brief_never_requests_provider_work() -> None:
    module = import_module("ai_film_studio.storyboard.application.outline_pipeline")
    stages = FakeStages()
    with pytest.raises(ValidationError):
        asyncio.run(
            module.generate_outline_and_allocation({**BRIEF, "target_shot_count": 8}, stages)
        )
    assert not stages.kinds


def test_provider_stages_persist_rejected_and_accepted_evidence(tmp_path: Path) -> None:
    from ai_film_studio.storyboard.application.outline_pipeline import (
        generate_outline_and_allocation,
    )
    from ai_film_studio.storyboard.application.provider_stages import ProviderStageRunner
    from ai_film_studio.storyboard.infrastructure.execution_stage_store import ExecutionStageStore
    from ai_film_studio.storyboard.infrastructure.generation_cache import GenerationCache
    from ai_film_studio.storyboard.infrastructure.job_repository import JobRepository
    from ai_film_studio.storyboard.infrastructure.model_session import open_model_session
    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
    from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
    from ai_film_studio.storyboard.infrastructure.revision_repository import AcceptedStageIndex
    from ai_film_studio.storyboard.infrastructure.stage_repository import StageRepository

    project = tmp_path / "project"
    project.mkdir()
    storage = ProjectStorage(project)
    jobs = JobRepository(storage)
    stages = StageRepository(storage)
    index = AcceptedStageIndex(storage, stages)
    settings = StoryboardSettings()
    owned = ResourceCoordinator(tmp_path / "shared")
    with owned.project_lock(project):
        job = jobs.create(EpisodeBrief.model_validate(BRIEF))
        jobs.transition(job.execution_id, JobStatus.VALIDATING)
        jobs.transition(job.execution_id, JobStatus.GENERATING)
    results = ExecutionStageStore(
        stages,
        index,
        jobs,
        GenerationCache(storage, stages),
        execution_id=job.execution_id,
    )
    provider = AsyncMock()
    provider.discover_model.return_value = ModelIdentity(
        provider_name="fake",
        provider_version="1.0",
        model_name=settings.model,
        model_digest=settings.model_digest,
    )
    provider.list_loaded_models.return_value = ()
    proposal = FakeStages()

    async def run() -> None:
        outline = await proposal.generate(StageKind.STORY_OUTLINE, lambda value: value)
        allocation = await proposal.generate(StageKind.SCENE_ALLOCATION, lambda value: value)
        provider.generate.side_effect = [
            GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
            for value in ({}, outline, allocation)
        ]
        async with open_model_session(
            owned,
            provider,
            settings,
            ExecutionBudget(),
            execution_id=job.execution_id,
            project_root=project,
        ) as session:
            runner = ProviderStageRunner(session, results, settings, execution_id=job.execution_id)
            result = await generate_outline_and_allocation(BRIEF, runner)
            assert result.allocation.scenes[0].location_id == "location-001"
            assert await generate_outline_and_allocation(BRIEF, runner) == result

    asyncio.run(run())
    assert provider.generate.await_count == 3
    persisted = jobs.read_execution(job.execution_id)
    assert persisted.accepted_stage_ids == ("story-outline", "scene-allocation")
    assert len(persisted.attempt_ids) == 3
    first = storage.read_json(f".storyboard/attempts/{persisted.attempt_ids[0]}.json")
    assert first["outcome"] == "rejected"
