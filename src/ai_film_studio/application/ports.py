"""Application provider contracts for AI Film Studio."""

from collections.abc import Sequence
from pathlib import Path
from threading import Event
from typing import Protocol

from ai_film_studio.domain.composition import CompositionClip
from ai_film_studio.domain.media import MediaMetadata
from ai_film_studio.domain.models import OutputProfile, Shot
from ai_film_studio.domain.render_job import RenderArtifact, RenderJob


class PathResolver(Protocol):
    """Resolve local paths within configured project boundaries."""

    def resolve_asset(self, relative_path: str) -> Path:
        """Resolve an existing local input asset.

        Raises:
            UnsafePathError: If the path violates filesystem boundaries.
            AssetValidationError: If the asset is missing or inaccessible.
        """
        ...

    def resolve_output(self, relative_path: str) -> Path:
        """Resolve a local output path within authorized boundaries.

        This operation does not create directories, write files,
        or authorize overwriting existing files.

        Raises:
            UnsafePathError: If the path violates filesystem boundaries.
        """
        ...


class ImageValidator(Protocol):
    """Validate local PNG and JPEG image assets."""

    def validate(self, path: Path) -> None:
        """Validate image format and integrity.

        Raises:
            AssetValidationError: If the image is invalid,
                unsupported, inaccessible or corrupted.
        """
        ...


class AudioValidator(Protocol):
    """Validate local WAV audio assets."""

    def validate(
        self,
        path: Path,
        *,
        duration_frames: int,
    ) -> None:
        """Validate WAV integrity and duration.

        The maximum permitted duration is defined by
        duration_frames at 24 FPS.

        Shorter audio is accepted. Audio padding belongs
        to the rendering stage.

        Raises:
            AssetValidationError: If the audio is invalid,
                inaccessible or longer than the shot duration.
        """
        ...


class MediaProbe(Protocol):
    """Inspect metadata for existing local media files."""

    def inspect(
        self,
        path: Path,
        *,
        count_frames: bool = False,
        cancel_event: Event | None = None,
    ) -> MediaMetadata:
        """Inspect container and stream metadata.

        Raises:
            MediaValidationError: If inspection or parsing fails.
            ProcessTimeoutError: If inspection exceeds its timeout.
            ProcessCancelledError: If inspection is cancelled.
        """
        ...


