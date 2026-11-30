"""Unit tests for local FFmpeg executable discovery."""

import os
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from ai_film_studio.domain.errors import DependencyError
from ai_film_studio.infrastructure.ffmpeg import (
    FFmpegDiscovery,
    FFmpegExecutables,
)


@pytest.fixture
def discovery() -> FFmpegDiscovery:
    return FFmpegDiscovery()


def _create_executable(
    directory: Path,
    name: str,
) -> Path:
    """Create a discovery-only executable fixture."""
    directory.mkdir(parents=True, exist_ok=True)

    filename = f"{name}.exe" if os.name == "nt" else name

    path = directory / filename
    path.write_bytes(b"test-executable")
    path.chmod(0o755)

    return path.resolve()


@pytest.fixture
def executables(
    tmp_path: Path,
) -> FFmpegExecutables:
    directory = tmp_path / "Media Tools"

    return FFmpegExecutables(
        ffmpeg=_create_executable(directory, "ffmpeg"),
        ffprobe=_create_executable(directory, "ffprobe"),
    )


def test_discover_explicit_paths(
    discovery: FFmpegDiscovery,
    executables: FFmpegExecutables,
) -> None:
    result = discovery.discover(
        ffmpeg_path=executables.ffmpeg,
        ffprobe_path=executables.ffprobe,
    )

    assert result == executables
    assert result.ffmpeg.is_absolute()
    assert result.ffprobe.is_absolute()


def test_discover_from_path(
    discovery: FFmpegDiscovery,
    executables: FFmpegExecutables,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "PATH",
        str(executables.ffmpeg.parent),
    )

    assert discovery.discover() == executables


