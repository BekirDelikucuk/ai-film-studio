"""Check bounded correction after a definitively completed rejection."""

from importlib import import_module

import pytest

from ai_film_studio.storyboard.domain.errors import (
    IncompleteGeneration,
    InvalidStructuredOutput,
    ProviderStateUncertain,
    ProviderTimeout,
    RetryExhausted,
)


def policy():
    module = import_module("ai_film_studio.storyboard.application.retry_policy")
    return module.RetryPolicy()


def test_distinct_completed_rejections_allow_two_corrections() -> None:
    state = policy()
    error = InvalidStructuredOutput("Invalid scene.")
    assert state.correction(error, b"first").attempt_number == 2
    assert state.correction(error, b"second").attempt_number == 3
    with pytest.raises(RetryExhausted, match="attempt"):
        state.correction(error, b"third")


def test_identical_rejected_output_stops_early() -> None:
    state = policy()
    state.correction(IncompleteGeneration("Incomplete."), b"partial")
    with pytest.raises(RetryExhausted, match="identical"):
        state.correction(InvalidStructuredOutput("Invalid."), b"partial")


@pytest.mark.parametrize("failure", [ProviderStateUncertain("Uncertain"), ProviderTimeout("Late")])
def test_uncertain_failure_propagates_without_using_retry_budget(failure: Exception) -> None:
    state = policy()
    with pytest.raises(type(failure)) as result:
        state.correction(failure, b"content")
    assert result.value is failure
    assert state.correction(InvalidStructuredOutput("Invalid"), b"content").attempt_number == 2


def test_correction_feedback_has_a_utf8_byte_limit() -> None:
    correction = policy().correction(InvalidStructuredOutput("\u00e9" * 3000), b"content")
    assert 0 < len(correction.feedback.encode("utf-8")) <= 2048
