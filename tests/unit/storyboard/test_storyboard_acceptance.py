"""Deterministic acceptance of the complete creative pipeline."""

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from ai_film_studio.storyboard.application.provider_ports import (
    GenerationRequest,
    GenerationResponse,
    ModelIdentity,
)
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.enums import JobStatus
from ai_film_studio.storyboard.infrastructure.generation_backend import build_generation_service
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository


@pytest.mark.parametrize(
    ("episode", "title", "premise", "frames", "shots"),
    [
        (
            "observatory",
            "The Signal",
            "A mountain observatory receives a voice from tomorrow.",
            1440,
            6,
        ),
        (
            "greenhouse",
            "White Seed",
            "A gardener discovers a plant that flowers only at midnight.",
            2880,
            24,
        ),
        ("tide", "Low Tide", "A tide pool reveals a key under the last stone.", 120, 1),
    ],
)
def test_full_fake_pipeline_for_distinct_briefs(
    tmp_path: Path,
    episode: str,
    title: str,
    premise: str,
    frames: int,
    shots: int,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    storage = ProjectStorage(project)
    settings = StoryboardSettings()
    provider = AsyncMock()
    provider.discover_model.return_value = ModelIdentity(
        provider_name="fake",
        provider_version="1.0",
        model_name=settings.model,
        model_digest=settings.model_digest,
    )
    provider.list_loaded_models.return_value = ()

    async def generate(request: GenerationRequest) -> GenerationResponse:
        source = json.loads(request.messages[1].content)
        if request.stage_id == "story-outline":
            assert source["premise"] == premise
            value = {
                "title": title,
                "logline": premise,
                "synopsis": premise,
                "characters": [],
                "locations": [
                    {
                        "name": title,
                        "description": "A quiet interior",
                        "visual_details": "",
                        "lighting": "",
                        "atmosphere": "",
                    }
                ],
                "story_beats": [{"phase": "beginning", "summary": premise}],
            }
        elif request.stage_id == "scene-allocation":
            value = {
                "scenes": [
                    {
                        "beat_indices": [0],
                        "location_index": 0,
                        "character_indices": [],
                        "scene_purpose": "Establish the central mystery.",
                    }
                ]
            }
        elif request.stage_id.startswith("screenplay-"):
            value = {
                "scenes": [
                    {"action": premise, "emotional_state": "", "speech": []}
                    for _ in source["scenes"]
                ]
            }
        else:
            value = {
                "results": [
                    {
                        "composition": "Wide shot",
                        "camera_motion": "static",
                        "visual_prompt": (
                            f"A photorealistic light pattern in {title}, viewpoint "
                            f"{shot['shot_id']}."
                        ),
                    }
                    for shot in source["shots"]
                ]
            }
            if shots == 6 and request.stage_id == "visual-shot-003" and "correction" not in source:
                value["results"][0]["visual_prompt"] = (
                    f"A photorealistic light pattern in {title}, viewpoint shot-001."
                )
        validator = Draft202012Validator(request.output_schema)
        validator.validate(value)
        assert not validator.is_valid({**value, "unexpected": True})
        return GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")

    provider.generate.side_effect = generate
    generation = build_generation_service(
        storage, ResourceCoordinator(tmp_path / "shared"), provider, settings
    )
    payload = {
        "schema_version": "1.0",
        "episode_id": episode,
        "title": title,
        "premise": premise,
        "genre": "Drama",
        "tone": "Tense",
        "language": "en",
        "target_duration_frames": frames,
        "target_shot_count": shots,
    }
    result = asyncio.run(generation.generate(payload))
    assert result.job.status is JobStatus.COMPLETED
    revision = RevisionRepository(storage).read_revision(result.revision.revision_id)
    assert revision.storyboard.episode_id == episode
    assert len(revision.storyboard.shots) == shots
    assert sum(shot.duration_frames for shot in revision.storyboard.shots) == frames
    assert all(shot.duration_frames == frames // shots for shot in revision.storyboard.shots)
    assert len({shot.visual_prompt for shot in revision.storyboard.shots}) == shots
    assert len(revision.sources.sources) == 5
    if shots == 6:
        cold_calls = provider.generate.await_count
        visual_retries = [
            call.args[0]
            for call in provider.generate.await_args_list
            if call.args[0].stage_id == "visual-shot-003"
        ]
        assert len(visual_retries) == 2
        correction = json.loads(visual_retries[1].messages[1].content)["correction"]
        assert "duplicates an earlier accepted prompt" in correction
        warm = asyncio.run(generation.generate(payload))
        assert warm.revision.content_sha256 == result.revision.content_sha256
        assert provider.generate.await_count == cold_calls
        uncached = asyncio.run(generation.generate(payload, use_cache=False))
        assert uncached.revision.content_sha256 == result.revision.content_sha256
        assert provider.generate.await_count == 2 * cold_calls
    contracts = Path(__file__).resolve().parents[3] / "specs/002-storyboard-engine/contracts"
    schemas = {
        path.name: json.loads(path.read_text(encoding="utf-8-sig"))
        for path in contracts.glob("*.schema.json")
    }
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas.values()
    )
    visual_schema = Draft202012Validator(
        schemas["visual-enrichment.schema.json"], registry=registry
    )
    visual_paths = sorted((project / ".storyboard/stages").glob("*/visual-*/content.json"))
    assert visual_paths
    for path in visual_paths:
        persisted = json.loads(path.read_bytes())
        visual_schema.validate(persisted)
        assert not visual_schema.is_valid({**persisted, "schema_version": "2.0"})
    for filename, document in (
        ("creative-storyboard.schema.json", revision.storyboard),
        ("creative-revision.schema.json", revision.metadata),
        ("sources.schema.json", revision.sources),
    ):
        Draft202012Validator(schemas[filename], registry=registry).validate(
            document.model_dump(mode="json")
        )


def test_process_exit_leaves_active_request_and_releases_only_os_lock(tmp_path: Path) -> None:
    from ai_film_studio.storyboard.infrastructure.resource_coordination import read_shared_json

    code = """
import asyncio
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock
from ai_film_studio.storyboard.application.execution_budget import ExecutionBudget
from ai_film_studio.storyboard.application.provider_ports import GenerationRequest, ModelIdentity
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.infrastructure.model_session import open_model_session
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

async def main():
    settings=StoryboardSettings()
    provider=AsyncMock()
    provider.discover_model.return_value=ModelIdentity(
        provider_name="fake",provider_version="1",model_name=settings.model,
        model_digest=settings.model_digest,
    )
    provider.list_loaded_models.return_value=()
    provider.generate.side_effect=lambda *_: os._exit(9)
    execution="exec-"+"a"*32
    request=GenerationRequest.model_validate({
        "stage_id":"outline","execution_id":execution,"model_name":settings.model,
        "expected_model_digest":settings.model_digest,"prompt_template_version":"1.0",
        "messages":[{"role":"user","content":"Outline."}],"output_schema":{"type":"object"},
        "options":{"num_ctx":4096,"num_predict":1024,"temperature":0.7,"seed":42,
                   "keep_alive_seconds":120},"deadline_seconds":180,
    })
    coordinator=ResourceCoordinator(Path(sys.argv[1]))
    async with open_model_session(
        coordinator,provider,settings,ExecutionBudget(),execution_id=execution,
    ) as session:
        await session.dispatch(request,attempt_id="attempt-"+"b"*32)

asyncio.run(main())
"""
    state = tmp_path / "shared"
    completed = subprocess.run(
        [sys.executable, "-c", code, str(state)],
        capture_output=True,
        check=False,
        timeout=20,
    )
    assert completed.returncode == 9, completed.stderr.decode(errors="replace")
    with ResourceCoordinator(state).shared_lock():
        record = read_shared_json(state, "active-session.json")
        assert isinstance(record, dict)
        assert record["status"] == "request_in_flight"
