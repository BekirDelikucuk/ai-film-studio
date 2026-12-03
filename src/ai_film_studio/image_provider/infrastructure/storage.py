"""Bounded candidate storage. Caller holds the project write lock."""

import json
import os
import stat
import tempfile
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import cast

from PIL import Image
from pydantic import TypeAdapter, ValidationError

from ai_film_studio.image_provider.application.workflow import Workflow
from ai_film_studio.image_provider.domain.batch import ImageBatch
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import (
    Identifier,
    ImageApproval,
    ImageBindingManifest,
    ImageCandidate,
    ImageRequest,
    safe_path,
)
from ai_film_studio.storyboard.application.content_identity import canonical_json, content_sha256
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.json_codec import decode_json

MAX_PNG_BYTES = 32 * 1024**2
MAX_JSON_BYTES = 4 * 1024**2


def strict_json(data: bytes) -> object:
    try:
        return decode_json(data, max_bytes=MAX_JSON_BYTES)
    except CreativeValidationError as exc:
        raise ImageProviderError("Invalid bounded JSON evidence.") from exc


def verify_workflow(
    actual: object, expected: Workflow, reference_sha256: str | None, *, reference_node: str = "9"
) -> None:
    """Allow only the observed LoadImage digest annotation."""
    if isinstance(actual, dict) and reference_sha256 is not None:
        actual = actual.copy()
        entry = actual.get(reference_node)
        if isinstance(entry, dict) and "is_changed" in entry:
            if entry["is_changed"] != [reference_sha256]:
                raise ImageProviderError("Unexpected reference digest annotation.")
            actual[reference_node] = {k: v for k, v in entry.items() if k != "is_changed"}
    if json.dumps(actual, sort_keys=True, allow_nan=False) != json.dumps(
        expected, sort_keys=True, allow_nan=False
    ):
        raise ImageProviderError("Workflow evidence differs from submitted workflow.")


def verify_png(data: bytes, workflow: Workflow, reference_sha256: str | None) -> str:
    if not 0 < len(data) <= MAX_PNG_BYTES:
        raise ImageProviderError("PNG size outside permitted bounds.")
    try:
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            if (
                image.size != (1024, 576)
                or image.mode != "RGB"
                or getattr(image, "n_frames", 1) != 1
            ):
                raise ImageProviderError("Expected a single 1024x576 RGB PNG.")
            prompt = image.info.get("prompt")
            if not isinstance(prompt, str):
                raise ImageProviderError("PNG workflow metadata missing.")
            verify_workflow(strict_json(prompt.encode("utf-8")), workflow, reference_sha256)
            image.verify()
        with Image.open(BytesIO(data), formats=["PNG"]) as image:
            image.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ImageProviderError("Invalid PNG evidence.") from exc
    return sha256(data).hexdigest()


