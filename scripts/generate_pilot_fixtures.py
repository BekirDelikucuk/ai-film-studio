"""Generate deterministic local media for the technical pilot."""

import argparse
import hashlib
import json
import struct
import wave
from pathlib import Path

from PIL import Image, ImageDraw

from ai_film_studio.infrastructure.storyboard_loader import (
    LocalStoryboardLoader,
)

REPOSITORY = Path(__file__).resolve().parents[1]

CANONICAL_STORYBOARD = REPOSITORY / "tests" / "fixtures" / "storyboards" / "pilot.json"

WIDTH = 960
HEIGHT = 540

PALETTES = (
    ((24, 42, 62), (88, 126, 150)),
    ((35, 58, 48), (105, 155, 125)),
    ((54, 40, 68), (139, 111, 165)),
    ((68, 43, 29), (177, 125, 78)),
    ((30, 55, 71), (79, 150, 175)),
    ((53, 53, 60), (145, 145, 158)),
)

AUDIO_PROFILES = {
    1: (24000, 1, 10, 200),
    2: (48000, 2, 6, 240),
    4: (44100, 1, 10, 300),
    5: (48000, 2, 8, 360),
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_image(
    path: Path,
    index: int,
) -> None:
    background, foreground = PALETTES[index - 1]

    image = Image.new(
        "RGB",
        (WIDTH, HEIGHT),
        background,
    )

    draw = ImageDraw.Draw(image)

    for y in range(HEIGHT):
        color = tuple(
            background[channel] + ((foreground[channel] - background[channel]) * y) // (HEIGHT - 1)
            for channel in range(3)
        )

        draw.line(
            (0, y, WIDTH - 1, y),
            fill=color,
        )

    for x in range(0, WIDTH, 80):
        draw.line(
            (x, 0, x, HEIGHT - 1),
            fill=(72, 85, 98),
            width=1,
        )

    for y in range(0, HEIGHT, 60):
        draw.line(
            (0, y, WIDTH - 1, y),
            fill=(72, 85, 98),
            width=1,
        )

    draw.polygon(
        [
            (0, 460),
            (180, 240),
            (310, 390),
            (510, 160),
            (740, 420),
            (959, 280),
            (959, 539),
            (0, 539),
        ],
        fill=(18, 27, 38),
    )

    center_x = 150 + index * 90

    draw.ellipse(
        (
            center_x - 45,
            85,
            center_x + 45,
            175,
        ),
        fill=(220, 190, 110),
    )

    draw.rectangle(
        (70, 110, 110, 400),
        fill=(180, 70, 55),
    )

    draw.rectangle(
        (790, 200, 900, 280),
        fill=(65, 170, 165),
    )

    draw.rectangle(
        (36, 36, 923, 503),
        outline=(225, 225, 225),
        width=3,
    )

    for marker in range(index):
        x = 60 + marker * 42

        draw.rectangle(
            (x, 465, x + 25, 485),
            fill=(240, 220, 150),
        )

    image.save(
        path,
        format="PNG",
        optimize=False,
        compress_level=9,
    )


def generate_audio(
    path: Path,
    sample_rate: int,
    channels: int,
    seconds: int,
    frequency: int,
) -> None:
    total_samples = sample_rate * seconds
    amplitude = 3500
    fade_samples = sample_rate // 20

    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(channels)
        stream.setsampwidth(2)
        stream.setframerate(sample_rate)

        block = bytearray()

        for index in range(total_samples):
            phase = (index * frequency) % sample_rate

            triangle = (
                4 * phase if phase <= sample_rate // 2 else 4 * (sample_rate - phase)
            ) - sample_rate

            envelope = min(
                index,
                total_samples - 1 - index,
                fade_samples,
            )

            sample = (amplitude * triangle * envelope) // (sample_rate * fade_samples)

            block.extend(struct.pack("<h", sample))

            if channels == 2:
                block.extend(struct.pack("<h", sample // 2))

            if len(block) >= 65536:
                stream.writeframesraw(block)
                block.clear()

        if block:
            stream.writeframesraw(block)


def generate_project(root: Path) -> Path:
    allowed_root = (REPOSITORY / "output" / "phase-h").resolve(strict=True)

    if not root.is_absolute() or root.parent != allowed_root or not root.name.startswith("pilot-"):
        raise ValueError("Use a new pilot-* directory under output/phase-h.")

    if root.exists() or root.is_symlink():
        raise FileExistsError(root)

    original_hash = digest(CANONICAL_STORYBOARD)

    canonical = LocalStoryboardLoader().load(CANONICAL_STORYBOARD)

    if (
        canonical.shot_count != 6
        or canonical.total_frames != 1440
        or any(shot.duration_frames != 240 for shot in canonical.shots)
    ):
        raise ValueError("Unexpected canonical pilot profile.")

    document = canonical.model_dump(mode="json")

    for index, shot in enumerate(document["shots"], start=1):
        expected = f"assets/shot-{index:03d}.png"

        if shot["image_path"] != expected:
            raise ValueError(f"Unexpected canonical image path: {expected}")

    root.mkdir(exist_ok=False)

    assets = root / "assets"
    assets.mkdir()

    (root / "output").mkdir()

    for index, shot in enumerate(document["shots"], start=1):
        image_name = f"shot-{index:03d}.png"

        generate_image(
            assets / image_name,
            index,
        )

        if index in AUDIO_PROFILES:
            audio_name = f"shot-{index:03d}.wav"

            generate_audio(
                assets / audio_name,
                *AUDIO_PROFILES[index],
            )

            shot["audio_path"] = f"assets/{audio_name}"

        else:
            shot["audio_path"] = None

    storyboard_path = root / "storyboard.json"

    storyboard_path.write_text(
        json.dumps(
            document,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )

    generated = LocalStoryboardLoader().load(storyboard_path)

    assert generated.total_frames == 1440

    records = []

    for file in sorted([storyboard_path, *assets.iterdir()]):
        records.append(
            {
                "path": file.relative_to(root).as_posix(),
                "size_bytes": file.stat().st_size,
                "sha256": digest(file),
            }
        )

    manifest = {
        "schema_version": "1.0",
        "canonical_storyboard_sha256": original_hash,
        "total_shots": 6,
        "total_frames": 1440,
        "files": records,
    }

    manifest_path = root / "fixture-manifest.json"

    manifest_path.write_text(
        json.dumps(
            manifest,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )

    assert digest(CANONICAL_STORYBOARD) == original_hash

    return manifest_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--project-root",
        required=True,
        type=Path,
    )

    args = parser.parse_args()

    root = args.project_root

    if not root.is_absolute():
        root = Path.cwd() / root

    manifest = generate_project(root)

    print("PROJECT ROOT:", root)
    print("IMAGES: 6")
    print("WAV FILES: 4")
    print("SILENT SHOTS: 2")
    print("TOTAL FRAMES: 1440")
    print("MANIFEST:", manifest)
    print("SUCCESS: Deterministic pilot fixtures generated.")


if __name__ == "__main__":
    main()
