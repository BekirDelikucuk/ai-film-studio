import asyncio
import json
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path
from threading import Event
from time import monotonic

import httpx
import pytest
from PIL import Image

from ai_film_studio.application.local_render_queue import RenderSubmission, RenderTicket
from ai_film_studio.audio_subtitles.models import AssetApproval
from ai_film_studio.audio_subtitles.service import publish_approval
from ai_film_studio.domain.errors import RenderError
from ai_film_studio.infrastructure.render_ticket_store import LocalRenderTicketStore
from ai_film_studio.registry.models import RegistryRecord
from ai_film_studio.registry.storage import RegistryStore
from ai_film_studio.storyboard.domain.story_outline import CharacterProfile


@asynccontextmanager
async def api_client(root: Path, **options: object) -> AsyncIterator[httpx.AsyncClient]:
    pytest.importorskip("fastapi")
    from ai_film_studio.interfaces.local_api import create_app

    app = create_app(root, **options)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            yield client


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    Image.new("RGB", (640, 360), "#103450").save(tmp_path / "assets" / "frame.png")
    (tmp_path / "storyboard.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "storyboard_id": "api-fixture",
                "title": "API fixture",
                "shots": [
                    {"shot_id": "shot-1", "image_path": "assets/frame.png", "duration_frames": 24}
                ],
            }
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_local_api_validation_and_path_scope(project: Path) -> None:
    async def exercise() -> None:
        async with api_client(project) as client:
            result = await client.post("/v1/storyboards/validate", json={"path": "storyboard.json"})
            assert result.json() == {"storyboard_id": "api-fixture", "shots": 1, "frames": 24}
            missing = await client.post("/v1/storyboards/validate", json={"path": "missing.json"})
            assert missing.status_code == 404
            invalid = await client.post("/v1/media/inspect", json={"path": "../outside.mp4"})
            assert invalid.status_code == 422
            assert str(project) not in invalid.text
            assert (await client.get("/v1/render-jobs/render-" + "0" * 32)).status_code == 404
            assert (
                await client.post(
                    "/v1/render-jobs",
                    json={
                        "storyboard": "storyboard.json",
                        "output": "test.mp4",
                        "overwrite": True,
                    },
                )
            ).status_code == 422

    asyncio.run(exercise())


def test_dashboard_inventory_and_static_entry(project: Path, tmp_path: Path) -> None:
    distribution = tmp_path / "dashboard-build"
    (distribution / "assets").mkdir(parents=True)
    (distribution / "index.html").write_text("<title>Studio fixture</title>", encoding="utf-8")
    (distribution / "assets" / "fixture.js").write_text("export {};", encoding="utf-8")
    profile = CharacterProfile(
        character_id="emma",
        name="Emma",
        appearance="Dark hair",
        wardrobe="",
        personality="",
        motivation="",
    )
    registry_digest = RegistryStore(project).publish(
        RegistryRecord(registry_id="emma", profile=profile)
    )
    audio = project / "assets" / "dialogue.wav"
    audio.write_bytes(b"approved fixture audio")
    publish_approval(
        project,
        AssetApproval(
            approval_id="dialogue",
            content_sha256="a" * 64,
            path="assets/dialogue.wav",
            sha256=sha256(audio.read_bytes()).hexdigest(),
            role="dialogue",
            speech_id="line-1",
        ),
    )

    async def exercise() -> None:
        async with api_client(project, dashboard_dir=distribution) as client:
            assert "Studio fixture" in (await client.get("/")).text
            assert (await client.get("/assets/fixture.js")).status_code == 200
            assert (await client.get("/assets/frame.png")).status_code == 404
            project_info = (await client.get("/v1/project")).json()
            assert project_info["name"] == project.name
            assert str(project) not in json.dumps(project_info)
            assert (await client.get("/v1/inventory/storyboards")).json() == {
                "items": [],
                "next_offset": None,
            }
            character = (await client.get("/v1/inventory/characters")).json()["items"][0]
            assert (character["title"], character["sha256"]) == ("Emma", registry_digest)
            media = (await client.get("/v1/inventory/media")).json()["items"][0]
            assert (media["reference"], media["approved"]) == ("assets/dialogue.wav", True)
            audio.write_bytes(b"changed")
            invalid = await client.get("/v1/inventory/media")
            assert invalid.status_code == 422
            assert invalid.json()["error"]["code"] == "invalid_inventory"

    asyncio.run(exercise())


def test_local_api_admission_and_shutdown_preserve_status(project: Path) -> None:
    working = Event()

    def renderer(_request, _observer, stop):
        working.set()
        assert stop.wait(10)
        raise RenderError("Internal error with a private path.")

    async def exercise() -> None:
        async with api_client(project, renderer=renderer) as client:
            body = {"storyboard": "storyboard.json", "output": "test.mp4"}
            submitted = await client.post("/v1/render-jobs", json=body)
            assert submitted.status_code == 202
            assert await asyncio.to_thread(working.wait, 5)
            location = submitted.headers["Location"]
            assert (await client.get(location)).json()["state"] == "running"
            conflict = await client.post("/v1/render-jobs", json=body)
            assert conflict.status_code == 409
            assert conflict.json()["error"]["code"] == "renderer_busy"
        async with api_client(project, renderer=renderer) as client:
            recovered = (await client.get(location)).json()
            assert recovered["state"] == "interrupted"
            assert recovered["error_code"] == "render_interrupted"

    asyncio.run(exercise())


def test_local_api_recovers_an_interrupted_submission(project: Path) -> None:
    jobs = project / ".api-jobs"
    jobs.mkdir()
    ticket = RenderTicket(
        job_id="render-" + "b" * 32,
        state="accepted",
        request=RenderSubmission(storyboard="storyboard.json", output="pending.mp4"),
        storyboard_sha256="a" * 64,
        total_frames=24,
    )
    LocalRenderTicketStore(jobs).save(ticket)

    async def exercise() -> None:
        async with api_client(project) as client:
            status = await client.get(f"/v1/render-jobs/{ticket.job_id}")
            assert status.status_code == 200
            assert status.json()["state"] == "interrupted"

    asyncio.run(exercise())


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="Requires FFmpeg and FFprobe"
)
def test_local_api_real_render_and_inspection(project: Path) -> None:
    async def exercise() -> None:
        async with api_client(project) as client:
            body = {"storyboard": "storyboard.json", "output": "test.mp4"}
            submitted = await client.post("/v1/render-jobs", json=body)
            assert submitted.status_code == 202, submitted.text
            location = submitted.headers["Location"]
            deadline = monotonic() + 90
            while True:
                status = (await client.get(location)).json()
                if status["state"] not in {"accepted", "running"}:
                    break
                assert monotonic() < deadline
                await asyncio.sleep(0.1)
            assert status["state"] == "completed", status
            assert status["completed_frames"] == 24
            inspected = await client.post("/v1/media/inspect", json={"path": "output/test.mp4"})
            assert inspected.status_code == 200, inspected.text
            video = next(
                stream for stream in inspected.json()["streams"] if stream["codec_type"] == "video"
            )
            assert video["counted_frame_count"] == 24
            previous = (project / "output" / "test.mp4").read_bytes()
            assert (await client.post("/v1/render-jobs", json=body)).status_code == 409
            assert (project / "output" / "test.mp4").read_bytes() == previous

        async with api_client(project) as client:
            assert (await client.get(location)).json()["state"] == "completed"

    asyncio.run(exercise())
