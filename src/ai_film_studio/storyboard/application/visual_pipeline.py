"""Enrich a verified shot plan with unique visuals and assemble the storyboard."""

from functools import partial
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, JsonValue

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.creative_assembly import assemble_creative_storyboard
from ai_film_studio.storyboard.application.outline_pipeline import OutlineStages, ProviderStages
from ai_film_studio.storyboard.application.request_partitioning import (
    PartitionItem,
    partition_requests,
)
from ai_film_studio.storyboard.application.screenplay_pipeline import ScreenplayStages
from ai_film_studio.storyboard.domain.creative_storyboard import (
    CreativeStoryboard,
    visual_prompt_key,
)
from ai_film_studio.storyboard.domain.enums import StageKind
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.shot_plan import VisualEnrichment
from ai_film_studio.storyboard.domain.validation import StoryboardDocument, freeze_array
from ai_film_studio.storyboard.prompts.proposal_schemas import build_proposal_schema


class VisualGroup(StoryboardDocument):
    """The legacy results-only persistence envelope."""

    results: Annotated[
        tuple[VisualEnrichment, ...],
        Field(min_length=1, max_length=2),
        BeforeValidator(freeze_array),
    ]


VISUAL_LEGACY_ALGORITHM = "1.0"
VISUAL_VERSIONED_ALGORITHM = "1.1"


class VersionedVisualGroup(VisualGroup):
    """The current visual stage document."""

    schema_version: Literal["1.0"]


def validate_distinct_prompts(
    group: VisualGroup, expected: tuple[str, ...], prior_keys: set[str]
) -> None:
    if tuple(item.shot_id for item in group.results) != expected:
        raise CreativeValidationError("Visual results do not match the ordered shot group.")
    keys = set(prior_keys)
    for visual in group.results:
        key = visual_prompt_key(visual.visual_prompt)
        if key in keys:
            raise CreativeValidationError(
                f"Visual prompt for {visual.shot_id} duplicates an earlier accepted prompt."
            )
        keys.add(key)


def map_visual_group(data: object, expected: tuple[str, ...], prior_keys: set[str]) -> VisualGroup:
    """Validate provider-owned fields and attach the fixed authoritative shot identities."""
    if not isinstance(data, dict) or data.keys() != {"results"}:
        raise CreativeValidationError("Visual proposal must contain only results.")
    entries = data["results"]
    if not isinstance(entries, list) or len(entries) != len(expected):
        raise CreativeValidationError("Visual response must match the requested shot count.")
    results: list[VisualEnrichment] = []
    for shot_id, raw in zip(expected, entries, strict=True):
        if not isinstance(raw, dict) or raw.keys() != {
            "camera_motion",
            "composition",
            "visual_prompt",
        }:
            raise CreativeValidationError(
                "Visual proposal cannot change authoritative shot metadata."
            )
        results.append(VisualEnrichment.model_validate({**raw, "shot_id": shot_id}))
    group = VersionedVisualGroup(schema_version="1.0", results=tuple(results))
    validate_distinct_prompts(group, expected, prior_keys)
    return group


def visual_partition_items(
    source: OutlineStages, planned: ScreenplayStages
) -> tuple[PartitionItem, ...]:
    """Project the relevant final scene and continuity facts without omitting visible subjects."""
    outline = source.outline
    by_scene = {scene.scene_id: scene for scene in planned.screenplay.scenes}
    locations = {location.location_id: location for location in outline.locations}
    characters = {character.character_id: character for character in outline.characters}
    result = []
    for shot in planned.plan.shots:
        scene = by_scene[shot.scene_id]
        context: dict[str, JsonValue] = {
            "shot_id": shot.shot_id,
            "scene_action": scene.action,
            "emotional_state": scene.emotional_state,
            "location": locations[shot.location_id].model_dump(mode="json"),
            "visible_characters": [
                characters[character_id].model_dump(mode="json")
                for character_id in shot.character_ids
            ],
        }
        result.append(PartitionItem(shot.shot_id, shot.scene_id, context))
    return tuple(result)


