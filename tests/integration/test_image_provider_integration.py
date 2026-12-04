"""Exercise image storage and review with real creative revision verification and fake ComfyUI."""

import json
from contextlib import contextmanager, nullcontext
from importlib import import_module
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from typer.testing import CliRunner

from ai_film_studio.domain.models import Shot, Storyboard
from ai_film_studio.image_provider.application.review import approve_candidate, export_bindings
from ai_film_studio.image_provider.application.service import generate_batch, resume_batch
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.profile import ModelFile, ModelProfile
from ai_film_studio.image_provider.infrastructure.comfyui import ComfyClient
from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
from ai_film_studio.image_provider.interfaces import cli as image_cli
from ai_film_studio.interfaces.cli import app
from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.creative_assembly import assemble_creative_storyboard
from ai_film_studio.storyboard.application.operational_records import (
    SourceManifest,
)
from ai_film_studio.storyboard.application.scene_mapping import map_scene_allocation
from ai_film_studio.storyboard.application.shot_planner import build_shot_plan
from ai_film_studio.storyboard.application.speech_placement import place_speech
from ai_film_studio.storyboard.domain.creative_storyboard import CreativeRevision
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft
from ai_film_studio.storyboard.domain.shot_plan import VisualEnrichment
from ai_film_studio.storyboard.domain.story_outline import StoryOutline
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator
from ai_film_studio.storyboard.infrastructure.revision_approval import RevisionApproval

JOB = "job-" + "a" * 32
EXECUTION = "exec-" + "b" * 32


def repository(root: Path):
    module = import_module("ai_film_studio.storyboard.infrastructure.revision_repository")
    return module.RevisionRepository(ProjectStorage(root))


