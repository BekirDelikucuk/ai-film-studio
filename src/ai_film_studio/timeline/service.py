"""Verify source approvals and publish immutable editorial draft versions."""

import wave
from dataclasses import dataclass
from hashlib import file_digest
from itertools import pairwise
from pathlib import Path
from uuid import uuid4

from ai_film_studio.audio_subtitles.models import AssetApproval, AudioTrack, Caption
from ai_film_studio.audio_subtitles.service import inspect
from ai_film_studio.image_provider.domain.models import ImageBindingManifest
from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.image_provider.infrastructure.storage import CandidateStore
from ai_film_studio.infrastructure.audio_validator import WaveAudioValidator
from ai_film_studio.storyboard.application.content_identity import canonical_json
from ai_film_studio.storyboard.domain.creative_storyboard import CreativeStoryboard
from ai_film_studio.storyboard.domain.errors import StoryboardError
from ai_film_studio.storyboard.infrastructure.project_storage import ProjectStorage
from ai_film_studio.storyboard.infrastructure.resource_coordination import (
    ResourceCoordinator,
    _mkdir,
    archive_shared_payload,
    read_shared_json,
    replace_shared_json,
)
from ai_film_studio.timeline.models import (
    AudioPlacement,
    TimelineAudioOption,
    TimelineCreate,
    TimelineEdit,
    TimelineSave,
    TimelineShot,
    TimelineVersion,
)


class TimelineConflict(ValueError):
    """An edit is based on a stale version."""


@dataclass(frozen=True)
class VerifiedTimeline:
    source: CreativeStoryboard
    images: tuple[tuple[Path, str], ...]
    tracks: tuple[AudioTrack, ...]
    captions: tuple[Caption, ...]
    text: dict[str, str]