async def generate_visual_storyboard(
    source: OutlineStages,
    planned: ScreenplayStages,
    stages: ProviderStages,
    *,
    safety_margin: int = 512,
) -> CreativeStoryboard:
    """Accept compatible visual groups and assemble a complete creative document."""
    brief, outline, allocation = source.brief, source.outline, source.allocation
    screenplay, plan = planned.screenplay, planned.plan
    stage = StageKind.VISUAL_ENRICHMENT
    shared: dict[str, JsonValue] = {
        "visual_style": brief.visual_style,
        "tone": brief.tone,
        "constraints": list(brief.creative_constraints),
    }
    items = visual_partition_items(source, planned)
    item_by_id = {item.item_id: item.source for item in items}
    groups = partition_requests(
        stage, items, shared, stages.options_for(stage), safety_margin=safety_margin
    )
    brief_digest = content_sha256(brief)
    outline_digest = content_sha256(outline)
    screenplay_digest = content_sha256(screenplay)
    plan_digest = content_sha256(plan)
    visuals: list[VisualEnrichment] = []
    prior_keys: set[str] = set()
    dependencies = (brief_digest, outline_digest, screenplay_digest, plan_digest)
    for request in groups:
        expected = request.item_ids
        entries: list[JsonValue] = [item_by_id[identity] for identity in expected]
        group_source = {**shared, "shots": entries}
        group = await stages.generate(
            stage,
            partial(map_visual_group, expected=expected, prior_keys=prior_keys),
            model_type=VisualGroup,
            source=group_source,
            schema=request.schema,
            dependencies=(*dependencies, content_sha256(tuple(visuals))),
            partition_ids=expected,
            stage_id=f"visual-{expected[0]}",
        )
        validate_distinct_prompts(group, expected, prior_keys)
        visuals.extend(group.results)
        prior_keys.update(visual_prompt_key(item.visual_prompt) for item in group.results)

    return assemble_creative_storyboard(
        brief,
        outline,
        allocation,
        screenplay,
        plan,
        visuals,
        brief_content_sha256=brief_digest,
        outline_content_sha256=outline_digest,
        screenplay_content_sha256=screenplay_digest,
        shot_plan_content_sha256=plan_digest,
    )


async def regenerate_visual_shot(
    original: CreativeStoryboard,
    source: OutlineStages,
    planned: ScreenplayStages,
    shot_id: str,
    instruction: str,
    stages: ProviderStages,
) -> CreativeStoryboard:
    """Request fresh visuals for one known shot and preserve every other field."""
    matching = [item for item in visual_partition_items(source, planned) if item.item_id == shot_id]
    if not matching:
        raise CreativeValidationError("The selected shot does not exist.")
    original_hash = content_sha256(original)
    prior = {
        visual_prompt_key(shot.visual_prompt) for shot in original.shots if shot.shot_id != shot_id
    }
    expected = (shot_id,)
    stage = StageKind.VISUAL_ENRICHMENT
    payload: dict[str, JsonValue] = {
        "visual_style": source.brief.visual_style,
        "tone": source.brief.tone,
        "constraints": list(source.brief.creative_constraints),
        "shots": [matching[0].source],
        "instruction": instruction,
    }
    result = await stages.generate(
        stage,
        partial(map_visual_group, expected=expected, prior_keys=prior),
        model_type=VisualGroup,
        source=payload,
        schema=build_proposal_schema(stage, group_count=1),
        dependencies=(original_hash, content_sha256(planned.plan)),
        partition_ids=expected,
        stage_id=f"visual-{shot_id}",
    )
    validate_distinct_prompts(result, expected, prior)
    replacement = result.results[0].model_dump(exclude={"shot_id"})
    shots = [
        {**shot.model_dump(), **replacement} if shot.shot_id == shot_id else shot
        for shot in original.shots
    ]
    return CreativeStoryboard.model_validate({**original.model_dump(), "shots": shots})
