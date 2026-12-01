"""Permanent acceptance tests for deterministic pilot fixtures."""

import hashlib
import importlib.util
import json
import shutil
import struct
import wave
from pathlib import Path

import pytest
from PIL import Image

from ai_film_studio.bootstrap import (
    build_validation_dependencies,
)
from ai_film_studio.config import ApplicationSettings
from ai_film_studio.infrastructure.storyboard_loader import (
    LocalStoryboardLoader,
)

REPOSITORY = Path(__file__).resolve().parents[2]

SCRIPT = REPOSITORY / "scripts" / "generate_pilot_fixtures.py"

CANONICAL = REPOSITORY / "tests" / "fixtures" / "storyboards" / "pilot.json"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def generator(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "pilot_fixture_generator",
        SCRIPT,
    )

    assert spec is not None
    assert spec.loader is not None

    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    repository = tmp_path.resolve()

    canonical = repository / "tests" / "fixtures" / "storyboards" / "pilot.json"

    canonical.parent.mkdir(
        parents=True,
        exist_ok=False,
    )

    shutil.copyfile(
        CANONICAL,
        canonical,
    )

    allowed = repository / "output" / "phase-h"

    allowed.mkdir(
        parents=True,
        exist_ok=False,
    )

    monkeypatch.setattr(
        module,
        "REPOSITORY",
        repository,
    )

    monkeypatch.setattr(
        module,
        "CANONICAL_STORYBOARD",
        canonical,
    )

    return module, allowed


@pytest.fixture
def generated_project(generator):
    module, allowed = generator

    root = allowed / "pilot-test"

    manifest_path = module.generate_project(root)

    assert manifest_path == (root / "fixture-manifest.json")

    return root


@pytest.mark.parametrize(
    "index",
    [1, 2, 3, 4, 5, 6],
)
def test_image_reproduction(generator, tmp_path, index):
    module, _ = generator

    first = tmp_path / "first.png"
    second = tmp_path / "second.png"

    module.generate_image(first, index)
    module.generate_image(second, index)

    assert sha256(first) == sha256(second)

    with Image.open(first) as image:
        assert image.format == "PNG"
        assert image.mode == "RGB"
        assert image.size == (960, 540)

        image.verify()


@pytest.mark.parametrize(
    ("rate", "channels", "frequency"),
    [
        (24000, 1, 200),
        (48000, 2, 240),
        (44100, 1, 300),
        (48000, 2, 360),
    ],
)
def test_audio_reproduction(
    generator,
    tmp_path,
    rate,
    channels,
    frequency,
):
    module, _ = generator

    first = tmp_path / "first.wav"
    second = tmp_path / "second.wav"

    for path in (first, second):
        module.generate_audio(
            path,
            rate,
            channels,
            1,
            frequency,
        )

    assert sha256(first) == sha256(second)

    with wave.open(str(first), "rb") as audio:
        assert audio.getframerate() == rate
        assert audio.getnchannels() == channels
        assert audio.getsampwidth() == 2
        assert audio.getnframes() == rate
        assert audio.getcomptype() == "NONE"

        data = audio.readframes(rate)

    samples = [item[0] for item in struct.iter_unpack("<h", data)]

    assert len(samples) == rate * channels
    assert min(samples) < 0
    assert max(samples) > 0

    assert max(abs(sample) for sample in samples) <= 3500

    assert samples[:channels] == [0] * channels

    assert samples[-channels:] == ([0] * channels)


def test_independent_project_reproduction(
    generator,
):
    module, allowed = generator

    original_hash = sha256(module.CANONICAL_STORYBOARD)

    first = allowed / "pilot-first"
    second = allowed / "pilot-second"

    manifest_a = module.generate_project(first)
    manifest_b = module.generate_project(second)

    assert manifest_a.read_bytes() == (manifest_b.read_bytes())

    manifest = json.loads(manifest_a.read_text(encoding="utf-8"))

    assert manifest["schema_version"] == "1.0"
    assert manifest["total_shots"] == 6
    assert manifest["total_frames"] == 1440

    assert len(manifest["files"]) == 11

    assert manifest["canonical_storyboard_sha256"] == original_hash

    for record in manifest["files"]:
        a = first / record["path"]
        b = second / record["path"]

        assert a.is_file()
        assert b.is_file()

        assert sha256(a) == record["sha256"]
        assert sha256(b) == record["sha256"]

        assert a.stat().st_size == (record["size_bytes"])

        assert b.stat().st_size == (record["size_bytes"])

    assert sha256(module.CANONICAL_STORYBOARD) == original_hash