def approved_revision(
    tmp_path, *, frames=1440, shots=6, with_speech=False, episode_id="pilot", approve=True
):
    store = ProjectStorage(tmp_path)
    repo = repository(tmp_path)
    episode = {"schema_version": "1.0", "episode_id": episode_id, "language": "en"}
    suffix = content_sha256(episode_id)[:32]
    execution = EXECUTION if episode_id == "pilot" else f"exec-{suffix}"
    job = JOB if episode_id == "pilot" else f"job-{suffix}"
    brief = EpisodeBrief.model_validate(
        {
            **episode,
            "title": "Signal",
            "premise": "A light turns on.",
            "genre": "Drama",
            "tone": "Tense",
            "target_duration_frames": frames,
            "target_shot_count": shots,
        }
    )
    outline = StoryOutline.model_validate(
        {
            **episode,
            "title": "Signal",
            "logline": "A signal.",
            "synopsis": "A light turns on.",
            "characters": [],
            "locations": [
                {
                    "location_id": "hut",
                    "name": "Hut",
                    "description": "Radio hut",
                    "visual_details": "",
                    "lighting": "",
                    "atmosphere": "",
                }
            ],
            "story_beats": [
                {"beat_id": "beat", "phase": "beginning", "summary": "A light turns on."}
            ],
        }
    )
    hashes = {
        "brief_content_sha256": content_sha256(brief),
        "outline_content_sha256": content_sha256(outline),
    }
    allocation = map_scene_allocation(
        {
            "scenes": [
                {
                    "beat_indices": [0],
                    "location_index": 0,
                    "character_indices": [],
                    "scene_purpose": "Introduce the radio hut.",
                }
            ],
        },
        brief,
        outline,
        **hashes,
    )
    screenplay = ScreenplayDraft.model_validate(
        {
            **episode,
            "outline_content_sha256": hashes["outline_content_sha256"],
            "scenes": [
                {
                    "scene_id": "scene-001",
                    "location_id": "hut",
                    "beat_ids": ["beat"],
                    "character_ids": [],
                    "action": "A light turns on.",
                    "emotional_state": "",
                    "speech": [
                        {
                            "speech_id": "line-1",
                            "kind": "narration",
                            "speaker_id": None,
                            "source": "voiceover",
                            "text": "A signal arrives.",
                        }
                    ]
                    if with_speech
                    else [],
                }
            ],
        }
    )
    hashes["screenplay_content_sha256"] = content_sha256(screenplay)
    plan = build_shot_plan(
        brief,
        screenplay,
        brief_content_sha256=hashes["brief_content_sha256"],
        screenplay_content_sha256=hashes["screenplay_content_sha256"],
    )
    if with_speech:
        plan = place_speech(plan, screenplay)
    hashes["shot_plan_content_sha256"] = content_sha256(plan)
    story = assemble_creative_storyboard(
        brief,
        outline,
        allocation,
        screenplay,
        plan,
        [
            VisualEnrichment.model_validate(
                {
                    "shot_id": f"shot-{index:03d}",
                    "composition": "Wide shot",
                    "visual_prompt": f"A storm-lit radio hut seen through window {index}.",
                    "camera_motion": "static" if index % 2 else "pan_left",
                }
            )
            for index in range(1, shots + 1)
        ],
        **hashes,
    )
    revision_id = "rev-" + ("c" * 32 if episode_id == "pilot" else suffix)
    entries = []
    for kind, source in zip(
        ("episode_brief", "story_outline", "scene_allocation", "screenplay", "shot_plan"),
        (brief, outline, allocation, screenplay, plan),
        strict=True,
    ):
        reference = f".storyboard/stages/{execution}/{kind.replace('_', '-')}/content.json"
        store.publish_json(reference, source)
        entries.append(
            {
                "kind": kind,
                "document_reference": reference,
                "content_sha256": content_sha256(source),
            }
        )
    sources = SourceManifest.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": episode_id,
            "revision_id": revision_id,
            "sources": entries,
        }
    )
    intent = repo.reserve(
        job,
        execution,
        revision_id=revision_id,
        content_sha256=content_sha256(story),
        source_manifest_sha256=content_sha256(sources),
    )
    metadata = CreativeRevision.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": episode_id,
            "revision_id": revision_id,
            "parent_revision_id": None,
            "content_sha256": intent.content_sha256,
            "source_manifest_sha256": intent.source_manifest_sha256,
            "content_reference": f"creative/revisions/{revision_id}/creative-storyboard.json",
            "provenance_references": [],
            "origin": "generated",
            "created_at": "2026-12-02T12:00:00Z",
        }
    )

    repo.publish(intent, metadata, story, sources)
    if not approve:
        return metadata
    return RevisionApproval(store, ResourceCoordinator(None)).approve(
        revision_id, expected_content_sha256=intent.content_sha256, confirm=True
    )


class FakeComfyRuntime:
    def __init__(self, root):
        self.coordinator = ResourceCoordinator(None)
        self.root = root
        self.posts = []
        self.cleanup = False

    def project_operation(self):
        return self.coordinator.project_lock(self.root)

    def batch_operation(self, profile):
        return nullcontext()

    @contextmanager
    def operation(self, attempt_id, request, profile):
        self.cleanup = False
        yield self
        self.cleanup = True

    def provenance(self):
        return {"cleanup_verified": self.cleanup}

    def generate(self, workflow, reference):
        prompt_id = "12345678-1234-4234-8234-123456789abc"
        prefix = workflow["8"]["inputs"]["filename_prefix"]
        history = {
            "prompt": [0, prompt_id, workflow, {}, ["8"]],
            "outputs": {
                "8": {
                    "images": [
                        {"filename": f"{prefix}_00001_.png", "subfolder": "", "type": "output"}
                    ]
                }
            },
            "status": {"completed": True, "status_str": "success"},
        }

        def handler(request):
            assert request.url.host == "127.0.0.1"
            if request.url.path == "/prompt":
                self.posts.append(prefix)
                return httpx.Response(200, json={"prompt_id": prompt_id, "node_errors": {}})
            if request.url.path.startswith("/history"):
                return httpx.Response(200, json={prompt_id: history})
            if request.url.path == "/queue":
                return httpx.Response(200, json={"queue_running": [], "queue_pending": []})
            assert request.url.path == "/view"
            buffer = BytesIO()
            metadata = PngInfo()
            metadata.add_text("prompt", json.dumps(workflow))
            Image.new("RGB", (1024, 576)).save(buffer, format="PNG", pnginfo=metadata)
            return httpx.Response(200, content=buffer.getvalue())

        with ComfyClient(8188, transport=httpx.MockTransport(handler)) as client:
            assert client.submit(workflow) == prompt_id
            result = client.result(prompt_id, workflow, None)
            assert result is not None
            client.verify_terminal(prompt_id, history)
            return result


