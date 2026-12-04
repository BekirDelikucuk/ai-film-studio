"""Technical generation and finalization with a fake local provider."""

import asyncio
import json
from importlib import import_module
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from ai_film_studio.storyboard.application.provider_ports import GenerationResponse, ModelIdentity
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.enums import JobStatus
from ai_film_studio.storyboard.domain.errors import PersistenceError, RevisionCommittedError
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import ResourceCoordinator

BRIEF = {
    "schema_version": "1.0",
    "episode_id": "pilot",
    "title": "Signal",
    "premise": "A light turns on.",
    "genre": "Drama",
    "tone": "Tense",
    "language": "en",
    "target_duration_frames": 120,
    "target_shot_count": 1,
}
OUTPUTS = [
    {
        "title": "Signal",
        "logline": "A light turns on.",
        "synopsis": "An empty hut lights up.",
        "characters": [],
        "locations": [
            {
                "name": "Hut",
                "description": "Radio hut",
                "visual_details": "",
                "lighting": "",
                "atmosphere": "",
            }
        ],
        "story_beats": [{"phase": "beginning", "summary": "A light turns on."}],
    },
    {
        "scenes": [
            {
                "beat_indices": [0],
                "location_index": 0,
                "character_indices": [],
                "scene_purpose": "Reveal the hut.",
            }
        ]
    },
    {"scenes": [{"action": "A light turns on.", "emotional_state": "", "speech": []}]},
    {
        "results": [
            {
                "visual_prompt": "A remote radio hut glows in an approaching storm.",
                "composition": "Wide shot",
                "camera_motion": "static",
            }
        ]
    },
]


def service(tmp_path: Path, fake):
    module = import_module("ai_film_studio.storyboard.infrastructure.generation_backend")
    project = tmp_path / "project"
    project.mkdir()
    settings = StoryboardSettings()
    fake.discover_model.return_value = ModelIdentity(
        provider_name="fake",
        provider_version="1.0",
        model_name=settings.model,
        model_digest=settings.model_digest,
    )
    fake.list_loaded_models.return_value = ()
    return module.build_generation_service(
        ProjectStorage(project), ResourceCoordinator(tmp_path / "shared"), fake, settings
    )


def test_complete_generation_follows_technical_state_without_creative_approval(
    tmp_path: Path,
) -> None:
    fake = AsyncMock()
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in OUTPUTS
    ]
    result = asyncio.run(service(tmp_path, fake).generate(BRIEF))
    assert result.job.status == JobStatus.COMPLETED
    assert result.job.committed_revision_id == result.revision.revision_id
    assert fake.generate.await_count == 4
    approvals = tmp_path / "project" / "creative" / "approvals"
    assert not approvals.exists()
    assert (tmp_path / "project" / result.revision.content_reference).is_file()


def test_invalid_brief_never_acquires_model_resources(tmp_path: Path) -> None:
    fake = AsyncMock()
    with pytest.raises(ValueError):
        asyncio.run(service(tmp_path, fake).generate({**BRIEF, "target_shot_count": 24}))
    fake.discover_model.assert_not_awaited()


def test_resume_after_commit_does_not_generate_again(tmp_path: Path, monkeypatch) -> None:
    from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository

    fake = AsyncMock()
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in OUTPUTS
    ]
    generation = service(tmp_path, fake)

    def fail_after_commit(*args) -> None:
        raise PersistenceError("Simulated failure before intent finalization.")

    with monkeypatch.context() as interrupted:
        interrupted.setattr(RevisionRepository, "_finish", fail_after_commit)
        with pytest.raises(RevisionCommittedError) as failure:
            asyncio.run(generation.generate(BRIEF))

    jobs = tmp_path / "project" / ".storyboard" / "jobs"
    job_id = next(jobs.iterdir()).name
    result = asyncio.run(generation.resume(job_id))
    assert result.job.status is JobStatus.COMPLETED
    assert result.revision.revision_id == failure.value.revision_id
    assert fake.generate.await_count == 4
    assert len(list((tmp_path / "project" / "creative" / "revisions").iterdir())) == 1


