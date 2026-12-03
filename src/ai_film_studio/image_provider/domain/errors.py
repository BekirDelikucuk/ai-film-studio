"""Image provider error boundary."""


class ImageProviderError(Exception):
    """Base error for controlled image provider failures."""


class GenerationNotStarted(ImageProviderError):
    """Admission failed before any provider session or dispatch could start."""