@pytest.mark.parametrize("prompt_policy", ["1.0", "equipment-1.0"])
def test_six_shots_resume_after_second_publication_and_export(tmp_path, monkeypatch, prompt_policy):
    approval = approved_revision(tmp_path)
    revision, digest = approval.revision_id, approval.content_sha256
    source = LocalCreativeInput(tmp_path)
    runtime = FakeComfyRuntime(tmp_path)
    store = CandidateStore(tmp_path)
    model = ModelFile(name="fixture.safetensors", sha256="a" * 64)
    profile = ModelProfile(
        schema_version="1.0",
        profile_id="fixture",
        runtime_commit="a" * 40,
        runtime_config_sha256="b" * 64,
        package_inventory_sha256="c" * 64,
        adapter_commit="d" * 40,
        adapter_source_sha256="e" * 64,
        checkpoint=model,
        vae=model,
        adapter=model,
        encoder=model,
    )
    save = store.save_batch

    def stop_after_second_publish(batch, *, create=False):
        if sum(shot.status == "complete" for shot in batch.shots) == 2:
            raise ImageProviderError("interrupted after publication")
        save(batch, create=create)

    monkeypatch.setattr(store, "save_batch", stop_after_second_publish)
    with pytest.raises(ImageProviderError, match="interrupted"):
        generate_batch(
            source,
            revision,
            digest,
            profile,
            runtime,
            store,
            job_id="job-pilot",
            prompt_policy=prompt_policy,
        )
    first_posts = runtime.posts.copy()
    assert len(first_posts) == 2
    monkeypatch.setattr(store, "save_batch", save)
    resumed = resume_batch(source, "job-pilot", runtime, CandidateStore(tmp_path))
    assert all(shot.request.prompt_policy_version == prompt_policy for shot in resumed.shots)
    assert len(runtime.posts) == len(set(runtime.posts)) == 6
    assert runtime.posts[:2] == first_posts

    selection = {}
    for shot in reversed(resumed.shots):
        candidate = store.read(shot.candidate_id)
        accepted = approve_candidate(
            store,
            runtime.project_operation,
            candidate.candidate_id,
            candidate.image_sha256,
            confirmed=True,
        )
        selection[candidate.shot_id] = (candidate.candidate_id, accepted.approval_id)
    manifest = export_bindings(
        source, store, runtime.project_operation, revision, digest, selection
    )
    shots = tuple(
        Shot.model_validate(
            binding.model_dump(exclude={"candidate_id", "approval_id", "image_sha256"})
        )
        for binding in manifest.shots
    )
    renderer_story = Storyboard(
        schema_version="1.0",
        storyboard_id="pilot",
        title="Signal from Tomorrow",
        shots=shots,
    )
    assert renderer_story.total_frames == 1440
    assert [shot.shot_id for shot in shots] == [
        shot.shot_id for shot in source.read(revision, digest).storyboard.shots
    ]
    assert all((tmp_path / shot.image_path).is_file() for shot in shots)
    assert len(runtime.posts) == 6

    def unexpected_runtime(_root):
        pytest.fail("Read-only CLI entered the inference runtime.")

    monkeypatch.setattr(image_cli, "_runtime", unexpected_runtime)
    cli_result = CliRunner().invoke(
        app,
        ["image", "inspect", manifest.shots[0].candidate_id, "--project-root", str(tmp_path)],
    )
    assert cli_result.exit_code == 0, cli_result.output
    assert json.loads(cli_result.output)["image_sha256"] == manifest.shots[0].image_sha256