def test_manual_edit_creates_unapproved_revision_and_preserves_original(tmp_path: Path) -> None:
    module = import_module("ai_film_studio.storyboard.infrastructure.revision_editing")
    fake = AsyncMock()
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in OUTPUTS
    ]
    generation = service(tmp_path, fake)
    result = asyncio.run(generation.generate(BRIEF))
    root = tmp_path / "project"
    storage = ProjectStorage(root)
    editor = module.RevisionEditor(storage, ResourceCoordinator(tmp_path / "shared"))
    source = storage.read_json(result.revision.content_reference)
    changed = json.loads(json.dumps(source))
    changed["shots"][0]["composition"] = "Close shot"
    revision = editor.edit(
        result.revision.revision_id, changed, expected_content_sha256=result.revision.content_sha256
    )
    assert revision.parent_revision_id == result.revision.revision_id
    assert revision.revision_id != result.revision.revision_id
    assert storage.read_json(result.revision.content_reference) == source
    assert storage.read_json(revision.content_reference)["shots"][0]["composition"] == "Close shot"
    assert fake.generate.await_count == 4
    assert not (root / "creative" / "approvals").exists()


def test_manual_retiming_binds_a_new_shot_plan(tmp_path: Path) -> None:
    module = import_module("ai_film_studio.storyboard.infrastructure.revision_editing")
    fake = AsyncMock()
    alternate = {
        "visual_prompt": "A close view of the radio receiver against a dark wooden wall.",
        "composition": "Close shot",
        "camera_motion": "static",
    }
    output = [*OUTPUTS[:-1], {"results": [*OUTPUTS[-1]["results"], alternate]}]
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in output
    ]
    result = asyncio.run(service(tmp_path, fake).generate({**BRIEF, "target_shot_count": 2}))
    root = tmp_path / "project"
    storage = ProjectStorage(root)
    editor = module.RevisionEditor(storage, ResourceCoordinator(tmp_path / "shared"))
    source = storage.read_json(result.revision.content_reference)
    edited = json.loads(json.dumps(source))
    edited["shots"][0]["duration_frames"] = 50
    edited["shots"][1]["duration_frames"] = 70
    revision = editor.edit(
        result.revision.revision_id,
        edited,
        expected_content_sha256=result.revision.content_sha256,
    )
    actual = storage.read_json(revision.content_reference)
    assert [shot["duration_frames"] for shot in actual["shots"]] == [50, 70]
    assert actual["shot_plan_content_sha256"] != source["shot_plan_content_sha256"]
    assert storage.read_json(result.revision.content_reference) == source


def test_selective_regeneration_uses_fresh_inference_and_a_new_revision(tmp_path: Path) -> None:
    module = import_module("ai_film_studio.storyboard.infrastructure.shot_regeneration")
    fake = AsyncMock()
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in [*OUTPUTS, OUTPUTS[-1]]
    ]
    base = asyncio.run(service(tmp_path, fake).generate(BRIEF))
    root = tmp_path / "project"
    storage = ProjectStorage(root)
    regenerater = module.ShotRegenerator(
        storage, ResourceCoordinator(tmp_path / "shared"), fake, StoryboardSettings()
    )
    result = asyncio.run(
        regenerater.regenerate(
            base.revision.revision_id,
            "shot-001",
            expected_content_sha256=base.revision.content_sha256,
        )
    )
    assert result.revision.revision_id != base.revision.revision_id
    assert result.revision.parent_revision_id == base.revision.revision_id
    assert result.identical_content
    assert fake.generate.await_count == 5
    assert not (root / "creative" / "approvals").exists()


