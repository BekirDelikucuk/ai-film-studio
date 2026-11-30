"""Domain descriptors for ordered media composition."""

from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path


@dataclass(frozen=True, slots=True)
class CompositionClip:
    """Describe a normalized intermediate clip and its frame budget."""

    path: Path
    frame_count: int

    def __post_init__(self) -> None:
        """Validate descriptor invariants."""

        if not isinstance(self.path, Path):
            raise ValueError("Composition clip path must be a Path.")

        if type(self.frame_count) is not int or self.frame_count <= 0:
            raise ValueError("Composition clip frame count must be a positive integer.")

    @property
    def duration_seconds(self) -> Fraction:
        """Return the exact duration at 24 FPS."""
        return Fraction(self.frame_count, 24)
