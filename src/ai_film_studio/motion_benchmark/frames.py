"""Validate the exact native AnimateDiff image sequence."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image

from ai_film_studio.motion_benchmark.workflow import FRAME_COUNT, HEIGHT, WIDTH
from ai_film_studio.storyboard.infrastructure.resource_coordination import _inspect_local

_MAX_FRAME_BYTES = 4 * 1024 * 1024


def verify_frames(folder: Path) -> dict[str, str]:
    """Return ordered frame hashes after bounded full PNG verification."""
    _inspect_local(folder)
    expected = [f"motion-benchmark_{index:05d}_.png" for index in range(1, FRAME_COUNT + 1)]
    if sorted(path.name for path in folder.iterdir()) != expected:
        raise ValueError("Expected exactly 24 ordered frames from the owned motion workflow.")
    digests = {}
    for name in expected:
        path = folder / name
        _inspect_local(path)
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError("Unsafe motion frame path.")
        with path.open("rb") as handle:
            data = handle.read(_MAX_FRAME_BYTES + 1)
        if not 0 < len(data) <= _MAX_FRAME_BYTES:
            raise ValueError("Motion frame exceeds its byte limit.")
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            if (
                image.size != (WIDTH, HEIGHT)
                or image.mode != "RGB"
                or getattr(image, "n_frames", 1) != 1
            ):
                raise ValueError("Invalid motion frame dimensions or RGB mode.")
            image.verify()
        with Image.open(BytesIO(data), formats=["PNG"]) as decoded:
            decoded.load()
        digests[name] = sha256(data).hexdigest()
    return digests
