"""Recover a committed revision from its durable publication intent."""

from importlib import import_module
from pathlib import Path

import pytest

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.creative_assembly import assemble_creative_storyboard
from ai_film_studio.storyboard.application.operational_records import (
    PublicationIntent,
    SourceManifest,
)
from ai_film_studio.storyboard.application.scene_mapping import map_scene_allocation
from ai_film_studio.storyboard.application.shot_planner import build_shot_plan
from ai_film_studio.storyboard.domain.creative_storyboard import CreativeRevision
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import PersistenceError, ProtectedOutputError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft
from ai_film_studio.storyboard.domain.shot_plan import VisualEnrichment
from ai_film_studio.storyboard.domain.story_outline import StoryOutline
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

JOB = "job-" + "a" * 32
EXECUTION = "exec-" + "b" * 32


def repository(root: Path):
    module = import_module("ai_film_studio.storyboard.infrastructure.revision_repository")
    return module.RevisionRepository(ProjectStorage(root))


def test_publication_reservation_is_idempotent_and_bound_to_source_hash(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    intent = repo.reserve(JOB, EXECUTION, content_sha256="a" * 64, source_manifest_sha256="b" * 64)
    assert isinstance(intent, PublicationIntent)
    assert (
        repo.reserve(JOB, EXECUTION, content_sha256="a" * 64, source_manifest_sha256="b" * 64)
        == intent
    )
    with pytest.raises(ProtectedOutputError):
        repo.reserve(JOB, EXECUTION, content_sha256="a" * 64, source_manifest_sha256="c" * 64)
    assert repo.read_intent(EXECUTION) == intent


def test_current_execution_cannot_rewrite_another_jobs_reservation(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    original = repo.reserve(
        JOB, EXECUTION, content_sha256="a" * 64, source_manifest_sha256="b" * 64
    )
    with pytest.raises(ProtectedOutputError):
        repo.reserve(
            "job-" + "f" * 32, EXECUTION, content_sha256="a" * 64, source_manifest_sha256="b" * 64
        )
    assert repo.read_intent(EXECUTION) == original


def test_recovery_rejects_an_intent_copied_from_another_execution(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    original = repo.reserve(
        JOB, EXECUTION, content_sha256="a" * 64, source_manifest_sha256="b" * 64
    )
    copied = original.model_copy(update={"execution_id": "exec-" + "d" * 32})
    module = import_module("ai_film_studio.storyboard.infrastructure.revision_repository")
    ProjectStorage(tmp_path).replace_json(module._intent_reference(EXECUTION), copied)
    with pytest.raises(PersistenceError, match="references a different execution"):
        repo.recover_committed(original)


def test_recovery_rejects_an_altered_reservation(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    original = repo.reserve(
        JOB, EXECUTION, content_sha256="a" * 64, source_manifest_sha256="b" * 64
    )
    altered = original.model_copy(update={"content_sha256": "d" * 64})
    with pytest.raises(ProtectedOutputError, match="differs from stored evidence"):
        repo.recover_committed(altered)
    assert repo.read_intent(EXECUTION) == original


def test_crash_after_publication_reuses_the_only_committed_revision(
    tmp_path: Path, monkeypatch
) -> None:
    store = ProjectStorage(tmp_path)
    repo = repository(tmp_path)
    episode = {"schema_version": "1.0", "episode_id": "pilot", "language": "en"}
    brief = EpisodeBrief.model_validate(
        {
            **episode,
            "title": "Signal",
            "premise": "A light turns on.",
            "genre": "Drama",
            "tone": "Tense",
            "target_duration_frames": 120,
            "target_shot_count": 1,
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
                    "speech": [],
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
                    "shot_id": "shot-001",
                    "composition": "Wide shot",
                    "visual_prompt": "A remote radio hut illuminated in the middle of a storm.",
                    "camera_motion": "static",
                }
            )
        ],
        **hashes,
    )
    revision_id = "rev-" + "c" * 32
    entries = []
    for kind, source in zip(
        ("episode_brief", "story_outline", "scene_allocation", "screenplay", "shot_plan"),
        (brief, outline, allocation, screenplay, plan),
        strict=True,
    ):
        reference = f".storyboard/stages/{EXECUTION}/{kind.replace('_', '-')}/content.json"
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
            "episode_id": "pilot",
            "revision_id": revision_id,
            "sources": entries,
        }
    )
    intent = repo.reserve(
        JOB,
        EXECUTION,
        revision_id=revision_id,
        content_sha256=content_sha256(story),
        source_manifest_sha256=content_sha256(sources),
    )
    metadata = CreativeRevision.model_validate(
        {
            "schema_version": "1.0",
            "episode_id": "pilot",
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

    def interruption(*_args) -> None:
        raise PersistenceError("Simulated interruption after immutable publication.")

    with monkeypatch.context() as stopped:
        stopped.setattr(ProjectStorage, "replace_json", interruption)
        with pytest.raises(PersistenceError):
            repo.publish(intent, metadata, story, sources)

    assert repo.read_intent(EXECUTION).status == "reserved"
    recovered = repo.recover_committed(intent)
    assert recovered.storyboard == story
    assert repo.read_intent(EXECUTION).status == "published"
    assert repo.publish(intent, metadata, story, sources) == recovered
    assert [path.name for path in (tmp_path / "creative" / "revisions").iterdir()] == [revision_id]

    with pytest.raises(ProtectedOutputError, match="reserved publication identity"):
        repo.publish(
            intent, metadata.model_copy(update={"content_sha256": "d" * 64}), story, sources
        )
    revision_root = tmp_path / "creative" / "revisions" / revision_id
    revision_root.rename(revision_root.with_name("missing"))
    with pytest.raises(PersistenceError, match="Recorded published revision is missing"):
        repo.recover_committed(intent)
