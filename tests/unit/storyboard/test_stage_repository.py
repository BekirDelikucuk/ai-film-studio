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


def test_archived_visual_identity_cache_and_resume(tmp_path: Path) -> None:
    from ai_film_studio.storyboard.application.content_identity import canonical_json
    from ai_film_studio.storyboard.application.operational_records import AcceptedStage
    from ai_film_studio.storyboard.application.visual_pipeline import (
        VersionedVisualGroup,
        VisualGroup,
    )
    from ai_film_studio.storyboard.infrastructure.execution_stage_store import ExecutionStageStore
    from ai_film_studio.storyboard.infrastructure.job_repository import JobRepository
    from ai_film_studio.storyboard.infrastructure.revision_repository import AcceptedStageIndex
    from ai_film_studio.storyboard.prompts.proposal_schemas import build_proposal_schema
    from ai_film_studio.storyboard.prompts.registry import get_prompt

    fixture = Path(__file__).parents[2] / "fixtures/storyboard/legacy-visual-stage.json"
    archived = json.loads(fixture.read_bytes())
    storage = ProjectStorage(tmp_path)
    for reference, payload in archived.items():
        storage.publish_json(reference, payload)
    artifact_ref, artifact = next(
        (name, data) for name, data in archived.items() if name.endswith("/stage-artifact.json")
    )
    old = GenerationProvenance.model_validate(archived[artifact["provenance_reference"]])
    kind = StageKind.VISUAL_ENRICHMENT
    identity = GenerationIdentity(
        schema_version="1.0",
        canonicalization_version="1.0",
        stage_kind=kind,
        stage_schema_version=old.output_schema_version,
        input_content_sha256=old.input_content_sha256,
        dependency_content_sha256=old.dependency_content_sha256,
        provider_name=old.provider_name,
        provider_version=old.provider_version,
        model_digest=old.model_digest,
        prompt_version=old.prompt_version,
        prompt_template_sha256=content_sha256(get_prompt(kind).messages({})[0].content),
        output_schema_sha256=content_sha256(build_proposal_schema(kind, group_count=1)),
        effective_options=old.effective_options,
        partition_ids=("shot-001",),
        algorithm_version="1.0",
    )
    assert identity.generation_key() == artifact["generation_key_sha256"]
    current = identity.model_copy(update={"algorithm_version": "1.1"})
    assert current.generation_key() != identity.generation_key()
    accepted = AcceptedStage(
        stage_id=old.stage_id,
        source_execution_id=old.execution_id,
        artifact_reference=artifact_ref,
        generation_key_sha256=identity.generation_key(),
        content_sha256=old.output_content_sha256,
    )
    stages = repository(tmp_path)
    visual = stages.read_stage(accepted, kind, VisualGroup)
    assert "schema_version" not in visual.model_dump()
    assert (
        content_sha256(visual) == "371731ad60c8df96f750df9125e74b8fa0ace81d8cff2a947182dd1bdc700d60"
    )
    with pytest.raises(PersistenceError, match="require the versioned"):
        stages.publish_stage(kind, visual, old)
    indices = AcceptedStageIndex(storage, stages)
    indices.record(old.execution_id, accepted, identity, VisualGroup)
    jobs = JobRepository(storage)
    job = jobs.create(brief())
    cached = cache(tmp_path)
    assert cached.lookup(identity, VisualGroup).content == visual
    assert cached.lookup(current, VisualGroup) is None
    changes = (
        {"model_digest": "e" * 64},
        {"prompt_version": "other"},
        {"effective_options": old.effective_options.model_copy(update={"seed": 17})},
    )
    for change in changes:
        incompatible = identity.model_copy(update=change)
        assert cached.lookup(incompatible, VisualGroup) is None
        assert indices.recover(old.execution_id, old.stage_id, incompatible, VisualGroup) is None
    resumed = ExecutionStageStore(
        stages,
        indices,
        jobs,
        cached,
        execution_id=job.execution_id,
        prior_execution_id=old.execution_id,
        use_cache=False,
    )
    assert resumed.reuse(old.stage_id, current, VisualGroup) == visual
    assert resumed.reuse(old.stage_id, current, VisualGroup) == visual
    assert indices.read(job.execution_id).stages == (accepted,)
    assert all(storage.read_bytes(name) == canonical_json(data) for name, data in archived.items())
    with pytest.raises(PersistenceError, match="does not match the requested model"):
        stages.read_stage(accepted, kind, VersionedVisualGroup)
    provenance_path = storage.resolve(artifact["provenance_reference"])
    provenance_path.write_bytes(canonical_json(old.model_copy(update={"algorithm_version": "2.0"})))
    with pytest.raises(PersistenceError, match="Unsupported visual stage"):
        stages.read_stage(accepted, kind, VisualGroup)
    provenance_path.write_bytes(canonical_json(old))
    path = storage.resolve(artifact["document_reference"])
    path.write_bytes(b'{"results":[],"results":[]}')
    with pytest.raises(PersistenceError, match="Invalid project JSON"):
        stages.read_stage(accepted, kind, VisualGroup)
    changed = visual.model_dump(mode="json")
    changed["results"][0]["composition"] = "A different composition."
    path.write_bytes(canonical_json(changed))
    with pytest.raises(PersistenceError, match="hash does not match"):
        resumed.reuse(old.stage_id, current, VisualGroup)
