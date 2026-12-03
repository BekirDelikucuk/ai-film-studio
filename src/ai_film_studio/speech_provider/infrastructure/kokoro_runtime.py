"""Invoke an isolated, owned CPU Kokoro interpreter."""

import json
import os
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import _inspect_local

MAX_WAV_BYTES = 15 * 1024 * 1024


@dataclass(frozen=True)
class KokoroRuntime:
    python: Path
    assets: Path
    digests: Mapping[str, str]
    voices: Mapping[str, str]
    packages: Mapping[str, str]
    timeout_seconds: int = 120

    def identity(self) -> str:
        worker = Path(__file__).with_name("kokoro_worker.py")
        with worker.open("rb") as handle:
            worker_digest = file_digest(handle, "sha256").hexdigest()
        return content_sha256(
            {
                "worker_sha256": worker_digest,
                "assets": dict(self.digests),
                "voices": dict(self.voices),
                "packages": dict(self.packages),
            }
        )

    def _asset(self, reference: str) -> Path:
        file = ProjectStorage(self.assets).resolve(reference)
        expected = self.digests.get(reference)
        if expected is None or not file.is_file() or file.stat().st_nlink != 1:
            raise ValueError("Kokoro asset is missing or unpinned.")
        with file.open("rb") as handle:
            if file_digest(handle, "sha256").hexdigest() != expected:
                raise ValueError("Kokoro asset digest mismatch.")
        return file

    def synthesize(self, text: str, voice_id: str) -> bytes:
        if not 1 <= len(text) <= 600 or not 1 <= self.timeout_seconds <= 300:
            raise ValueError("Speech request exceeds runtime bounds.")
        voice = self.voices.get(voice_id)
        if voice is None:
            raise ValueError("Unknown Kokoro voice.")
        _inspect_local(self.python)
        payload = json.dumps(
            {
                "text": text,
                "config": str(self._asset("config.json")),
                "model": str(self._asset("kokoro-v1_0.pth")),
                "voice": str(self._asset(voice)),
                "packages": dict(self.packages),
            }
        ).encode("ascii")
        worker = Path(__file__).with_name("kokoro_worker.py")
        env = {**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
        with TemporaryDirectory(prefix="studio-speech-") as scratch:
            try:
                subprocess.run(
                    [str(self.python), "-I", str(worker)],
                    input=payload,
                    env=env,
                    cwd=scratch,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=self.timeout_seconds,
                    check=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                output = Path(scratch) / "speech.wav"
                _inspect_local(output)
                with output.open("rb") as handle:
                    data = handle.read(MAX_WAV_BYTES + 1)
            except (OSError, subprocess.SubprocessError) as exc:
                raise ValueError("The owned Kokoro worker failed or timed out.") from exc
        if not 0 < len(data) <= MAX_WAV_BYTES:
            raise ValueError("Invalid Kokoro response size.")
        return data
