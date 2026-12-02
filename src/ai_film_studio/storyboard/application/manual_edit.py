"""Validate creative edits and recompute the authoritative timing and speech plan."""

from ai_film_studio.storyboard.application.content_identity import content_sha256
from ai_film_studio.storyboard.application.creative_assembly import assemble_creative_storyboard
from ai_film_studio.storyboard.application.outline_pipeline import OutlineStages
from ai_film_studio.storyboard.application.screenplay_pipeline import ScreenplayStages
from ai_film_studio.storyboard.application.shot_planner import retime_shot_plan
from ai_film_studio.storyboard.application.speech_placement import place_speech
from ai_film_studio.storyboard.domain.creative_storyboard import CreativeStoryboard
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.shot_plan import ShotPlan, VisualEnrichment

_EDITABLE = {"duration_frames", "camera_motion", "composition", "visual_prompt"}


def apply_manual_edit(
    original: CreativeStoryboard,
    input_document: object,
    source: OutlineStages,
    planned: ScreenplayStages,
) -> tuple[CreativeStoryboard, ShotPlan]:
    """Allow visual edits and replan timing without accepting arbitrary metadata changes."""
    edited = CreativeStoryboard.model_validate(input_document)
    if original.model_dump(exclude={"shots"}) != edited.model_dump(exclude={"shots"}):
        raise CreativeValidationError("An edit may only change shot visuals and durations.")
    if tuple(shot.model_dump(exclude=_EDITABLE) for shot in original.shots) != tuple(
        shot.model_dump(exclude=_EDITABLE) for shot in edited.shots
    ):
        raise CreativeValidationError(
            "Edits must preserve shot identities, order and source speech."
        )
    timing = [(shot.shot_id, shot.duration_frames) for shot in edited.shots]
    plan = planned.plan
    if timing != [(shot.shot_id, shot.duration_frames) for shot in original.shots]:
        plan = place_speech(retime_shot_plan(plan, timing), planned.screenplay)
    visuals = tuple(
        VisualEnrichment(
            shot_id=shot.shot_id,
            camera_motion=shot.camera_motion,
            composition=shot.composition,
            visual_prompt=shot.visual_prompt,
        )
        for shot in edited.shots
    )
    return assemble_creative_storyboard(
        source.brief,
        source.outline,
        source.allocation,
        planned.screenplay,
        plan,
        visuals,
        brief_content_sha256=content_sha256(source.brief),
        outline_content_sha256=content_sha256(source.outline),
        screenplay_content_sha256=content_sha256(planned.screenplay),
        shot_plan_content_sha256=content_sha256(plan),
    ), plan
