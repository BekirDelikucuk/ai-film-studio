"""Synthesize one line inside the separately installed Kokoro environment."""

import importlib
import importlib.metadata
import json
import platform
import sys
import wave

MAX_SAMPLES = 24_000 * 300


def _guard(event: str, _args: tuple[object, ...]) -> None:
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "subprocess.Popen"}:
        raise RuntimeError("Offline speech worker prohibited network or child process activity.")


def main() -> None:
    payload = json.loads(sys.stdin.buffer.read(32768))
    platform.uname()
    sys.addaudithook(_guard)
    for name, version in payload["packages"].items():
        if importlib.metadata.version(name) != version:
            raise RuntimeError("Speech runtime package identity mismatch.")
    importlib.metadata.version("en-core-web-sm")
    torch = importlib.import_module("torch")
    np = importlib.import_module("numpy")
    kokoro = importlib.import_module("kokoro")
    if torch.version.cuda is not None:
        raise RuntimeError("A CPU-only PyTorch build is required.")
    torch.set_num_threads(2)
    repo = "hexgrad/Kokoro-82M"
    model = (
        kokoro.KModel(
            repo_id=repo,
            config=payload["config"],
            model=payload["model"],
        )
        .to("cpu")
        .eval()
    )
    pipeline = kokoro.KPipeline(lang_code="a", repo_id=repo, model=model, device="cpu")
    samples = 0
    with torch.inference_mode(), wave.open("speech.wav", "wb") as output:
        output.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        for result in pipeline(payload["text"], voice=payload["voice"], speed=1.0):
            audio = result.audio.numpy()
            samples += audio.size
            if audio.ndim != 1 or samples > MAX_SAMPLES or not np.isfinite(audio).all():
                raise ValueError("Invalid speech audio.")
            output.writeframesraw((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        if samples == 0:
            raise ValueError("Kokoro returned no audio.")


if __name__ == "__main__":
    main()
