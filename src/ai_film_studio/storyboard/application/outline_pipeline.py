"""Generate the authoritative outline and scene allocation from a validated brief."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import JsonValue

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.provider_ports import GenerationOptions
from ai_film_studio.storyboard.application.scene_mapping import map_scene_allocation
from ai_film_studio.storyboard.domain.enums import StageKind
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.shot_plan import SceneAllocation
from ai_film_studio.storyboard.domain.story_outline import StoryOutline
from ai_film_studio.storyboard.domain.validation import StoryboardDocument
from ai_film_studio.storyboard.prompts.proposal_schemas import build_proposal_schema

Document = TypeVar("Document", bound=StoryboardDocument)


class ProviderStages(Protocol):
    """Execute one generation stage, verifying output before accepting it."""

    def options_for(self, stage: StageKind) -> GenerationOptions: ...

    async def generate(
        self,
        stage: StageKind,
        transform: Callable[[object], Document],
        *,
        model_type: type[Document],
        source: dict[str, JsonValue],
        schema: dict[str, JsonValue],
        dependencies: tuple[str, ...],
        partition_ids: tuple[str, ...] = (),
        stage_id: str | None = None,
    ) -> Document: ...


@dataclass(frozen=True, slots=True)
class OutlineStages:
    brief: EpisodeBrief
    outline: StoryOutline
    allocation: SceneAllocation


def _inventory(proposal: object, prefix: str, id_field: str) -> list[dict[str, object]]:
    if not isinstance(proposal, list):
        raise CreativeValidationError("Outline inventory must be an ordered array.")
    result: list[dict[str, object]] = []
    for index, item in enumerate(proposal, start=1):
        if not isinstance(item, dict) or id_field in item:
            raise CreativeValidationError("Outline entries cannot assign authoritative identities.")
        result.append({**item, id_field: f"{prefix}-{index:03d}"})
    return result


def _outline(data: object, brief: EpisodeBrief) -> StoryOutline:
    required = {"title", "logline", "synopsis", "characters", "locations", "story_beats"}
    if not isinstance(data, dict) or data.keys() != required:
        raise CreativeValidationError("Outline proposal differs from the approved field set.")
    return StoryOutline.model_validate(
        {
            **data,
            "schema_version": "1.0",
            "episode_id": brief.episode_id,
            "language": brief.language,
            "characters": _inventory(data["characters"], "character", "character_id"),
            "locations": _inventory(data["locations"], "location", "location_id"),
            "story_beats": _inventory(data["story_beats"], "beat", "beat_id"),
        }
    )


def allocation_prompt_data(brief: EpisodeBrief, outline: StoryOutline) -> dict[str, JsonValue]:
    """Project the indexed narrative facts needed for a scene allocation proposal."""
    return {
        "characters": [
            {"name": item.name, "motivation": item.motivation} for item in outline.characters
        ],
        "locations": [
            {"name": item.name, "description": item.description} for item in outline.locations
        ],
        "story_beats": [
            {"phase": item.phase.value, "summary": item.summary} for item in outline.story_beats
        ],
        "target_shot_count": brief.target_shot_count,
    }


async def generate_outline_and_allocation(
    brief_payload: object, stages: ProviderStages
) -> OutlineStages:
    """Validate input, then accept the first two provider-backed generation stages."""
    brief = EpisodeBrief.model_validate(brief_payload)
    brief_digest = content_sha256(brief)
    outline = await stages.generate(
        StageKind.STORY_OUTLINE,
        lambda data: _outline(data, brief),
        model_type=StoryOutline,
        source=brief.model_dump(mode="json", exclude={"schema_version", "episode_id"}),
        schema=build_proposal_schema(StageKind.STORY_OUTLINE),
        dependencies=(brief_digest,),
    )
    outline_digest = content_sha256(outline)
    inventory = allocation_prompt_data(brief, outline)
    allocation = await stages.generate(
        StageKind.SCENE_ALLOCATION,
        lambda data: map_scene_allocation(
            data,
            brief,
            outline,
            brief_content_sha256=brief_digest,
            outline_content_sha256=outline_digest,
        ),
        model_type=SceneAllocation,
        source=inventory,
        schema=build_proposal_schema(
            StageKind.SCENE_ALLOCATION,
            beat_count=len(outline.story_beats),
            location_count=len(outline.locations),
            character_count=len(outline.characters),
            shot_count=brief.target_shot_count,
        ),
        dependencies=(brief_digest, outline_digest),
    )
    return OutlineStages(brief, outline, allocation)
