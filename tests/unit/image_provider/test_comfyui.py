import httpx
import pytest
from test_storage import png
from test_workflow import profile, request

from ai_film_studio.image_provider.application.workflow import build_workflow
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.infrastructure.comfyui import ComfyClient

PID = "12345678-1234-4234-8234-123456789abc"


def test_success():
    w = build_workflow(request(), profile(), "attempt-1")
    history = {
        "prompt": [0, PID, w, {}, ["8"]],
        "outputs": {
            "8": {
                "images": [{"filename": "attempt-1_00001_.png", "subfolder": "", "type": "output"}]
            }
        },
        "status": {"completed": True, "status_str": "success"},
    }
    calls = []

    def handler(req):
        calls.append((req.method, req.url.path))
        assert req.url.host == "127.0.0.1"
        if req.url.path == "/prompt":
            return httpx.Response(200, json={"prompt_id": PID, "node_errors": {}})
        if req.url.path == "/history":
            return httpx.Response(200, json={PID: history})
        if req.url.path == "/queue":
            return httpx.Response(200, json={"queue_running": [], "queue_pending": []})
        return httpx.Response(200, content=png(w))

    with ComfyClient(8189, transport=httpx.MockTransport(handler)) as client:
        assert client.submit(w) == PID
        result = client.result(PID, w, None)
        assert result is not None and result.image == png(w)
        client.verify_terminal(PID, history)
    assert calls.count(("POST", "/prompt")) == 1


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(302, headers={"location": "https://example.com"}),
        httpx.Response(200, content=b'{"prompt_id":1,"prompt_id":2}'),
        httpx.Response(200, content=b"x" * (4 * 1024**2 + 1)),
    ],
)
def test_bad_submission(response):
    calls = []

    def handler(req):
        calls.append(req)
        return response

    with ComfyClient(8189, transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ImageProviderError):
            client.submit(build_workflow(request(), profile(), "attempt-1"))
    assert len(calls) == 1


def test_lost_submission():
    calls = []

    def handler(req):
        calls.append(req)
        raise httpx.ReadTimeout("lost", request=req)

    with ComfyClient(8189, transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ImageProviderError, match="uncertain"):
            client.submit(build_workflow(request(), profile(), "attempt-1"))
    assert len(calls) == 1


@pytest.mark.parametrize("filename", ["../escape.png", "other_00001_.png", "attempt-1_00001_.png/"])
def test_bad_output(filename):
    w = build_workflow(request(), profile(), "attempt-1")
    history = {
        "prompt": [0, PID, w, {}, ["8"]],
        "outputs": {"8": {"images": [{"filename": filename, "subfolder": "", "type": "output"}]}},
        "status": {"completed": True, "status_str": "success"},
    }

    def handler(req):
        assert req.url.path == "/history"
        return httpx.Response(200, json={PID: history})

    with ComfyClient(8189, transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ImageProviderError):
            client.result(PID, w, None)
