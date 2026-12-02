"""Build context-admitted, ordered screenplay and visual generation groups."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import JsonValue

from ai_film_studio.storyboard.application.context_budget import ContextEstimate, assess_context
from ai_film_studio.storyboard.application.provider_ports import (
    GenerationMessage,
    GenerationOptions,
)
from ai_film_studio.storyboard.domain.enums import StageKind
from ai_film_studio.storyboard.domain.errors import ContextCapacityError, CreativeValidationError
from ai_film_studio.storyboard.prompts.proposal_schemas import build_proposal_schema
from ai_film_studio.storyboard.prompts.registry import get_prompt


@dataclass(frozen=True, slots=True)
class PartitionItem:
    """A source item with its authoritative identity and essential creative data."""

    item_id: str
    scene_id: str
    source: dict[str, JsonValue]


@dataclass(frozen=True, slots=True)
class GenerationGroup:
    """An admitted request group with stable ordered item identities."""

    stage: StageKind
    item_ids: tuple[str, ...]
    prompt_version: str
    messages: tuple[GenerationMessage, ...]
    schema: dict[str, JsonValue]
    estimate: ContextEstimate


def partition_requests(
    stage: StageKind,
    items: Sequence[PartitionItem],
    common_source: dict[str, JsonValue],
    options: GenerationOptions,
    *,
    character_count: int = 0,
    safety_margin: int = 512,
) -> tuple[GenerationGroup, ...]:
    """Try adjacent pairs first and preserve every item when falling back to singles."""
    if stage not in {StageKind.SCREENPLAY_GROUP, StageKind.VISUAL_ENRICHMENT}:
        raise CreativeValidationError("Only screenplay and visual requests support grouping.")
    if not 1 <= len(items) <= 24 or len({item.item_id for item in items}) != len(items):
        raise CreativeValidationError("Grouping requires 1 to 24 items with unique identities.")
    key = "scenes" if stage == StageKind.SCREENPLAY_GROUP else "shots"
    if key in common_source:
        raise CreativeValidationError(f"Shared prompt data cannot redefine {key}.")

    prompt = get_prompt(stage)

    def admit(group: Sequence[PartitionItem]) -> GenerationGroup:
        entries: list[JsonValue] = [item.source for item in group]
        source = {**common_source, key: entries}
        messages = prompt.messages(source)
        schema = build_proposal_schema(
            stage, group_count=len(group), character_count=character_count
        )
        estimate = assess_context(messages, schema, options, safety_margin=safety_margin)
        return GenerationGroup(
            stage, tuple(item.item_id for item in group), prompt.version, messages, schema, estimate
        )

    def admit_single(item: PartitionItem) -> GenerationGroup:
        try:
            return admit((item,))
        except ContextCapacityError as exc:
            raise ContextCapacityError(
                f"Essential context for {stage} item {item.item_id} exceeds its budget. {exc}"
            ) from exc

    groups: list[GenerationGroup] = []
    offset = 0
    while offset < len(items):
        pair = items[offset : offset + 2]
        if len(pair) == 2 and (
            stage == StageKind.SCREENPLAY_GROUP or pair[0].scene_id == pair[1].scene_id
        ):
            try:
                groups.append(admit(pair))
            except ContextCapacityError:
                groups.extend(admit_single(item) for item in pair)
            offset += 2
        else:
            groups.append(admit_single(items[offset]))
            offset += 1
    return tuple(groups)