def test_approval_is_explicit_immutable_and_does_not_transfer(tmp_path: Path) -> None:
    module = import_module("ai_film_studio.storyboard.infrastructure.revision_approval")
    editor_module = import_module("ai_film_studio.storyboard.infrastructure.revision_editing")
    fake = AsyncMock()
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in OUTPUTS
    ]
    generated = asyncio.run(service(tmp_path, fake).generate(BRIEF))
    storage = ProjectStorage(tmp_path / "project")
    coordinator = ResourceCoordinator(tmp_path / "shared")
    approvals = module.RevisionApproval(storage, coordinator)
    revision = generated.revision
    from ai_film_studio.storyboard.domain.errors import (
        CreativeValidationError,
        ProtectedOutputError,
    )

    with pytest.raises(CreativeValidationError):
        approvals.approve(
            revision.revision_id, expected_content_sha256=revision.content_sha256, confirm=False
        )
    with pytest.raises(ProtectedOutputError):
        approvals.approve(revision.revision_id, expected_content_sha256="f" * 64, confirm=True)
    with pytest.raises(CreativeValidationError, match="note exceeds"):
        approvals.approve(
            revision.revision_id,
            expected_content_sha256=revision.content_sha256,
            confirm=True,
            note="x" * 1001,
        )
    approved = approvals.approve(
        revision.revision_id,
        expected_content_sha256=revision.content_sha256,
        confirm=True,
        note="Reviewed.",
    )
    assert (
        approvals.approve(
            revision.revision_id,
            expected_content_sha256=revision.content_sha256,
            confirm=True,
            note="Reviewed.",
        )
        == approved
    )
    with pytest.raises(ProtectedOutputError):
        approvals.approve(
            revision.revision_id,
            expected_content_sha256=revision.content_sha256,
            confirm=True,
            note="Different.",
        )
    editor = editor_module.RevisionEditor(storage, coordinator)
    document = storage.read_json(revision.content_reference)
    for payload, message in (
        ({**document, "title": "Changed title"}, "may only change shot visuals"),
        (
            {**document, "shots": [{**document["shots"][0], "shot_id": "another-shot"}]},
            "preserve shot identities",
        ),
    ):
        with pytest.raises(CreativeValidationError, match=message):
            editor.edit(
                revision.revision_id, payload, expected_content_sha256=revision.content_sha256
            )
    child = editor.edit(
        revision.revision_id,
        document,
        expected_content_sha256=revision.content_sha256,
    )
    assert approvals.status(revision.revision_id) == approved
    assert approvals.status(child.revision_id) is None
    approval_reference = f"creative/approvals/{approved.approval_id}.json"
    approval_path = storage.resolve(approval_reference)
    original_bytes = approval_path.read_bytes()
    original = approved.model_dump(mode="json")
    for corrupt_record, message in (
        ([], "must be a JSON object"),
        ({**original, "approval_id": "approval-" + "f" * 32}, "inconsistent"),
        ({**original, "episode_id": "another-episode"}, "inconsistent"),
        ({**original, "content_sha256": "f" * 64}, "inconsistent"),
        ({**original, "content_sha256": "bad"}, "Could not verify"),
    ):
        approval_path.write_text(json.dumps(corrupt_record), encoding="utf-8")
        with pytest.raises(PersistenceError, match=message):
            approvals.status(revision.revision_id)
    approval_path.write_bytes(original_bytes)
    storage.publish_json("creative/approvals/readme.json", {})
    assert approvals.status(revision.revision_id) == approved
    manifest = storage.read_json(f"creative/revisions/{child.revision_id}/sources.json")
    corrupt = storage.resolve(manifest["sources"][0]["document_reference"])
    corrupt.write_bytes(b"{}")
    with pytest.raises(PersistenceError):
        approvals.approve(
            child.revision_id, expected_content_sha256=child.content_sha256, confirm=True
        )
    assert fake.generate.await_count == 4


