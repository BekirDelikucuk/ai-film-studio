"""Strict narrative authoring and deterministic source reconstruction."""

from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, StringConstraints

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.creative_assembly import assemble_creative_storyboard
from ai_film_studio.storyboard.application.operational_records import RevisionSource
from ai_film_studio.storyboard.application.speech_placement import place_speech
from ai_film_studio.storyboard.domain.creative_storyboard import (
    CreativeStoryboard,
    RevisionId,
    UtcTimestamp,
)
from ai_film_studio.storyboard.domain.enums import SpeechSource
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft, SpeechItem
from ai_film_studio.storyboard.domain.shot_plan import (
    PlannedShot,
    SceneAllocation,
    ShotPlan,
    VisualEnrichment,
)
from ai_film_studio.storyboard.domain.story_outline import (
    CharacterProfile,
    LocationProfile,
    StoryBeat,
    StoryOutline,
)
from ai_film_studio.storyboard.domain.validation import (
    Prose,
    SafeIdentifier,
    Sha256,
    StoryboardDocument,
    freeze_array,
)

OperationId = Annotated[str, StringConstraints(pattern=r"^edit-[a-f0-9]{32}$", max_length=37)]


class OutlineEdit(StoryboardDocument):
    logline: Prose = Field(min_length=1, max_length=300)
    synopsis: Prose = Field(min_length=1, max_length=1200)
    beats: Annotated[
        tuple[StoryBeat, ...], Field(min_length=1, max_length=8), BeforeValidator(freeze_array)
    ]


class ScenePurposeEdit(StoryboardDocument):
    scene_id: SafeIdentifier
    scene_purpose: Prose = Field(min_length=1, max_length=240)


class SceneNarrativeEdit(StoryboardDocument):
    scene_id: SafeIdentifier
    action: Prose = Field(min_length=1, max_length=800)
    emotional_state: Prose = Field(max_length=240)
    speech: Annotated[tuple[SpeechItem, ...], Field(max_length=8), BeforeValidator(freeze_array)]


class InventoryEdit(StoryboardDocument):
    characters: Annotated[
        tuple[CharacterProfile, ...], Field(max_length=8), BeforeValidator(freeze_array)
    ]
    locations: Annotated[
        tuple[LocationProfile, ...],
        Field(min_length=1, max_length=8),
        BeforeValidator(freeze_array),
    ]
    character_remap: dict[SafeIdentifier, SafeIdentifier | None] = Field(max_length=8)
    location_remap: dict[SafeIdentifier, SafeIdentifier] = Field(max_length=8)

    def validate_remaps(self, parent: StoryOutline) -> None:
        if not self.character_remap.keys() <= {entry.character_id for entry in parent.characters}:
            raise CreativeValidationError("Inventory edit references an unknown parent character.")
        if not self.location_remap.keys() <= {entry.location_id for entry in parent.locations}:
            raise CreativeValidationError("Inventory edit references an unknown parent location.")
        if not (set(self.character_remap.values()) - {None}) <= {
            entry.character_id for entry in self.characters
        }:
            raise CreativeValidationError("Inventory edit maps to an unknown character.")
        if not set(self.location_remap.values()) <= {entry.location_id for entry in self.locations}:
            raise CreativeValidationError("Inventory edit maps to an unknown location.")

    def remap_references(
        self, location_id: SafeIdentifier, character_ids: tuple[SafeIdentifier, ...]
    ) -> dict[str, object]:
        mapped = (self.character_remap.get(identity, identity) for identity in character_ids)
        return {
            "location_id": self.location_remap.get(location_id, location_id),
            "character_ids": tuple(dict.fromkeys(identity for identity in mapped if identity)),
        }

    def remap_shot(self, shot: PlannedShot) -> dict[str, object]:
        references = self.remap_references(shot.location_id, shot.character_ids)
        visible = references["character_ids"]
        assert isinstance(visible, tuple)
        return {
            **shot.model_dump(),
            **references,
            "speech": tuple(
                line
                for line in shot.speech
                if line.source is not SpeechSource.LIVE_CHARACTER or line.speaker_id in visible
            ),
        }


class NarrativeEditRequest(StoryboardDocument):
    schema_version: Literal["1.0"]
    outline: OutlineEdit
    scene_purposes: Annotated[
        tuple[ScenePurposeEdit, ...],
        Field(min_length=1, max_length=24),
        BeforeValidator(freeze_array),
    ]
    scenes: Annotated[
        tuple[SceneNarrativeEdit, ...],
        Field(min_length=1, max_length=24),
        BeforeValidator(freeze_array),
    ]
    visuals: Annotated[
        tuple[VisualEnrichment, ...], Field(max_length=24), BeforeValidator(freeze_array)
    ]
    # Preserve canonical request bytes for previously persisted edits.
    inventory: InventoryEdit | None = Field(default=None, exclude_if=lambda value: value is None)


NarrativeSources = tuple[EpisodeBrief, StoryOutline, SceneAllocation, ScreenplayDraft, ShotPlan]