class MediaDecodeValidator(Protocol):
    """Verify full decoding of local video and audio streams."""

    def validate(
        self,
        path: Path,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        """Verify media decodability without modifying the file.

        Raises:
            MediaValidationError: If decoding fails.
            ProcessTimeoutError: If decoding exceeds its timeout.
            ProcessCancelledError: If decoding is cancelled.
        """
        ...


class VideoRenderer(Protocol):
    """Render normalized video-only shot intermediates."""

    def render(
        self,
        shot: Shot,
        image_path: Path,
        output_path: Path,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> Path:
        """Render and verify a video-only intermediate.

        Input and output paths must be authorized by the caller.

        Raises:
            RenderError: If rendering fails.
            OutputExistsError: If the output already exists.
            MediaValidationError: If verification fails.
            ProcessTimeoutError: If execution exceeds its timeout.
            ProcessCancelledError: If rendering is cancelled.
        """
        ...


class AudioNormalizer(Protocol):
    """Normalize local audio to exact frame-based PCM WAV."""

    def normalize(
        self,
        audio_path: Path | None,
        output_path: Path,
        *,
        duration_frames: int,
        cancel_event: Event | None = None,
    ) -> Path:
        """Normalize audio or generate silence.

        Paths must be authorized by the caller.
        Existing output files must not be overwritten.
        """
        ...


class CompleteShotRenderer(Protocol):
    """Render and verify a complete intermediate audiovisual shot."""

    def render(
        self,
        shot: Shot,
        image_path: Path,
        audio_path: Path | None,
        output_path: Path,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> Path:
        """Create a verified MKV with normalized video and PCM audio.

        Paths must be authorized by the caller.
        Existing destination files must not be replaced.
        """
        ...


class VideoComposer(Protocol):
    """Compose normalized clips into an ordered video-only MP4."""

    def compose(
        self,
        clips: Sequence[CompositionClip],
        output_path: Path,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> Path:
        """Compose, verify and publish an ordered video sequence.

        Input and output paths must be authorized by the caller.
        The clip sequence must not be empty.
        Clip order must be preserved.
        Existing destinations must not be overwritten.

        Raises:
            RenderError: If composition fails.
            OutputExistsError: If the output already exists.
            MediaValidationError: If verification fails.
            ProcessTimeoutError: If execution exceeds its timeout.
            ProcessCancelledError: If composition is cancelled.
        """
        ...


class AudioComposer(Protocol):
    """Compose normalized shot audio into an exact AAC timeline."""

    def compose(
        self,
        clips: Sequence[CompositionClip],
        output_path: Path,
        *,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> Path:
        """Compose, verify and publish an audio-only MP4.

        Paths must be authorized by the caller.
        The clip sequence must not be empty.
        Source PCM sample order must be preserved.
        Existing destinations must not be overwritten.

        Raises:
            RenderError: If audio composition fails.
            OutputExistsError: If the output already exists.
            MediaValidationError: If verification fails.
            ProcessTimeoutError: If execution exceeds its timeout.
            ProcessCancelledError: If composition is cancelled.
        """
        ...


class FinalMediaComposer(Protocol):
    """Compose and publish a verified final audiovisual MP4."""

    def compose(
        self,
        video_path: Path,
        audio_path: Path,
        output_path: Path,
        *,
        expected_frames: int,
        profile: OutputProfile,
        overwrite: bool = False,
        cancel_event: Event | None = None,
    ) -> Path:
        """Remux verified tracks without additional encoding.

        Paths must be authorized by the caller.
        The expected frame count must be a positive integer.
        Both presentation timelines must match the frame budget.
        Existing output requires explicit overwrite authorization.
        Final media must be verified before atomic publication.

        Raises:
            UnsafePathError: If publication paths are unsafe.
            OutputExistsError: If replacement is not authorized.
            RenderError: If final composition fails.
            MediaValidationError: If final media validation fails.
            ProcessTimeoutError: If execution exceeds its timeout.
            ProcessCancelledError: If the operation is cancelled.
        """
        ...


class CachedMediaValidator(Protocol):
    """Validate standalone complete audiovisual artifacts."""

    def validate_cached(
        self,
        path: Path,
        *,
        expected_frames: int,
        profile: OutputProfile,
        cancel_event: Event | None = None,
    ) -> None:
        """Verify cached media without original intermediates.

        The caller must authorize the path and verify
        the artifact content identity.
        """
        ...


class ArtifactCache(Protocol):
    """Store and retrieve verified content-addressed artifacts."""

    def lookup(
        self,
        cache_key: str,
        *,
        shot_id: str,
        expected_frames: int,
        profile: OutputProfile,
        renderer_version: str,
        ffmpeg_version: str,
        cancel_event: Event | None = None,
    ) -> RenderArtifact | None:
        """Return a verified artifact or a cache miss.

        Operational failures and cancellation propagate.
        """
        ...

    def store(
        self,
        source_path: Path,
        cache_key: str,
        *,
        shot_id: str,
        expected_frames: int,
        profile: OutputProfile,
        renderer_version: str,
        ffmpeg_version: str,
        cancel_event: Event | None = None,
    ) -> RenderArtifact:
        """Verify and publish a complete artifact.

        The source path must be authorized by the caller.
        Existing valid cache entries must be preserved.
        """
        ...


class JobManifestRepository(Protocol):
    """Persist immutable render job snapshots."""

    def create(
        self,
        job: RenderJob,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        """Create a pending job without replacing existing state."""
        ...

    def load(
        self,
        job_id: str,
        *,
        cancel_event: Event | None = None,
    ) -> RenderJob | None:
        """Load validated state or return None for an absent job."""
        ...

    def update(
        self,
        previous_job: RenderJob,
        updated_job: RenderJob,
        *,
        cancel_event: Event | None = None,
    ) -> None:
        """Publish one authorized state change.

        The current stored job must equal previous_job.
        Stale updates and invalid lifecycle changes are rejected.
        """
        ...
