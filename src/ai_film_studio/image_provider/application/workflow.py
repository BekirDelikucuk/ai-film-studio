"""Pure allowlisted ComfyUI workflow construction; no filesystem or HTTP."""

from typing import TypedDict

from pydantic import TypeAdapter

from ai_film_studio.image_provider.domain.models import Identifier, ImageRequest
from ai_film_studio.image_provider.domain.profile import ModelProfile


class Node(TypedDict):
    class_type: str
    inputs: dict[str, object]


Workflow = dict[str, Node]


def node(kind: str, **inputs: object) -> Node:
    return {"class_type": kind, "inputs": inputs}


def build_workflow(request: ImageRequest, profile: ModelProfile, attempt_id: str) -> Workflow:
    TypeAdapter(Identifier).validate_python(attempt_id, strict=True)
    if request.model_profile_sha256 != profile.identity() or request.workflow_version != "1.0":
        raise ValueError("Unsupported workflow or mismatched model identity.")
    w: Workflow = {
        "1": node("CheckpointLoaderSimple", ckpt_name=profile.checkpoint.name),
        "2": node("VAELoader", vae_name=profile.vae.name),
        "3": node("CLIPTextEncode", text=request.positive_prompt, clip=["1", 1]),
        "4": node("CLIPTextEncode", text=request.negative_prompt, clip=["1", 1]),
        "5": node("EmptyLatentImage", width=request.width, height=request.height, batch_size=1),
        "6": node(
            "KSampler",
            model=["1", 0],
            positive=["3", 0],
            negative=["4", 0],
            latent_image=["5", 0],
            seed=request.seed,
            steps=request.steps,
            cfg=request.cfg,
            sampler_name=request.sampler,
            scheduler=request.scheduler,
            denoise=float(request.denoise),
        ),
        "7": node("VAEDecode", samples=["6", 0], vae=["2", 0]),
        "8": node("SaveImage", images=["7", 0], filename_prefix=attempt_id),
    }
    ref = request.reference
    if ref is not None:
        w.update(
            {
                "9": node("LoadImage", image=f"{attempt_id}-reference.png"),
                "10": node("IPAdapterModelLoader", ipadapter_file=profile.adapter.name),
                "11": node("CLIPVisionLoader", clip_name=profile.encoder.name),
                "12": node(
                    "IPAdapterAdvanced",
                    model=["1", 0],
                    ipadapter=["10", 0],
                    image=["9", 0],
                    clip_vision=["11", 0],
                    weight=ref.weight,
                    weight_type=ref.weight_type,
                    combine_embeds=ref.combine_embeds,
                    start_at=float(ref.start_at),
                    end_at=float(ref.end_at),
                    embeds_scaling=ref.embeds_scaling,
                ),
            }
        )
        w["6"]["inputs"]["model"] = ["12", 0]
    return w