def test_storyboard_cli_uses_real_local_stores_with_a_fake_provider(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    from ai_film_studio.interfaces.cli_runtime import run_cli
    from ai_film_studio.storyboard.bootstrap import StoryboardFactory

    module = import_module("ai_film_studio.storyboard.interfaces.cli")
    settings = StoryboardSettings()
    fake = AsyncMock()
    fake.discover_model.return_value = ModelIdentity(
        provider_name="fake",
        provider_version="1.0",
        model_name=settings.model,
        model_digest=settings.model_digest,
    )
    fake.list_loaded_models.return_value = ()
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in [*OUTPUTS, OUTPUTS[-1]]
    ]
    state = tmp_path / "appdata"
    project = tmp_path / "project"
    state.mkdir()
    project.mkdir()
    factory = StoryboardFactory(local_appdata=str(state), provider_factory=lambda _: fake)
    monkeypatch.setattr(module, "_factory", lambda: factory)
    (project / "brief.json").write_text(json.dumps(BRIEF), encoding="utf-8")
    root = ["--project-root", str(project)]

    def command(*args):
        assert run_cli(["storyboard", *args, *root]) == 0
        return json.loads(capsys.readouterr().out)

    assert command("validate", "brief.json")["valid"]
    assert command("validate", str(project / "brief.json"))["type"] == "EpisodeBrief"
    generated = command("generate", "brief.json")
    revision = generated["revision"]
    revision_id = revision["revision_id"]
    revision_path = project / revision["content_reference"]
    original_bytes = revision_path.read_bytes()
    expected = ["--expected-content-sha256", revision["content_sha256"]]
    assert command("validate", revision["content_reference"])["valid"]
    inspected = command("inspect", revision_id)
    assert inspected["approval"] is None
    for source in inspected["sources"]["sources"]:
        assert command("validate", source["document_reference"])["valid"]
    job = generated["job"]
    assert command("inspect", job["job_id"])["execution"]["execution_id"] == job["execution_id"]
    assert command("inspect", job["execution_id"])["committed_revision_id"] == revision_id
    assert command("approve", revision_id, *expected, "--confirm")["revision_id"] == revision_id
    assert command("inspect", revision_id)["approval"]["revision_id"] == revision_id
    edited = command("edit", revision_id, revision["content_reference"], *expected)
    assert edited["parent_revision_id"] == revision_id
    regenerated = command("regenerate-shot", revision_id, "shot-001", *expected)
    assert regenerated["revision"]["parent_revision_id"] == revision_id
    assert revision_path.read_bytes() == original_bytes
    assert run_cli(["storyboard", "resume", generated["job"]["job_id"], *root]) == 4
    capsys.readouterr()
    assert run_cli(["storyboard", "recover-resources"]) == 2
    capsys.readouterr()
    assert run_cli(["storyboard", "inspect", "unknown", *root]) == 2
    assert run_cli(["storyboard", "validate", str(tmp_path / "outside.json"), *root]) == 2
    (project / "unsupported.json").write_text("{}", encoding="utf-8")
    assert run_cli(["storyboard", "validate", "unsupported.json", *root]) == 2
    assert fake.generate.await_count == 5


@pytest.mark.parametrize("boundary", ["accepted_index", "progress", "cache"])
def test_resume_at_ordered_stage_publication_boundaries(
    tmp_path: Path, monkeypatch, boundary: str
) -> None:
    fake = AsyncMock()
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in [OUTPUTS[0], *(OUTPUTS if boundary == "accepted_index" else OUTPUTS[1:])]
    ]
    generation = service(tmp_path, fake)
    replace = ProjectStorage.replace_json
    failed = False

    def fail_once(storage, reference, record):
        nonlocal failed
        target = (
            (boundary == "accepted_index" and reference.endswith("accepted-stages.json"))
            or (
                boundary == "progress"
                and "story-outline" in getattr(record, "accepted_stage_ids", ())
                and getattr(record, "status", None) is JobStatus.GENERATING
            )
            or (boundary == "cache" and reference.startswith(".storyboard/cache/"))
        )
        if target and not failed:
            failed = True
            raise PersistenceError("Injected stage publication interruption.")
        return replace(storage, reference, record)

    with monkeypatch.context() as interrupted:
        interrupted.setattr(ProjectStorage, "replace_json", fail_once)
        with pytest.raises(PersistenceError):
            asyncio.run(generation.generate(BRIEF))

    jobs_dir = tmp_path / "project" / ".storyboard" / "jobs"
    job_id = next(jobs_dir.iterdir()).name
    result = asyncio.run(generation.resume(job_id))
    assert result.job.status is JobStatus.COMPLETED
    assert result.job.prior_execution_id is not None
    assert fake.generate.await_count == (5 if boundary == "accepted_index" else 4)


