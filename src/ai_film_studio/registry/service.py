"""Validate registry grants and project profiles onto episode-local IDs."""

from collections.abc import Mapping
from pathlib import Path

from ai_film_studio.image_provider.domain.models import ReferenceBinding
from ai_film_studio.image_provider.domain.reference import ReferenceApprovalEvidence
from ai_film_studio.image_provider.infrastructure.creative_input import LocalCreativeInput
from ai_film_studio.registry.models import (
    EpisodeSelection,
    EpisodeSnapshot,
    ReferenceGrant,
    RegistryRecord,
    Selection,
    SourceRevision,
)
from ai_film_studio.registry.storage import RegistryStore
from ai_film_studio.speech_provider.domain.models import VoiceAssignments
from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.domain.story_outline import CharacterProfile, LocationProfile


def import_profile(
    root: Path, revision_id: str, digest: str, kind: str, entity_id: str, registry_id: str
) -> RegistryRecord:
    source = LocalCreativeInput(root).read(revision_id, digest)
    profiles: Mapping[str, CharacterProfile | LocationProfile]
    if kind == "character":
        profiles = {c.character_id: c for c in source.storyboard.characters}
    elif kind == "location":
        profiles = {loc.location_id: loc for loc in source.storyboard.locations}
    else:
        raise ValueError("Expected character or location.")
    profile = profiles.get(entity_id)
    if profile is None:
        raise ValueError("The source profile is absent from the approved revision.")
    return RegistryRecord(
        registry_id=registry_id,
        profile=profile,
        source=SourceRevision(
            revision_id=revision_id,
            content_sha256=digest,
            approval_id=source.approval.approval_id,
        ),
    )


def _project_reference(
    store: RegistryStore,
    episode_id: str,
    key: Selection,
    grant: ReferenceGrant,
) -> ReferenceGrant:
    LocalCreativeInput(store.project.root).read_reference(grant.binding, grant.approval_path)
    new_id = content_sha256({"selection": key, "character_id": episode_id})[:32]
    raw = grant.binding.model_dump()
    raw.update(character_id=episode_id, approval_id=f"approval-{new_id}")
    binding = ReferenceBinding.model_validate(raw)
    evidence = ReferenceApprovalEvidence(
        schema_version="1.0",
        character_id=episode_id,
        path=binding.path,
        sha256=binding.sha256,
        approval_id=binding.approval_id,
        scope=binding.scope,
        approval_method="explicit_user_confirmation",
    )
    return ReferenceGrant(binding=binding, approval_path=store.publish_reference(evidence))


def prepare_snapshot(
    store: RegistryStore,
    characters: dict[str, Selection],
    locations: dict[str, Selection],
    voice_runtime_sha256: str | None,
) -> EpisodeSnapshot:
    selection = EpisodeSelection(
        characters=characters,
        locations=locations,
        voice_runtime_sha256=voice_runtime_sha256,
    )
    character_profiles = {}
    location_profiles = {}
    voices = {}
    references = {}
    for episode_id, key in selection.characters.items():
        record = store.read(key)
        if not isinstance(record.profile, CharacterProfile):
            raise ValueError("Character selection points to a location.")
        character_profiles[episode_id] = CharacterProfile.model_validate(
            {**record.profile.model_dump(), "character_id": episode_id}
        )
        if record.voice:
            if record.voice.runtime_sha256 != voice_runtime_sha256:
                raise ValueError("Registry voice runtime does not match the target speech profile.")
            voices[episode_id] = record.voice.voice_id
        if record.reference:
            references[episode_id] = _project_reference(store, episode_id, key, record.reference)
    for episode_id, key in selection.locations.items():
        record = store.read(key)
        if not isinstance(record.profile, LocationProfile):
            raise ValueError("Location selection points to a character.")
        location_profiles[episode_id] = LocationProfile.model_validate(
            {**record.profile.model_dump(), "location_id": episode_id}
        )
    return EpisodeSnapshot(
        selection=selection,
        characters=character_profiles,
        locations=location_profiles,
        voices=VoiceAssignments(characters=voices),
        references=references,
    )
