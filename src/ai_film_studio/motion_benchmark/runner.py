"""Run a single reviewed AnimateDiff experiment using owned GPU lifecycle controls."""

from hashlib import file_digest, sha256
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from pydantic import Field

from ai_film_studio.image_provider.application.workflow import Workflow
from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import ImageRequest
from ai_film_studio.image_provider.domain.profile import ModelProfile
from ai_film_studio.image_provider.infrastructure.comfyui import as_object
from ai_film_studio.image_provider.infrastructure.runtime import ManagedRuntime
from ai_film_studio.image_provider.infrastructure.runtime_identity import tree_manifest, verify_file
from ai_film_studio.image_provider.infrastructure.storage import verify_workflow
from ai_film_studio.image_provider.infrastructure.windows_backend import (
    WindowsBackend,
    WindowsSession,
    validate_node,
)
from ai_film_studio.motion_benchmark.frames import verify_frames
from ai_film_studio.motion_benchmark.workflow import (
    FRAME_COUNT,
    MOTION_MODEL,
    build_motion_workflow,
)
from ai_film_studio.storyboard.application.content_identity import canonical_json, content_sha256

NODE_PACK = "ComfyUI-AnimateDiff-Evolved"
MOTION_SHA256 = "69ed0f5fef82b110aca51bcab73b21104242bc65d6ab4b8b2a2a94d31cad1bf0"


def validate_frame_inventory(listed: object) -> None:
    if not isinstance(listed, list) or len(listed) != FRAME_COUNT:
        count = len(listed) if isinstance(listed, list) else "non-list"
        raise ImageProviderError(f"Expected {FRAME_COUNT} motion frame records, got {count}.")
    for index, actual in enumerate(listed, 1):
        frame = as_object(actual)
        expected = f"motion-benchmark_{index:05d}_.png"
        if (
            frame.get("filename") != expected
            or frame.get("subfolder") != ""
            or frame.get("type") != "output"
        ):
            raise ImageProviderError(f"Unexpected motion frame identity at position {index}.")


class MotionRetrySettings(ImageSettings):
    """Explicit resource override scoped to the approved motion retry."""

    min_commit_bytes: int = Field(default=12 * 1024**3, ge=9_932_111_872)


class MotionBackend(WindowsBackend):
    """Use a separate base directory and only the reviewed motion extension."""

    def __init__(self, base_directory: Path, parent: WindowsBackend, nodes_sha256: str) -> None:
        super().__init__(parent.root, parent.paths, parent.settings)
        self.base_directory = base_directory
        self.nodes_sha256 = nodes_sha256

    def _verify_identity(self, profile: ModelProfile) -> dict[str, object]:
        identity = super()._verify_identity(profile)
        verify_file(
            self.base_directory / "models" / "animatediff_models" / MOTION_MODEL, MOTION_SHA256
        )
        nodes = tree_manifest(self.base_directory / "custom_nodes" / NODE_PACK)
        if content_sha256(nodes) != self.nodes_sha256:
            raise ImageProviderError("Motion extension source digest mismatch.")
        return {
            **identity,
            "motion_sha256": MOTION_SHA256,
            "motion_nodes_sha256": self.nodes_sha256,
        }

    def _launch_args(self, attempt: Path) -> list[str]:
        args = super()._launch_args(attempt)
        args[args.index("--whitelist-custom-nodes") + 1] = NODE_PACK
        return [*args, "--base-directory", str(self.base_directory), "--lowvram"]


def _collect(
    session: WindowsSession,
    workflow: Workflow,
    image_sha256: str,
) -> dict[str, object]:
    for entry in workflow.values():
        kind = entry["class_type"]
        info = session.client._json("GET", "/object_info/" + kind)
        validate_node(entry, as_object(info.get(kind)))
    session.backend._check(session.process, session.identity)
    session.client.verify_empty()
    prompt = session.client.submit(workflow)
    (session.folder / "motion-prompt.json").write_bytes(canonical_json({"prompt_id": prompt}))
    deadline = monotonic() + session.backend.settings.generation_timeout_seconds
    while monotonic() < deadline:
        session.backend._check(session.process, session.identity)
        inventory = session.client._json("GET", "/history")
        if not inventory:
            sleep(3)
            continue
        if set(inventory) != {prompt}:
            raise ImageProviderError("Unexpected motion history inventory.")
        history = as_object(inventory[prompt])
        with (session.folder / "motion-history.json").open("xb") as detail:
            detail.write(canonical_json(history))
        status = as_object(history.get("status"))
        recorded = history.get("prompt")
        if (
            status.get("completed") is not True
            or status.get("status_str") != "success"
            or not isinstance(recorded, list)
            or len(recorded) < 5
            or recorded[1] != prompt
            or recorded[4] != ["13"]
        ):
            raise ImageProviderError("Motion workflow did not complete successfully.")
        verify_workflow(recorded[2], workflow, image_sha256, reference_node="3")
        outputs = as_object(history.get("outputs"))
        if set(outputs) != {"13"}:
            raise ImageProviderError("Unexpected motion output node.")
        listed = as_object(outputs["13"]).get("images")
        validate_frame_inventory(listed)
        session.client.verify_terminal(prompt, history)
        return history
    raise ImageProviderError("Motion generation timed out and dispatch is unresolved.")


def run_motion(
    runtime: ManagedRuntime,
    profile: ModelProfile,
    request: ImageRequest,
    source: Path,
    expected_sha256: str,
) -> dict[str, object]:
    workflow = build_motion_workflow(request.positive_prompt, request.negative_prompt)
    with source.open("rb") as handle:
        image = handle.read(32 * 1024 * 1024 + 1)
    if len(image) > 32 * 1024 * 1024 or sha256(image).hexdigest() != expected_sha256:
        raise ImageProviderError("Approved motion source image changed.")
    attempt = f"attempt-{uuid4().hex}"
    with runtime.project_operation(), runtime.operation(attempt, request, profile) as owned:
        if not isinstance(owned, WindowsSession):
            raise ImageProviderError("The motion runtime did not supply an owned Windows session.")
        approved = owned.folder / "input" / "approved-shot.png"
        with approved.open("xb") as handle:
            handle.write(image)
        with approved.open("rb") as handle:
            if file_digest(handle, "sha256").hexdigest() != expected_sha256:
                raise ImageProviderError("Staged motion source mismatch.")
        (owned.folder / "motion-workflow.json").write_bytes(canonical_json(workflow))
        _collect(owned, workflow, expected_sha256)
        frames = verify_frames(owned.folder / "output")
    report: dict[str, object] = {
        "attempt_id": attempt,
        "image_sha256": expected_sha256,
        "frames": frames,
        "provenance": runtime.provenance(),
    }
    (owned.folder / "motion-evidence.json").write_bytes(canonical_json(report))
    return report
