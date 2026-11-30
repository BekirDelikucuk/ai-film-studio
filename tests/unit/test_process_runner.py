"""Unit tests for safe local process execution."""

import json
import os
import subprocess
import sys
import time
from dataclasses import FrozenInstanceError
from pathlib import Path
from threading import Event, Timer
from unittest.mock import Mock, patch

import pytest

from ai_film_studio.domain.errors import (
    FilmStudioError,
    ProcessCancelledError,
    ProcessExecutionError,
    ProcessTimeoutError,
)
from ai_film_studio.infrastructure.process_runner import (
    ProcessResult,
    ProcessRunner,
)


@pytest.fixture
def runner() -> ProcessRunner:
    return ProcessRunner()


@pytest.fixture
def python_executable() -> Path:
    return Path(sys.executable).resolve()


def test_successful_process(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    result = runner.run(
        python_executable,
        ["-c", "print('success')"],
        timeout=10,
    )

    assert isinstance(result, ProcessResult)
    assert result.returncode == 0
    assert result.stdout.strip() == "success"
    assert result.stderr == ""
    assert result.elapsed_seconds >= 0


def test_stdout_and_stderr_capture(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    result = runner.run(
        python_executable,
        [
            "-c",
            "import sys; print('stdout'); print('stderr', file=sys.stderr)",
        ],
        timeout=10,
    )

    assert result.stdout.strip() == "stdout"
    assert result.stderr.strip() == "stderr"


def test_nonzero_exit_code(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    with pytest.raises(
        ProcessExecutionError,
        match="exit code 7",
    ):
        runner.run(
            python_executable,
            ["-c", "raise SystemExit(7)"],
            timeout=10,
        )


def test_failure_diagnostics_preserved(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    with pytest.raises(
        ProcessExecutionError,
        match="intentional failure",
    ):
        runner.run(
            python_executable,
            [
                "-c",
                "import sys; print('intentional failure', file=sys.stderr); raise SystemExit(1)",
            ],
            timeout=10,
        )


def test_relative_executable_rejected(
    runner: ProcessRunner,
) -> None:
    with pytest.raises(
        ProcessExecutionError,
        match="absolute",
    ):
        runner.run(Path("python.exe"))


def test_missing_executable(
    runner: ProcessRunner,
    tmp_path: Path,
) -> None:
    with pytest.raises(
        ProcessExecutionError,
        match="Cannot start process",
    ):
        runner.run(tmp_path / "missing.exe")


@pytest.mark.parametrize(
    "filename",
    ["script.bat", "script.cmd", "script.ps1"],
)
def test_windows_scripts_rejected(
    runner: ProcessRunner,
    tmp_path: Path,
    filename: str,
) -> None:
    if os.name != "nt":
        pytest.skip("Windows executable test.")

    with pytest.raises(ProcessExecutionError):
        runner.run(tmp_path / filename)


@pytest.mark.parametrize(
    "timeout",
    [
        0.0,
        -1.0,
        float("inf"),
        float("-inf"),
        float("nan"),
        True,
        False,
    ],
)
def test_invalid_timeout_rejected(
    runner: ProcessRunner,
    python_executable: Path,
    timeout: float,
) -> None:
    with pytest.raises(
        ProcessExecutionError,
        match="finite and positive",
    ):
        runner.run(
            python_executable,
            timeout=timeout,
        )


def test_process_timeout(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    started = time.monotonic()

    with pytest.raises(ProcessTimeoutError):
        runner.run(
            python_executable,
            ["-c", "import time; time.sleep(30)"],
            timeout=0.5,
        )

    assert time.monotonic() - started < 10


def test_cancel_before_execution(
    runner: ProcessRunner,
    python_executable: Path,
    tmp_path: Path,
) -> None:
    marker = tmp_path / "started.txt"

    event = Event()
    event.set()

    with pytest.raises(ProcessCancelledError):
        runner.run(
            python_executable,
            [
                "-c",
                "import sys; from pathlib import Path; Path(sys.argv[1]).write_text('started')",
                str(marker),
            ],
            cancel_event=event,
            timeout=10,
        )

    assert not marker.exists()


def test_cancel_running_process(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    event = Event()
    timer = Timer(0.5, event.set)

    timer.start()
    started = time.monotonic()

    try:
        with pytest.raises(ProcessCancelledError):
            runner.run(
                python_executable,
                ["-c", "import time; time.sleep(30)"],
                cancel_event=event,
                timeout=10,
            )
    finally:
        timer.cancel()
        timer.join()

    assert time.monotonic() - started < 10


def test_argument_values_preserved(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    arguments = [
        "normal",
        "with spaces",
        "çekim",
        '"quoted"',
        "&",
        "|",
        ";",
        "",
    ]

    result = runner.run(
        python_executable,
        [
            "-c",
            "import json, sys; print(json.dumps(sys.argv[1:]))",
            *arguments,
        ],
        timeout=10,
    )

    assert json.loads(result.stdout) == arguments


def test_unicode_output(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    result = runner.run(
        python_executable,
        [
            "-X",
            "utf8",
            "-c",
            "print('Film çekimleri')",
        ],
        timeout=10,
    )

    assert result.stdout.strip() == "Film çekimleri"


def test_invalid_utf8_output_replaced(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    result = runner.run(
        python_executable,
        [
            "-c",
            "import sys; sys.stdout.buffer.write(bytes([255]))",
        ],
        timeout=10,
    )

    assert result.stdout == "\ufffd"


def test_stdin_is_disabled(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    result = runner.run(
        python_executable,
        [
            "-c",
            "import sys; print(repr(sys.stdin.read()))",
        ],
        timeout=10,
    )

    assert result.stdout.strip() == "''"


def test_command_is_preserved(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    arguments = ["-c", "print('test')"]

    result = runner.run(
        python_executable,
        arguments,
        timeout=10,
    )

    assert result.command == (
        str(python_executable),
        *arguments,
    )


def test_process_result_is_immutable(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    result = runner.run(
        python_executable,
        ["-c", "print('test')"],
        timeout=10,
    )

    with pytest.raises(FrozenInstanceError):
        result.returncode = 1  # type: ignore[misc]


@pytest.mark.parametrize(
    "error_type",
    [
        ProcessExecutionError,
        ProcessTimeoutError,
        ProcessCancelledError,
    ],
)
def test_process_error_hierarchy(
    error_type: type[Exception],
) -> None:
    assert issubclass(error_type, FilmStudioError)
    assert issubclass(error_type, ProcessExecutionError)


@pytest.mark.parametrize(
    "value",
    [
        r"\\server\share\ffmpeg.exe",
        r"\\?\C:\tools\ffmpeg.exe",
        r"\\.\C:\tools\ffmpeg.exe",
    ],
)
def test_network_and_device_executable_rejected(
    runner: ProcessRunner,
    value: str,
) -> None:
    if os.name != "nt":
        pytest.skip("Windows executable path test.")

    with pytest.raises(ProcessExecutionError):
        runner.run(Path(value))


def test_keyboard_interrupt_cleanup(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    process = Mock(spec=subprocess.Popen)
    process.poll.return_value = None
    process.communicate.side_effect = [
        KeyboardInterrupt(),
        (b"", b""),
    ]

    with patch(
        "ai_film_studio.infrastructure.process_runner.subprocess.Popen",
        return_value=process,
    ):
        with pytest.raises(
            ProcessCancelledError,
            match="interrupted",
        ) as error:
            runner.run(python_executable)

    assert isinstance(
        error.value.__cause__,
        KeyboardInterrupt,
    )

    process.kill.assert_called_once()
    process.wait.assert_called_once()
    assert process.communicate.call_count == 2


def test_communication_failure_cleanup(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    process = Mock(spec=subprocess.Popen)
    process.poll.return_value = None
    process.communicate.side_effect = [
        OSError("Communication failed"),
        (b"", b""),
    ]

    with patch(
        "ai_film_studio.infrastructure.process_runner.subprocess.Popen",
        return_value=process,
    ):
        with pytest.raises(
            ProcessExecutionError,
            match="communication failed",
        ) as error:
            runner.run(python_executable)

    assert isinstance(error.value.__cause__, OSError)

    process.kill.assert_called_once()
    process.wait.assert_called_once()


def test_cleanup_failure_reported(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    process = Mock(spec=subprocess.Popen)
    process.poll.return_value = None
    process.communicate.side_effect = KeyboardInterrupt()
    process.kill.side_effect = OSError("Cannot kill")

    with patch(
        "ai_film_studio.infrastructure.process_runner.subprocess.Popen",
        return_value=process,
    ):
        with pytest.raises(
            ProcessExecutionError,
            match="Failed to clean up",
        ) as error:
            runner.run(python_executable)

    assert isinstance(error.value.__cause__, OSError)


def test_cleanup_timeout_reported(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    process = Mock(spec=subprocess.Popen)
    process.poll.return_value = None

    process.communicate.side_effect = [
        KeyboardInterrupt(),
        subprocess.TimeoutExpired(
            cmd="test",
            timeout=5,
        ),
    ]

    with patch(
        "ai_film_studio.infrastructure.process_runner.subprocess.Popen",
        return_value=process,
    ):
        with pytest.raises(
            ProcessExecutionError,
            match="cleanup timed out",
        ) as error:
            runner.run(python_executable)

    assert isinstance(
        error.value.__cause__,
        subprocess.TimeoutExpired,
    )

    process.kill.assert_called_once()
    process.wait.assert_called_once()


def test_cleanup_already_exited_process(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    process = Mock(spec=subprocess.Popen)
    process.poll.return_value = 0
    process.communicate.side_effect = [
        KeyboardInterrupt(),
        (b"", b""),
    ]

    with patch(
        "ai_film_studio.infrastructure.process_runner.subprocess.Popen",
        return_value=process,
    ):
        with pytest.raises(ProcessCancelledError):
            runner.run(python_executable)

    process.kill.assert_not_called()
    process.wait.assert_called_once()

    assert process.communicate.call_count == 2


def test_timeout_reaps_direct_child(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    with patch.object(
        runner,
        "_cleanup",
        wraps=runner._cleanup,
    ) as cleanup:
        with pytest.raises(ProcessTimeoutError):
            runner.run(
                python_executable,
                ["-c", "import time; time.sleep(30)"],
                timeout=0.5,
            )

    cleanup.assert_called_once()
    assert cleanup.call_args is not None

    process: subprocess.Popen[bytes] = cleanup.call_args.args[0]

    assert process.poll() is not None
    assert process.returncode is not None
    assert process.stdout is not None
    assert process.stderr is not None
    assert process.stdout.closed
    assert process.stderr.closed


def test_cancellation_reaps_direct_child(
    runner: ProcessRunner,
    python_executable: Path,
) -> None:
    event = Event()
    timer = Timer(0.5, event.set)

    timer.start()

    try:
        with patch.object(
            runner,
            "_cleanup",
            wraps=runner._cleanup,
        ) as cleanup:
            with pytest.raises(ProcessCancelledError):
                runner.run(
                    python_executable,
                    ["-c", "import time; time.sleep(30)"],
                    timeout=10,
                    cancel_event=event,
                )

        cleanup.assert_called_once()
        assert cleanup.call_args is not None

        process: subprocess.Popen[bytes] = cleanup.call_args.args[0]

        assert process.poll() is not None
        assert process.returncode is not None
        assert process.stdout is not None
        assert process.stderr is not None
        assert process.stdout.closed
        assert process.stderr.closed

    finally:
        timer.cancel()
        timer.join()
