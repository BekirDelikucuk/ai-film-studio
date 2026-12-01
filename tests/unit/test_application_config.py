"""Tests for pure explicit application configuration."""

from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from ai_film_studio.config import (
    ApplicationSettings,
    TimeoutSettings,
    ToolSettings,
)
from ai_film_studio.domain.models import OutputProfile


def test_default_configuration(tmp_path):
    root = tmp_path.resolve()

    settings = ApplicationSettings(project_root=root)

    assert settings.asset_root == root / "assets"
    assert settings.output_root == root / "output"
    assert settings.cache_root == root / ".cache"
    assert settings.jobs_root == root / ".cache" / "jobs"

    assert settings.tools.ffmpeg_path is None
    assert settings.tools.ffprobe_path is None

    assert settings.timeouts == TimeoutSettings()
    assert settings.profile == OutputProfile()


def test_configuration_has_no_filesystem_side_effects(
    tmp_path,
):
    root = tmp_path.resolve() / "missing"

    with (
        patch.object(
            Path,
            "mkdir",
            side_effect=AssertionError("Settings must not create directories."),
        ),
        patch(
            "subprocess.Popen",
            side_effect=AssertionError("Settings must not start subprocesses."),
        ),
    ):
        settings = ApplicationSettings(
            project_root=root,
        )

    assert settings.project_root == root
    assert not root.exists()


def test_custom_settings(tmp_path):
    root = tmp_path.resolve()

    settings = ApplicationSettings(
        project_root=root,
        asset_directory="source",
        output_directory="delivery",
        cache_directory="local-cache",
        tools=ToolSettings(
            ffmpeg_path=root / "tools" / "ffmpeg.exe",
            ffprobe_path=root / "tools" / "ffprobe.exe",
        ),
        timeouts=TimeoutSettings(
            probe_seconds=45,
            decode_seconds=180,
            render_seconds=300,
            composition_seconds=600,
        ),
        profile=OutputProfile(
            crf=18,
            preset="medium",
        ),
    )

    assert settings.asset_root == root / "source"
    assert settings.output_root == root / "delivery"
    assert settings.cache_root == root / "local-cache"
    assert settings.timeouts.render_seconds == 300
    assert settings.profile.crf == 18
    assert settings.profile.preset == "medium"


@pytest.mark.parametrize(
    "field",
    [
        "asset_directory",
        "output_directory",
        "cache_directory",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        ".",
        "..",
        "../escape",
        "nested/path",
        r"nested\path",
        "NUL",
        "CON.txt",
        "COM1",
        "trailing.",
        "trailing ",
        "bad:name",
        "bad*name",
        "bad\x00name",
        123,
        None,
    ],
)
def test_unsafe_directory_names_rejected(tmp_path, field, value):
    with pytest.raises(ValidationError):
        ApplicationSettings(
            project_root=tmp_path.resolve(),
            **{field: value},
        )


@pytest.mark.parametrize(
    "updates",
    [
        {"asset_directory": "output"},
        {"asset_directory": ".cache"},
        {"output_directory": ".cache"},
        {"asset_directory": "OUTPUT"},
        {"cache_directory": "ASSETS"},
    ],
)
def test_overlapping_directory_names_rejected(tmp_path, updates):
    with pytest.raises(ValidationError):
        ApplicationSettings(
            project_root=tmp_path.resolve(),
            **updates,
        )


@pytest.mark.parametrize(
    "value",
    [
        Path("relative/project"),
        Path("../project"),
        "",
        "relative/project",
        None,
        True,
    ],
)
def test_invalid_project_root(value):
    with pytest.raises(ValidationError):
        ApplicationSettings(project_root=value)


def test_project_root_traversal_rejected(tmp_path):
    with pytest.raises(ValidationError):
        ApplicationSettings(project_root=(tmp_path.resolve() / ".." / "project"))


@pytest.mark.parametrize(
    "field",
    ["ffmpeg_path", "ffprobe_path"],
)
@pytest.mark.parametrize(
    "value",
    [
        Path("relative.exe"),
        Path("../tool.exe"),
        "ffmpeg.exe",
        True,
        123,
    ],
)
def test_invalid_executable_override(field, value):
    with pytest.raises(ValidationError):
        ToolSettings(**{field: value})


@pytest.mark.parametrize(
    "field",
    [
        "probe_seconds",
        "decode_seconds",
        "render_seconds",
        "composition_seconds",
    ],
)
@pytest.mark.parametrize(
    "value",
    [
        0,
        -1,
        True,
        False,
        "120",
        None,
        float("nan"),
        float("inf"),
        float("-inf"),
        10**400,
    ],
)
def test_invalid_timeout_rejected(field, value):
    with pytest.raises(ValidationError):
        TimeoutSettings(**{field: value})


@pytest.mark.parametrize(
    "value",
    [0.1, 1, 120, 600.5],
)
def test_valid_timeout(value):
    settings = TimeoutSettings(render_seconds=value)

    assert settings.render_seconds == float(value)


def test_unknown_settings_rejected(tmp_path):
    with pytest.raises(ValidationError):
        ApplicationSettings(
            project_root=tmp_path.resolve(),
            unexpected=True,
        )


def test_invalid_nested_profile_rejected(tmp_path):
    profile = OutputProfile().model_copy(update={"crf": 99})

    with pytest.raises(ValidationError):
        ApplicationSettings(
            project_root=tmp_path.resolve(),
            profile=profile,
        )


def test_invalid_nested_timeouts_rejected(tmp_path):
    timeouts = TimeoutSettings().model_copy(update={"render_seconds": -1})

    with pytest.raises(ValidationError):
        ApplicationSettings(
            project_root=tmp_path.resolve(),
            timeouts=timeouts,
        )


def test_invalid_nested_tools_rejected(tmp_path):
    tools = ToolSettings().model_copy(update={"ffmpeg_path": Path("relative.exe")})

    with pytest.raises(ValidationError):
        ApplicationSettings(
            project_root=tmp_path.resolve(),
            tools=tools,
        )


def test_configuration_is_immutable(tmp_path):
    settings = ApplicationSettings(project_root=tmp_path.resolve())

    with pytest.raises(ValidationError):
        settings.asset_directory = "different"

    with pytest.raises(ValidationError):
        settings.timeouts.render_seconds = 300

    with pytest.raises(ValidationError):
        settings.tools.ffmpeg_path = tmp_path / "ffmpeg.exe"


def test_configuration_json_round_trip(tmp_path):
    settings = ApplicationSettings(project_root=tmp_path.resolve())

    restored = ApplicationSettings.model_validate_json(settings.model_dump_json())

    assert restored == settings


def test_environment_does_not_override_settings(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "AI_FILM_STUDIO_OUTPUT_DIRECTORY",
        "unexpected",
    )

    monkeypatch.setenv(
        "AI_FILM_STUDIO_RENDER_SECONDS",
        "9999",
    )

    settings = ApplicationSettings(project_root=tmp_path.resolve())

    assert settings.output_directory == "output"
    assert settings.timeouts.render_seconds == 120
