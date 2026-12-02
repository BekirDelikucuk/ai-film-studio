"""Exact frame allocation and manual shot timing."""

from collections.abc import Sequence

from pydantic import ValidationError

from ai_film_studio.storyboard.domain.episode_brief import EpisodeBrief
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft
from ai_film_studio.storyboard.domain.shot_plan import PlannedShot, ShotPlan

PLANNER_VERSION = "deterministic-1.0"
MANUAL_PLANNER_VERSION = "manual-timing-1.0"


def scene_frame_groups(brief: EpisodeBrief, scene_count: int) -> tuple[tuple[int, ...], ...]:
    """Return the exact deterministic frame budget of each shot in each scene."""
    if not 1 <= scene_count <= brief.target_shot_count:
        raise CreativeValidationError("Each screenplay scene requires at least one shot.")
    shots_per_scene, extra_shots = divmod(brief.target_shot_count, scene_count)
    frames_per_shot, extra_frames = divmod(brief.target_duration_frames, brief.target_shot_count)
    offset = 0
    groups = []
    for scene_index in range(scene_count):
        shot_count = shots_per_scene + (scene_index < extra_shots)
        groups.append(
            tuple(
                frames_per_shot + (index < extra_frames)
                for index in range(offset, offset + shot_count)
            )
        )
        offset += shot_count
    return tuple(groups)


def build_shot_plan(
    brief: EpisodeBrief,
    screenplay: ScreenplayDraft,
    *,
    brief_content_sha256: str,
    screenplay_content_sha256: str,
) -> ShotPlan:
    """Distribute shots across scenes, then distribute all frames across shots."""
    if screenplay.episode_id != brief.episode_id:
        raise CreativeValidationError("Screenplay and brief episode IDs must match.")
    shots: list[PlannedShot] = []
    for scene, frames in zip(
        screenplay.scenes, scene_frame_groups(brief, len(screenplay.scenes)), strict=True
    ):
        for duration in frames:
            shot_index = len(shots)
            shots.append(
                PlannedShot(
                    shot_id=f"shot-{shot_index + 1:03d}",
                    scene_id=scene.scene_id,
                    location_id=scene.location_id,
                    character_ids=scene.character_ids,
                    duration_frames=duration,
                    speech=(),
                )
            )

    return ShotPlan(
        schema_version="1.0",
        episode_id=brief.episode_id,
        brief_content_sha256=brief_content_sha256,
        screenplay_content_sha256=screenplay_content_sha256,
        planner_version=PLANNER_VERSION,
        shots=tuple(shots),
        total_duration_frames=brief.target_duration_frames,
    )


def retime_shot_plan(plan: ShotPlan, timing: Sequence[tuple[str, object]]) -> ShotPlan:
    """Replace durations while retaining shot structure and the original total."""
    if tuple(shot_id for shot_id, _ in timing) != tuple(shot.shot_id for shot in plan.shots):
        raise CreativeValidationError("Manual timing must preserve shot identities and order.")
    try:
        shots = tuple(
            PlannedShot.model_validate({**shot.model_dump(), "duration_frames": duration})
            for shot, (_, duration) in zip(plan.shots, timing, strict=True)
        )
        return ShotPlan.model_validate(
            {**plan.model_dump(), "planner_version": MANUAL_PLANNER_VERSION, "shots": shots}
        )
    except ValidationError as exc:
        raise CreativeValidationError(
            "Manual timing requires strict integer durations of at least 24 frames "
            "and must preserve the original total."
        ) from exc
