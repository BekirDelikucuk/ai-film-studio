"""Operator-assisted recovery of an unresolved local model session."""

from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from ai_film_studio.storyboard.application.operational_records import (
    FailedResourceRecovery,
    ResourceRecovery,
)
from ai_film_studio.storyboard.application.provider_ports import LanguageModelProvider
from ai_film_studio.storyboard.config import StoryboardSettings
from ai_film_studio.storyboard.domain.errors import ProviderStateUncertain
from ai_film_studio.storyboard.domain.json_codec import decode_json
from ai_film_studio.storyboard.infrastructure.model_session import (
    ACTIVE_SESSION,
    UNCERTAINTY,
    ResourceSession,
)
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    archive_shared_json,
    archive_shared_payload,
    clear_shared_record,
    read_shared_payload,
    replace_shared_json,
)


async def recover_resources(
    coordinator: ResourceCoordinator,
    provider: LanguageModelProvider,
    settings: StoryboardSettings,
    *,
    operator_confirmed_restart: bool,
    operator_confirmed_clients_quiescent: bool,
) -> dict[str, object]:
    """Preserve recovery evidence before allowing future inference."""
    settings = StoryboardSettings.model_validate(settings)
    recovery_id = f"recovery-{uuid4().hex}"
    state = coordinator.state_directory
    evidence: dict[str, object] = {
        "schema_version": "1.0",
        "recovery_id": recovery_id,
        "prior_session_id": None,
        "prior_execution_id": None,
        "expected_model_digest": settings.model_digest,
        "observed_model_digest": None,
        "provider_version": None,
        "loaded_models_count": None,
        "operator_confirmed_restart": operator_confirmed_restart is True,
        "operator_confirmed_clients_quiescent": operator_confirmed_clients_quiescent is True,
        "shared_lock_acquired": True,
        "created_at": datetime.now(UTC).isoformat(),
    }
    with coordinator.shared_lock():
        try:
            prior_bytes = read_shared_payload(state, ACTIVE_SESSION)
            uncertainty = read_shared_payload(state, UNCERTAINTY)
            if prior_bytes is None:
                raise ProviderStateUncertain("Recovery requires the prior active session record.")
            prior = ResourceSession.model_validate(decode_json(prior_bytes))
            evidence["prior_session_id"] = prior.session_id
            evidence["prior_execution_id"] = prior.execution_id
            evidence["expected_model_digest"] = prior.model_digest
            if uncertainty is None and prior.status == "released":
                raise ProviderStateUncertain("There is no unresolved model session.")
            if (
                operator_confirmed_restart is not True
                or operator_confirmed_clients_quiescent is not True
            ):
                raise ProviderStateUncertain(
                    "Confirm provider restart and external client quiescence."
                )
            if settings.model_digest != prior.model_digest or settings.model != prior.model_name:
                raise ProviderStateUncertain(
                    "Current configuration does not match the prior model."
                )
            model = await provider.discover_model(prior.model_name, prior.model_digest)
            evidence["provider_version"] = model.provider_version
            evidence["observed_model_digest"] = model.model_digest
            if model.model_digest != prior.model_digest or model.model_name != prior.model_name:
                raise ProviderStateUncertain(
                    "Installed model identity differs from the prior session."
                )
            loaded = await provider.list_loaded_models()
            evidence["loaded_models_count"] = len(loaded)
            if loaded:
                raise ProviderStateUncertain("The provider reports loaded models after restart.")

            archive_shared_payload(state, f"prior-session-{recovery_id}.json", prior_bytes)
            if uncertainty is not None:
                archive_shared_payload(state, f"prior-uncertainty-{recovery_id}.json", uncertainty)
        except Exception as exc:
            diagnostic = (
                str(exc).encode("utf-8", errors="replace")[:2048].decode("utf-8", errors="ignore")
            )
            failure = FailedResourceRecovery.model_validate(
                {**evidence, "error_category": type(exc).__name__, "diagnostic": diagnostic}
            )
            archive_shared_json(state, f"{recovery_id}.json", failure.model_dump(mode="json"))
            raise ProviderStateUncertain(
                "Resource recovery could not verify a safe state."
            ) from exc

        resolved = {
            **evidence,
            "model_name": model.model_name,
            "provider_endpoint": settings.endpoint,
            "prior_session_sha256": sha256(prior_bytes).hexdigest(),
            "outcome": "resolved",
            "diagnostic": "Restart and client quiescence asserted. No models loaded.",
        }
        result = ResourceRecovery.model_validate(resolved).model_dump(mode="json")
        archive_shared_json(state, f"{recovery_id}.json", result)
        released = ResourceSession.model_validate(
            {
                **prior.model_dump(),
                "status": "released",
                "active_attempt_id": None,
                "updated_at": datetime.now(UTC),
                "uncertainty_reason": None,
                "unload_verified": True,
            }
        )
        replace_shared_json(state, ACTIVE_SESSION, released.model_dump(mode="json"))
        clear_shared_record(state, UNCERTAINTY)
        return result
