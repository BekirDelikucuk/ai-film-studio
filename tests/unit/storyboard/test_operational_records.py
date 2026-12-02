"""Validate exact operational identities and cross-field invariants."""

from importlib import import_module

import pytest
from pydantic import ValidationError


def models():
    return import_module("ai_film_studio.storyboard.application.operational_records")


def intent(**changes: object) -> dict[str, object]:
    return {
        "schema_version": "1.0",
        "canonicalization_version": "1.0",
        "stage_kind": "shot_plan",
        "stage_schema_version": "1.0",
        "input_content_sha256": "a" * 64,
        "dependency_content_sha256": ["b" * 64],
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


def test_deterministic_generation_identity_records_explicit_nulls() -> None:
    record = models().GenerationIdentity.model_validate(intent())
    assert record.model_dump(mode="json") == intent()
    assert len(record.generation_key()) == 64


@pytest.mark.parametrize(
    "changes",
    [
        {"provider_name": "ollama"},
        {"stage_kind": "story_outline"},
        {"partition_ids": ["scene-1", "scene-1"]},
    ],
)
def test_intent_rejects_incompatible_fields(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        models().GenerationIdentity.model_validate(intent(**changes))


def test_source_manifest_requires_the_approved_order() -> None:
    kinds = ["episode_brief", "story_outline", "scene_allocation", "screenplay", "shot_plan"]
    payload = {
        "schema_version": "1.0",
        "revision_id": "rev-" + "a" * 32,
        "episode_id": "pilot",
        "sources": [
            {
                "kind": kind,
                "document_reference": f".storyboard/content/{kind}.json",
                "content_sha256": "a" * 64,
            }
            for kind in kinds
        ],
    }
    assert len(models().SourceManifest.model_validate(payload).sources) == 5
    payload["sources"].reverse()
    with pytest.raises(ValidationError):
        models().SourceManifest.model_validate(payload)


def test_provider_intent_hash_changes_with_prompt_schema_and_model() -> None:
    payload = intent(
        stage_kind="story_outline",
        provider_name="ollama",
        provider_version="1.0",
        model_digest="a" * 64,
        prompt_version="outline-1.0",
        prompt_template_sha256="b" * 64,
        output_schema_sha256="c" * 64,
        effective_options={
            "num_ctx": 4096,
            "num_predict": 512,
            "temperature": 0.2,
            "seed": 42,
            "keep_alive_seconds": 120,
        },
    )
    baseline = models().GenerationIdentity.model_validate(payload)
    for field in ("model_digest", "prompt_template_sha256", "output_schema_sha256"):
        changed = models().GenerationIdentity.model_validate({**payload, field: "d" * 64})
        assert changed.generation_key() != baseline.generation_key()


def test_attempt_records_preserve_only_observed_metrics_and_bound_diagnostics() -> None:
    payload = {
        "attempt_id": "attempt-" + "a" * 32,
        "execution_id": "exec-" + "b" * 32,
        "stage_id": "outline",
        "attempt_number": 1,
        "started_at": "2026-12-02T12:00:00Z",
        "completed_at": "2026-12-02T12:00:01Z",
        "outcome": "accepted",
        "effective_options": {
            "num_ctx": 4096,
            "num_predict": 512,
            "temperature": 0.2,
            "seed": 42,
            "keep_alive_seconds": 120,
        },
        "response_sha256": "a" * 64,
        "response_byte_count": 25,
        "validation_errors": [],
        "provider_metrics": {"eval_count": 14},
        "provider_state_uncertain": False,
        "request_identity_sha256": "b" * 64,
        "diagnostic_reference": None,
        "diagnostic_truncated": False,
    }
    attempt = models().GenerationAttempt.model_validate(payload)
    assert attempt.model_dump(mode="json")["provider_metrics"] == {"eval_count": 14}
    with pytest.raises(ValidationError):
        models().GenerationAttempt.model_validate({**payload, "provider_state_uncertain": True})
    with pytest.raises(ValidationError, match="must not precede"):
        models().GenerationAttempt.model_validate(
            {**payload, "completed_at": "2026-12-02T11:59:59Z"}
        )
    for changes in ({"response_sha256": None}, {"validation_errors": ["Unexpected error"]}):
        with pytest.raises(ValidationError, match="require a verified response"):
            models().GenerationAttempt.model_validate({**payload, **changes})
    with pytest.raises(ValidationError):
        models().GenerationAttempt.model_validate(
            {
                **payload,
                "outcome": "rejected",
                "validation_errors": ["\u00e9" * 1025],
            }
        )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"prior_execution_id": "exec-" + "a" * 32}, "Invalid execution chronology"),
        ({"updated_at": "2026-12-02T11:59:59Z"}, "Invalid execution chronology"),
        ({"accepted_stage_ids": ["outline", "outline"]}, "stage identities must be unique"),
        ({"attempt_ids": ["attempt-" + "a" * 32] * 2}, "Attempt identities must be unique"),
        ({"committed_revision_id": None}, "require a committed revision"),
        ({"resource_state": "uncertain"}, "resolved resources"),
    ],
)
def test_completed_job_rejects_inconsistent_execution_evidence(
    change: dict[str, object], message: str
) -> None:
    payload = {
        "schema_version": "1.0",
        "job_id": "job-" + "a" * 32,
        "episode_id": "episode",
        "execution_id": "exec-" + "a" * 32,
        "prior_execution_id": None,
        "brief_content_sha256": "a" * 64,
        "status": "completed",
        "accepted_stage_ids": ["outline"],
        "attempt_ids": ["attempt-" + "a" * 32],
        "resource_state": "released",
        "created_at": "2026-12-02T12:00:00Z",
        "updated_at": "2026-12-02T12:00:01Z",
        "error": None,
        "committed_revision_id": "rev-" + "a" * 32,
    }
    assert models().GenerationJob.model_validate(payload).committed_revision_id
    with pytest.raises(ValidationError, match=message):
        models().GenerationJob.model_validate({**payload, **change})


def test_history_rejects_incorrect_latest_identity() -> None:
    execution_id = "exec-" + "a" * 32
    payload = {
        "schema_version": "1.0",
        "job_id": "job-" + "a" * 32,
        "episode_id": "episode",
        "brief_content_sha256": "a" * 64,
        "brief_reference": ".storyboard/jobs/episode-brief.json",
        "executions": [
            {"execution_id": execution_id, "record_reference": ".storyboard/executions/a.json"}
        ],
        "latest_execution_id": execution_id,
        "created_at": "2026-12-02T12:00:00Z",
        "updated_at": "2026-12-02T12:00:00Z",
    }
    assert models().JobHistory.model_validate(payload).latest_execution_id == execution_id
    with pytest.raises(ValidationError):
        models().JobHistory.model_validate({**payload, "latest_execution_id": "exec-" + "b" * 32})
    with pytest.raises(ValidationError, match="unique"):
        models().JobHistory.model_validate({**payload, "executions": payload["executions"] * 2})