def test_explicit_ffmpeg_overrides_path(
    discovery: FFmpegDiscovery,
    executables: FFmpegExecutables,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alternate = _create_executable(
        tmp_path / "alternate",
        "ffmpeg",
    )

    monkeypatch.setenv(
        "PATH",
        str(executables.ffmpeg.parent),
    )

    result = discovery.discover(
        ffmpeg_path=alternate,
    )

    assert result.ffmpeg == alternate
    assert result.ffprobe == executables.ffprobe


def test_explicit_ffprobe_overrides_path(
    discovery: FFmpegDiscovery,
    executables: FFmpegExecutables,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alternate = _create_executable(
        tmp_path / "alternate",
        "ffprobe",
    )

    monkeypatch.setenv(
        "PATH",
        str(executables.ffmpeg.parent),
    )

    result = discovery.discover(
        ffprobe_path=alternate,
    )

    assert result.ffmpeg == executables.ffmpeg
    assert result.ffprobe == alternate


def test_path_search_order(
    discovery: FFmpegDiscovery,
    executables: FFmpegExecutables,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first_ffmpeg = _create_executable(
        tmp_path / "first",
        "ffmpeg",
    )

    monkeypatch.setenv(
        "PATH",
        os.pathsep.join(
            [
                str(first_ffmpeg.parent),
                str(executables.ffmpeg.parent),
            ]
        ),
    )

    result = discovery.discover()

    assert result.ffmpeg == first_ffmpeg
    assert result.ffprobe == executables.ffprobe


def test_missing_ffmpeg(
    discovery: FFmpegDiscovery,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_executable(tmp_path, "ffprobe")
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(
        DependencyError,
        match="ffmpeg executable was not found",
    ):
        discovery.discover()


def test_missing_ffprobe(
    discovery: FFmpegDiscovery,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_executable(tmp_path, "ffmpeg")
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(
        DependencyError,
        match="ffprobe executable was not found",
    ):
        discovery.discover()


@pytest.mark.parametrize(
    "explicit_name",
    ["ffmpeg", "ffprobe"],
)
def test_invalid_explicit_path_never_falls_back(
    discovery: FFmpegDiscovery,
    executables: FFmpegExecutables,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    explicit_name: str,
) -> None:
    monkeypatch.setenv(
        "PATH",
        str(executables.ffmpeg.parent),
    )

    missing = tmp_path / "missing.exe"

    with pytest.raises(DependencyError):
        if explicit_name == "ffmpeg":
            discovery.discover(ffmpeg_path=missing)
        else:
            discovery.discover(ffprobe_path=missing)


def test_relative_explicit_path_rejected(
    discovery: FFmpegDiscovery,
) -> None:
    with pytest.raises(
        DependencyError,
        match="must be absolute",
    ):
        discovery.discover(ffmpeg_path=Path("tools/ffmpeg.exe"))


def test_directory_as_executable_rejected(
    discovery: FFmpegDiscovery,
    tmp_path: Path,
) -> None:
    directory = tmp_path / "ffmpeg.exe"
    directory.mkdir()

    with pytest.raises(
        DependencyError,
        match="not a file",
    ):
        discovery.discover(ffmpeg_path=directory)


@pytest.mark.parametrize(
    "filename",
    ["ffmpeg.bat", "ffmpeg.cmd", "ffmpeg.ps1"],
)
def test_windows_script_rejected(
    discovery: FFmpegDiscovery,
    tmp_path: Path,
    filename: str,
) -> None:
    if os.name != "nt":
        pytest.skip("Windows executable extension test.")

    path = tmp_path / filename
    path.write_text("test", encoding="utf-8")

    with pytest.raises(
        DependencyError,
        match="must be an .exe",
    ):
        discovery.discover(ffmpeg_path=path)


def test_current_directory_not_searched(
    discovery: FFmpegDiscovery,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _create_executable(tmp_path, "ffmpeg")
    _create_executable(tmp_path, "ffprobe")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")

    with pytest.raises(DependencyError):
        discovery.discover()


def test_relative_path_entries_ignored(
    discovery: FFmpegDiscovery,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tools = tmp_path / "tools"

    _create_executable(tools, "ffmpeg")
    _create_executable(tools, "ffprobe")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "tools")

    with pytest.raises(DependencyError):
        discovery.discover()


def test_invalid_path_entries_are_skipped(
    discovery: FFmpegDiscovery,
    executables: FFmpegExecutables,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "PATH",
        os.pathsep.join(
            [
                "",
                ".",
                str(tmp_path / "missing"),
                str(executables.ffmpeg.parent),
            ]
        ),
    )

    assert discovery.discover() == executables


def test_missing_path_environment(
    discovery: FFmpegDiscovery,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PATH", raising=False)

    with pytest.raises(DependencyError):
        discovery.discover()


def test_unicode_executable_directory(
    discovery: FFmpegDiscovery,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory = tmp_path / "Film Araçları"

    ffmpeg = _create_executable(directory, "ffmpeg")
    ffprobe = _create_executable(directory, "ffprobe")

    monkeypatch.setenv("PATH", str(directory))

    result = discovery.discover()

    assert result.ffmpeg == ffmpeg
    assert result.ffprobe == ffprobe


def test_quoted_path_directory(
    discovery: FFmpegDiscovery,
    executables: FFmpegExecutables,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory = executables.ffmpeg.parent

    monkeypatch.setenv(
        "PATH",
        f'"{directory}"',
    )

    assert discovery.discover() == executables


@pytest.mark.parametrize(
    "value",
    [
        r"\\server\share\ffmpeg.exe",
        r"\\?\C:\tools\ffmpeg.exe",
        r"\\.\C:\tools\ffmpeg.exe",
    ],
)
def test_windows_network_and_device_paths_rejected(
    discovery: FFmpegDiscovery,
    value: str,
) -> None:
    if os.name != "nt":
        pytest.skip("Windows path test.")

    with pytest.raises(DependencyError):
        discovery.discover(ffmpeg_path=Path(value))


def test_non_executable_file_rejected(
    discovery: FFmpegDiscovery,
    executables: FFmpegExecutables,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def deny_access(
        *args: object,
        **kwargs: object,
    ) -> bool:
        return False

    monkeypatch.setattr(os, "access", deny_access)

    with pytest.raises(
        DependencyError,
        match="not executable",
    ):
        discovery.discover(
            ffmpeg_path=executables.ffmpeg,
            ffprobe_path=executables.ffprobe,
        )


def test_result_is_immutable(
    executables: FFmpegExecutables,
) -> None:
    with pytest.raises(FrozenInstanceError):
        executables.ffmpeg = Path("changed.exe")  # type: ignore[misc]
