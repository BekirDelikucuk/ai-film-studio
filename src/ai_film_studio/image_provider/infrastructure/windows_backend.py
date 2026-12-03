"""Windows-only owned ComfyUI backend. Live use requires explicit acceptance testing."""

import os
import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep

from pydantic import TypeAdapter

from ai_film_studio.image_provider.application.workflow import Node, Workflow
from ai_film_studio.image_provider.config import ImageSettings
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import Identifier, ImageRequest, safe_path
from ai_film_studio.image_provider.domain.profile import ModelProfile
from ai_film_studio.image_provider.infrastructure.comfyui import (
    ComfyClient,
    ProviderResult,
    as_object,
)
from ai_film_studio.image_provider.infrastructure.resources import (
    ImageResourceSession,
    ResourceSample,
)
from ai_film_studio.image_provider.infrastructure.runtime_identity import RuntimePaths, command
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore, strict_json
from ai_film_studio.storyboard.application.content_identity import canonical_json


def launch_args(paths: RuntimePaths, settings: ImageSettings, attempt: Path) -> list[str]:
    return [
        str(paths.python),
        "-B",
        "-s",
        str(paths.comfy / "main.py"),
        "--offline",
        "--disable-all-custom-nodes",
        "--whitelist-custom-nodes",
        "ComfyUI_IPAdapter_plus",
        "--disable-auto-launch",
        "--listen",
        "127.0.0.1",
        "--port",
        str(settings.port),
        "--input-directory",
        str(attempt / "input"),
        "--output-directory",
        str(attempt / "output"),
        "--temp-directory",
        str(attempt / "temp"),
    ]


def validate_node(node: Node, info: dict[str, object]) -> None:
    schema = as_object(info.get("input"))
    required = as_object(schema.get("required", {}))
    allowed = {**required, **as_object(schema.get("optional", {}))}
    if not set(required) <= set(node["inputs"]) <= set(allowed):
        raise ImageProviderError("Workflow inputs differ from registered node schema.")
    for key, value in node["inputs"].items():
        spec = allowed[key]
        if not isinstance(spec, list) or not spec:
            raise ImageProviderError("Invalid registered node input schema.")
        if isinstance(spec[0], list) and value not in spec[0]:
            raise ImageProviderError("Workflow option is absent from registered node schema.")