def rebuild_narrative(
    request: NarrativeEditRequest, original: CreativeStoryboard, sources: NarrativeSources
) -> tuple[CreativeStoryboard, NarrativeSources]:
    """Rebuild authored documents while preserving scene and shot structure."""
    brief, outline, allocation, screenplay, plan = sources
    scene_ids = tuple(scene.scene_id for scene in allocation.scenes)
    if (
        tuple(beat.beat_id for beat in request.outline.beats)
        != tuple(beat.beat_id for beat in outline.story_beats)
        or tuple(scene.scene_id for scene in request.scene_purposes) != scene_ids
        or tuple(scene.scene_id for scene in request.scenes) != scene_ids
    ):
        raise CreativeValidationError(
            "The edit must preserve the ordered beat and scene identities."
        )
    visual_by_id = {item.shot_id: item for item in request.visuals}
    shot_ids = {shot.shot_id for shot in original.shots}
    if len(visual_by_id) != len(request.visuals) or not visual_by_id.keys() <= shot_ids:
        raise CreativeValidationError("Visual edits require unique existing shot identities.")
    speech_owners = {
        line.speech_id: scene.scene_id for scene in screenplay.scenes for line in scene.speech
    }
    if any(
        speech_owners.get(line.speech_id, scene.scene_id) != scene.scene_id
        for scene in request.scenes
        for line in scene.speech
    ):
        raise CreativeValidationError("An existing speech identity cannot move to another scene.")

    inventory = request.inventory
    if inventory is not None:
        inventory.validate_remaps(outline)

    def references(
        location_id: SafeIdentifier, character_ids: tuple[SafeIdentifier, ...]
    ) -> dict[str, object]:
        return inventory.remap_references(location_id, character_ids) if inventory else {}

    outline = StoryOutline.model_validate(
        {
            **outline.model_dump(),
            **request.outline.model_dump(exclude={"beats"}),
            "characters": inventory.characters if inventory else outline.characters,
            "locations": inventory.locations if inventory else outline.locations,
            "story_beats": request.outline.beats,
        }
    )
    outline_hash = content_sha256(outline)
    allocation = SceneAllocation.model_validate(
        {
            **allocation.model_dump(),
            "outline_content_sha256": outline_hash,
            "scenes": tuple(
                {
                    **scene.model_dump(),
                    **references(scene.location_id, scene.character_ids),
                    "scene_purpose": edit.scene_purpose,
                }
                for scene, edit in zip(allocation.scenes, request.scene_purposes, strict=True)
            ),
        }
    )
    screenplay = ScreenplayDraft.model_validate(
        {
            **screenplay.model_dump(),
            "outline_content_sha256": outline_hash,
            "scenes": tuple(
                {
                    **scene.model_dump(),
                    **references(scene.location_id, scene.character_ids),
                    **edit.model_dump(),
                }
                for scene, edit in zip(screenplay.scenes, request.scenes, strict=True)
            ),
        }
    )
    screenplay.validate_references(brief, outline)
    screenplay_hash = content_sha256(screenplay)
    plan = place_speech(
        ShotPlan.model_validate(
            {
                **plan.model_dump(),
                "screenplay_content_sha256": screenplay_hash,
                "shots": (
                    tuple(inventory.remap_shot(shot) for shot in plan.shots)
                    if inventory
                    else plan.shots
                ),
            }
        ),
        screenplay,
    )
    visuals = tuple(
        visual_by_id.get(shot.shot_id)
        or VisualEnrichment(
            shot_id=shot.shot_id,
            visual_prompt=shot.visual_prompt,
            composition=shot.composition,
            camera_motion=shot.camera_motion,
        )
        for shot in original.shots
    )
    storyboard = assemble_creative_storyboard(
        brief,
        outline,
        allocation,
        screenplay,
        plan,
        visuals,
        brief_content_sha256=content_sha256(brief),
        outline_content_sha256=outline_hash,
        screenplay_content_sha256=screenplay_hash,
        shot_plan_content_sha256=content_sha256(plan),
    )
    if storyboard == original:
        raise CreativeValidationError("The edit must change canonical creative content.")
    return storyboard, (brief, outline, allocation, screenplay, plan)


class NarrativeEditIntent(StoryboardDocument):
    """Durable binding of the input and output of one manual operation."""

    schema_version: Literal["1.0"]
    operation_id: OperationId
    parent_revision_id: RevisionId
    parent_content_sha256: Sha256
    request_sha256: Sha256
    child_revision_id: RevisionId
    content_sha256: Sha256
    source_manifest_sha256: Sha256
    evidence_sha256: Sha256
    created_at: UtcTimestamp
    status: Literal["reserved", "published"]


class NarrativeEditEvidence(StoryboardDocument):
    """Human authorship evidence for an immutable narrative source snapshot."""

    schema_version: Literal["1.0"]
    authorship: Literal["human"]
    operation_id: OperationId
    parent_revision_id: RevisionId
    parent_content_sha256: Sha256
    child_revision_id: RevisionId
    request_sha256: Sha256
    content_sha256: Sha256
    source_manifest_sha256: Sha256
    created_at: UtcTimestamp
    previous_sources: Annotated[
        tuple[RevisionSource, ...], Field(min_length=5, max_length=5), BeforeValidator(freeze_array)
    ]
    current_sources: Annotated[
        tuple[RevisionSource, ...], Field(min_length=5, max_length=5), BeforeValidator(freeze_array)
    ]
