"""The fixed, bounded AnimateDiff evaluation workflow."""

from ai_film_studio.image_provider.application.workflow import Workflow, node

MOTION_MODEL = "mm_sd_v15_v2.ckpt"
CHECKPOINT = "Realistic_Vision_V5.1_fp16-no-ema.safetensors"
VAE = "vae-ft-mse-840000-ema-pruned.safetensors"
FRAME_COUNT = 24
WIDTH = 512
HEIGHT = 288
PREVIEW_RATE = 8


def build_motion_workflow(positive: str, negative: str) -> Workflow:
    if not 0 < len(positive) <= 16000 or len(negative) > 16000:
        raise ValueError("Motion benchmark prompt exceeds its bounds.")
    return {
        "1": node("CheckpointLoaderSimple", ckpt_name=CHECKPOINT),
        "2": node("VAELoader", vae_name=VAE),
        "3": node("LoadImage", image="approved-shot.png"),
        "4": node(
            "ImageScale",
            image=["3", 0],
            upscale_method="lanczos",
            width=WIDTH,
            height=HEIGHT,
            crop="disabled",
        ),
        "5": node("VAEEncode", pixels=["4", 0], vae=["2", 0]),
        "6": node("RepeatLatentBatch", samples=["5", 0], amount=FRAME_COUNT),
        "7": node("CLIPTextEncode", clip=["1", 1], text=positive),
        "8": node("CLIPTextEncode", clip=["1", 1], text=negative),
        "9": node("ADE_StandardStaticContextOptions", context_length=8, context_overlap=2),
        "10": node(
            "ADE_AnimateDiffLoaderGen1",
            model=["1", 0],
            model_name=MOTION_MODEL,
            beta_schedule="autoselect",
            context_options=["9", 0],
        ),
        "11": node(
            "KSampler",
            model=["10", 0],
            seed=783302,
            steps=12,
            cfg=7.0,
            sampler_name="dpmpp_2m",
            scheduler="karras",
            positive=["7", 0],
            negative=["8", 0],
            latent_image=["6", 0],
            denoise=0.35,
        ),
        "12": node("VAEDecode", samples=["11", 0], vae=["2", 0]),
        "13": node("SaveImage", images=["12", 0], filename_prefix="motion-benchmark"),
    }