def test_visual_retry_has_actionable_field_feedback_without_replacing_source(
    tmp_path: Path,
) -> None:
    fake = AsyncMock()
    oversized = {
        "results": [{**OUTPUTS[-1]["results"][0], "composition": "x" * 241}],
    }
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in [*OUTPUTS[:-1], oversized, OUTPUTS[-1]]
    ]
    result = asyncio.run(service(tmp_path, fake).generate(BRIEF))
    assert result.job.status is JobStatus.COMPLETED
    rejected, corrected = [call.args[0] for call in fake.generate.await_args_list[-2:]]
    original_source = json.loads(rejected.messages[1].content)
    corrected_source = json.loads(corrected.messages[1].content)
    feedback = corrected_source.pop("correction")
    assert "composition" in feedback and "240" in feedback
    assert corrected_source == original_source


@pytest.mark.parametrize("failure_kind", ["timeout", "transport", "outer_limit", "cancelled"])
def test_terminal_request_failures_preserve_attempt_evidence_without_retry(
    tmp_path: Path, failure_kind: str
) -> None:
    from ai_film_studio.storyboard.domain.errors import (
        ProviderStateUncertain,
        ProviderTimeout,
        ProviderUnavailable,
        ResponseTooLarge,
    )

    fake = AsyncMock()
    if failure_kind == "cancelled":
        error: BaseException = asyncio.CancelledError()
        expected = "cancelled"
    else:
        expected, cause = {
            "timeout": ("timeout", ProviderTimeout("Deadline")),
            "transport": ("transport_failure", ProviderUnavailable("Connection")),
            "outer_limit": ("response_too_large", ResponseTooLarge("Envelope")),
        }[failure_kind]
        error = ProviderStateUncertain("Completion is unknown.")
        error.__cause__ = cause
    fake.generate.side_effect = error
    generation = service(tmp_path, fake)
    with pytest.raises(type(error)):
        asyncio.run(generation.generate(BRIEF))
    fake.generate.assert_awaited_once()
    project = tmp_path / "project"
    persisted = next((project / ".storyboard" / "attempts").glob("attempt-*.json"))
    evidence = json.loads(persisted.read_text(encoding="utf-8"))
    assert evidence["outcome"] == expected
    assert evidence["provider_state_uncertain"]


