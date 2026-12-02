"""Verify the public storyboard commands through the production root CLI."""

from importlib import import_module
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from ai_film_studio.interfaces.cli_runtime import run_cli
from ai_film_studio.storyboard.domain.errors import (
    CreativeValidationError,
    GenerationCancelled,
    ModelIdentityMismatch,
    ProviderStateUncertain,
    ProviderTimeout,
    ProviderUnavailable,
    ResourceBusyError,
    RevisionCommittedError,
)


@pytest.mark.parametrize(
    "command",
    [
        "generate",
        "validate",
        "inspect",
        "edit",
        "edit-narrative",
        "approve",
        "resume",
        "regenerate-shot",
        "recover-resources",
    ],
)
def test_public_command_help(command: str, capsys) -> None:
    import_module("ai_film_studio.storyboard.interfaces.cli")
    assert run_cli(["storyboard", command, "--help"]) == 0
    assert "Usage" in capsys.readouterr().out


def test_validate_rejects_unmanaged_inputs_without_provider(tmp_path: Path, capsys) -> None:
    import_module("ai_film_studio.storyboard.interfaces.cli")
    assert (
        run_cli(["storyboard", "validate", "../brief.json", "--project-root", str(tmp_path)]) == 2
    )
    assert "INVALID_INPUT" in capsys.readouterr().err


@pytest.mark.parametrize(
    "failure,exit_code,label",
    [
        (ProviderUnavailable("Unavailable"), 3, "PROVIDER_UNAVAILABLE"),
        (RevisionCommittedError("rev-" + "a" * 32), 6, "REVISION_COMMITTED"),
    ],
)
def test_exit_mapping_is_specific_to_storyboard(
    failure: Exception, exit_code: int, label: str
) -> None:
    module = import_module("ai_film_studio.storyboard.interfaces.cli")
    assert module.classify_storyboard_error(failure)[0:2] == (exit_code, label)


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (GenerationCancelled("Cancelled"), (130, "CANCELLED")),
        (ModelIdentityMismatch("Wrong model"), (4, "IDENTITY_CONFLICT")),
        (ProviderTimeout("Late"), (5, "DEADLINE_EXCEEDED")),
        (CreativeValidationError("Invalid"), (2, "INVALID_INPUT")),
        (ResourceBusyError("Locked"), (1, "RESOURCE_BUSY")),
        (ProviderStateUncertain("Unknown"), (1, "RESOURCE_UNCERTAIN")),
        (RuntimeError("Failed"), (1, "STORYBOARD_FAILURE")),
    ],
)
def test_additional_storyboard_exit_codes(error: Exception, expected: tuple[int, str]) -> None:
    module = import_module("ai_film_studio.storyboard.interfaces.cli")
    assert module.classify_storyboard_error(error) == expected


def test_resource_flag_carries_both_operator_assertions(monkeypatch, capsys) -> None:
    module = import_module("ai_film_studio.storyboard.interfaces.cli")
    fake = AsyncMock()
    fake.recover.return_value = {"outcome": "resolved"}
    monkeypatch.setattr(module, "_factory", lambda: fake)
    assert run_cli(["storyboard", "recover-resources", "--confirm-provider-restarted"]) == 0
    fake.recover.assert_awaited_once_with(
        operator_confirmed_restart=True,
        operator_confirmed_clients_quiescent=True,
    )
    assert '"outcome": "resolved"' in capsys.readouterr().out


@pytest.mark.parametrize("payload", ["[]", '{"schema_version":"1.0"}', '{"fps":24}'])
def test_validate_rejects_unsupported_or_unbound_documents(
    tmp_path: Path, capsys, payload: str
) -> None:
    (tmp_path / "candidate.json").write_text(payload, encoding="utf-8")
    assert (
        run_cli(["storyboard", "validate", "candidate.json", "--project-root", str(tmp_path)]) == 2
    )
    assert "INVALID_INPUT" in capsys.readouterr().err


def test_invalid_project_root_is_an_input_error(tmp_path: Path, capsys) -> None:
    missing = str(tmp_path / "missing")
    assert run_cli(["storyboard", "inspect", "not-an-id", "--project-root", missing]) == 2
    assert "INVALID_INPUT" in capsys.readouterr().err


def test_narrative_edit_requires_operation_id(tmp_path: Path, capsys) -> None:
    assert (
        run_cli(
            [
                "storyboard",
                "edit-narrative",
                "rev-" + "a" * 32,
                "request.json",
                "--project-root",
                str(tmp_path),
                "--expected-content-sha256",
                "b" * 64,
            ]
        )
        == 2
    )
    assert "--operation-id" in capsys.readouterr().err


def test_cancelled_generation_has_storyboard_exit_code(tmp_path: Path, monkeypatch, capsys) -> None:
    import json
    from types import SimpleNamespace

    from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage

    module = import_module("ai_film_studio.storyboard.interfaces.cli")
    generate = AsyncMock(side_effect=GenerationCancelled("Cancelled by operator."))
    factory = SimpleNamespace(
        storage=ProjectStorage,
        generation=lambda _: SimpleNamespace(generate=generate),
    )
    monkeypatch.setattr(module, "_factory", lambda: factory)
    (tmp_path / "brief.json").write_text(
        json.dumps(
            {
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
        ),
        encoding="utf-8",
    )
    assert run_cli(["storyboard", "generate", "brief.json", "--project-root", str(tmp_path)]) == 130
    assert "CANCELLED" in capsys.readouterr().err
    generate.assert_awaited_once()
