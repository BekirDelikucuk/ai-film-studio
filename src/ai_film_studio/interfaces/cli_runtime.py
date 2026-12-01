"""Shared execution boundary for the installed and module CLI."""

from collections.abc import Sequence

import typer
from rich.console import Console
from rich.text import Text
from typer._click.exceptions import NoArgsIsHelpError, UsageError

from ai_film_studio.interfaces.cli import app
from ai_film_studio.interfaces.cli_errors import (
    CLIError,
    ExitCode,
    classify_error,
    safe_error_text,
)


def _report_error(error: CLIError) -> int:
    console = Console(stderr=True)

    style = (
        "yellow"
        if error.code
        in (
            ExitCode.CANCELLED,
            ExitCode.OUTPUT_COMMITTED,
        )
        else "bold red"
    )

    console.print(Text(f"ERROR [{error.label}]", style=style))

    console.print(Text(error.message))

    if error.hint is not None:
        console.print(Text(error.hint))

    return int(error.code)


def run_cli(
    args: Sequence[str] | None = None,
) -> int:
    """Execute one CLI invocation and return its process status."""

    try:
        result = app(
            args=None if args is None else list(args),
            prog_name="ai-film-studio",
            standalone_mode=False,
        )

        if type(result) is int:
            return result

        return int(ExitCode.SUCCESS)

    except typer.Exit as error:
        return int(error.exit_code)

    except NoArgsIsHelpError:
        return int(ExitCode.INVALID_INPUT)

    except UsageError as error:
        return _report_error(
            CLIError(
                code=ExitCode.INVALID_INPUT,
                label="INVALID_ARGUMENTS",
                message=safe_error_text(error.format_message()),
                hint="Use --help to review the available commands and options.",
            )
        )

    except typer.Abort:
        return _report_error(classify_error(KeyboardInterrupt()))

    except KeyboardInterrupt as error:
        return _report_error(classify_error(error))

    except Exception as error:
        return _report_error(classify_error(error))
