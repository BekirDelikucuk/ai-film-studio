"""Domain-specific exceptions for AI Film Studio."""


class FilmStudioError(Exception):
    """Base exception for all AI Film Studio errors."""


class StoryboardValidationError(FilmStudioError):
    """Raised when storyboard validation fails."""


class AssetValidationError(FilmStudioError):
    """Raised when a media asset is missing or invalid."""


class UnsafePathError(FilmStudioError):
    """Raised when a filesystem path violates security rules."""


class RenderError(FilmStudioError):
    """Raised when a rendering operation fails."""


class MediaValidationError(FilmStudioError):
    """Raised when generated media fails validation."""


class CacheError(FilmStudioError):
    """Raised when an artifact cache operation fails."""


class OutputExistsError(FilmStudioError):
    """Raised when an existing output cannot be overwritten."""


class DependencyError(FilmStudioError):
    """Raised when a required application dependency is unavailable."""


class ProcessExecutionError(FilmStudioError):
    """Raised when a local process cannot execute successfully."""


class ProcessTimeoutError(ProcessExecutionError):
    """Raised when a local process exceeds its execution timeout."""


class ProcessCancelledError(ProcessExecutionError):
    """Raised when a local process is cancelled."""


class ManifestError(FilmStudioError):
    """Raised when persistent job manifest operations fail."""


class ManifestConflictError(ManifestError):
    """Raised when a manifest publication conflicts with existing state."""


class RecoveryError(FilmStudioError):
    """Raised when render recovery reconciliation is inconsistent."""


class OutputCommittedError(RenderError):
    """Report committed media with incomplete manifest persistence."""

    def __init__(
        self,
        *,
        job_id: str,
        output_path: str,
        persistence_error: Exception,
    ) -> None:
        self.job_id = job_id
        self.output_path = output_path
        self.persistence_error = persistence_error

        super().__init__(
            f"Verified output was published at '{output_path}', "
            f"but completion of job '{job_id}' could not be persisted: "
            f"{persistence_error}. "
            "Do not overwrite or delete the committed output automatically."
        )
