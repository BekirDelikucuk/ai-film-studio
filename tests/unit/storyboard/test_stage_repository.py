"""Verify scoped immutable stage and attempt evidence."""

import json
from importlib import import_module
from pathlib import Path

import pytest

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.operational_records import (
    CacheIndex,
    GenerationAttempt,
    GenerationIdentity,
    GenerationProvenance,
)
from ai_film_studio.storyboard.domain.enums import StageKind
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import PersistenceError, ProtectedOutputError
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

EXECUTION = "exec-" + "a" * 32


def repository(path: Path):
    module = import_module("ai_film_studio.storyboard.infrastructure.stage_repository")
    return module.StageRepository(ProjectStorage(path))


def brief(title: str = "Pilot") -> EpisodeBrief:
    return EpisodeBrief(
        schema_version="1.0",
        episode_id="pilot",
        title=title,
        premise="A signal arrives.",
        genre="Drama",
        tone="Tense",
        language="en",
        target_duration_frames=120,
        target_shot_count=1,
    )


def provenance(document: EpisodeBrief) -> GenerationProvenance:
    return GenerationProvenance.model_validate(
        {
            "schema_version": "1.0",
            "stage_id": "brief",
            "execution_id": EXECUTION,
            "provider_name": None,
            "provider_version": None,
            "model_name": None,
            "model_digest": None,
            "prompt_version": None,
            "output_schema_version": "1.0",
            "algorithm_version": "1.0",
            "effective_options": None,
            "input_content_sha256": "a" * 64,
            "dependency_content_sha256": [],
            "generation_key_sha256": "b" * 64,
            "output_content_sha256": content_sha256(document),
            "accepted_attempt_id": None,
            "created_at": "2026-12-02T12:00:00Z",
        }
    )