def test_generated_storyboard_contract(
    generated_project,
):
    canonical = LocalStoryboardLoader().load(CANONICAL)

    generated = LocalStoryboardLoader().load(generated_project / "storyboard.json")

    assert generated.schema_version == (canonical.schema_version)

    assert generated.storyboard_id == (canonical.storyboard_id)

    assert generated.title == canonical.title

    assert generated.shot_count == 6
    assert generated.total_frames == 1440

    assert generated.total_duration_seconds == 60

    for original, actual in zip(
        canonical.shots,
        generated.shots,
        strict=True,
    ):
        assert actual.shot_id == original.shot_id
        assert actual.image_path == original.image_path

        assert actual.duration_frames == (original.duration_frames)

        assert actual.camera_motion == (original.camera_motion)

    assert [shot.audio_path for shot in generated.shots] == [
        "assets/shot-001.wav",
        "assets/shot-002.wav",
        None,
        "assets/shot-004.wav",
        "assets/shot-005.wav",
        None,
    ]


def test_production_validation(
    generated_project,
):
    root = generated_project

    dependencies = build_validation_dependencies(ApplicationSettings(project_root=root))

    storyboard = LocalStoryboardLoader().load(root / "storyboard.json")

    validated = dependencies.storyboard_validator.validate(storyboard)

    assert len(validated.shots) == 6

    assert not (root / ".cache").exists()


def test_distinct_source_images(
    generated_project,
):
    images = sorted((generated_project / "assets").glob("*.png"))

    assert len(images) == 6

    assert len({sha256(image) for image in images}) == 6


@pytest.mark.parametrize(
    ("index", "rate", "channels", "seconds"),
    [
        (1, 24000, 1, 10),
        (2, 48000, 2, 6),
        (4, 44100, 1, 10),
        (5, 48000, 2, 8),
    ],
)
def test_full_project_audio_profiles(
    generated_project,
    index,
    rate,
    channels,
    seconds,
):
    path = generated_project / "assets" / f"shot-{index:03d}.wav"

    with wave.open(str(path), "rb") as audio:
        assert audio.getframerate() == rate
        assert audio.getnchannels() == channels
        assert audio.getsampwidth() == 2
        assert audio.getnframes() == rate * seconds
        assert audio.getcomptype() == "NONE"


def test_existing_project_is_not_overwritten(
    generator,
):
    module, allowed = generator

    root = allowed / "pilot-protected"

    root.mkdir()

    sentinel = root / "protected.txt"

    sentinel.write_bytes(b"existing project must survive")

    with pytest.raises(FileExistsError):
        module.generate_project(root)

    assert sentinel.read_bytes() == (b"existing project must survive")

    assert sorted(root.iterdir()) == [sentinel]


@pytest.mark.parametrize(
    "location",
    [
        "relative",
        "wrong-parent",
        "wrong-prefix",
        "nested",
    ],
)
def test_invalid_project_destinations(
    generator,
    location,
):
    module, allowed = generator

    destinations = {
        "relative": Path("pilot-relative"),
        "wrong-parent": allowed.parent / "pilot-wrong",
        "wrong-prefix": allowed / "not-allowed",
        "nested": allowed / "nested" / "pilot-test",
    }

    root = destinations[location]

    with pytest.raises(ValueError):
        module.generate_project(root)

    assert not root.exists()


def test_invalid_canonical_duration(
    generator,
):
    module, allowed = generator

    canonical = module.CANONICAL_STORYBOARD

    document = json.loads(canonical.read_text(encoding="utf-8"))

    document["shots"][0]["duration_frames"] = 120

    canonical.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    root = allowed / "pilot-invalid"

    with pytest.raises(
        ValueError,
        match="Unexpected canonical pilot profile",
    ):
        module.generate_project(root)

    assert not root.exists()


def test_invalid_canonical_image_path(
    generator,
):
    module, allowed = generator

    canonical = module.CANONICAL_STORYBOARD

    document = json.loads(canonical.read_text(encoding="utf-8"))

    document["shots"][0]["image_path"] = "assets/wrong-image.png"

    canonical.write_text(
        json.dumps(document),
        encoding="utf-8",
    )

    root = allowed / "pilot-invalid"

    with pytest.raises(
        ValueError,
        match="Unexpected canonical image path",
    ):
        module.generate_project(root)

    assert not root.exists()
