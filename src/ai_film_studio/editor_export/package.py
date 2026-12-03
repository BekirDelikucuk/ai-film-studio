"""Verify byte identities and publish an exclusive portable editor package."""

import os
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import TypeAdapter

from ai_film_studio.image_provider.domain.models import RelativePath
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.domain.validation import Sha256
from ai_film_studio.storyboard.infrastructure.resource_coordination import _inspect_local


@dataclass(frozen=True)
class Asset:
    source: Path
    relative_path: str
    sha256: str


def _digest(path: Path) -> str:
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def publish_package(
    destination: Path,
    assets: Sequence[Asset],
    details: Mapping[str, object],
    *,
    timeline_csv: bytes | None = None,
) -> None:
    """Publish selected assets into a new directory under the caller's project lock."""
    _inspect_local(destination)
    if destination.exists():
        raise ValueError("Editor package destination already exists.")
    if not 1 <= len(assets) <= 64:
        raise ValueError("Editor package requires between 1 and 64 assets.")
    seen = {"manifest.json", "timeline.csv"}
    for asset in assets:
        try:
            TypeAdapter(RelativePath).validate_python(asset.relative_path, strict=True)
        except ValueError as exc:
            raise ValueError("Expected a safe relative editor asset path.") from exc
        key = asset.relative_path.casefold()
        if key in seen or any(key.startswith(p + "/") or p.startswith(key + "/") for p in seen):
            raise ValueError("Editor package asset paths collide.")
        seen.add(key)
        _inspect_local(asset.source)
        TypeAdapter(Sha256).validate_python(asset.sha256, strict=True)
        if not asset.source.is_file() or asset.source.stat().st_nlink != 1:
            raise ValueError("Editor source must be a regular local file.")
        if _digest(asset.source) != asset.sha256:
            raise ValueError("Editor source digest mismatch.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".editor-stage-") as name:
        staging = Path(name)
        inventory = []
        for asset in assets:
            staged = staging / asset.relative_path
            staged.parent.mkdir(parents=True, exist_ok=True)
            with asset.source.open("rb") as source, staged.open("xb") as output:
                shutil.copyfileobj(source, output)
                output.flush()
                os.fsync(output.fileno())
            if _digest(staged) != asset.sha256:
                raise ValueError("Staged editor asset digest mismatch.")
            inventory.append(
                {
                    "path": asset.relative_path,
                    "sha256": asset.sha256,
                    "bytes": staged.stat().st_size,
                }
            )
        if timeline_csv is not None:
            path = staging / "timeline.csv"
            with path.open("xb") as timeline:
                timeline.write(timeline_csv)
                timeline.flush()
                os.fsync(timeline.fileno())
            inventory.append(
                {"path": path.name, "sha256": _digest(path), "bytes": len(timeline_csv)}
            )
        payload = canonical_json({**details, "schema_version": "1.0", "assets": inventory})
        with (staging / "manifest.json").open("xb") as manifest:
            manifest.write(payload)
            manifest.flush()
            os.fsync(manifest.fileno())
        _inspect_local(destination)
        os.rename(staging, destination)
