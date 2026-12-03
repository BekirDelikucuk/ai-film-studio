"""Bounded loopback transport for an externally coordinated, owned ComfyUI session."""

import re
from dataclasses import dataclass
from time import monotonic
from typing import Self
from uuid import UUID

import httpx

from ai_film_studio.image_provider.application.workflow import Workflow
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.storage import (
    MAX_JSON_BYTES,
    MAX_PNG_BYTES,
    strict_json,
    verify_png,
    verify_workflow,
)


@dataclass(frozen=True)
class ProviderResult:
    image: bytes
    history: dict[str, object]
    image_sha256: str


def as_object(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(k, str) for k in value):
        raise ImageProviderError("Expected a JSON object.")
    return dict(value)


def prompt_id(value: object) -> str:
    if not isinstance(value, str):
        raise ImageProviderError("Invalid prompt identity.")
    try:
        if str(UUID(value)) != value:
            raise ValueError("Noncanonical UUID")
    except ValueError as exc:
        raise ImageProviderError("Invalid prompt identity.") from exc
    return value


class ComfyClient:
    """No automatic POST retry. Caller must persist dispatch intent and handle uncertainty."""

    def __init__(self, port: int, *, transport: httpx.BaseTransport | None = None) -> None:
        if type(port) is not int or not 1 <= port <= 65535:
            raise ImageProviderError("Invalid loopback port.")
        self._client = httpx.Client(
            base_url=f"http://127.0.0.1:{port}",
            timeout=httpx.Timeout(5.0),
            trust_env=False,
            follow_redirects=False,
            transport=transport,
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self._client.close()

    def _read(
        self,
        method: str,
        path: str,
        limit: int,
        *,
        body: object = None,
        params: dict[str, str] | None = None,
    ) -> bytes:
        deadline = monotonic() + 10.0
        data = bytearray()
        try:
            with self._client.stream(
                method, path, json=body, params=params, headers={"Accept-Encoding": "identity"}
            ) as response:
                response.raise_for_status()
                if response.headers.get("content-encoding", "identity") != "identity":
                    raise ImageProviderError("Unexpected response encoding.")
                for chunk in response.iter_bytes(chunk_size=65536):
                    if len(data) + len(chunk) > limit or monotonic() > deadline:
                        raise ImageProviderError("Provider response exceeded bounds.")
                    data.extend(chunk)
        except httpx.HTTPError as exc:
            raise ImageProviderError("Local provider transport failed.") from exc
        return bytes(data)

    def _json(self, method: str, path: str, body: object = None) -> dict[str, object]:
        return as_object(strict_json(self._read(method, path, MAX_JSON_BYTES, body=body)))

    def submit(self, workflow: Workflow) -> str:
        try:
            reply = self._json("POST", "/prompt", {"prompt": workflow})
            if reply.get("node_errors") != {}:
                raise ImageProviderError("Provider node validation failed.")
            return prompt_id(reply.get("prompt_id"))
        except ImageProviderError as exc:
            raise ImageProviderError("Submission uncertain; do not retry automatically.") from exc

    def verify_empty(self) -> None:
        if self._json("GET", "/history") != {}:
            raise ImageProviderError("Owned history is not empty.")
        self._verify_queue()

    def _verify_queue(self) -> None:
        queue = self._json("GET", "/queue")
        if queue.get("queue_running") != [] or queue.get("queue_pending") != []:
            raise ImageProviderError("Owned queue is not empty.")

    def verify_terminal(self, identity: str, history: dict[str, object]) -> None:
        self._verify_queue()
        if self._json("GET", "/history") != {prompt_id(identity): history}:
            raise ImageProviderError("Unexpected final history inventory.")

    def result(
        self, identity: str, workflow: Workflow, reference_sha256: str | None
    ) -> ProviderResult | None:
        identity = prompt_id(identity)
        inventory = self._json("GET", "/history")
        if not inventory:
            return None
        if set(inventory) != {identity}:
            raise ImageProviderError("Unexpected prompt history inventory.")
        history = as_object(inventory[identity])
        status = as_object(history.get("status"))
        if status.get("completed") is not True or status.get("status_str") != "success":
            raise ImageProviderError("Provider did not report successful completion.")
        prompt = history.get("prompt")
        if (
            not isinstance(prompt, list)
            or len(prompt) < 5
            or prompt[1] != identity
            or prompt[4] != ["8"]
        ):
            raise ImageProviderError("Unexpected history prompt identity.")
        verify_workflow(prompt[2], workflow, reference_sha256)
        outputs = as_object(history.get("outputs"))
        if set(outputs) != {"8"}:
            raise ImageProviderError("Unexpected output nodes.")
        images = as_object(outputs["8"]).get("images")
        if not isinstance(images, list) or len(images) != 1:
            raise ImageProviderError("Expected exactly one image.")
        image = as_object(images[0])
        filename = image.get("filename")
        prefix = workflow["8"]["inputs"]["filename_prefix"]
        if (
            not isinstance(prefix, str)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,127}", prefix)
            or not isinstance(filename, str)
            or not re.fullmatch(re.escape(prefix) + r"_[0-9]{5}_\.png", filename)
            or image.get("subfolder") != ""
            or image.get("type") != "output"
        ):
            raise ImageProviderError("Unsafe or unexpected provider output name.")
        data = self._read(
            "GET",
            "/view",
            MAX_PNG_BYTES,
            params={"filename": filename, "subfolder": "", "type": "output"},
        )
        return ProviderResult(data, history, verify_png(data, workflow, reference_sha256))
