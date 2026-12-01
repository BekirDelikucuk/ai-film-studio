"""Tests for explicit local production dependency construction."""

from dataclasses import FrozenInstanceError
from pathlib import Path
from unittest.mock import patch

import pytest

from ai_film_studio import bootstrap
from ai_film_studio.application.render_service import RenderService
from ai_film_studio.application.validator import StoryboardValidator
from ai_film_studio.config import (
    ApplicationSettings,
    TimeoutSettings,
    ToolSettings,
)
from ai_film_studio.domain.errors import (
    AssetValidationError,
    DependencyError,
)
from ai_film_studio.infrastructure.ffmpeg import FFmpegExecutables


@pytest.fixture
def settings(tmp_path):
    root = tmp_path.resolve()

    (root / "assets").mkdir()

    return ApplicationSettings(project_root=root)


@pytest.fixture
def tools(tmp_path, monkeypatch):
    root = tmp_path.resolve() / "tools"

    root.mkdir()

    executables = FFmpegExecutables(
        ffmpeg=root / "ffmpeg.exe",
        ffprobe=root / "ffprobe.exe",
    )

    def discover(*args, **kwargs):
        return executables

    monkeypatch.setattr(
        bootstrap.FFmpegDiscovery,
        "discover",
        discover,
    )

    return executables


def test_validation_dependencies_are_readonly(settings):
    settings.output_root.mkdir()

    with (
        patch.object(
            bootstrap.FFmpegDiscovery,
            "discover",
            side_effect=AssertionError("Validation must not discover FFmpeg."),
        ),
        patch(
            "subprocess.Popen",
            side_effect=AssertionError("Validation must not execute tools."),
        ),
        patch.object(
            Path,
            "mkdir",
            side_effect=AssertionError("Validation must not create directories."),
        ),
    ):
        dependencies = bootstrap.build_validation_dependencies(settings)

    assert isinstance(
        dependencies.storyboard_validator,
        StoryboardValidator,
    )

    assert dependencies.settings == settings
    assert not settings.cache_root.exists()


def test_validation_requires_existing_output(settings):
    with pytest.raises(AssetValidationError):
        bootstrap.build_validation_dependencies(settings)

    assert not settings.output_root.exists()
    assert not settings.cache_root.exists()


def test_validation_dependencies_are_immutable(settings):
    settings.output_root.mkdir()

    dependencies = bootstrap.build_validation_dependencies(settings)

    with pytest.raises(FrozenInstanceError):
        dependencies.settings = settings


def test_inspection_without_project_layout(tools):
    with patch.object(
        bootstrap.LocalProjectLayout,
        "prepare",
        side_effect=AssertionError("Inspection must not initialize project layout."),
    ):
        dependencies = bootstrap.build_inspection_dependencies()

    assert dependencies.executables == tools


def test_inspection_starts_no_subprocess(tools):
    with patch(
        "subprocess.Popen",
        side_effect=AssertionError("Construction must not execute FFmpeg."),
    ):
        dependencies = bootstrap.build_inspection_dependencies()

    assert dependencies.executables == tools


def test_explicit_tool_overrides_forwarded(tmp_path):
    root = tmp_path.resolve()

    settings = ToolSettings(
        ffmpeg_path=root / "custom-ffmpeg.exe",
        ffprobe_path=root / "custom-ffprobe.exe",
    )

    executables = FFmpegExecutables(
        ffmpeg=settings.ffmpeg_path,
        ffprobe=settings.ffprobe_path,
    )

    with patch.object(
        bootstrap.FFmpegDiscovery,
        "discover",
        return_value=executables,
    ) as discover:
        bootstrap.build_inspection_dependencies(tools=settings)

    discover.assert_called_once_with(
        ffmpeg_path=settings.ffmpeg_path,
        ffprobe_path=settings.ffprobe_path,
    )


def test_render_dependency_graph(settings, tools):
    dependencies = bootstrap.build_render_dependencies(settings)

    assert isinstance(
        dependencies.render_service,
        RenderService,
    )

    assert dependencies.inspection.executables == tools

    assert dependencies.validation.settings == settings

    assert settings.output_root.is_dir()
    assert settings.cache_root.is_dir()
    assert settings.jobs_root.is_dir()

    assert not list(settings.jobs_root.glob("*/manifest.json"))


