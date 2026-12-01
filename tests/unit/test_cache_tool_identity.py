"""Tests for deterministic media toolchain identity inspection."""

import hashlib
from threading import Event
from unittest.mock import Mock

import pytest

from ai_film_studio.domain.errors import (
    CacheError,
    DependencyError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.infrastructure import cache_keys
from ai_film_studio.infrastructure.ffmpeg import (
    FFmpegExecutables,
)
from ai_film_studio.infrastructure.process_runner import (
    ProcessResult,
)


@pytest.fixture
def environment(tmp_path):

    root = tmp_path.resolve()

    ffmpeg = root / "ffmpeg.exe"
    ffprobe = root / "ffprobe.exe"

    ffmpeg.write_bytes(b"synthetic-ffmpeg-binary")

    ffprobe.write_bytes(b"synthetic-ffprobe-binary")

    tools = FFmpegExecutables(
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
    )

    runner = Mock()

    def run(executable, arguments, **kwargs):

        name = executable.stem

        return ProcessResult(
            (str(executable), *arguments),
            0,
            f"{name} version synthetic-build\n",
            "",
            0.01,
        )

    runner.run.side_effect = run

    return tools, runner


def inspect(environment, event=None):

    tools, runner = environment

    return cache_keys.inspect_tool_identity(
        tools,
        runner,
        cancel_event=event,
    )


def test_successful_tool_identity(environment):

    tools, runner = environment

    identity = inspect(environment)

    assert identity.ffmpeg_version == ("ffmpeg version synthetic-build")

    assert identity.ffprobe_version == ("ffprobe version synthetic-build")

    assert identity.ffmpeg_sha256 == (hashlib.sha256(tools.ffmpeg.read_bytes()).hexdigest())

    assert identity.ffprobe_sha256 == (hashlib.sha256(tools.ffprobe.read_bytes()).hexdigest())

    assert runner.run.call_count == 2


def test_identity_repeatability(environment):

    assert inspect(environment) == inspect(environment)


def test_each_executable_hashed_once(
    environment,
    monkeypatch,
):

    tools, _ = environment

    original = cache_keys.hash_file
    calls = []

    def hash_file(path, **kwargs):

        calls.append(path)

        return original(path, **kwargs)

    monkeypatch.setattr(
        cache_keys,
        "hash_file",
        hash_file,
    )

    inspect(environment)

    assert calls == [
        tools.ffmpeg,
        tools.ffprobe,
    ]


def test_process_context_propagation(environment):

    tools, runner = environment

    event = Event()

    inspect(environment, event)

    calls = runner.run.call_args_list

    assert len(calls) == 2

    for call, executable in zip(
        calls,
        (tools.ffmpeg, tools.ffprobe),
        strict=True,
    ):
        assert call.args == (
            executable,
            ["-version"],
        )

        assert call.kwargs["timeout"] == 30.0

        assert call.kwargs["cancel_event"] is event


@pytest.mark.parametrize(
    "name",
    ["ffmpeg", "ffprobe"],
)
def test_missing_executable(
    environment,
    name,
):

    tools, _ = environment

    getattr(tools, name).unlink()

    with pytest.raises(DependencyError):
        inspect(environment)


@pytest.mark.parametrize(
    "exception",
    [
        ProcessExecutionError,
        OSError,
        RuntimeError,
        ValueError,
        CacheError,
    ],
)
def test_identity_process_failure(
    environment,
    exception,
):

    _, runner = environment

    runner.run.side_effect = exception("Synthetic process failure.")

    with pytest.raises(DependencyError):
        inspect(environment)


@pytest.mark.parametrize(
    "exception",
    [
        ProcessCancelledError,
        ProcessTimeoutError,
    ],
)
def test_process_control_error_preserved(
    environment,
    exception,
):

    _, runner = environment

    runner.run.side_effect = exception("Synthetic process control event.")

    with pytest.raises(exception):
        inspect(environment)


@pytest.mark.parametrize(
    "stdout",
    [
        "",
        "\n",
        "invalid response",
        "ffprobe version wrong-tool",
        "ffmpeg version ",
        "ffmpeg version    ",
    ],
)
def test_invalid_version_response(
    environment,
    stdout,
):

    _, runner = environment

    runner.run.side_effect = None

    runner.run.return_value = ProcessResult(
        ("ffmpeg", "-version"),
        0,
        stdout,
        "",
        0.01,
    )

    with pytest.raises(DependencyError):
        inspect(environment)


def test_nonzero_version_exit(environment):

    _, runner = environment

    runner.run.side_effect = None

    runner.run.return_value = ProcessResult(
        ("ffmpeg", "-version"),
        1,
        "ffmpeg version synthetic-build",
        "Synthetic error.",
        0.01,
    )

    with pytest.raises(DependencyError):
        inspect(environment)


def test_executable_changed_after_hash(
    environment,
    monkeypatch,
):

    tools, runner = environment

    original = cache_keys.hash_file

    def hash_file(path, **kwargs):

        digest = original(path, **kwargs)

        if path == tools.ffmpeg:
            with path.open("ab") as stream:
                stream.write(b"changed-binary")

        return digest

    monkeypatch.setattr(
        cache_keys,
        "hash_file",
        hash_file,
    )

    with pytest.raises(
        DependencyError,
        match="changed during hashing",
    ):
        inspect(environment)

    runner.run.assert_not_called()


def test_executable_changed_during_version(
    environment,
):

    _, runner = environment

    original = runner.run.side_effect

    def run(executable, arguments, **kwargs):

        with executable.open("ab") as stream:
            stream.write(b"changed-binary")

        return original(
            executable,
            arguments,
            **kwargs,
        )

    runner.run.side_effect = run

    with pytest.raises(
        DependencyError,
        match="changed during version inspection",
    ):
        inspect(environment)


def test_pre_cancelled_identity(environment):

    _, runner = environment

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        inspect(environment, event)

    runner.run.assert_not_called()


def test_cancel_between_tool_inspections(
    environment,
):

    _, runner = environment

    event = Event()

    original = runner.run.side_effect

    def run(*args, **kwargs):

        result = original(
            *args,
            **kwargs,
        )

        event.set()

        return result

    runner.run.side_effect = run

    with pytest.raises(ProcessCancelledError):
        inspect(environment, event)

    assert runner.run.call_count == 1


def test_cancel_after_final_tool_inspection(
    environment,
):

    _, runner = environment

    event = Event()

    original = runner.run.side_effect

    def run(executable, arguments, **kwargs):

        result = original(
            executable,
            arguments,
            **kwargs,
        )

        if executable.stem == "ffprobe":
            event.set()

        return result

    runner.run.side_effect = run

    with pytest.raises(ProcessCancelledError):
        inspect(environment, event)

    assert runner.run.call_count == 2


def test_binary_change_invalidates_tool_identity(
    environment,
):

    tools, _ = environment

    original = inspect(environment)

    tools.ffmpeg.write_bytes(b"different-binary-same-version")

    updated = inspect(environment)

    assert original.ffmpeg_version == updated.ffmpeg_version

    assert original.ffmpeg_sha256 != updated.ffmpeg_sha256

    assert original.ffprobe_sha256 == updated.ffprobe_sha256
