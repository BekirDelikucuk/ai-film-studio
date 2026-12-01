"""Local AI Film Studio package entry point."""


def main() -> int:
    """Run the production command-line application."""

    from ai_film_studio.interfaces.cli_runtime import run_cli

    return run_cli()
