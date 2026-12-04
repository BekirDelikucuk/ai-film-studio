import asyncio
import shutil
import wave
from pathlib import Path
from time import monotonic

import httpx
import pytest
from test_image_provider_integration import FakeComfyRuntime, approved_revision

from ai_film_studio.audio_subtitles.models import AssetApproval
from ai_film_studio.audio_subtitles.service import publish_approval
from ai_film_studio.image_provider.application.review import approve_candidate, export_bindings
from ai_film_studio.image_provider.application.service import generate_batch
from ai_film_studio.image_provider.domain.profile import ModelFile, ModelProfile
from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.timeline.service import file_sha256


def setup_project(root: Path):
    (root / "assets").mkdir()
    approval = approved_revision(root, frames=120, shots=2, with_speech=True)
    revision, digest = approval.revision_id, approval.content_sha256
    source = LocalCreativeInput(root)
    runtime = FakeComfyRuntime(root)
    store = CandidateStore(root)
    file = ModelFile(name="fixture.safetensors", sha256="a" * 64)
    profile = ModelProfile(
        schema_version="1.0",
        profile_id="fixture",
        runtime_commit="a" * 40,
        runtime_config_sha256="b" * 64,
        package_inventory_sha256="c" * 64,
        adapter_commit="d" * 40,
        adapter_source_sha256="e" * 64,
        checkpoint=file,
        vae=file,
        adapter=file,
        encoder=file,
    )
    job = generate_batch(
        source, revision, digest, profile, runtime, store, job_id="job-timeline-base"
    )
    selected = {}
    for shot in job.shots:
        candidate = store.read(shot.candidate_id)
        image_approval = approve_candidate(
            store,
            runtime.project_operation,
            candidate.candidate_id,
            candidate.image_sha256,
            confirmed=True,
        )
        selected[candidate.shot_id] = candidate.candidate_id, image_approval.approval_id
    export = export_bindings(source, store, runtime.project_operation, revision, digest, selected)
    clip = root / "assets" / "voice.wav"
    with wave.open(str(clip), "wb") as audio:
        audio.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x01\x00" * 6000)
    publish_approval(
        root,
        AssetApproval(
            approval_id="fixture-voice",
            content_sha256=digest,
            path="assets/voice.wav",
            sha256=file_sha256(clip),
            role="narration",
            speech_id="line-1",
        ),
    )

    def regenerate(version, requested):
        alternate = generate_batch(
            source,
            version.source_revision_id,
            version.source_sha256,
            profile,
            runtime,
            store,
            job_id=requested.operation_id,
            shot_id=requested.shot_id,
            seed=requested.seed,
        )
        return store.read(alternate.shots[0].candidate_id)

    return {
        "source_revision_id": revision,
        "source_sha256": digest,
        "image_export_id": export.export_id,
    }, regenerate


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="Requires FFmpeg and FFprobe"
)
def test_timeline_preview_reorder_audio_and_regeneration(tmp_path: Path) -> None:
    pytest.importorskip("fastapi")
    from ai_film_studio.interfaces.local_api import create_app

    data, regenerate = setup_project(tmp_path)
    app = create_app(tmp_path, timeline_regenerator=regenerate)

    async def run() -> None:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
            ) as client,
        ):
            created = await client.post("/v1/timelines", json=data)
            assert created.status_code == 201, created.text
            original = created.json()
            url = f"/v1/timelines/{original['version']['draft_id']}"
            options = await client.get(
                url + "/audio-options", params={"version_sha256": original["version_sha256"]}
            )
            assert options.json() == [
                {
                    "approval_id": "fixture-voice",
                    "duration_frames": 6,
                    "role": "narration",
                    "shot_id": "shot-001",
                }
            ]
            edit = original["version"]["edit"]
            edit["shots"].reverse()
            edit["shots"][0]["duration_frames"] = 72
            edit["audio"] = [
                {"approval_id": "fixture-voice", "shot_id": "shot-001", "start_frame": 3}
            ]
            invalid = {"shots": edit["shots"], "audio": [{**edit["audio"][0], "start_frame": 59}]}
            assert (
                await client.put(
                    url, json={"base_sha256": original["version_sha256"], "edit": invalid}
                )
            ).status_code == 422
            edit_request = {"base_sha256": original["version_sha256"], "edit": edit}
            response = await client.put(url, json=edit_request)
            assert response.status_code == 200, response.text
            saved = response.json()
            assert saved["starts"] == {"shot-002": 0, "shot-001": 72}
            assert saved["total_frames"] == 132
            assert (await client.put(url, json=edit_request)).json() == saved
            assert (
                await client.put(
                    url, json={"base_sha256": original["version_sha256"], "edit": invalid}
                )
            ).status_code == 409
            assert (
                await client.get(url, params={"version_sha256": original["version_sha256"]})
            ).json()["total_frames"] == 120

            version = {"version_sha256": saved["version_sha256"]}
            generated = await client.post(
                url + "/regenerations",
                json={
                    **version,
                    "shot_id": "shot-002",
                    "operation_id": "timeline-image-" + "1" * 32,
                },
            )
            assert generated.status_code == 200, generated.text
            candidate = generated.json()
            assert candidate["shot_id"] == "shot-002"
            rejected = await client.post(
                url + "/regenerations",
                json={
                    "version_sha256": original["version_sha256"],
                    "shot_id": "shot-002",
                    "operation_id": "timeline-image-" + "1" * 32,
                },
            )
            assert rejected.status_code == 409
            candidate_url = url + "/candidates/" + candidate["candidate_id"]
            assert (await client.get(candidate_url, params=version)).headers[
                "content-type"
            ] == "image/png"
            assert (await client.get(url)).json() == saved

            submitted = await client.post(url + "/previews", json=version)
            assert submitted.status_code == 202, submitted.text
            location = submitted.headers["Location"]
            job_id = submitted.json()["job_id"]
            deadline = monotonic() + 120
            while True:
                status = (await client.get(location)).json()
                if status["state"] not in {"accepted", "running"}:
                    break
                assert monotonic() < deadline
                await asyncio.sleep(0.2)
            assert status["state"] == "completed", status
            assert status["completed_frames"] == 132
            from ai_film_studio.application.local_render_queue import RenderTicket
            from ai_film_studio.interfaces.timeline_api import can_recover_render

            ticket = RenderTicket.model_validate(status)
            project = ProjectStorage(tmp_path)
            assert can_recover_render(project, ticket)
            playback = f"{url}/previews/{job_id}"
            caption = await client.get(playback + "/captions", params=version)
            assert caption.text == "1\n00:00:03,125 --> 00:00:03,375\nA signal arrives.\n"
            media = await client.get(
                playback + "/video", params=version, headers={"Range": "bytes=0-127"}
            )
            assert media.status_code == 206 and len(media.content) == 128

        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
            ) as client,
        ):
            assert (await client.get(url)).json() == saved
            assert (await client.get(location)).json()["state"] == "completed"
            published = await client.post(
                url + "/image-approvals",
                json={
                    **version,
                    "candidate_id": candidate["candidate_id"],
                    "image_sha256": candidate["image_sha256"],
                    "confirm": True,
                },
            )
            assert published.status_code == 200, published.text
            edit["shots"][0]["image_approval_id"] = published.json()["approval_id"]
            promoted = await client.put(
                url, json={"base_sha256": saved["version_sha256"], "edit": edit}
            )
            assert promoted.status_code == 200, promoted.text
            assert (
                promoted.json()["version"]["edit"]["shots"][1]
                == saved["version"]["edit"]["shots"][1]
            )
            assert (await client.get(playback + "/captions", params=version)).text == caption.text
            receipt = project.resolve(ticket.request.storyboard).parent / (
                f"preview-{Path(ticket.request.output).stem}.json"
            )
            receipt.unlink()
            assert not can_recover_render(project, ticket)

    asyncio.run(run())