@pytest.mark.parametrize("boundary", ["none", "reservation", "child", "finalize"])
def test_narrative_edit_rebuilds_sources_and_retries_same_child(
    tmp_path: Path, monkeypatch, boundary: str
) -> None:
    from concurrent.futures import ThreadPoolExecutor
    from copy import deepcopy
    from threading import Event

    from pydantic import ValidationError

    from ai_film_studio.storyboard.application.content_identity import content_sha256
    from ai_film_studio.storyboard.domain.errors import (
        CreativeValidationError,
        ProtectedOutputError,
        ResourceBusyError,
    )
    from ai_film_studio.storyboard.infrastructure.narrative_editing import NarrativeEditor
    from ai_film_studio.storyboard.infrastructure.revision_approval import RevisionApproval
    from ai_film_studio.storyboard.infrastructure.revision_repository import RevisionRepository

    fake = AsyncMock()
    fake.generate.side_effect = [
        GenerationResponse(content=json.dumps(value).encode(), done_reason="stop")
        for value in OUTPUTS
    ]
    generated = asyncio.run(service(tmp_path, fake).generate(BRIEF))
    parent = generated.revision
    storage = ProjectStorage(tmp_path / "project")
    repo = RevisionRepository(storage)
    original = repo.read_revision(parent.revision_id)
    _, outline, allocation, screenplay, _ = repo.read_inputs(original.sources)
    payload = {
        "schema_version": "1.0",
        "outline": {
            "logline": "A warning arrives.",
            "synopsis": "The warning light begins to flash.",
            "beats": [beat.model_dump(mode="json") for beat in outline.story_beats],
        },
        "scene_purposes": [
            {"scene_id": scene.scene_id, "scene_purpose": "Show the warning."}
            for scene in allocation.scenes
        ],
        "scenes": [
            {
                "scene_id": scene.scene_id,
                "action": "The warning light flashes.",
                "emotional_state": "Uneasy",
                "speech": [
                    {
                        "speech_id": "new-line",
                        "kind": "narration",
                        "speaker_id": None,
                        "source": "voiceover",
                        "text": "A warning arrives.",
                    }
                ],
            }
            for scene in allocation.scenes
        ],
        "visuals": [],
    }
    editor = NarrativeEditor(storage, ResourceCoordinator(tmp_path / "shared"))
    inputs = {
        "expected_content_sha256": parent.content_sha256,
        "operation_id": "edit-" + "a" * 32,
    }
    coordinator = ResourceCoordinator(None)
    approval = RevisionApproval(storage, coordinator)
    approved = approval.approve(
        parent.revision_id, expected_content_sha256=parent.content_sha256, confirm=True
    )
    with coordinator.project_lock(storage.root), pytest.raises(ResourceBusyError):
        editor.edit(parent.revision_id, payload, **inputs)

    if boundary == "none":
        with pytest.raises(ProtectedOutputError, match="parent content hash"):
            editor.edit(
                parent.revision_id, payload, **{**inputs, "expected_content_sha256": "f" * 64}
            )
        unchanged = {
            **payload,
            "outline": {
                "logline": outline.logline,
                "synopsis": outline.synopsis,
                "beats": payload["outline"]["beats"],
            },
            "scene_purposes": [
                item.model_dump(mode="json", include={"scene_id", "scene_purpose"})
                for item in allocation.scenes
            ],
            "scenes": [
                item.model_dump(
                    mode="json", include={"scene_id", "action", "emotional_state", "speech"}
                )
                for item in screenplay.scenes
            ],
        }
        with pytest.raises(CreativeValidationError, match="change canonical creative content"):
            editor.edit(parent.revision_id, unchanged, **inputs)
        visual = original.storyboard.shots[0].model_dump(
            mode="json", include={"shot_id", "visual_prompt", "composition", "camera_motion"}
        )
        with pytest.raises(CreativeValidationError, match="unique existing shot"):
            editor.edit(parent.revision_id, {**payload, "visuals": [visual, visual]}, **inputs)
        for field, value, error in (
            ("scene_id", "changed", CreativeValidationError),
            ("duration_frames", 240, ValidationError),
        ):
            invalid = deepcopy(payload)
            invalid["scenes"][0][field] = value
            with pytest.raises(error):
                editor.edit(parent.revision_id, invalid, **inputs)
        for changes, message in (
            ({"text": "word " * 25}, "capacity"),
            (
                {"kind": "dialogue", "speaker_id": "unknown", "source": "live_character"},
                "unknown speaker",
            ),
        ):
            invalid = deepcopy(payload)
            invalid["scenes"][0]["speech"][0].update(changes)
            with pytest.raises(CreativeValidationError, match=message):
                editor.edit(parent.revision_id, invalid, **inputs)

    if boundary != "none":

        def interrupt(*_args):
            raise PersistenceError("Injected interruption")

        with monkeypatch.context() as stopped:
            if boundary == "reservation":
                stopped.setattr(ProjectStorage, "publish_directory", interrupt)
            elif boundary == "child":
                stopped.setattr(RevisionRepository, "publish_prepared", interrupt)
            else:
                stopped.setattr(ProjectStorage, "replace_json", interrupt)
            with pytest.raises(PersistenceError):
                editor.edit(parent.revision_id, payload, **inputs)
        revisions = storage.root / "creative" / "revisions"
        assert len(list(revisions.iterdir())) == (2 if boundary == "finalize" else 1)

    if boundary == "none":
        entered = Event()
        release = Event()
        publish = ProjectStorage.publish_directory

        def pause_reservation(storage, reference, files):
            if reference.startswith(".storyboard/narrative-edits/"):
                entered.set()
                assert release.wait(10)
            return publish(storage, reference, files)

        with monkeypatch.context() as concurrent:
            concurrent.setattr(ProjectStorage, "publish_directory", pause_reservation)
            with ThreadPoolExecutor(max_workers=1) as pool:
                active = pool.submit(editor.edit, parent.revision_id, payload, **inputs)
                try:
                    assert entered.wait(10)
                    with pytest.raises(ResourceBusyError):
                        editor.edit(parent.revision_id, payload, **inputs)
                finally:
                    release.set()
                child = active.result(timeout=10)
    else:
        child = editor.edit(parent.revision_id, payload, **inputs)
    assert editor.edit(parent.revision_id, payload, **inputs) == child
    result = repo.read_revision(child.revision_id)
    assert child.parent_revision_id == parent.revision_id
    assert child.origin.value == "manually_edited"
    assert result.storyboard.scenes[0].action == "The warning light flashes."
    assert result.storyboard.shots[0].speech[0].text == "A warning arrives."
    assert (
        result.storyboard.shots[0].duration_frames == original.storyboard.shots[0].duration_frames
    )
    assert repo.read_revision(parent.revision_id) == original
    assert approval.status(parent.revision_id) == approved
    assert approval.status(child.revision_id) is None
    assert child.content_sha256 == content_sha256(result.storyboard)
    assert child.source_manifest_sha256 == content_sha256(result.sources)
    assert result.sources.sources[0] == original.sources.sources[0]
    evidence = storage.read_json(child.provenance_references[-1])
    assert evidence["authorship"] == "human"
    assert evidence["child_revision_id"] == child.revision_id
    if boundary == "none":
        from ai_film_studio.interfaces.cli_runtime import run_cli
        from ai_film_studio.storyboard.application.narrative_edit import NarrativeEditRequest

        assert content_sha256(NarrativeEditRequest.model_validate(payload)) == content_sha256(
            payload
        )
        previous_location = outline.locations[0].location_id
        location = outline.locations[0].model_dump(mode="json")
        location.update(location_id="corrected-location", name="Observatory")
        inventory = {
            "locations": [location],
            "characters": [],
            "location_remap": {previous_location: "corrected-location"},
            "character_remap": {entry.character_id: None for entry in outline.characters},
        }
        corrections = {**inputs, "operation_id": "edit-" + "b" * 32}
        invalid = {**inventory, "location_remap": {previous_location: "missing-location"}}
        with pytest.raises(CreativeValidationError, match="unknown location"):
            editor.edit(parent.revision_id, {**payload, "inventory": invalid}, **corrections)
        corrected_payload = {**payload, "inventory": inventory}
        corrected = editor.edit(parent.revision_id, corrected_payload, **corrections)
        assert editor.edit(parent.revision_id, corrected_payload, **corrections) == corrected
        storyboard = repo.read_revision(corrected.revision_id).storyboard
        assert storyboard.locations[0].name == "Observatory"
        assert storyboard.characters == ()
        assert all(
            item.location_id == "corrected-location" and not item.character_ids
            for item in (*storyboard.scenes, *storyboard.shots)
        )
        assert [(shot.shot_id, shot.duration_frames) for shot in storyboard.shots] == [
            (shot.shot_id, shot.duration_frames) for shot in original.storyboard.shots
        ]
        assert approval.status(corrected.revision_id) is None

        request = storage.root / "narrative-request.json"
        request.write_text(json.dumps(payload), encoding="utf-8")
        assert (
            run_cli(
                [
                    "storyboard",
                    "edit-narrative",
                    parent.revision_id,
                    request.name,
                    "--project-root",
                    str(storage.root),
                    "--expected-content-sha256",
                    parent.content_sha256,
                    "--operation-id",
                    inputs["operation_id"],
                ]
            )
            == 0
        )
        intent_ref = child.provenance_references[-1].replace("evidence", "intent")
        intent = storage.read_json(intent_ref)
        storage.replace_json(intent_ref, {**intent, "evidence_sha256": "f" * 64})
        with pytest.raises(ProtectedOutputError, match="reservation disagrees"):
            editor.edit(parent.revision_id, payload, **inputs)
        storage.replace_json(intent_ref, intent)
    changed = deepcopy(payload)
    changed["scenes"][0]["action"] = "A different action."
    with pytest.raises(ProtectedOutputError, match="different inputs"):
        editor.edit(parent.revision_id, changed, **inputs)
    request_path = storage.resolve(child.provenance_references[-1].replace("evidence", "request"))
    request_path.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(PersistenceError, match="does not match its operation"):
        repo.read_revision(child.revision_id)
    with pytest.raises(PersistenceError, match="disagrees with the operation"):
        editor.edit(parent.revision_id, payload, **inputs)
