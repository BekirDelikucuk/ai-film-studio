"""Deterministic English prompt policy for verified creative shots."""

from ai_film_studio.image_provider.application.ports import VerifiedCreative
from ai_film_studio.image_provider.domain.errors import ImageProviderError
from ai_film_studio.image_provider.domain.models import ImageRequest, ReferenceBinding
from ai_film_studio.image_provider.domain.profile import ModelProfile
from ai_film_studio.storyboard.application.content_identity import content_sha256

NEGATIVE_PROMPT = (
    "cartoon, illustration, watermark, illegible text, malformed anatomy, "
    "extra limbs, blurry, split screen, collage"
)
EQUIPMENT_PROMPT_POLICY = "equipment-1.0"
CHARACTER_PROMPT_POLICY = "character-1.0"


def build_request(
    creative: VerifiedCreative,
    shot_id: str,
    profile: ModelProfile,
    *,
    seed: int,
    reference: ReferenceBinding | None,
    prompt_policy: str = "1.0",
) -> ImageRequest:
    """Reference must already be independently verified by the caller."""
    board = creative.storyboard
    approval = creative.approval
    if content_sha256(board) != approval.content_sha256 or board.episode_id != approval.episode_id:
        raise ImageProviderError("Creative content and approval mismatch.")
    shot = next((s for s in board.shots if s.shot_id == shot_id), None)
    if shot is None:
        raise ImageProviderError("Unknown shot.")
    if reference is not None and shot.character_ids != (reference.character_id,):
        raise ImageProviderError("Reference requires exactly one matching visible character.")
    negative = NEGATIVE_PROMPT
    if prompt_policy == EQUIPMENT_PROMPT_POLICY:
        if reference is not None:
            raise ImageProviderError("Equipment inserts cannot use facial conditioning.")
        parts = ["Photorealistic macro equipment insert", shot.visual_prompt]
        negative += ", room overview, wide angle, establishing shot, portrait, visible face"
    elif prompt_policy == CHARACTER_PROMPT_POLICY:
        if len(shot.character_ids) != 1:
            raise ImageProviderError("Character framing requires exactly one visible character.")
        character = next(
            item for item in board.characters if item.character_id == shot.character_ids[0]
        )
        parts = [
            "Photorealistic cinematic still of a single person",
            shot.visual_prompt,
            character.appearance,
            character.wardrobe,
        ]
        negative += ", empty room, unoccupied chair, multiple people, duplicate person"
    elif prompt_policy == "1.0":
        characters = {c.character_id: c for c in board.characters}
        location = next(loc for loc in board.locations if loc.location_id == shot.location_id)
        parts = ["Photorealistic cinematic film still", shot.visual_prompt, shot.composition]
        for cid in shot.character_ids:
            character = characters[cid]
            parts.extend((character.name, character.appearance, character.wardrobe))
        parts.extend(
            (
                location.name,
                location.description,
                location.visual_details,
                location.lighting,
                location.atmosphere,
            )
        )
    else:
        raise ImageProviderError("Unknown image prompt policy.")
    return ImageRequest(
        schema_version="1.0",
        revision_id=approval.revision_id,
        content_sha256=approval.content_sha256,
        shot_id=shot_id,
        creative_approval_id=approval.approval_id,
        model_profile_sha256=profile.identity(),
        prompt_policy_version=prompt_policy,
        workflow_version="1.0",
        positive_prompt=", ".join(part for part in parts if part),
        negative_prompt=negative,
        seed=seed,
        width=1024,
        height=576,
        steps=20,
        cfg=7.0,
        sampler="dpmpp_2m",
        scheduler="karras",
        denoise=1,
        reference=reference,
    )
