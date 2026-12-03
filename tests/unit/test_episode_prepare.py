from hashlib import sha256
from types import SimpleNamespace

import pytest

from ai_film_studio.episode_orchestrator import prepare as assembly
from ai_film_studio.interfaces.cli_runtime import run_cli
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage


def test_renderer_shot_preserves_timing_motion_and_audio_path():
    shot = assembly.renderer_shot("shot-005", 240, "zoom_in", "safe/image.png", "safe/audio.wav")
    assert shot.duration_frames == 240
    assert shot.camera_motion.value == "zoom_in"
    assert shot.audio_path == "safe/audio.wav"


def test_episode_cli_is_registered_and_rejects_missing_project(tmp_path):
    assert run_cli(["episode", "--help"]) == 0
    assert (
        run_cli(
            [
                "episode",
                "prepare",
                "--project-root",
                str(tmp_path / "missing"),
                "--image-export",
                "missing",
                "--speech-job",
                "missing",
                "--speech-approvals",
                "missing.json",
            ]
        )
        == 1
    )


def test_asset_copy_rejects_changed_bytes(tmp_path):
    (tmp_path / "image.png").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Approved asset bytes changed"):
        assembly._verified_bytes(ProjectStorage(tmp_path), "image.png", "a" * 64, 32)


def test_recover_preparation_after_interrupted_publication(tmp_path, monkeypatch):
    revision = {
        "revision_id": "rev-" + "0" * 32,
        "content_sha256": "a" * 64,
    }
    identity = {**revision, "approval_id": "approval-1"}
    upstream = SimpleNamespace(
        approval=SimpleNamespace(approval_id="approval-1"),
        storyboard=SimpleNamespace(
            episode_id="pilot",
            title="Pilot",
            shots=(
                SimpleNamespace(
                    shot_id="shot-1",
                    duration_frames=240,
                    camera_motion=SimpleNamespace(value="static"),
                    speech=(),
                ),
            ),
        ),
    )
    monkeypatch.setattr(
        assembly, "LocalCreativeInput", lambda root: SimpleNamespace(read=lambda *args: upstream)
    )
    pixels = b"fixture image"
    binding = {
        "shot_id": "shot-1",
        "duration_frames": 240,
        "camera_motion": "static",
        "candidate_id": "candidate-1",
        "approval_id": "image-approval",
        "image_path": "fixture.png",
        "image_sha256": sha256(pixels).hexdigest(),
    }
    record = SimpleNamespace(**revision, **binding)
    monkeypatch.setattr(
        assembly,
        "CandidateStore",
        lambda root: SimpleNamespace(
            read=lambda key: record,
            read_approval=lambda key: record,
        ),
    )
    planned = SimpleNamespace(shot_id="shot-1", duration_frames=240, requests=())
    monkeypatch.setattr(
        assembly,
        "ClipStore",
        lambda root: SimpleNamespace(
            load_job=lambda key: SimpleNamespace(job_id="job-1", shots=(planned,), **identity),
        ),
    )

    files = {
        ".images/exports/export-1.json": canonical_json(
            {
                "schema_version": "1.0",
                **revision,
                "creative_approval_id": "approval-1",
                "export_id": "export-1",
                "shots": [binding],
            }
        ),
        ".speech/exports/job-1/manifest.json": canonical_json(
            {
                "schema_version": "1.0",
                **identity,
                "job_id": "job-1",
                "shots": [
                    {
                        "shot_id": "shot-1",
                        "duration_frames": 240,
                        "clips": [],
                        "speech_samples": 0,
                        "fits": True,
                    }
                ],
            }
        ),
        "approvals.json": b"{}",
        "fixture.png": pixels,
    }
    for reference, data in files.items():
        path = tmp_path / reference
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def interrupt(*_args):
        raise OSError("simulated publication failure")

    args = (tmp_path, "export-1", "job-1", "approvals.json")
    with monkeypatch.context() as failed:
        failed.setattr(assembly.os, "rename", interrupt)
        with pytest.raises(OSError, match="simulated"):
            assembly.prepare_episode(*args)
    prepared = assembly.prepare_episode(*args)
    assert assembly.prepare_episode(*args) == prepared
    assert (prepared.parent / "assets/shot-1.png").read_bytes() == pixels
    (tmp_path / "fixture.png").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="Approved asset bytes changed"):
        assembly.prepare_episode(*args)