def file_sha256(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


class TimelineService:
    def __init__(self, project: ProjectStorage) -> None:
        self.project = project
        self._source = LocalCreativeInput(project.root)
        self._images = CandidateStore(project.root)
        self._audio = WaveAudioValidator()

    def _audio_length(self, approval: AssetApproval, budget: int) -> int:
        path = self.project.resolve(approval.path)
        if not path.is_file() or path.stat().st_size > 64 * 1024**2 or path.stat().st_nlink != 1:
            raise ValueError("Expected a bounded local WAV.")
        if file_sha256(path) != approval.sha256:
            raise ValueError("Audio bytes differ from approval.")
        self._audio.validate(path, duration_frames=budget)
        with wave.open(str(path), "rb") as wav:
            rate = wav.getframerate()
            return (wav.getnframes() * 24 + rate - 1) // rate

    def audio_options(self, version: TimelineVersion) -> tuple[TimelineAudioOption, ...]:
        from ai_film_studio.domain.errors import FilmStudioError

        source = self._source.read(version.source_revision_id, version.source_sha256).storyboard
        speech = {
            line.speech_id: (shot.shot_id, line.kind.value)
            for shot in source.shots
            for line in shot.speech
        }
        options = []
        folder = self.project.resolve(".audio-approvals")
        for record in sorted(folder.glob("*.json")):
            try:
                approval = AssetApproval.model_validate(
                    self.project.read_json(f".audio-approvals/{record.name}")
                )
                if approval.approval_id != record.stem or (
                    approval.content_sha256 != version.source_sha256
                ):
                    continue
                shot_id = None
                if approval.speech_id is not None:
                    binding = speech.get(approval.speech_id)
                    if binding is None or binding[1] != approval.role:
                        continue
                    shot_id = binding[0]
                options.append(
                    TimelineAudioOption(
                        approval_id=approval.approval_id,
                        shot_id=shot_id,
                        role=approval.role,
                        duration_frames=self._audio_length(approval, 2880),
                    )
                )
            except (ValueError, FilmStudioError, StoryboardError, OSError, wave.Error):
                continue
        return tuple(options)

    def _folder(self, draft_id: str) -> Path:
        return self.project.resolve(f".timelines/{draft_id}")

    def _read_version(self, draft_id: str, digest: str) -> TimelineVersion:
        version = TimelineVersion.model_validate_json(
            self.project.read_bytes(f".timelines/{draft_id}/version-{digest}.json")
        )
        if version.draft_id != draft_id or version.identity() != digest:
            raise ValueError("Timeline version does not match its identity.")
        return version

    def read(self, draft_id: str, digest: str | None = None) -> TimelineVersion:
        if digest is None:
            head = read_shared_json(self._folder(draft_id), "head.json")
            if head is None:
                raise FileNotFoundError("Timeline draft is missing.")
            if not isinstance(head, dict) or not isinstance(head.get("version"), str):
                raise ValueError("Timeline head is invalid.")
            digest = head["version"]
        return self._read_version(draft_id, digest)

    def _write(self, version: TimelineVersion) -> TimelineVersion:
        folder = self._folder(version.draft_id)
        _mkdir(folder)
        name = f"version-{version.identity()}.json"
        if (folder / name).exists():
            self._read_version(version.draft_id, version.identity())
        else:
            archive_shared_payload(folder, name, canonical_json(version))
        replace_shared_json(folder, "head.json", {"version": version.identity()})
        return version

    def create(self, request: TimelineCreate) -> TimelineVersion:
        with ResourceCoordinator(None).project_lock(self.project.root):
            source = self._source.read(request.source_revision_id, request.source_sha256)
            images = ImageBindingManifest.model_validate(
                self.project.read_json(f".images/exports/{request.image_export_id}.json")
            )
            if (
                images.export_id,
                images.revision_id,
                images.content_sha256,
                images.creative_approval_id,
            ) != (
                request.image_export_id,
                request.source_revision_id,
                request.source_sha256,
                source.approval.approval_id,
            ):
                raise ValueError("Image export belongs to another source revision.")
            shots = tuple(
                TimelineShot(
                    shot_id=shot.shot_id,
                    duration_frames=shot.duration_frames,
                    image_approval_id=shot.approval_id,
                )
                for shot in images.shots
            )
            if [(shot.shot_id, shot.duration_frames) for shot in shots] != [
                (shot.shot_id, shot.duration_frames) for shot in source.storyboard.shots
            ]:
                raise ValueError("Image export shot timing differs from the source.")
            version = TimelineVersion(
                draft_id=f"timeline-{uuid4().hex}",
                source_revision_id=request.source_revision_id,
                source_sha256=request.source_sha256,
                edit=TimelineEdit(shots=shots, audio=self._initial_audio(request, shots)),
            )
            self.verify(version)
            return self._write(version)

    def _initial_audio(
        self, request: TimelineCreate, shots: tuple[TimelineShot, ...]
    ) -> tuple[AudioPlacement, ...]:
        if request.audio_plan_sha256 is None:
            return ()
        evidence = inspect(self.project.root, request.audio_plan_sha256)
        if not isinstance(evidence, dict):
            raise ValueError("Invalid audio plan.")
        plan = evidence["plan"]
        if (plan["revision_id"], plan["content_sha256"]) != (
            request.source_revision_id,
            request.source_sha256,
        ):
            raise ValueError("Audio plan belongs to another source revision.")
        storyboard = self._source.read(request.source_revision_id, request.source_sha256).storyboard
        speech_shots = {
            line.speech_id: shot.shot_id for shot in storyboard.shots for line in shot.speech
        }
        starts = TimelineEdit(shots=shots).starts()
        placements = []
        for track in plan["tracks"]:
            shot_id = speech_shots[track["speech_id"]] if track["speech_id"] else None
            offset = track["start_frame"] - (starts[shot_id] if shot_id else 0)
            placements.append(
                AudioPlacement(
                    approval_id=track["approval_id"],
                    shot_id=shot_id,
                    start_frame=offset,
                    gain_db=track["gain_db"],
                )
            )
        return tuple(placements)

    def save(self, draft_id: str, request: TimelineSave) -> TimelineVersion:
        with ResourceCoordinator(None).project_lock(self.project.root):
            current = self.read(draft_id)
            if request.base_sha256 != current.identity():
                if request.base_sha256 == current.parent_sha256 and request.edit == current.edit:
                    return current
                raise TimelineConflict("The draft was changed after this version was opened.")
            if request.edit == current.edit:
                return current
            version = current.model_copy(
                update={"parent_sha256": current.identity(), "edit": request.edit}
            )
            self.verify(version)
            return self._write(version)

    def verify(self, version: TimelineVersion) -> VerifiedTimeline:
        source = self._source.read(version.source_revision_id, version.source_sha256).storyboard
        original = {shot.shot_id: shot for shot in source.shots}
        shots = {shot.shot_id: shot for shot in version.edit.shots}
        if shots.keys() != original.keys():
            raise ValueError("Timeline must contain the exact source shot set.")
        images = []
        for shot in version.edit.shots:
            image_approval = self._images.read_approval(shot.image_approval_id)
            candidate = self._images.read(image_approval.candidate_id)
            expected = (
                version.source_revision_id,
                version.source_sha256,
                shot.shot_id,
                candidate.image_sha256,
            )
            if any(
                (item.revision_id, item.content_sha256, item.shot_id, item.image_sha256) != expected
                for item in (image_approval, candidate)
            ):
                raise ValueError("Image approval does not match the source shot.")
            images.append((self.project.resolve(candidate.image_path), candidate.image_sha256))

        starts = version.edit.starts()
        speech = {
            line.speech_id: (shot.shot_id, line) for shot in source.shots for line in shot.speech
        }
        tracks, captions = [], []
        text: dict[str, str] = {}
        for placement in version.edit.audio:
            approval = AssetApproval.model_validate(
                self.project.read_json(f".audio-approvals/{placement.approval_id}.json")
            )
            if (
                approval.approval_id != placement.approval_id
                or approval.content_sha256 != version.source_sha256
            ):
                raise ValueError("Audio approval does not match the source revision.")
            shot_id = placement.shot_id
            start = placement.start_frame
            budget = version.edit.total_frames - start
            if approval.speech_id is not None:
                binding = speech.get(approval.speech_id)
                if (
                    binding is None
                    or shot_id is None
                    or shot_id != binding[0]
                    or approval.role != binding[1].kind.value
                    or approval.speech_id in text
                ):
                    raise ValueError("Speech placement does not match its source shot.")
                text[approval.speech_id] = binding[1].text
                budget = shots[shot_id].duration_frames - start
                start += starts[shot_id]
            elif shot_id is not None:
                raise ValueError("Non-dialogue placement uses an absolute frame.")
            end = start + self._audio_length(approval, budget)
            tracks.append(
                AudioTrack(
                    start_frame=start,
                    end_frame=end,
                    role=approval.role,
                    path=approval.path,
                    sha256=approval.sha256,
                    approval_id=approval.approval_id,
                    speech_id=approval.speech_id,
                    gain_db=placement.gain_db,
                )
            )
            if approval.speech_id is not None:
                captions.append(
                    Caption(start_frame=start, end_frame=end, speech_id=approval.speech_id)
                )

        captions.sort(key=lambda cue: cue.start_frame)
        if any(left.end_frame > right.start_frame for left, right in pairwise(captions)):
            raise ValueError("Dialogue captions overlap.")
        return VerifiedTimeline(source, tuple(images), tuple(tracks), tuple(captions), text)
