"""Recovery verifies observations and preserves the prior uncertainty."""

import asyncio
import json
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError
from referencing import Registry, Resource

from ai_film_studio.storyboard.application.operational_records import (
    FailedResourceRecovery,
    ResourceRecovery,
)
from ai_film_studio.storyboard.application.provider_ports import LoadedModel, ModelIdentity
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.errors import ProviderStateUncertain, ProviderUnavailable
from ai_film_studio.storyboard.infrastructure.model_session import ResourceSession
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    read_shared_json,
    replace_shared_json,
)

SETTINGS = StoryboardSettings()


def contract_validator(name: str) -> Draft202012Validator:
    directory = Path(__file__).resolve().parents[3] / "specs/002-storyboard-engine/contracts"
    schemas = {
        path.name: json.loads(path.read_text(encoding="utf-8-sig"))
        for path in directory.glob("*.schema.json")
    }
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas.values()
    )
    return Draft202012Validator(schemas[f"{name}.schema.json"], registry=registry)


def recover(state: Path, fake, *, restarted: bool = True, quiescent: bool = True):
    module = import_module("ai_film_studio.storyboard.infrastructure.resource_recovery")
    return asyncio.run(
        module.recover_resources(
            ResourceCoordinator(state),
            fake,
            SETTINGS,
            operator_confirmed_restart=restarted,
            operator_confirmed_clients_quiescent=quiescent,
        )
    )


@pytest.fixture
def uncertain(tmp_path: Path):
    fake = AsyncMock()
    fake.discover_model.return_value = ModelIdentity(
        provider_name="fake",
        provider_version="1.0",
        model_name=SETTINGS.model,
        model_digest=SETTINGS.model_digest,
    )
    fake.list_loaded_models.return_value = ()
    replace_shared_json(
        tmp_path,
        "active-session.json",
        {
            "schema_version": "1.0",
            "session_id": "session-" + "a" * 32,
            "execution_id": "exec-" + "a" * 32,
            "provider_endpoint": SETTINGS.endpoint,
            "provider_version": "1.0",
            "model_name": SETTINGS.model,
            "model_digest": SETTINGS.model_digest,
            "owner_process_id": 1,
            "status": "request_in_flight",
            "active_attempt_id": "attempt-" + "b" * 32,
            "created_at": "2026-12-02T12:00:00Z",
            "updated_at": "2026-12-02T12:00:00Z",
            "uncertainty_reason": None,
            "unload_verified": False,
        },
    )
    replace_shared_json(tmp_path, "uncertainty.json", {"reason": "Uncertain"})
    return fake


def test_requires_both_operator_assertions(tmp_path: Path, uncertain) -> None:
    with pytest.raises(ProviderStateUncertain):
        recover(tmp_path, uncertain, quiescent=False)
    uncertain.discover_model.assert_not_awaited()
    assert read_shared_json(tmp_path, "uncertainty.json") is not None


def test_recovery_without_a_session_does_not_contact_provider(tmp_path: Path) -> None:
    fake = AsyncMock()
    with pytest.raises(ProviderStateUncertain) as caught:
        recover(tmp_path, fake)
    assert "requires the prior active session" in str(caught.value.__cause__)
    fake.discover_model.assert_not_awaited()


def test_recovery_rejects_mismatched_saved_model_before_provider_lookup(
    tmp_path: Path, uncertain
) -> None:
    prior = read_shared_json(tmp_path, "active-session.json")
    assert isinstance(prior, dict)
    replace_shared_json(tmp_path, "active-session.json", {**prior, "model_digest": "f" * 64})

    with pytest.raises(ProviderStateUncertain) as caught:
        recover(tmp_path, uncertain)
    assert "Current configuration does not match" in str(caught.value.__cause__)
    uncertain.discover_model.assert_not_awaited()


def test_success_archives_prior_state_before_unblocking(tmp_path: Path, uncertain) -> None:
    evidence = recover(tmp_path, uncertain)
    assert evidence["outcome"] == "resolved"
    assert evidence["loaded_models_count"] == 0
    preserved = next(tmp_path.glob("prior-session-*.json"))
    assert sha256(preserved.read_bytes()).hexdigest() == evidence["prior_session_sha256"]
    session = json.loads(preserved.read_bytes())
    for name, model, value in (
        ("resource-session", ResourceSession, session),
        ("resource-recovery", ResourceRecovery, evidence),
    ):
        validator = contract_validator(name)
        validator.validate(value)
        model.model_validate(value)
        invalid = {**value, "unexpected": True}
        assert not validator.is_valid(invalid)
        with pytest.raises(ValidationError):
            model.model_validate(invalid)
    assert list(tmp_path.glob("prior-uncertainty-*.json"))
    assert read_shared_json(tmp_path, "uncertainty.json") is None
    uncertain.unload_model.assert_not_awaited()
    for inconsistent in ({"loaded_models_count": 1}, {"observed_model_digest": "f" * 64}):
        with pytest.raises(ValidationError, match="matching model identity and zero residency"):
            ResourceRecovery.model_validate({**evidence, **inconsistent})
    with pytest.raises(ProviderStateUncertain) as caught:
        recover(tmp_path, uncertain)
    assert "no unresolved model session" in str(caught.value.__cause__)
    uncertain.discover_model.assert_awaited_once()
    assert [call[0] for call in uncertain.method_calls] == [
        "discover_model",
        "list_loaded_models",
    ]


@pytest.mark.parametrize("issue", ["unavailable", "loaded", "mismatch"])
def test_failed_recovery_keeps_uncertainty(tmp_path: Path, uncertain, issue: str) -> None:
    if issue == "unavailable":
        uncertain.discover_model.side_effect = ProviderUnavailable("Unavailable")
    elif issue == "mismatch":
        uncertain.discover_model.return_value = uncertain.discover_model.return_value.model_copy(
            update={"model_digest": "f" * 64}
        )
    else:
        uncertain.list_loaded_models.return_value = (
            LoadedModel(model_name=SETTINGS.model, model_digest=SETTINGS.model_digest),
        )
    with pytest.raises(ProviderStateUncertain):
        recover(tmp_path, uncertain)
    assert read_shared_json(tmp_path, "uncertainty.json") is not None
    failure = next(tmp_path.glob("recovery-*.json"))
    fields = read_shared_json(tmp_path, failure.name)
    assert isinstance(fields, dict)
    validator = contract_validator("failed-recovery")
    validator.validate(fields)
    FailedResourceRecovery.model_validate(fields)
    invalid = {**fields, "unexpected": True}
    assert not validator.is_valid(invalid)
    with pytest.raises(ValidationError):
        FailedResourceRecovery.model_validate(invalid)
    if issue == "unavailable":
        assert fields["provider_version"] is None
        assert fields["observed_model_digest"] is None
        assert fields["loaded_models_count"] is None
    uncertain.unload_model.assert_not_awaited()
