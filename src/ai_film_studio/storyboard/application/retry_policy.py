"""Bound correction attempts for one logical generation stage."""

from dataclasses import dataclass
from hashlib import sha256

from ai_film_studio.storyboard.domain.errors import (
    IncompleteGeneration,
    InvalidStructuredOutput,
    RetryExhausted,
)


@dataclass(frozen=True, slots=True)
class Correction:
    """Next authorized attempt and its bounded diagnostic."""

    attempt_number: int
    rejected_sha256: str
    feedback: str


class RetryPolicy:
    """Track identical rejections and the attempt budget for one stage."""

    def __init__(self, *, max_attempts: int = 3, max_feedback_bytes: int = 2048) -> None:
        if type(max_attempts) is not int or not 1 <= max_attempts <= 3:
            raise ValueError("The stage must allow one to three attempts.")
        if type(max_feedback_bytes) is not int or not 1 <= max_feedback_bytes <= 2048:
            raise ValueError("Correction feedback limit must be between 1 and 2048 bytes.")
        self._max_attempts = max_attempts
        self._max_feedback_bytes = max_feedback_bytes
        self._seen: set[str] = set()

    def correction(self, failure: Exception, rejected_content: bytes) -> Correction:
        """Authorize a correction only after a known terminal output rejection."""
        if not isinstance(failure, (InvalidStructuredOutput, IncompleteGeneration)):
            raise failure
        digest = sha256(rejected_content).hexdigest()
        if digest in self._seen:
            raise RetryExhausted("Generation repeated identical rejected output.") from failure
        if len(self._seen) + 1 >= self._max_attempts:
            raise RetryExhausted("Generation exhausted the stage attempt budget.") from failure
        feedback = str(failure).encode("utf-8", errors="replace")[: self._max_feedback_bytes]
        self._seen.add(digest)
        return Correction(
            attempt_number=len(self._seen) + 1,
            rejected_sha256=digest,
            feedback=feedback.decode("utf-8", errors="ignore"),
        )
