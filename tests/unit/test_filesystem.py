"""Unit tests for secure local filesystem adapters."""

import os
import subprocess
from pathlib import Path

import pytest

from ai_film_studio.application.ports import PathResolver
from ai_film_studio.domain.errors import (
    AssetValidationError,
    UnsafePathError,
)
from ai_film_studio.infrastructure.filesystem import (
    LocalPathResolver,
    _ensure_contained,
    _reject_reparse_point,
    _validate_relative_path,
    _validate_root,
)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("image.png", Path("image.png")),
        ("assets/image.png", Path("assets/image.png")),
        (r"assets\image.png", Path("assets/image.png")),
        (
            r"assets/scenes\image.png",
            Path("assets/scenes/image.png"),
        ),
        (
            "assets/My Image.png",
            Path("assets/My Image.png"),
        ),
        (
            "assets/çekim.png",
            Path("assets/çekim.png"),
        ),
        (
            "assets/image..v2.png",
            Path("assets/image..v2.png"),
        ),
        (
            "assets/CONCEPT.png",
            Path("assets/CONCEPT.png"),
        ),
        (
            "assets/NULL_VALUE.png",
            Path("assets/NULL_VALUE.png"),
        ),
        (
            "assets/scene-001.jpeg",
            Path("assets/scene-001.jpeg"),
        ),
        (
            "assets/.hidden.png",
            Path("assets/.hidden.png"),
        ),
        (
            "episode-001.mp4",
            Path("episode-001.mp4"),
        ),
    ],
)
def test_valid_relative_paths(
    value: str,
    expected: Path,
) -> None:
    result = _validate_relative_path(value)

    assert result == expected
    assert not result.is_absolute()


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "   ",
        "\t",
        "\n",
    ],
)
def test_empty_paths_rejected(value: str) -> None:
    with pytest.raises(UnsafePathError):
        _validate_relative_path(value)


@pytest.mark.parametrize(
    "value",
    [
        "/assets/image.png",
        r"\assets\image.png",
        r"C:\Windows\file.txt",
        "C:/Windows/file.txt",
        "C:file.txt",
        "c:file.txt",
        "Z:file.txt",
        r"\\server\share\image.png",
        "//server/share/image.png",
        r"\\?\C:\image.png",
        r"\\.\PhysicalDrive0",
    ],
)
def test_absolute_and_rooted_paths_rejected(
    value: str,
) -> None:
    with pytest.raises(UnsafePathError):
        _validate_relative_path(value)


@pytest.mark.parametrize(
    "value",
    [
        "..",
        "../secret.txt",
        r"..\secret.txt",
        "assets/../secret.txt",
        r"assets\..\secret.txt",
        "assets/../../secret.txt",
        "assets/subfolder/../image.png",
        ".",
        "./image.png",
        "assets/./image.png",
    ],
)
def test_traversal_components_rejected(
    value: str,
) -> None:
    with pytest.raises(UnsafePathError):
        _validate_relative_path(value)


@pytest.mark.parametrize(
    "value",
    [
        "CON",
        "con.png",
        "PRN.txt",
        "AUX.jpeg",
        "NUL.wav",
        "COM1.png",
        "com9.txt",
        "LPT1.mp4",
        "lpt9.png",
        "assets/CON/image.png",
        "assets/NUL.png",
        "assets/COM1.txt",
        "assets/LPT2/image.png",
        "COM¹.png",
        "LPT².txt",
        "COM³",
    ],
)
def test_reserved_windows_names_rejected(
    value: str,
) -> None:
    with pytest.raises(UnsafePathError):
        _validate_relative_path(value)


@pytest.mark.parametrize(
    "value",
    [
        "https://example.com/image.png",
        "http://example.com/image.png",
        "file:///C:/image.png",
        "assets/image.png:stream",
        "assets/image.png::$DATA",
        "assets/image?.png",
        "assets/image*.png",
        'assets/image".png',
        "assets/image<.png",
        "assets/image>.png",
        "assets/image|.png",
    ],
)
def test_invalid_windows_characters_rejected(
    value: str,
) -> None:
    with pytest.raises(UnsafePathError):
        _validate_relative_path(value)


@pytest.mark.parametrize(
    "character",
    [chr(code) for code in range(32)] + ["\x7f"],
)
def test_control_characters_rejected(
    character: str,
) -> None:
    value = f"assets/image{character}.png"

    with pytest.raises(UnsafePathError):
        _validate_relative_path(value)


