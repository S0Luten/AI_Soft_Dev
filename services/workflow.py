from dataclasses import dataclass

from app.prompt_profiles import is_jankun, is_pony
from app.schema import Generation


@dataclass(frozen=True)
class Edit:
    mode: str
    image: str
    model: str = ""


def choices(nodes: dict, node: str, key: str) -> list[str]:
    value = nodes.get(node, {}).get("input", {}).get("required", {}).get(key, [])
    names = value[0] if value and isinstance(value[0], list) else []
    if (node, key) == ("VAELoader", "vae_name"):
        return [name for name in names if name.casefold() != "pixel_space"]
    return names


def workflow(settings: Generation, seed: int, nodes: dict, edit: Edit | None = None) -> dict:
    graph = {}

    def add(kind: str, **inputs) -> list:
        if kind not in nodes:
            raise ValueError(f"ComfyUI: отсутствует узел {kind}")
        identifier = str(len(graph) + 1)
        graph[identifier] = {"class_type": kind, "inputs": inputs}
        return [identifier, 0]

    def require(node: str, key: str, name: str) -> str:
        if name not in choices(nodes, node, key):
            raise ValueError(f"ComfyUI {key}: {name}")
        return name

    if edit and edit.mode == "upscale":
        image = add("LoadImage", image=edit.image)
        upscale = add(
            "UpscaleModelLoader", model_name=require("UpscaleModelLoader", "model_name", edit.model)
        )
        image = add("ImageUpscaleWithModel", upscale_model=upscale, image=image)
    else:
        model = add(
            "CheckpointLoaderSimple",
            ckpt_name=require("CheckpointLoaderSimple", "ckpt_name", settings.checkpoint),
        )
        clip, vae = [model[0], 1], [model[0], 2]
        for lora in settings.loras:
            if lora.enabled:
                model = add(
                    "LoraLoader",
                    model=model,
                    clip=clip,
                    lora_name=require("LoraLoader", "lora_name", lora.name),
                    strength_model=lora.strength_model,
                    strength_clip=lora.strength_clip,
                )
                clip = [model[0], 1]
        if is_pony(settings.checkpoint) and "CLIPSetLastLayer" in nodes:
            clip = add("CLIPSetLastLayer", clip=clip, stop_at_clip_layer=-2)
        if is_jankun(settings.checkpoint):
            model = add("ModelSamplingDiscrete", model=model, sampling="v_prediction", zsnr=True)
        if settings.vae:
            vae = add("VAELoader", vae_name=require("VAELoader", "vae_name", settings.vae))
        positive = add("CLIPTextEncode", clip=clip, text=settings.positive)
        negative = add("CLIPTextEncode", clip=clip, text=settings.negative)
        if edit:
            image = add("LoadImage", image=edit.image)
            if edit.mode == "inpaint":
                latent = add(
                    "VAEEncodeForInpaint", pixels=image, vae=vae, mask=[image[0], 1], grow_mask_by=6
                )
            elif edit.mode == "img2img":
                latent = add("VAEEncode", pixels=image, vae=vae)
            else:
                raise ValueError(edit.mode)
            if settings.batch_size > 1:
                latent = add("RepeatLatentBatch", samples=latent, amount=settings.batch_size)
        else:
            latent = add(
                "EmptyLatentImage",
                width=settings.width,
                height=settings.height,
                batch_size=settings.batch_size,
            )
        samples = add(
            "KSampler",
            model=model,
            positive=positive,
            negative=negative,
            latent_image=latent,
            seed=seed,
            steps=settings.steps,
            cfg=settings.cfg,
            sampler_name=require("KSampler", "sampler_name", settings.sampler),
            scheduler=require("KSampler", "scheduler", settings.scheduler),
            denoise=settings.denoise,
        )
        image = add("VAEDecode", samples=samples, vae=vae)
    add("SaveImage", images=image, filename_prefix="LocalAIStudio")
    return graph