class WindowsBackend:
    def __init__(self, root: Path, paths: RuntimePaths, settings: ImageSettings) -> None:
        self.root = CandidateStore(root).root
        self.paths = paths
        self.settings = settings
        self._evidence: dict[str, object] = {}
        self._identity: dict[str, object] = {}
        self._batch_model_stats: dict[Path, tuple[int, int, int, int]] | None = None
        self._batch_profile: ModelProfile | None = None
        self.samples: list[dict[str, object]] = []

    @contextmanager
    def verify_batch(self, profile: ModelProfile) -> Iterator[None]:
        if self._batch_profile is not None:
            raise ImageProviderError("Nested model verification is forbidden.")
        stats = self.paths.model_stats(profile)
        self.paths.verify_models(profile)
        self._batch_model_stats, self._batch_profile = stats, profile
        try:
            self._verify_model_stats(profile)
            yield
        finally:
            self._batch_model_stats, self._batch_profile = None, None
            self.paths.verify_models(profile)

    def _verify_model_stats(self, profile: ModelProfile) -> None:
        if (
            profile != self._batch_profile
            or self.paths.model_stats(profile) != self._batch_model_stats
        ):
            raise ImageProviderError("Pinned batch model identity changed.")

    def _verify_identity(self, profile: ModelProfile) -> dict[str, object]:
        in_batch = self._batch_profile is not None
        if in_batch:
            self._verify_model_stats(profile)
        return self.paths.verify(profile, verify_model_digests=not in_batch)

    def _ps(self, script: str) -> object:
        return strict_json(
            command(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    '$ErrorActionPreference="Stop"; '
                    "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); "
                    + script,
                ],
                self.root,
            )
        )

    def listeners(self) -> list[dict[str, object]]:
        ports = sorted({8188, 8189, self.settings.port})
        values = ",".join(str(p) for p in ports)
        rows = self._ps(
            f"$r=@(Get-NetTCPConnection -State Listen | Where-Object "
            f"{{$_.LocalPort -in @({values})}} | Select-Object "
            "LocalAddress,LocalPort,OwningProcess); "
            "ConvertTo-Json -InputObject $r -Compress"
        )
        if not isinstance(rows, list):
            raise ImageProviderError("Invalid listener inventory.")
        return [as_object(row) for row in rows]

    def processes(self) -> list[dict[str, object]]:
        rows = self._ps(
            "$r=@(Get-CimInstance Win32_Process | Select-Object "
            "ProcessId,ParentProcessId,ExecutablePath,CreationDate); "
            "ConvertTo-Json -InputObject $r -Compress"
        )
        if not isinstance(rows, list):
            raise ImageProviderError("Invalid process inventory.")
        return [as_object(row) for row in rows]

    def ollama_idle(self) -> None:
        try:
            with ComfyClient(11434) as client:
                inventory = client._json("GET", "/api/ps")
        except ImageProviderError as exc:
            raise ImageProviderError("Cannot verify Ollama residency.") from exc
        if inventory.get("models") != []:
            raise ImageProviderError("Ollama still has resident models.")

    def sample(self) -> ResourceSample:
        raw = (
            command(
                [
                    "nvidia-smi",
                    "--query-gpu=memory.free,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                self.root,
            )
            .decode("ascii")
            .strip()
        )
        if len(raw.splitlines()) != 1:
            raise ImageProviderError("Expected exactly one GPU telemetry row.")
        try:
            free, temperature = (int(v.strip()) for v in raw.split(","))
            memory = as_object(
                self._ps(
                    "$m=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory; "
                    "@{ram_mib=[int64]$m.AvailableMBytes; "
                    "commit_bytes=([int64]$m.CommitLimit-[int64]$m.CommittedBytes)} "
                    "| ConvertTo-Json -Compress"
                )
            )
            sample = ResourceSample.model_validate(
                {
                    **memory,
                    "gpu_free_mib": free,
                    "gpu_temperature_c": temperature,
                    "disk_free_bytes": min(
                        shutil.disk_usage(self.root).free, shutil.disk_usage(self.paths.comfy).free
                    ),
                }
            )
        except (ValueError, OSError) as exc:
            raise ImageProviderError("Cannot verify resource telemetry.") from exc
        self.samples.append(sample.model_dump(mode="json"))
        return sample

    def preflight(self, profile: ModelProfile) -> None:
        if os.name != "nt":
            raise ImageProviderError("Live runtime requires Windows.")
        self._evidence = {}
        self.samples = []
        if self.listeners():
            raise ImageProviderError("ComfyUI port already occupied; no attachment allowed.")
        for row in self.processes():
            executable = row.get("ExecutablePath")
            if isinstance(executable, str) and Path(executable).is_relative_to(
                self.paths.python.parent
            ):
                raise ImageProviderError("Configured embedded runtime already running.")
        self.ollama_idle()
        self._identity = self._verify_identity(profile)
        self.sample().admit(self.settings)

    def verify_recovery_idle(self, session: ImageResourceSession) -> None:
        if session.port != self.settings.port or self.listeners():
            raise ImageProviderError("Cannot establish release of the recorded provider port.")
        for row in self.processes():
            executable = row.get("ExecutablePath")
            if (
                row.get("ProcessId") == session.owner_pid
                or row.get("ParentProcessId") == session.owner_pid
                or (
                    isinstance(executable, str)
                    and Path(executable).is_relative_to(self.paths.python.parent)
                )
            ):
                raise ImageProviderError(
                    "Cannot establish absence of the previous owner or runtime."
                )
        self.ollama_idle()

    def _identity_row(self, pid: int) -> dict[str, object]:
        rows = [r for r in self.processes() if r.get("ProcessId") == pid]
        if len(rows) != 1:
            raise ImageProviderError("Owned runtime process is not uniquely identifiable.")
        row = rows[0]
        executable = row.get("ExecutablePath")
        if not isinstance(executable, str) or Path(executable) != self.paths.python:
            raise ImageProviderError("Owned runtime executable mismatch.")
        if not isinstance(row.get("CreationDate"), str):
            raise ImageProviderError("Missing process creation identity.")
        return row

    def _check(
        self,
        process: subprocess.Popen[bytes],
        identity: dict[str, object],
        *,
        listening: bool = True,
    ) -> None:
        if process.poll() is not None or self._identity_row(process.pid) != identity:
            raise ImageProviderError("Owned process identity lost.")
        self.sample().monitor(self.settings)
        self.ollama_idle()
        rows = self.listeners()
        if rows and any(
            row
            != {
                "LocalAddress": "127.0.0.1",
                "LocalPort": self.settings.port,
                "OwningProcess": process.pid,
            }
            for row in rows
        ):
            raise ImageProviderError("Unexpected listener ownership.")
        if listening and not rows:
            raise ImageProviderError("Owned loopback listener is absent.")

    @contextmanager
    def open(
        self, attempt_id: str, request: ImageRequest, profile: ModelProfile
    ) -> Iterator["WindowsSession"]:
        started = monotonic()
        TypeAdapter(Identifier).validate_python(attempt_id, strict=True)
        safe_path(attempt_id)
        folder = self.root / ".images" / "attempts" / attempt_id
        CandidateStore._inspect(folder)
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("input", "output", "temp"):
            (folder / name).mkdir(exist_ok=False)
        args = self._launch_args(folder)
        env = os.environ.copy()
        for key in ("PYTHONPATH", "PYTHONHOME"):
            env.pop(key, None)
        env.update(PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")
        # The managed runtime already wrote a durable start intent before calling open().
        if self.listeners():
            raise ImageProviderError("Port became occupied before launch.")
        with (
            (folder / "server.stdout.log").open("xb") as out,
            (folder / "server.stderr.log").open("xb") as err,
        ):
            process = subprocess.Popen(
                args,
                cwd=self.paths.comfy,
                env=env,
                stdout=out,
                stderr=err,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
            identity: dict[str, object] = {}
            try:
                identity = self._identity_row(process.pid)
                with (folder / "process.json").open("xb") as handle:
                    handle.write(canonical_json(identity))
                    handle.flush()
                    os.fsync(handle.fileno())
                deadline = monotonic() + self.settings.startup_timeout_seconds
                with ComfyClient(self.settings.port) as client:
                    while monotonic() < deadline:
                        self._check(process, identity, listening=False)
                        if self.listeners():
                            try:
                                client._json("GET", "/system_stats")
                            except ImageProviderError:
                                sleep(2)
                                continue
                            break
                        sleep(2)
                    else:
                        raise ImageProviderError("Owned runtime startup timed out.")
                    client.verify_empty()
                    yield WindowsSession(self, process, identity, client, folder, request)
            finally:
                # Terminate only the handle created by this invocation, never a discovered PID.
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=10)
                deadline = monotonic() + 15
                while self.listeners() and monotonic() < deadline:
                    sleep(1)
                if self.listeners() or process.poll() is None:
                    raise ImageProviderError("Owned runtime cleanup could not be verified.")
                if any(row.get("ParentProcessId") == process.pid for row in self.processes()):
                    raise ImageProviderError(
                        "Possible child process remains; manual recovery required."
                    )
                self.ollama_idle()
                if self._verify_identity(profile) != self._identity:
                    raise ImageProviderError("Runtime identity changed during generation.")
                self._evidence = {
                    **self._identity,
                    "cleanup_verified": True,
                    "process": identity,
                    "exit_code": process.returncode,
                    "samples": self.samples,
                    "ports_released": True,
                    "elapsed_seconds": monotonic() - started,
                }

    def cleanup_evidence(self) -> dict[str, object]:
        return dict(self._evidence)

    def _launch_args(self, attempt: Path) -> list[str]:
        return launch_args(self.paths, self.settings, attempt)


class WindowsSession:
    def __init__(
        self,
        backend: WindowsBackend,
        process: subprocess.Popen[bytes],
        identity: dict[str, object],
        client: ComfyClient,
        folder: Path,
        request: ImageRequest,
    ) -> None:
        self.backend = backend
        self.process = process
        self.identity = identity
        self.client = client
        self.folder = folder
        self.request = request
        self.dispatched = False

    def generate(self, workflow: Workflow, reference: bytes | None) -> ProviderResult:
        if self.dispatched:
            raise ImageProviderError("A second dispatch is forbidden.")
        digest = self.request.reference.sha256 if self.request.reference else None
        if reference is not None:
            if digest != sha256(reference).hexdigest():
                raise ImageProviderError("Reference hash mismatch.")
            name = workflow["9"]["inputs"]["image"]
            if not isinstance(name, str) or name != self.folder.name + "-reference.png":
                raise ImageProviderError("Unexpected reference filename.")
            with (self.folder / "input" / name).open("xb") as handle:
                handle.write(reference)
        elif digest is not None:
            raise ImageProviderError("Reference bytes missing.")
        self.backend._check(self.process, self.identity)
        for entry in workflow.values():
            kind = entry["class_type"]
            if kind not in {
                "CheckpointLoaderSimple",
                "VAELoader",
                "CLIPTextEncode",
                "EmptyLatentImage",
                "KSampler",
                "VAEDecode",
                "SaveImage",
                "LoadImage",
                "IPAdapterModelLoader",
                "CLIPVisionLoader",
                "IPAdapterAdvanced",
            }:
                raise ImageProviderError("Unexpected workflow node.")
            info = self.client._json("GET", "/object_info/" + kind)
            validate_node(entry, as_object(info.get(kind)))
        self.backend._check(self.process, self.identity)
        self.client.verify_empty()
        self.dispatched = True
        identity = self.client.submit(workflow)
        with (self.folder / "prompt.json").open("xb") as handle:
            handle.write(canonical_json({"prompt_id": identity}))
            handle.flush()
            os.fsync(handle.fileno())
        deadline = monotonic() + self.backend.settings.generation_timeout_seconds
        while monotonic() < deadline:
            self.backend._check(self.process, self.identity)
            result = self.client.result(identity, workflow, digest)
            if result is not None:
                self.client.verify_terminal(identity, result.history)
                return result
            sleep(3)
        raise ImageProviderError("Generation deadline expired; dispatch is uncertain.")
