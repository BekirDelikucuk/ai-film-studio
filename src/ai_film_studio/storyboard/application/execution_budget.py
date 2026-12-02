"""Monotonic scheduling and a separate bounded cleanup window."""

import asyncio
import math
from collections.abc import Awaitable, Callable
from time import monotonic
from typing import TypeVar

from ai_film_studio.storyboard.application.provider_ports import (
    GenerationRequest,
    GenerationResponse,
    LanguageModelProvider,
)
from ai_film_studio.storyboard.domain.errors import (
    GenerationCancelled,
    ProviderStateUncertain,
    ProviderTimeout,
)

Result = TypeVar("Result")


class ExecutionBudget:
    """Track a generation execution's remaining time and cancellation state."""

    def __init__(
        self,
        *,
        execution_seconds: float = 1800,
        cleanup_seconds: float = 30,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        if not math.isfinite(execution_seconds) or not 0 < execution_seconds <= 1800:
            raise ValueError("Execution deadline must be between zero and 1800 seconds.")
        if not math.isfinite(cleanup_seconds) or not 0 < cleanup_seconds <= 30:
            raise ValueError("Cleanup deadline must be between zero and 30 seconds.")
        self._clock = clock
        self._deadline = clock() + execution_seconds
        self._cleanup_seconds = cleanup_seconds
        self._cancelled = False

    def cancel(self) -> None:
        """Prevent later dispatch as soon as cancellation has been requested."""
        self._cancelled = True

    def request_timeout(self, ordinary_seconds: float) -> float:
        """Return the allowed timeout immediately before dispatch."""
        if self._cancelled:
            raise GenerationCancelled("Generation has been cancelled.")
        remaining = self._deadline - self._clock()
        if remaining <= 0:
            raise ProviderTimeout("Generation execution deadline expired before dispatch.")
        if not math.isfinite(ordinary_seconds) or ordinary_seconds <= 0:
            raise ValueError("Request timeout must be positive and finite.")
        return min(ordinary_seconds, remaining)

    async def dispatch(
        self, provider: LanguageModelProvider, request: GenerationRequest
    ) -> GenerationResponse:
        """Apply the remaining job deadline and prevent dispatch after cancellation."""
        seconds = self.request_timeout(request.deadline_seconds)
        bounded_request = GenerationRequest.model_validate(
            {**request.model_dump(), "deadline_seconds": seconds}
        )
        try:
            async with asyncio.timeout(seconds):
                return await provider.generate(bounded_request)
        except TimeoutError as exc:
            raise ProviderStateUncertain(
                "Execution deadline elapsed during active inference."
            ) from exc
        except asyncio.CancelledError:
            self.cancel()
            raise

    async def cleanup(self, operation: Callable[[], Awaitable[Result]]) -> Result:
        """Allow resource recovery its own bounded window after scheduling stops."""
        try:
            async with asyncio.timeout(self._cleanup_seconds):
                return await operation()
        except TimeoutError as exc:
            raise ProviderTimeout("Generation cleanup exceeded its separate time budget.") from exc
