"""Deterministically place whole screenplay lines on compatible shots."""

from itertools import groupby

from ai_film_studio.storyboard.domain.enums import SpeechSource
from ai_film_studio.storyboard.domain.errors import CreativeValidationError
from ai_film_studio.storyboard.domain.screenplay import ScreenplayDraft, ScreenplayScene, SpeechItem
from ai_film_studio.storyboard.domain.shot_plan import PlannedShot, ShotPlan

_FRAMES_PER_WORD = 12


def place_speech(plan: ShotPlan, screenplay: ScreenplayDraft) -> ShotPlan:
    """Keep valid assignments and otherwise place each speech item exactly once."""
    groups = [
        (scene_id, tuple(shots))
        for scene_id, shots in groupby(plan.shots, key=lambda shot: shot.scene_id)
    ]
    if plan.episode_id != screenplay.episode_id or tuple(
        scene_id for scene_id, _ in groups
    ) != tuple(scene.scene_id for scene in screenplay.scenes):
        raise CreativeValidationError(
            "Speech placement requires a plan matching screenplay scene order."
        )

    shots = tuple(
        shot
        for (_, scene_shots), scene in zip(groups, screenplay.scenes, strict=True)
        for shot in _place_scene_speech(scene_shots, scene)
    )
    return ShotPlan.model_validate({**plan.model_dump(), "shots": shots})


def _word_count(item: SpeechItem) -> int:
    return len(item.text.split())


def _place_scene_speech(
    shots: tuple[PlannedShot, ...], scene: ScreenplayScene
) -> tuple[PlannedShot, ...]:
    capacities = [shot.duration_frames // _FRAMES_PER_WORD for shot in shots]
    existing = tuple(item for shot in shots for item in shot.speech)
    if existing == scene.speech and all(
        sum(map(_word_count, shot.speech)) <= capacity
        for shot, capacity in zip(shots, capacities, strict=True)
    ):
        return shots

    assignments: list[list[SpeechItem]] = [[] for _ in shots]
    next_shot = 0
    for item in scene.speech:
        words = _word_count(item)
        for index in range(next_shot, len(shots)):
            if (
                item.source is SpeechSource.LIVE_CHARACTER
                and item.speaker_id not in shots[index].character_ids
            ):
                continue
            if words <= capacities[index]:
                assignments[index].append(item)
                capacities[index] -= words
                next_shot = index
                break
        else:
            raise CreativeValidationError(
                f"Speech {item.speech_id} needs {words} words of capacity "
                f"in scene {scene.scene_id}. "
                "Increase a compatible shot's duration or revise the screenplay."
            )

    return tuple(
        PlannedShot.model_validate({**shot.model_dump(), "speech": tuple(items)})
        for shot, items in zip(shots, assignments, strict=True)
    )
