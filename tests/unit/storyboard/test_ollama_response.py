"""Verify completion status, strict nested content, and metric units."""

import json
from importlib import import_module

import pytest

from ai_film_studio.storyboard.domain.errors import (
    CompletedResponseProtocolError,
    CompletedResponseTooLarge,
    ProviderError,
    ProviderStateUncertain,
)


def parse(payload: bytes, max_output_bytes: int = 32768):
    module = import_module("ai_film_studio.storyboard.infrastructure.ollama_response")
    return module.parse_chat_response(payload, max_output_bytes=max_output_bytes)


def envelope(**fields: object) -> bytes:
    return json.dumps(
        {
            "done": True,
            "done_reason": "stop",
            "message": {"role": "assistant", "content": "{}"},
            **fields,
        }
    ).encode()


def test_metrics_remain_in_nanoseconds_and_missing_values_remain_null() -> None:
    result = parse(envelope(total_duration=1_003_000_000, eval_count=25))
    assert result.content == b"{}"
    assert result.done_reason == "stop"
    assert result.total_duration_ns == 1_003_000_000
    assert result.eval_count == 25
    assert result.load_duration_ns is None


@pytest.mark.parametrize("content", ['{"a": 1, "a": 2}', '{"x": 1e999}', "[]", "{broken"])
def test_rejects_invalid_structured_content(content: str) -> None:
    with pytest.raises(ProviderError) as failure:
        parse(envelope(message={"role": "assistant", "content": content}))
    assert not isinstance(failure.value, ProviderStateUncertain)


def test_inner_limit_is_measured_in_utf8_bytes() -> None:
    data = envelope(message={"role": "assistant", "content": '{"a":"\u00e9"}'})
    with pytest.raises(CompletedResponseTooLarge):
        parse(data, max_output_bytes=9)
    assert parse(data, max_output_bytes=10).content == '{"a":"\u00e9"}'.encode()


@pytest.mark.parametrize(
    "payload",
    [
        b"{}",
        b'{"done":1}',
        b'{"done":false}',
        b'{"done":true}',
        b'{"done":true,"done":false}',
    ],
)
def test_missing_completion_evidence_is_uncertain(payload: bytes) -> None:
    with pytest.raises(ProviderStateUncertain):
        parse(payload)


def test_finished_length_termination_is_rejected_as_incomplete() -> None:
    with pytest.raises(ProviderError, match="length") as failure:
        parse(envelope(done_reason="length"))
    assert not isinstance(failure.value, ProviderStateUncertain)


@pytest.mark.parametrize(
    "change",
    [
        {"total_duration": 1.2},
        {"eval_count": True},
        {"load_duration": -1},
        {"message": {"role": "user", "content": "{}"}},
        {"message": {"role": "assistant", "content": "{}", "tool_calls": [{"name": "tool"}]}},
    ],
)
def test_rejects_invalid_completion_metadata(change: dict[str, object]) -> None:
    with pytest.raises(CompletedResponseProtocolError):
        parse(envelope(**change))
