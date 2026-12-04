import json
import subprocess
import sys
from pathlib import Path

import pytest
from test_image_provider_integration import FakeComfyRuntime, approved_revision

from ai_film_studio.image_provider.application.review import approve_candidate, export_bindings
from ai_film_studio.image_provider.application.service import generate_batch
from ai_film_studio.image_provider.domain.profile import ModelFile, ModelProfile
from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
from ai_film_studio.production_workflow import service as workflow
from ai_film_studio.production_workflow.models import BatchPlan, EpisodeInput, Template
from ai_film_studio.speech_provider.domain.models import (
    ShotSpeech,
    ShotSpeechResult,
    SpeechJob,
    SpeechManifest,
    VoiceAssignments,
)
from ai_film_studio.speech_provider.infrastructure.clip_storage import ClipStore


def publish_assets(root: Path, episode: EpisodeInput) -> tuple[str, str, str]:
    runtime = FakeComfyRuntime(root)
    source = LocalCreativeInput(root)
    store = CandidateStore(root)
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
    batch = generate_batch(
        source,
        episode.revision_id,
        episode.content_sha256,
        profile,
        runtime,
        store,
        job_id=f"image-{episode.episode_id}",
    )
    selected = {}
    for output in batch.shots:
        candidate = store.read(output.candidate_id)
        approval = approve_candidate(
            store,
            runtime.project_operation,
            candidate.candidate_id,
            candidate.image_sha256,
            confirmed=True,
        )
        selected[candidate.shot_id] = candidate.candidate_id, approval.approval_id
    exported = export_bindings(
        source,
        store,
        runtime.project_operation,
        episode.revision_id,
        episode.content_sha256,
        selected,
    )
    creative = source.read(episode.revision_id, episode.content_sha256)
    clips = ClipStore(root)
    job_id = f"speech-{episode.episode_id}"
    job = SpeechJob(
        job_id=job_id,
        revision_id=episode.revision_id,
        content_sha256=episode.content_sha256,
        approval_id=creative.approval.approval_id,
        runtime_profile_sha256="9" * 64,
        assignments=VoiceAssignments(characters={}),
        shots=tuple(
            ShotSpeech(shot_id=shot.shot_id, duration_frames=shot.duration_frames, requests=())
            for shot in creative.storyboard.shots
        ),
    )
    clips.save_job(job)
    clips.publish_manifest(
        SpeechManifest(
            job_id=job_id,
            revision_id=job.revision_id,
            content_sha256=job.content_sha256,
            approval_id=job.approval_id,
            shots=tuple(
                ShotSpeechResult(
                    shot_id=shot.shot_id,
                    duration_frames=shot.duration_frames,
                    clips=(),
                    speech_samples=0,
                    fits=True,
                )
                for shot in job.shots
            ),
        )
    )
    approvals = f"approvals-{episode.episode_id}.json"
    (root / approvals).write_bytes(b"{}")
    return exported.export_id, job_id, approvals


def test_production_batch_waits_recovers_and_reuses(tmp_path: Path, monkeypatch) -> None:
    service = workflow.ProductionService(tmp_path)
    documents = (
        approved_revision(tmp_path, frames=120, shots=2),
        approved_revision(tmp_path, frames=120, shots=2, episode_id="return", approve=False),
    )
    episodes = tuple(
        EpisodeInput(
            episode_id=doc.episode_id,
            revision_id=doc.revision_id,
            content_sha256=doc.content_sha256,
        )
        for doc in documents
    )

    def cli(*args: str, exit_code: int = 0) -> dict:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "ai_film_studio",
                "production",
                *args,
                "--project-root",
                str(tmp_path),
            ],
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )
        assert result.returncode == exit_code, result.stderr
        return json.loads(result.stdout)

    template = Template(name="Signal preparation")
    (tmp_path / "template.json").write_text(template.model_dump_json(), encoding="utf-8")
    assert cli("publish-template", "template.json")["template_sha256"] == template.identity()
    plan = BatchPlan(template_sha256=template.identity(), episodes=episodes)
    (tmp_path / "plan.json").write_text(plan.model_dump_json(), encoding="utf-8")
    digest = cli("create", "plan.json")["batch_sha256"]
    assert digest == plan.identity()
    waiting = cli("resume", digest)
    assert [entry["reason"] for entry in waiting["episodes"]] == [
        "asset-binding",
        "creative-approval",
    ]
    first = publish_assets(tmp_path, episodes[0])
    assert (
        cli(
            "bind",
            digest,
            episodes[0].episode_id,
            "--image-export",
            first[0],
            "--speech-job",
            first[1],
            "--speech-approvals",
            first[2],
        )["episodes"][0]["status"]
        == "pending"
    )
    assert service.bind(digest, episodes[0].episode_id, *first).episodes[0].status == "pending"
    with pytest.raises(ValueError, match="evidence is pinned"):
        service.bind(digest, episodes[0].episode_id, "another-export", first[1], first[2])

    actual_prepare = workflow.prepare_episode
    prepared: list[Path] = []

    def interrupt(*args):
        prepared.append(actual_prepare(*args))
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(workflow, "prepare_episode", interrupt)
        with pytest.raises(KeyboardInterrupt):
            service.resume(digest)
    assert service.status(digest)[1].episodes[0].status == "preparing"
    timestamp = prepared[0].stat().st_mtime_ns
    resumed = cli("resume", digest)
    assert [entry["status"] for entry in resumed["episodes"]] == ["prepared", "waiting"]
    assert prepared[0].stat().st_mtime_ns == timestamp

    service.approvals.approve(
        episodes[1].revision_id,
        expected_content_sha256=episodes[1].content_sha256,
        confirm=True,
    )
    second = publish_assets(tmp_path, episodes[1])
    service.bind(digest, episodes[1].episode_id, *second)
    asset = prepared[0].parent / "assets/shot-001.png"
    original = asset.read_bytes()
    asset.write_bytes(b"altered")
    mixed = cli("resume", digest, exit_code=1)
    assert [entry["status"] for entry in mixed["episodes"]] == ["failed", "prepared"]
    assert mixed["episodes"][0]["reason"] == "prepared-package-invalid"

    asset.write_bytes(original)
    monkeypatch.setattr(workflow, "prepare_episode", lambda *_: pytest.fail("Repeated preparation"))
    final = service.resume(digest)
    assert [entry.status for entry in final.episodes] == ["prepared", "prepared"]
    assert service.create(plan) == final
    assert (
        cli("status", digest)["checkpoint"]["episodes"] == final.model_dump(mode="json")["episodes"]
    )

    invalid = service.create(
        BatchPlan(
            template_sha256=template.identity(),
            episodes=(episodes[1],),
        )
    )
    service.bind(invalid.batch_sha256, episodes[1].episode_id, *first)
    result = service.resume(invalid.batch_sha256)
    assert result.episodes[0].reason == "verification-failed"
