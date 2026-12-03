from ai_film_studio.interfaces.cli_runtime import run_cli


def test_speech_inspection_reads_job_without_runtime(tmp_path):
    assert run_cli(["speech", "inspect", "unknown", "--project-root", str(tmp_path)]) != 0


def test_speech_group_is_available():
    assert run_cli(["speech", "--help"]) == 0