@pytest.mark.parametrize(
    "value",
    [
        "assets/image.png ",
        "assets/image.png.",
        "assets/folder /image.png",
        "assets/folder./image.png",
        "assets/ /image.png",
        "assets/image.png/",
        "assets/image.png\\",
        "assets//image.png",
        r"assets\\image.png",
    ],
)
def test_invalid_path_components_rejected(
    value: str,
) -> None:
    with pytest.raises(UnsafePathError):
        _validate_relative_path(value)


def test_valid_existing_root(tmp_path: Path) -> None:
    assert _validate_root(tmp_path) == tmp_path.resolve()


def test_relative_root_rejected() -> None:
    with pytest.raises(UnsafePathError):
        _validate_root(Path("relative/project"))


def test_missing_root_rejected(tmp_path: Path) -> None:
    with pytest.raises(AssetValidationError):
        _validate_root(tmp_path / "missing")


def test_file_as_root_rejected(tmp_path: Path) -> None:
    file_path = tmp_path / "file.txt"
    file_path.write_text("test", encoding="utf-8")

    with pytest.raises(AssetValidationError):
        _validate_root(file_path)


def test_root_with_spaces(tmp_path: Path) -> None:
    root = tmp_path / "My Project"
    root.mkdir()

    assert _validate_root(root) == root.resolve()


def test_root_with_unicode(tmp_path: Path) -> None:
    root = tmp_path / "Film Projesi Çekimleri"
    root.mkdir()

    assert _validate_root(root) == root.resolve()


def test_root_traversal_rejected(tmp_path: Path) -> None:
    child = tmp_path / "child"
    child.mkdir()

    with pytest.raises(UnsafePathError):
        _validate_root(child / "..")


def test_contained_path(tmp_path: Path) -> None:
    path = tmp_path / "assets" / "image.png"

    _ensure_contained(path, tmp_path)


def test_root_itself_is_contained(tmp_path: Path) -> None:
    _ensure_contained(tmp_path, tmp_path)


def test_external_path_rejected(tmp_path: Path) -> None:
    root = tmp_path / "project"
    outside = tmp_path / "outside" / "image.png"

    with pytest.raises(UnsafePathError):
        _ensure_contained(outside, root)


def test_similar_root_prefix_rejected(tmp_path: Path) -> None:
    root = tmp_path / "assets"
    outside = tmp_path / "assets_backup" / "image.png"

    with pytest.raises(UnsafePathError):
        _ensure_contained(outside, root)


def test_regular_file_is_not_reparse_point(
    tmp_path: Path,
) -> None:
    path = tmp_path / "image.png"
    path.write_bytes(b"test")

    _reject_reparse_point(path)


def test_regular_directory_is_not_reparse_point(
    tmp_path: Path,
) -> None:
    _reject_reparse_point(tmp_path)


def test_missing_path_is_not_reparse_point(
    tmp_path: Path,
) -> None:
    _reject_reparse_point(tmp_path / "missing")


def test_file_symlink_rejected(tmp_path: Path) -> None:
    target = tmp_path / "target.txt"
    target.write_text("test", encoding="utf-8")

    link = tmp_path / "link.txt"

    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symbolic links unavailable: {exc}")

    with pytest.raises(UnsafePathError):
        _reject_reparse_point(link)