def test_render_construction_does_not_execute_tools(settings, tools):
    with patch(
        "subprocess.Popen",
        side_effect=AssertionError("Factory must not launch subprocesses."),
    ):
        bootstrap.build_render_dependencies(settings)


def test_render_construction_does_not_render(settings, tools):
    with patch.object(
        bootstrap.RenderService,
        "render",
        side_effect=AssertionError("Factory must not render films."),
    ) as render:
        bootstrap.build_render_dependencies(settings)

    render.assert_not_called()


def test_dependency_instances_are_not_global(settings, tools):
    first = bootstrap.build_render_dependencies(settings)

    second = bootstrap.build_render_dependencies(settings)

    assert first.render_service is not second.render_service

    assert first.inspection.runner is not second.inspection.runner

    assert first.manifest_repository is not second.manifest_repository

    assert first.artifact_cache is not second.artifact_cache


def test_invalid_tools_prevent_directory_initialization(
    settings,
):
    with patch.object(
        bootstrap.FFmpegDiscovery,
        "discover",
        side_effect=DependencyError("Synthetic missing executable."),
    ):
        with pytest.raises(DependencyError):
            bootstrap.build_render_dependencies(settings)

    assert not settings.output_root.exists()
    assert not settings.cache_root.exists()


def test_missing_assets_rejected(settings, tools):
    settings.asset_root.rmdir()

    with pytest.raises(AssetValidationError):
        bootstrap.build_render_dependencies(settings)

    assert not settings.asset_root.exists()
    assert not settings.output_root.exists()
    assert not settings.cache_root.exists()


def test_inspection_timeout_propagation(tools):
    limits = TimeoutSettings(
        probe_seconds=45,
        decode_seconds=180,
    )

    with (
        patch.object(
            bootstrap,
            "FFprobeAdapter",
            wraps=bootstrap.FFprobeAdapter,
        ) as probe,
        patch.object(
            bootstrap,
            "FFmpegDecodeValidator",
            wraps=bootstrap.FFmpegDecodeValidator,
        ) as decoder,
    ):
        dependencies = bootstrap.build_inspection_dependencies(timeouts=limits)

    probe.assert_called_once_with(
        tools.ffprobe,
        dependencies.runner,
        timeout=45,
    )

    decoder.assert_called_once_with(
        tools.ffmpeg,
        dependencies.runner,
        timeout=180,
    )


@pytest.mark.parametrize(
    ("adapter", "expected"),
    [
        (
            "FFprobeAdapter",
            {"timeout": 45},
        ),
        (
            "FFmpegDecodeValidator",
            {"timeout": 180},
        ),
        (
            "FFmpegShotRenderer",
            {"timeout": 300},
        ),
        (
            "FFmpegAudioNormalizer",
            {"timeout": 300},
        ),
        (
            "FFmpegCompleteShotRenderer",
            {"timeout": 300},
        ),
        (
            "FFmpegCompleteShotVerifier",
            {
                "probe_timeout": 45,
                "process_timeout": 300,
            },
        ),
        (
            "FFmpegVideoCompositionVerifier",
            {
                "probe_timeout": 45,
                "process_timeout": 600,
            },
        ),
        (
            "FFmpegAudioCompositionVerifier",
            {
                "probe_timeout": 45,
                "process_timeout": 600,
            },
        ),
        (
            "FFmpegVideoComposer",
            {"timeout": 600},
        ),
        (
            "FFmpegAudioComposer",
            {"timeout": 600},
        ),
        (
            "FFmpegFinalMediaComposer",
            {"timeout": 600},
        ),
        (
            "FFmpegFinalMediaVerifier",
            {"probe_timeout": 45},
        ),
    ],
)
def test_render_timeout_propagation(settings, tools, adapter, expected):
    limits = TimeoutSettings(
        probe_seconds=45,
        decode_seconds=180,
        render_seconds=300,
        composition_seconds=600,
    )

    settings = settings.model_copy(update={"timeouts": limits})

    with patch.object(
        bootstrap,
        adapter,
        wraps=getattr(bootstrap, adapter),
    ) as constructor:
        dependencies = bootstrap.build_render_dependencies(settings)

    constructor.assert_called_once()

    assert constructor.call_args.kwargs == expected

    assert any(
        argument is dependencies.inspection.runner for argument in constructor.call_args.args
    )