class CandidateStore:
    """Immutable candidate directories, exclusively published on Windows."""

    def __init__(self, root: Path) -> None:
        self.root = root.absolute()
        self._inspect(self.root)
        if not self.root.is_dir():
            raise ImageProviderError("Project root must exist.")

    @staticmethod
    def _inspect(path: Path) -> None:
        if not path.is_absolute() or path.drive.startswith("\\") or ".." in path.parts:
            raise ImageProviderError("Expected an absolute local storage path.")
        for component in (*reversed(path.parents), path):
            try:
                metadata = component.lstat()
            except FileNotFoundError:
                continue
            except OSError as exc:
                raise ImageProviderError("Cannot inspect local image path.") from exc
            if stat.S_ISLNK(metadata.st_mode) or (
                getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise ImageProviderError("Links and reparse points are forbidden.")
            if component != path and not stat.S_ISDIR(metadata.st_mode):
                raise ImageProviderError("Storage ancestor is not a directory.")
            if component == path and not (
                stat.S_ISDIR(metadata.st_mode)
                or (stat.S_ISREG(metadata.st_mode) and metadata.st_nlink == 1)
            ):
                raise ImageProviderError("Unsafe image storage entry.")

    def _directory(self, candidate_id: str) -> Path:
        return self._entry("candidates", candidate_id)

    def _entry(self, category: str, identity: str) -> Path:
        try:
            TypeAdapter(Identifier).validate_python(identity, strict=True)
            safe_path(identity)
        except ValueError as exc:
            raise ImageProviderError("Invalid image storage identity.") from exc
        path = self.root / ".images" / category / identity
        self._inspect(path)
        return path

    def load_batch(self, job_id: str) -> ImageBatch:
        folder = self._entry("jobs", job_id)
        try:
            batch = ImageBatch.model_validate(
                strict_json(self._read(folder, "checkpoint.json", MAX_JSON_BYTES))
            )
        except ValidationError as exc:
            raise ImageProviderError("Invalid batch checkpoint.") from exc
        if batch.job_id != job_id:
            raise ImageProviderError("Checkpoint job identity mismatch.")
        return batch

    def save_batch(self, batch: ImageBatch, *, create: bool = False) -> None:
        folder = self._entry("jobs", batch.job_id)
        destination = folder / "checkpoint.json"
        payload = canonical_json(ImageBatch.model_validate(batch))
        strict_json(payload)
        try:
            folder.mkdir(parents=True, exist_ok=not create)
            self._inspect(destination)
            with tempfile.TemporaryDirectory(dir=folder, prefix=".checkpoint-") as staging:
                source = Path(staging) / destination.name
                with source.open("xb") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(source, destination)
        except OSError as exc:
            raise ImageProviderError("Cannot save image checkpoint.") from exc

    def find_candidate(self, candidate_id: str) -> ImageCandidate | None:
        folder = self._directory(candidate_id)
        return self.read(candidate_id) if folder.exists() else None

    def read_approval(self, approval_id: str) -> ImageApproval:
        entry = self._entry("approvals", approval_id)
        data = self._read(entry.parent, f"{entry.name}.json", MAX_JSON_BYTES)
        strict_json(data)
        try:
            approval = ImageApproval.model_validate_json(data)
        except ValidationError as exc:
            raise ImageProviderError("Invalid image approval.") from exc
        if approval.approval_id != approval_id:
            raise ImageProviderError("Approval identity mismatch.")
        return approval

    def publish_approval(self, approval: ImageApproval) -> None:
        entry = self._entry("approvals", approval.approval_id)
        self._publish_record(entry, canonical_json(ImageApproval.model_validate(approval)))

    def publish_export(self, manifest: ImageBindingManifest) -> None:
        entry = self._entry("exports", manifest.export_id)
        self._publish_record(entry, canonical_json(ImageBindingManifest.model_validate(manifest)))

    def _publish_record(self, entry: Path, payload: bytes) -> None:
        if os.name != "nt":
            raise ImageProviderError("Exclusive image record publication requires Windows.")
        destination = entry.with_suffix(".json")
        self._inspect(destination)
        strict_json(payload)
        try:
            entry.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=entry.parent, prefix=".publish-") as staging:
                source = Path(staging) / destination.name
                with source.open("xb") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.rename(source, destination)
        except OSError as exc:
            raise ImageProviderError("Exclusive image record publication failed.") from exc

    def _read(self, folder: Path, name: str, limit: int) -> bytes:
        path = folder / name
        self._inspect(path)
        if not path.is_file():
            raise ImageProviderError(f"Missing candidate evidence: {name}")
        try:
            with path.open("rb") as handle:
                data = handle.read(limit + 1)
        except OSError as exc:
            raise ImageProviderError(f"Cannot read candidate evidence: {name}") from exc
        if len(data) > limit:
            raise ImageProviderError("Candidate evidence exceeds size limit.")
        return data

    def read(self, candidate_id: str) -> ImageCandidate:
        folder = self._directory(candidate_id)
        try:
            record = ImageCandidate.model_validate(
                strict_json(self._read(folder, "candidate.json", MAX_JSON_BYTES))
            )
            request = ImageRequest.model_validate(
                strict_json(self._read(folder, "request.json", MAX_JSON_BYTES))
            )
        except ValidationError as exc:
            raise ImageProviderError("Invalid candidate record.") from exc
        workflow_data = strict_json(self._read(folder, "workflow.json", MAX_JSON_BYTES))
        if not isinstance(workflow_data, dict):
            raise ImageProviderError("Invalid candidate workflow.")
        workflow = cast(Workflow, workflow_data)
        image = self._read(folder, "image.png", MAX_PNG_BYTES)
        ref = request.reference.sha256 if request.reference else None
        prefix = f".images/candidates/{candidate_id}/"
        if (
            record.candidate_id != candidate_id
            or record.revision_id != request.revision_id
            or record.content_sha256 != request.content_sha256
            or record.shot_id != request.shot_id
            or record.request_sha256 != request.identity()
            or record.workflow_sha256 != content_sha256(workflow)
            or record.image_path != prefix + "image.png"
            or record.provenance_reference != prefix + "provenance.json"
            or record.size_bytes != len(image)
            or record.image_sha256 != verify_png(image, workflow, ref)
        ):
            raise ImageProviderError("Candidate identity or media mismatch.")
        strict_json(self._read(folder, "history.json", MAX_JSON_BYTES))
        provenance = strict_json(self._read(folder, "provenance.json", MAX_JSON_BYTES))
        if not isinstance(provenance, dict) or provenance.get("cleanup_verified") is not True:
            raise ImageProviderError("Candidate cleanup evidence is missing or invalid.")
        return record

    def publish(
        self,
        record: ImageCandidate,
        request: ImageRequest,
        workflow: Workflow,
        image: bytes,
        history: object,
        provenance: object,
    ) -> None:
        """Publish only after the service has verified provider and cleanup evidence."""
        if os.name != "nt":
            raise ImageProviderError("Exclusive candidate publication requires Windows.")
        if not isinstance(provenance, dict) or provenance.get("cleanup_verified") is not True:
            raise ImageProviderError("Candidate cleanup evidence is required for publication.")
        folder = self._directory(record.candidate_id)
        if folder.exists():
            raise ImageProviderError("Candidate already exists.")
        ref = request.reference.sha256 if request.reference else None
        prefix = f".images/candidates/{record.candidate_id}/"
        if (
            record.revision_id != request.revision_id
            or record.content_sha256 != request.content_sha256
            or record.shot_id != request.shot_id
            or record.request_sha256 != request.identity()
            or record.workflow_sha256 != content_sha256(workflow)
            or record.image_path != prefix + "image.png"
            or record.provenance_reference != prefix + "provenance.json"
            or record.size_bytes != len(image)
            or record.image_sha256 != verify_png(image, workflow, ref)
        ):
            raise ImageProviderError("Candidate publication identity mismatch.")
        files = {"image.png": image}
        for name, value in (
            ("candidate.json", record),
            ("request.json", request),
            ("workflow.json", workflow),
            ("history.json", history),
            ("provenance.json", provenance),
        ):
            payload = canonical_json(value)
            strict_json(payload)
            files[name] = payload
        try:
            self._inspect(folder.parent)
            folder.parent.mkdir(parents=True, exist_ok=True)
            self._inspect(folder.parent)
            with tempfile.TemporaryDirectory(dir=folder.parent, prefix=".publish-") as name:
                staging = Path(name)
                for filename, payload in files.items():
                    with (staging / filename).open("xb") as handle:
                        handle.write(payload)
                        handle.flush()
                        os.fsync(handle.fileno())
                    if (staging / filename).read_bytes() != payload:
                        raise ImageProviderError("Candidate staging verification failed.")
                self._inspect(folder)
                os.rename(staging, folder)
        except OSError as exc:
            raise ImageProviderError("Candidate publication failed.") from exc
