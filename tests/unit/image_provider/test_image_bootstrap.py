from ai_film_studio.image_provider.bootstrap import build_runtime
from ai_film_studio.image_provider.config import ImageSettings


def test_acceptance_commit_override_preserves_other_resource_defaults():
    settings = ImageSettings(min_commit_bytes=10_630_044_057)
    assert settings.min_commit_bytes == 10_630_044_057
    assert ImageSettings().min_commit_bytes == 12 * 1024**3
    assert settings.min_ram_mib == 8192
    assert ImageSettings(min_ram_mib=6144).min_ram_mib == 6144
    constrained = ImageSettings(min_ram_mib=5120, min_commit_bytes=7808 * 1024**2)
    assert constrained.min_ram_mib == 5120
    assert constrained.min_commit_bytes == 7808 * 1024**2


def test_runtime_composition_does_not_start_provider(tmp_path, monkeypatch):
    from ai_film_studio.image_provider.infrastructure.runtime_identity import RuntimePaths

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    paths = RuntimePaths(tmp_path / "python.exe", tmp_path, tmp_path, tmp_path)
    runtime = build_runtime(tmp_path, paths, ImageSettings())
    assert runtime.settings == ImageSettings()
    assert runtime.provenance() == {}
