"""Exceptions shared by the storyboard layers."""

from ai_film_studio.domain.errors import FilmStudioError


class StoryboardError(FilmStudioError):
    """Base exception for the storyboard engine."""


class CreativeValidationError(StoryboardError):
    """Creative input or generated content violates its contract."""


class ProviderError(StoryboardError):
    """A local language model operation failed."""


class ContextCapacityError(StoryboardError):
    """A request exceeds the available model context."""


class RetryExhausted(StoryboardError):
    """A stage exhausted its retry budget."""


class GenerationCancelled(StoryboardError):
    """Generation was cancelled."""


class ResourceBusyError(StoryboardError):
    """The local generation resource is busy."""


class PersistenceError(StoryboardError):
    """Storyboard data could not be persisted or read."""


class StoryboardRecoveryError(StoryboardError):
    """Storyboard recovery could not reconcile persisted state."""


class ProviderUnavailable(ProviderError):
    """The local model provider is unavailable."""


class ModelUnavailable(ProviderError):
    """The selected model is unavailable from the local provider."""


class ModelIdentityMismatch(ProviderError):
    """The installed model differs from the expected identity."""


class ProviderProtocolError(ProviderError):
    """The provider response violates the transport contract."""


class RejectedProviderOutput(ProviderError):
    """A known terminal provider result rejected before acceptance."""

    def __init__(self, message: str, *, content: bytes = b"") -> None:
        super().__init__(message)
        self.content = content


class InvalidStructuredOutput(RejectedProviderOutput):
    """A completed response contains unusable structured content."""


class IncompleteGeneration(RejectedProviderOutput):
    """A definitively terminated request produced incomplete content."""


class ResponseTooLarge(ProviderError):
    """The provider response exceeds its size budget."""


class CompletedResponseTooLarge(ResponseTooLarge):
    """A verified terminal response exceeded its structured output limit."""


class CompletedResponseProtocolError(ProviderProtocolError):
    """A verified terminal response carried invalid completion metadata."""


class ProviderTimeout(ProviderError):
    """A provider operation exceeded its time budget."""


class ProviderStateUncertain(ProviderError):
    """The provider workload state could not be verified."""


class ProtectedOutputError(PersistenceError):
    """A persistence operation conflicts with protected output."""


class RevisionCommittedError(PersistenceError):
    """A creative revision is published, but technical finalization failed."""

    def __init__(self, revision_id: str) -> None:
        self.revision_id = revision_id
        super().__init__(
            f"Creative revision {revision_id} was committed. Resume the job to finalize it."
        )
