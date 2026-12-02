"""Contract tests for the storyboard core."""

import subprocess
import sys
from importlib import import_module

import pytest
from pydantic import ValidationError

from ai_film_studio.domain.enums import CameraMotion
from ai_film_studio.domain.errors import FilmStudioError

PACKAGE = "ai_film_studio.storyboard"


@pytest.mark.parametrize(
    ("name", "values"),
    [
        ("SpeechKind", "dialogue narration"),
        ("SpeechSource", "live_character offscreen_character screen_voice radio_voice voiceover"),
        ("StoryPhase", "beginning development climax resolution cliffhanger"),
        ("RevisionOrigin", "generated manually_edited selectively_regenerated"),
        (
            "AttemptOutcome",
            "accepted rejected transport_failure timeout cancelled "
            "protocol_failure response_too_large",
        ),
        (
            "StageKind",
            "episode_brief story_outline scene_allocation screenplay_group "
            "screenplay shot_plan visual_enrichment creative_storyboard",
        ),
        (
            "JobStatus",
            "pending validating generating assembling verifying completed failed "
            "cancelled resource_blocked",
        ),
        ("ResourceState", "not_acquired owned released uncertain"),
        ("ResourceSessionStatus", "active request_in_flight cleaning_up released uncertain"),
        ("RecoveryOutcome", "resolved rejected"),
    ],
)
def test_enum_values(name: str, values: str) -> None:
    module = import_module(f"{PACKAGE}.domain.enums")
    assert [item.value for item in getattr(module, name)] == values.split()


def test_camera_motion_is_shared() -> None:
    assert import_module(f"{PACKAGE}.domain.enums").CameraMotion is CameraMotion


@pytest.mark.parametrize(
    ("base", "children"),
    [
        (
            "StoryboardError",
            "CreativeValidationError ProviderError ContextCapacityError "
            "RetryExhausted GenerationCancelled ResourceBusyError "
            "PersistenceError StoryboardRecoveryError",
        ),
        (
            "ProviderError",
            "ProviderUnavailable ModelIdentityMismatch ProviderProtocolError "
            "ResponseTooLarge ProviderTimeout ProviderStateUncertain",
        ),
        ("PersistenceError", "ProtectedOutputError"),
    ],
)
def test_error_hierarchy(base: str, children: str) -> None:
    module = import_module(f"{PACKAGE}.domain.errors")
    parent = getattr(module, base)
    assert issubclass(parent, FilmStudioError)
    for child in children.split():
        assert issubclass(getattr(module, child), parent)


def test_settings_defaults() -> None:
    settings = import_module(f"{PACKAGE}.config").StoryboardSettings()
    assert settings.model_dump() == {
        "endpoint": "http://127.0.0.1:11434",
        "model": "llama3.2:latest",
        "model_digest": "a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72",
        "num_ctx": 4096,
        "context_safety_margin": 512,
        "outline_temperature": 0.7,
        "structured_temperature": 0.2,
        "outline_num_predict": 1024,
        "screenplay_num_predict": 1024,
        "visual_num_predict": 512,
        "seed": 42,
        "keep_alive_seconds": 120,
        "parallel_requests": 1,
        "max_attempts": 3,
        "connect_timeout_seconds": 10.0,
        "read_timeout_seconds": 120.0,
        "write_timeout_seconds": 30.0,
        "pool_timeout_seconds": 10.0,
        "request_deadline_seconds": 180.0,
        "discovery_deadline_seconds": 30.0,
        "unload_deadline_seconds": 30.0,
        "execution_deadline_seconds": 1800.0,
        "cleanup_budget_seconds": 30.0,
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("endpoint", "http://localhost:11434"),
        ("endpoint", "http://127.0.0.1:11434/"),
        ("model", "  "),
        ("model_digest", "A" * 64),
        ("model_digest", "a" * 63),
        ("model_digest", "a" * 64 + "\n"),
        ("num_ctx", 4096.0),
        ("num_ctx", 8192),
        ("parallel_requests", True),
        ("parallel_requests", 1.0),
        ("parallel_requests", 2),
        ("seed", False),
        ("seed", "42"),
        ("seed", -1),
        ("seed", 2147483648),
        ("keep_alive_seconds", -1),
        ("keep_alive_seconds", 121),
        ("outline_num_predict", 1025),
        ("screenplay_num_predict", 0),
        ("visual_num_predict", 1025),
        ("context_safety_margin", 0),
        ("context_safety_margin", 3072),
        ("max_attempts", 0),
        ("max_attempts", 4),
        ("outline_temperature", 1.01),
        ("structured_temperature", float("nan")),
        ("structured_temperature", -0.01),
        ("connect_timeout_seconds", True),
        ("read_timeout_seconds", float("inf")),
        ("write_timeout_seconds", 0),
        ("pool_timeout_seconds", "10"),
        ("request_deadline_seconds", 181),
        ("discovery_deadline_seconds", 31),
        ("unload_deadline_seconds", 31),
        ("execution_deadline_seconds", 1801),
        ("cleanup_budget_seconds", 31),
        ("unknown", 1),
    ],
)
def test_settings_reject_invalid_values(field: str, value: object) -> None:
    settings_type = import_module(f"{PACKAGE}.config").StoryboardSettings
    with pytest.raises(ValidationError):
        settings_type(**{field: value})


def test_settings_accept_contract_boundaries() -> None:
    settings_type = import_module(f"{PACKAGE}.config").StoryboardSettings
    settings = settings_type(
        seed=2147483647,
        outline_temperature=0,
        structured_temperature=1,
        keep_alive_seconds=0,
        context_safety_margin=3071,
    )
    assert settings.keep_alive_seconds == 0


def test_settings_are_frozen_and_revalidated() -> None:
    settings_type = import_module(f"{PACKAGE}.config").StoryboardSettings
    settings = settings_type()
    with pytest.raises(ValidationError):
        settings.seed = 0
    invalid = settings.model_copy(update={"seed": False})
    with pytest.raises(ValidationError):
        settings_type.model_validate(invalid)


def test_core_imports_without_network() -> None:
    script = """
from importlib import import_module
from socket import socket
from unittest.mock import patch

def reject_network(*args, **kwargs):
    raise AssertionError("Network access during storyboard core import")

with (
    patch.object(socket, "connect", reject_network),
    patch.object(socket, "connect_ex", reject_network),
    patch("socket.create_connection", reject_network),
    patch("socket.getaddrinfo", reject_network),
):
    for name in ("config", "domain.errors", "domain.enums"):
        import_module(f"ai_film_studio.storyboard.{name}")
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
