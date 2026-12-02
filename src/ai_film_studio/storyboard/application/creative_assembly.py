"""Assemble creative content from authoritative, validated source stages."""

from collections.abc import Sequence
from itertools import groupby

from pydantic import ValidationError

from ai_film_studio.storyboard.application.speech_placement import place_speech
from ai_film_studio.storyboard.domain.creative_storyboard import CreativeShot, CreativeStoryboard
from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft
from ai_film_studio.storyboard.domain.shot_plan import SceneAllocation, ShotPlan, VisualEnrichment
from ai_film_studio.storyboard.domain.story_outline import StoryOutline


def assemble_creative_storyboard(
    brief: EpisodeBrief,
    outline: StoryOutline,
    allocation: SceneAllocation,
    screenplay: ScreenplayDraft,
    plan: ShotPlan,
    visuals: Sequence[VisualEnrichment],
    *,
    brief_content_sha256: str,
    outline_content_sha256: str,
    screenplay_content_sha256: str,
    shot_plan_content_sha256: str,
) -> CreativeStoryboard:
    """Compose one storyboard using the caller's verified source content identities."""
    if (
        allocation.episode_id != brief.episode_id
        or allocation.brief_content_sha256 != brief_content_sha256
        or plan.brief_content_sha256 != brief_content_sha256
        or allocation.outline_content_sha256 != outline_content_sha256
        or screenplay.outline_content_sha256 != outline_content_sha256
        or plan.screenplay_content_sha256 != screenplay_content_sha256
    ):
        raise CreativeValidationError("Creative source identities do not match.")

    screenplay.validate_references(brief, outline)
    plan.validate_references(brief, screenplay)
    allocated_scenes = tuple(
        (scene.scene_id, scene.beat_ids, scene.location_id, scene.character_ids)
        for scene in allocation.scenes
    )
    screenplay_scenes = tuple(
        (scene.scene_id, scene.beat_ids, scene.location_id, scene.character_ids)
        for scene in screenplay.scenes
    )
    if allocated_scenes != screenplay_scenes:
        raise CreativeValidationError(
            "Screenplay scene references must match the scene allocation."
        )
    ordered_beats = (beat_id for scene in allocation.scenes for beat_id in scene.beat_ids)
    if tuple(beat_id for beat_id, _ in groupby(ordered_beats)) != tuple(
        beat.beat_id for beat in outline.story_beats
    ):
        raise CreativeValidationError("Scene allocation must cover the outline beats in order.")
    if place_speech(plan, screenplay).shots != plan.shots:
        raise CreativeValidationError(
            "Shot plan speech must already match the validated screenplay."
        )
    if tuple(visual.shot_id for visual in visuals) != tuple(shot.shot_id for shot in plan.shots):
        raise CreativeValidationError("Visual enrichment must match every planned shot in order.")

    try:
        shots = tuple(
            CreativeShot(
                **planned.model_dump(),
                camera_motion=visual.camera_motion,
                composition=visual.composition,
                visual_prompt=visual.visual_prompt,
            )
            for planned, visual in zip(plan.shots, visuals, strict=True)
        )
        return CreativeStoryboard(
            schema_version="1.0",
            episode_id=brief.episode_id,
            title=brief.title,
            language=brief.language,
            fps=24,
            total_duration_frames=plan.total_duration_frames,
            outline_content_sha256=outline_content_sha256,
            screenplay_content_sha256=screenplay_content_sha256,
            shot_plan_content_sha256=shot_plan_content_sha256,
            characters=outline.characters,
            locations=outline.locations,
            scenes=screenplay.scenes,
            shots=shots,
        )
    except ValidationError as exc:
        raise CreativeValidationError(
            "Assembled storyboard violates the creative contract."
        ) from exc
