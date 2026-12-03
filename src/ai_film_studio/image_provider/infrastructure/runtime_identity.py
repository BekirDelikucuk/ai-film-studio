"""Read-only runtime identity checks; no model loading or download."""

import hashlib
import subprocess
from dataclasses import dataclass
from pathlib import Path

from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.profile import ModelProfile
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore, strict_json
from ai_film_studio.storyboard.application.content_identity import content_sha256


def file_digest(path: Path) -> str:
    CandidateStore._inspect(path)
    if not path.is_file():
        raise ImageProviderError("Missing runtime identity file.")
    try:
        with path.open("rb") as handle:
            before = path.stat()
            result = hashlib.file_digest(handle, "sha256").hexdigest()
            after = path.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (
            after.st_size,
            after.st_mtime_ns,
            after.st_ino,
        ):
            raise ImageProviderError("Runtime identity file changed while reading.")
        return result
    except OSError as exc:
        raise ImageProviderError("Cannot read runtime identity file.") from exc


def verify_file(path: Path, expected: str) -> None:
    if file_digest(path) != expected:
        raise ImageProviderError(f"Runtime file digest mismatch: {path.name}")


def tree_manifest(root: Path) -> dict[str, str]:
    CandidateStore._inspect(root)
    if not root.is_dir():
        raise ImageProviderError("Missing adapter directory.")
    result: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        CandidateStore._inspect(path)
        if path.is_dir():
            continue
        if len(result) >= 1024:
            raise ImageProviderError("Adapter inventory exceeds bounds.")
        result[path.relative_to(root).as_posix()] = file_digest(path)
    if not result:
        raise ImageProviderError("Empty adapter inventory.")
    return result


def command(args: list[str], cwd: Path) -> bytes:
    try:
        return subprocess.run(args, cwd=cwd, check=True, capture_output=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        raise ImageProviderError("Runtime identity command failed.") from exc


@dataclass(frozen=True)
class RuntimePaths:
    python: Path
    comfy: Path
    adapter_source: Path
    models: Path

    def _model_files(self, profile: ModelProfile) -> dict[Path, str]:
        return {
            self.models / directory / model.name: model.sha256
            for directory, model in (
                ("checkpoints", profile.checkpoint),
                ("vae", profile.vae),
                ("ipadapter", profile.adapter),
                ("clip_vision", profile.encoder),
            )
        }

    def model_stats(self, profile: ModelProfile) -> dict[Path, tuple[int, int, int, int]]:
        result = {}
        for path in self._model_files(profile):
            CandidateStore._inspect(path)
            if not path.is_file():
                raise ImageProviderError("Missing runtime model file.")
            metadata = path.stat()
            result[path] = (
                metadata.st_dev,
                metadata.st_ino,
                metadata.st_size,
                metadata.st_mtime_ns,
            )
        return result

    def verify_models(self, profile: ModelProfile) -> None:
        for path, digest in self._model_files(profile).items():
            verify_file(path, digest)

    def verify(
        self, profile: ModelProfile, *, verify_model_digests: bool = True
    ) -> dict[str, object]:
        """Profile must be independently pinned; never trust a newly observed digest as approval."""
        for path in (self.python, self.comfy, self.adapter_source, self.models):
            CandidateStore._inspect(path)
        if not self.python.is_file():
            raise ImageProviderError("Missing embedded Python.")
        for root, commit in (
            (self.comfy, profile.runtime_commit),
            (self.adapter_source, profile.adapter_commit),
        ):
            if command(["git", "rev-parse", "HEAD"], root).strip() != commit.encode("ascii"):
                raise ImageProviderError("Runtime Git commit mismatch.")
            if command(["git", "status", "--porcelain"], root).strip():
                raise ImageProviderError("Runtime Git tree is not clean.")
        verify_file(self.comfy / "extra_model_paths.yaml", profile.runtime_config_sha256)
        if verify_model_digests:
            self.verify_models(profile)
        installed = tree_manifest(self.comfy / "custom_nodes" / "ComfyUI_IPAdapter_plus")
        if content_sha256(installed) != profile.adapter_source_sha256:
            raise ImageProviderError("Installed adapter inventory mismatch.")
        # The installed inventory is pinned separately from the upstream commit.
        for name, digest in installed.items():
            verify_file(self.adapter_source / name, digest)
        code = (
            "import importlib.metadata as m,json; "
            'print(json.dumps(sorted((d.metadata["Name"].lower(),d.version) '
            'for d in m.distributions() if d.metadata["Name"])))'
        )
        packages = strict_json(command([str(self.python), "-B", "-s", "-c", code], self.comfy))
        if content_sha256(packages) != profile.package_inventory_sha256:
            raise ImageProviderError("Embedded package inventory mismatch.")
        return {
            "model_profile_sha256": profile.identity(),
            "adapter_source_sha256": content_sha256(installed),
            "package_inventory_sha256": content_sha256(packages),
        }