def test_directory_symlink_rejected(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target"
    target.mkdir()

    link = tmp_path / "link"

    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symbolic links unavailable: {exc}")

    with pytest.raises(UnsafePathError):
        _validate_root(link)


def test_root_beneath_symlink_rejected(
    tmp_path: Path,
) -> None:
    target = tmp_path / "target"
    target.mkdir()
    (target / "child").mkdir()

    link = tmp_path / "link"

    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symbolic links unavailable: {exc}")

    with pytest.raises(UnsafePathError):
        _validate_root(link / "child")


def test_dangling_symlink_rejected(tmp_path: Path) -> None:
    link = tmp_path / "dangling.txt"

    try:
        link.symlink_to(tmp_path / "missing.txt")
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symbolic links unavailable: {exc}")

    with pytest.raises(UnsafePathError):
        _reject_reparse_point(link)


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Create an isolated local project structure."""
    project = tmp_path / "Film Project"
    project.mkdir()

    (project / "assets").mkdir()
    (project / "output").mkdir()

    (project / "assets" / "image.png").write_bytes(b"test-image")
    (project / "assets" / "audio.wav").write_bytes(b"test-audio")

    return project.resolve()


@pytest.fixture
def resolver(project_root: Path) -> LocalPathResolver:
    """Create a configured local path resolver."""
    return LocalPathResolver(
        project_root=project_root,
        asset_root=project_root / "assets",
        output_root=project_root / "output",
    )


def test_local_resolver_satisfies_protocol(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    provider: PathResolver = resolver

    assert provider.resolve_asset("assets/image.png") == (project_root / "assets" / "image.png")


def test_resolve_existing_image(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    result = resolver.resolve_asset("assets/image.png")

    assert result == project_root / "assets" / "image.png"
    assert result.is_absolute()


def test_resolve_existing_audio(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    result = resolver.resolve_asset("assets/audio.wav")

    assert result == project_root / "assets" / "audio.wav"


def test_resolve_asset_windows_separator(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    result = resolver.resolve_asset(r"assets\image.png")

    assert result == project_root / "assets" / "image.png"


def test_resolve_asset_with_spaces(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    asset = project_root / "assets" / "My Image.png"
    asset.write_bytes(b"test-image")

    assert resolver.resolve_asset("assets/My Image.png") == asset


def test_resolve_asset_with_unicode(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    asset = project_root / "assets" / "çekim.png"
    asset.write_bytes(b"test-image")

    assert resolver.resolve_asset("assets/çekim.png") == asset


def test_resolve_missing_asset(
    resolver: LocalPathResolver,
) -> None:
    with pytest.raises(AssetValidationError):
        resolver.resolve_asset("assets/missing.png")


def test_resolve_directory_as_asset(
    resolver: LocalPathResolver,
) -> None:
    with pytest.raises(AssetValidationError):
        resolver.resolve_asset("assets")


def test_resolve_asset_outside_authorized_root(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    private = project_root / "private.txt"
    private.write_text("private", encoding="utf-8")

    with pytest.raises(UnsafePathError):
        resolver.resolve_asset("private.txt")


def test_resolve_asset_from_output_root_rejected(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    output = project_root / "output" / "video.mp4"
    output.write_bytes(b"test-video")

    with pytest.raises(UnsafePathError):
        resolver.resolve_asset("output/video.mp4")


@pytest.mark.parametrize(
    "relative_path",
    [
        "../secret.txt",
        "assets/../secret.txt",
        "C:/Windows/file.txt",
        "C:file.txt",
        "https://example.com/image.png",
        "assets/CON.png",
    ],
)
def test_resolve_unsafe_asset(
    resolver: LocalPathResolver,
    relative_path: str,
) -> None:
    with pytest.raises(UnsafePathError):
        resolver.resolve_asset(relative_path)


def test_resolve_new_output(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    result = resolver.resolve_output("pilot.mp4")

    assert result == project_root / "output" / "pilot.mp4"
    assert not result.exists()


def test_resolve_nested_output(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    result = resolver.resolve_output("episodes/pilot.mp4")

    assert result == (project_root / "output" / "episodes" / "pilot.mp4")
    assert not result.parent.exists()


def test_resolve_existing_output_without_modification(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    output = project_root / "output" / "pilot.mp4"
    original = b"existing-video"
    output.write_bytes(original)

    assert resolver.resolve_output("pilot.mp4") == output
    assert output.read_bytes() == original


def test_resolve_directory_as_output_rejected(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    directory = project_root / "output" / "episodes"
    directory.mkdir()

    with pytest.raises(UnsafePathError):
        resolver.resolve_output("episodes")


def test_output_parent_is_file_rejected(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    file_path = project_root / "output" / "blocked"
    file_path.write_bytes(b"test")

    with pytest.raises(UnsafePathError):
        resolver.resolve_output("blocked/pilot.mp4")


@pytest.mark.parametrize(
    "relative_path",
    [
        "../pilot.mp4",
        "../assets/image.png",
        "C:/pilot.mp4",
        r"\\server\share\pilot.mp4",
        "pilot.mp4:stream",
        "CON.mp4",
    ],
)
def test_resolve_unsafe_output(
    resolver: LocalPathResolver,
    relative_path: str,
) -> None:
    with pytest.raises(UnsafePathError):
        resolver.resolve_output(relative_path)


def test_external_asset_root_rejected(
    project_root: Path,
    tmp_path: Path,
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()

    with pytest.raises(UnsafePathError):
        LocalPathResolver(
            project_root,
            outside,
            project_root / "output",
        )


def test_external_output_root_rejected(
    project_root: Path,
    tmp_path: Path,
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()

    with pytest.raises(UnsafePathError):
        LocalPathResolver(
            project_root,
            project_root / "assets",
            outside,
        )


def test_identical_roots_rejected(
    project_root: Path,
) -> None:
    assets = project_root / "assets"

    with pytest.raises(UnsafePathError):
        LocalPathResolver(project_root, assets, assets)


def test_output_root_inside_asset_root_rejected(
    project_root: Path,
) -> None:
    assets = project_root / "assets"
    nested = assets / "output"
    nested.mkdir()

    with pytest.raises(UnsafePathError):
        LocalPathResolver(project_root, assets, nested)


def test_asset_root_inside_output_root_rejected(
    project_root: Path,
) -> None:
    output = project_root / "output"
    nested = output / "assets"
    nested.mkdir()

    with pytest.raises(UnsafePathError):
        LocalPathResolver(project_root, nested, output)


def test_resolver_rejects_external_file_symlink(
    resolver: LocalPathResolver,
    project_root: Path,
    tmp_path: Path,
) -> None:
    target = tmp_path / "external.png"
    target.write_bytes(b"external")

    link = project_root / "assets" / "link.png"
    link.symlink_to(target)

    with pytest.raises(UnsafePathError):
        resolver.resolve_asset("assets/link.png")


def test_resolver_rejects_external_directory_symlink(
    resolver: LocalPathResolver,
    project_root: Path,
    tmp_path: Path,
) -> None:
    outside = tmp_path / "external"
    outside.mkdir()
    (outside / "image.png").write_bytes(b"external")

    link = project_root / "assets" / "linked"
    link.symlink_to(outside, target_is_directory=True)

    with pytest.raises(UnsafePathError):
        resolver.resolve_asset("assets/linked/image.png")


def test_resolver_rejects_internal_symlink(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    target = project_root / "assets" / "image.png"
    link = project_root / "assets" / "linked.png"

    link.symlink_to(target)

    with pytest.raises(UnsafePathError):
        resolver.resolve_asset("assets/linked.png")


def test_resolver_rejects_dangling_symlink(
    resolver: LocalPathResolver,
    project_root: Path,
) -> None:
    link = project_root / "assets" / "missing.png"

    link.symlink_to(project_root / "assets" / "nonexistent.png")

    with pytest.raises(UnsafePathError):
        resolver.resolve_asset("assets/missing.png")


def test_resolver_rejects_output_symlink(
    resolver: LocalPathResolver,
    project_root: Path,
    tmp_path: Path,
) -> None:
    target = tmp_path / "protected.mp4"
    original = b"protected-content"
    target.write_bytes(original)

    link = project_root / "output" / "pilot.mp4"
    link.symlink_to(target)

    with pytest.raises(UnsafePathError):
        resolver.resolve_output("pilot.mp4")

    assert target.read_bytes() == original


def _create_junction(link: Path, target: Path) -> None:
    """Create a Windows directory junction for testing."""
    if os.name != "nt":
        pytest.skip("Windows junction test.")

    command = [
        "cmd.exe",
        "/d",
        "/c",
        "mklink",
        "/J",
        str(link),
        str(target),
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        timeout=10,
        shell=False,
        check=False,
    )

    assert result.returncode == 0, f"Junction creation failed: {result.stderr!r}"


def test_resolver_rejects_asset_junction(
    resolver: LocalPathResolver,
    project_root: Path,
    tmp_path: Path,
) -> None:
    outside = tmp_path / "external-assets"
    outside.mkdir()
    (outside / "image.png").write_bytes(b"external")

    junction = project_root / "assets" / "junction"
    _create_junction(junction, outside)

    try:
        with pytest.raises(UnsafePathError):
            resolver.resolve_asset("assets/junction/image.png")
    finally:
        junction.rmdir()


def test_resolver_rejects_output_junction(
    resolver: LocalPathResolver,
    project_root: Path,
    tmp_path: Path,
) -> None:
    outside = tmp_path / "external-output"
    outside.mkdir()

    junction = project_root / "output" / "junction"
    _create_junction(junction, outside)

    try:
        with pytest.raises(UnsafePathError):
            resolver.resolve_output("junction/pilot.mp4")
    finally:
        junction.rmdir()


def test_junction_root_rejected(
    project_root: Path,
    tmp_path: Path,
) -> None:
    outside = tmp_path / "external-root"
    outside.mkdir()

    junction = project_root / "linked-assets"
    _create_junction(junction, outside)

    try:
        with pytest.raises(UnsafePathError):
            LocalPathResolver(
                project_root,
                junction,
                project_root / "output",
            )
    finally:
        junction.rmdir()


def test_unreadable_asset_rejected(
    resolver: LocalPathResolver,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def deny_open(
        *args: object,
        **kwargs: object,
    ) -> None:
        raise PermissionError("Access denied.")

    monkeypatch.setattr(Path, "open", deny_open)

    with pytest.raises(AssetValidationError):
        resolver.resolve_asset("assets/image.png")


def test_path_inspection_failure_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def deny_lstat(
        *args: object,
        **kwargs: object,
    ) -> None:
        raise PermissionError("Access denied.")

    monkeypatch.setattr(Path, "lstat", deny_lstat)

    with pytest.raises(UnsafePathError):
        _reject_reparse_point(tmp_path)