def test_verified_stage_round_trip_and_retry(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    document = brief()
    evidence = provenance(document)
    accepted = repo.publish_stage(StageKind.EPISODE_BRIEF, document, evidence)
    assert accepted.source_execution_id == EXECUTION
    assert repo.read_stage(accepted, StageKind.EPISODE_BRIEF, EpisodeBrief) == document
    assert repo.publish_stage(StageKind.EPISODE_BRIEF, document, evidence) == accepted


def test_immutable_conflict_preserves_prior_artifact(tmp_path: Path) -> None:
    prior = brief()
    different = brief("Different")
    repo = repository(tmp_path)
    accepted = repo.publish_stage(StageKind.EPISODE_BRIEF, prior, provenance(prior))
    with pytest.raises(ProtectedOutputError):
        repo.publish_stage(StageKind.EPISODE_BRIEF, different, provenance(different))
    assert repo.read_stage(accepted, StageKind.EPISODE_BRIEF, EpisodeBrief) == prior


def test_rejects_incomplete_or_incorrectly_scoped_stage(tmp_path: Path) -> None:
    document = brief()
    repo = repository(tmp_path)
    accepted = repo.publish_stage(StageKind.EPISODE_BRIEF, document, provenance(document))

    wrong_execution = accepted.model_copy(update={"source_execution_id": "exec-" + "f" * 32})
    with pytest.raises(PersistenceError):
        repo.read_stage(wrong_execution, StageKind.EPISODE_BRIEF, EpisodeBrief)

    path = tmp_path / ".storyboard" / "provenance" / EXECUTION / "brief.json"
    path.rename(path.with_suffix(".missing"))
    with pytest.raises(PersistenceError):
        repo.read_stage(accepted, StageKind.EPISODE_BRIEF, EpisodeBrief)


@pytest.mark.parametrize(
    ("evidence", "field", "replacement", "message"),
    [
        ("manifest", "stage_id", "alternate", "Stage manifest"),
        ("manifest", "stage_kind", "story_outline", "Stage manifest"),
        ("manifest", "generation_key_sha256", "d" * 64, "Stage manifest"),
        ("manifest", "content_sha256", "d" * 64, "Stage manifest"),
        ("manifest", "document_reference", "alternate.json", "Stage manifest"),
        ("manifest", "provenance_reference", "alternate.json", "Stage manifest"),
        ("provenance", "stage_id", "alternate", "Stage provenance"),
        ("provenance", "execution_id", "exec-" + "d" * 32, "Stage provenance"),
        ("provenance", "generation_key_sha256", "d" * 64, "Stage provenance"),
        ("provenance", "output_content_sha256", "d" * 64, "Stage provenance"),
        ("provenance", "dependency_content_sha256", ["d" * 64], "Stage provenance"),
        ("content", "title", "Altered pilot", "Stage content hash"),
    ],
)
def test_resume_rejects_changed_stage_evidence(
    tmp_path: Path, evidence: str, field: str, replacement: object, message: str
) -> None:
    repo = repository(tmp_path)
    document = brief()
    accepted = repo.publish_stage(StageKind.EPISODE_BRIEF, document, provenance(document))
    manifest = tmp_path / accepted.artifact_reference
    references = json.loads(manifest.read_bytes())
    paths = {
        "manifest": manifest,
        "provenance": tmp_path / references["provenance_reference"],
        "content": tmp_path / references["document_reference"],
    }
    path = paths[evidence]
    payload = json.loads(path.read_bytes())
    payload[field] = replacement
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(PersistenceError, match=message):
        repo.read_stage(accepted, StageKind.EPISODE_BRIEF, EpisodeBrief)


def test_stage_rejects_mismatched_provenance_before_publication(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    with pytest.raises(PersistenceError, match="provenance hash"):
        repo.publish_stage(StageKind.EPISODE_BRIEF, brief(), provenance(brief("Other")))
    assert list(tmp_path.iterdir()) == []


def test_provider_stage_cannot_publish_without_an_accepted_attempt(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    document = brief()
    with pytest.raises(PersistenceError, match="stage generation mode"):
        repo.publish_stage(StageKind.STORY_OUTLINE, document, provenance(document))
    assert list(tmp_path.iterdir()) == []


def test_attempt_preserves_bounded_rejected_bytes_and_truncation(tmp_path: Path) -> None:
    repo = repository(tmp_path)
    attempt = GenerationAttempt.model_validate(
        {
            "attempt_id": "attempt-" + "a" * 32,
            "execution_id": EXECUTION,
            "stage_id": "outline",
            "attempt_number": 1,
            "started_at": "2026-12-02T12:00:00Z",
            "completed_at": "2026-12-02T12:00:01Z",
            "outcome": "rejected",
            "effective_options": {
                "num_ctx": 4096,
                "num_predict": 1024,
                "temperature": 0.7,
                "seed": 42,
                "keep_alive_seconds": 120,
            },
            "response_sha256": "a" * 64,
            "response_byte_count": 3000,
            "validation_errors": ["Invalid output."],
            "provider_metrics": {},
            "provider_state_uncertain": False,
            "request_identity_sha256": "b" * 64,
            "diagnostic_reference": None,
            "diagnostic_truncated": False,
        }
    )
    persisted = repo.record_attempt(attempt, diagnostic=b"x" * 3000)
    assert persisted.diagnostic_truncated
    assert ProjectStorage(tmp_path).read_bytes(persisted.diagnostic_reference) == b"x" * 2048
    with pytest.raises(PersistenceError, match="requires its bounded evidence bytes"):
        repo.record_attempt(persisted)
    with pytest.raises(ProtectedOutputError):
        repo.record_attempt(attempt, diagnostic=b"y" * 3000)


def cache_intent(**changes: object) -> GenerationIdentity:
    return GenerationIdentity.model_validate(
        {
            "schema_version": "1.0",
            "canonicalization_version": "1.0",
            "stage_kind": "episode_brief",
            "stage_schema_version": "1.0",
            "input_content_sha256": "a" * 64,
            "dependency_content_sha256": [],
            "provider_name": None,
            "provider_version": None,
            "model_digest": None,
            "prompt_version": None,
            "prompt_template_sha256": None,
            "output_schema_sha256": None,
            "effective_options": None,
            "partition_ids": [],
            "algorithm_version": "1.0",
            **changes,
        }
    )


def cache(tmp_path: Path):
    module = import_module("ai_film_studio.storyboard.infrastructure.generation_cache")
    return module.GenerationCache(ProjectStorage(tmp_path), repository(tmp_path))


def test_cache_cold_warm_invalidation_and_no_cache(tmp_path: Path) -> None:
    index = cache(tmp_path)
    intent = cache_intent()
    assert index.lookup(intent, EpisodeBrief) is None
    doc = brief()
    metadata = provenance(doc).model_copy(update={"generation_key_sha256": intent.generation_key()})
    accepted = repository(tmp_path).publish_stage(StageKind.EPISODE_BRIEF, doc, metadata)
    index.store(intent, accepted, EpisodeBrief)
    assert index.lookup(intent, EpisodeBrief).content == doc
    assert index.lookup(intent, EpisodeBrief, enabled=False) is None
    assert index.lookup(cache_intent(algorithm_version="1.1"), EpisodeBrief) is None
    assert index.lookup(cache_intent(dependency_content_sha256=["b" * 64]), EpisodeBrief) is None
    assert index.lookup(intent, EpisodeBrief).content == doc


def test_cache_cannot_index_correct_hash_with_incompatible_provenance(tmp_path: Path) -> None:
    index = cache(tmp_path)
    intent = cache_intent()
    document = brief()
    metadata = provenance(document).model_copy(
        update={
            "generation_key_sha256": intent.generation_key(),
            "input_content_sha256": "f" * 64,
        }
    )
    stages = repository(tmp_path)
    accepted = stages.publish_stage(StageKind.EPISODE_BRIEF, document, metadata)
    with pytest.raises(PersistenceError, match="does not match the requested intent"):
        index.store(intent, accepted, EpisodeBrief)
    assert index.lookup(intent, EpisodeBrief) is None
    assert stages.read_stage(accepted, StageKind.EPISODE_BRIEF, EpisodeBrief) == document


def test_cache_quarantines_bad_index_without_touching_revision(tmp_path: Path) -> None:
    index = cache(tmp_path)
    intent = cache_intent()
    doc = brief()
    metadata = provenance(doc).model_copy(update={"generation_key_sha256": intent.generation_key()})
    accepted = repository(tmp_path).publish_stage(StageKind.EPISODE_BRIEF, doc, metadata)
    index.store(intent, accepted, EpisodeBrief)
    storage = ProjectStorage(tmp_path)
    revision = "creative/revisions/rev-id/content.json"
    storage.publish_json(revision, {"protected": True})
    reference = f".storyboard/cache/{intent.generation_key()}.json"
    storage.replace_json(reference, {"artifact_reference": revision})
    assert index.lookup(intent, EpisodeBrief) is None
    assert storage.read_json(revision) == {"protected": True}
    assert list((tmp_path / ".storyboard" / "quarantine").glob("cache-*.json"))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("generation_key_sha256", "f" * 64),
        ("artifact_reference", "creative/revision.json"),
        ("artifact_reference", f".storyboard/elsewhere/{EXECUTION}/brief/stage-artifact.json"),
        ("artifact_reference", f".storyboard/stages/{EXECUTION}/brief/content.json"),
        ("provenance_reference", ".storyboard/provenance/alternate.json"),
        ("accepted_request_sha256", "f" * 64),
    ],
)
def test_cache_rejects_valid_index_with_incompatible_evidence(
    tmp_path: Path, field: str, value: str
) -> None:
    index = cache(tmp_path)
    intent = cache_intent()
    document = brief()
    metadata = provenance(document).model_copy(
        update={"generation_key_sha256": intent.generation_key()}
    )
    stages = repository(tmp_path)
    accepted = stages.publish_stage(StageKind.EPISODE_BRIEF, document, metadata)
    stored = index.store(intent, accepted, EpisodeBrief)
    incompatible = CacheIndex.model_validate({**stored.model_dump(), field: value})
    reference = f".storyboard/cache/{intent.generation_key()}.json"
    ProjectStorage(tmp_path).replace_json(reference, incompatible)

    assert index.lookup(intent, EpisodeBrief) is None
    assert len(list((tmp_path / ".storyboard" / "quarantine").glob("cache-*.json"))) == 1
    assert stages.read_stage(accepted, StageKind.EPISODE_BRIEF, EpisodeBrief) == document


def test_accepted_index_can_reuse_original_execution_evidence(tmp_path: Path) -> None:
    module = import_module("ai_film_studio.storyboard.infrastructure.revision_repository")
    stages = repository(tmp_path)
    index = module.AcceptedStageIndex(ProjectStorage(tmp_path), stages)
    doc = brief()
    intent = cache_intent()
    metadata = provenance(doc).model_copy(update={"generation_key_sha256": intent.generation_key()})
    accepted = stages.publish_stage(StageKind.EPISODE_BRIEF, doc, metadata)
    resumed = "exec-" + "e" * 32
    index.record(resumed, accepted, intent, EpisodeBrief)
    assert index.read(resumed).stages[0].source_execution_id == EXECUTION
    assert index.recover(resumed, "brief", intent, EpisodeBrief).content == doc
    changed = cache_intent(algorithm_version="1.1")
    assert index.recover(resumed, "brief", changed, EpisodeBrief) is None
    other_doc = brief("Another pilot")
    other_metadata = provenance(other_doc).model_copy(
        update={
            "execution_id": "exec-" + "f" * 32,
            "generation_key_sha256": intent.generation_key(),
        }
    )
    other = stages.publish_stage(StageKind.EPISODE_BRIEF, other_doc, other_metadata)
    with pytest.raises(ProtectedOutputError, match="already bound"):
        index.record(resumed, other, intent, EpisodeBrief)
    assert index.recover(resumed, "brief", intent, EpisodeBrief).content == doc

    original = index.read(resumed)
    reference = f".storyboard/executions/{resumed}/accepted-stages.json"
    ProjectStorage(tmp_path).replace_json(
        reference, original.model_copy(update={"execution_id": EXECUTION})
    )
    with pytest.raises(PersistenceError, match="belongs to a different execution"):
        index.read(resumed)


@pytest.mark.parametrize("boundary", ["content.json", "brief.json", "stage-artifact.json"])
def test_interrupted_stage_is_incomplete_until_all_evidence_exists(
    tmp_path: Path,
    monkeypatch,
    boundary: str,
) -> None:
    repo = repository(tmp_path)
    doc = brief()
    evidence = provenance(doc)
    publish = ProjectStorage.publish_bytes

    def interrupt(self, reference, payload):
        if reference.endswith("/" + boundary):
            raise PersistenceError("Injected publication failure.")
        return publish(self, reference, payload)

    with monkeypatch.context() as failed:
        failed.setattr(ProjectStorage, "publish_bytes", interrupt)
        with pytest.raises(PersistenceError):
            repo.publish_stage(StageKind.EPISODE_BRIEF, doc, evidence)
        target = tmp_path / ".storyboard" / "stages" / EXECUTION / "brief" / "stage-artifact.json"
        assert not target.exists()
    accepted = repo.publish_stage(StageKind.EPISODE_BRIEF, doc, evidence)
    assert repo.read_stage(accepted, StageKind.EPISODE_BRIEF, EpisodeBrief) == doc
