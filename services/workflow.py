from dataclasses import dataclass

from app.prompt_profiles import is_anima, is_noob_vpred, is_pony
from app.schema import Generation, RegionPlan


@dataclass(frozen=True)
class Edit:
    mode: str
    image: str
    model: str = ""
    patch: tuple | None = None


def choices(nodes: dict, node: str, key: str) -> list[str]:
    value = nodes.get(node, {}).get("input", {}).get("required", {}).get(key, [])
    names = value[0] if value and isinstance(value[0], list) else []
    if value and value[0] == "COMBO" and len(value) > 1 and isinstance(value[1], dict):
        options = value[1].get("options")
        if isinstance(options, list):
            names = [name for name in options if isinstance(name, str)]
    if (node, key) == ("VAELoader", "vae_name"):
        return [name for name in names if name.casefold() != "pixel_space"]
    return names


def checkpoints(nodes: dict) -> list[str]:
    regular = choices(nodes, "CheckpointLoaderSimple", "ckpt_name")
    standalone = choices(nodes, "UNETLoader", "unet_name")
    return list(dict.fromkeys([*regular, *(name for name in standalone if is_anima(name))]))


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
        anima = is_anima(settings.checkpoint)
        if anima:
            encoder = "qwen_3_06b_base.safetensors"
            vae_name = settings.vae or "qwen_image_vae.safetensors"
            for node, key, name, folder in (
                ("UNETLoader", "unet_name", settings.checkpoint, "diffusion_models"),
                ("CLIPLoader", "clip_name", encoder, "text_encoders"),
                ("VAELoader", "vae_name", vae_name, "vae"),
            ):
                if name not in choices(nodes, node, key):
                    raise ValueError(
                        f"Anima: положите {name} в models/{folder} и обновите список движков."
                    )
            model = add("UNETLoader", unet_name=settings.checkpoint, weight_dtype="default")
            clip = add("CLIPLoader", clip_name=encoder, type="stable_diffusion")
            vae = add("VAELoader", vae_name=vae_name)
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
        if is_noob_vpred(settings.checkpoint):
            model = add("ModelSamplingDiscrete", model=model, sampling="v_prediction", zsnr=True)
        if settings.vae and not anima:
            vae = add("VAELoader", vae_name=require("VAELoader", "vae_name", settings.vae))
        positive = add("CLIPTextEncode", clip=clip, text=settings.positive)
        negative = add("CLIPTextEncode", clip=clip, text=settings.negative)
        regions = (
            RegionPlan.model_validate_json(settings.region_grid).areas()
            if settings.region_grid
            else [
                (0, 0, 0.5, 1, 1, settings.region_left),
                (0.5, 0, 0.5, 1, 1, settings.region_right),
            ]
        )
        if edit and edit.patch:
            regions = []
        for x, y, width, height, strength, text in regions:
            if text.strip():
                local = add("CLIPTextEncode", clip=clip, text=text)
                area = add(
                    "ConditioningSetAreaPercentage",
                    conditioning=local,
                    width=width,
                    height=height,
                    x=x,
                    y=y,
                    strength=strength,
                )
                positive = add("ConditioningCombine", conditioning_1=positive, conditioning_2=area)
        if edit and edit.mode == "controlnet":
            image = add("LoadImage", image=edit.image)
            control = add(
                "ControlNetLoader",
                control_net_name=require("ControlNetLoader", "control_net_name", edit.model),
            )
            positive = add(
                "ControlNetApplyAdvanced",
                positive=positive,
                negative=negative,
                control_net=control,
                image=image,
                strength=settings.control_strength,
                start_percent=0.0,
                end_percent=settings.control_end,
            )
            negative = [positive[0], 1]
        if edit and edit.mode == "ipadapter":
            from services.lora_matching import checkpoint_family

            if checkpoint_family(settings.checkpoint) not in {
                "sdxl",
                "pony",
                "animagine",
                "noobai",
                "illustrious",
            }:
                raise ValueError("IP-Adapter Face требует распознанную SDXL модель.")
            adapter = require(
                "IPAdapterModelLoader",
                "ipadapter_file",
                "ip-adapter-plus-face_sdxl_vit-h.safetensors",
            )
            vision = require(
                "CLIPVisionLoader", "clip_name", "CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"
            )
            model = add(
                "IPAdapterAdvanced",
                model=model,
                image=add("LoadImage", image=edit.image),
                ipadapter=add("IPAdapterModelLoader", ipadapter_file=adapter),
                clip_vision=add("CLIPVisionLoader", clip_name=vision),
                weight=0.65,
                weight_type="linear",
                combine_embeds="concat",
                start_at=0.0,
                end_at=0.8,
                embeds_scaling="V only",
            )
        if edit and edit.mode not in ("controlnet", "ipadapter"):
            image = add("LoadImage", image=edit.image)
            if edit.mode == "inpaint":
                latent = add(
                    "VAEEncodeForInpaint", pixels=image, vae=vae, mask=[image[0], 1], grow_mask_by=6
                )
            elif edit.mode == "detail":
                original = image
                latent = add(
                    "SetLatentNoiseMask",
                    samples=add("VAEEncode", pixels=image, vae=vae),
                    mask=[image[0], 1],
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
            denoise=1.0 if edit and edit.mode == "ipadapter" else settings.denoise,
        )
        if settings.hires > 1:
            if edit and edit.mode == "inpaint":
                raise ValueError("Для точечной правки отключите второй проход.")
            if max(settings.width, settings.height) * settings.hires > 4096:
                raise ValueError("Итоговый размер второго прохода превышает 4096 пикселей.")
            enlarged = add(
                "LatentUpscaleBy",
                samples=samples,
                upscale_method="bislerp",
                scale_by=settings.hires,
            )
            samples = add(
                "KSampler",
                model=model,
                positive=positive,
                negative=negative,
                latent_image=enlarged,
                seed=seed,
                steps=min(20, settings.steps),
                cfg=settings.cfg,
                sampler_name=settings.sampler,
                scheduler=settings.scheduler,
                denoise=0.35,
            )
        image = add("VAEDecode", samples=samples, vae=vae)
        if edit and edit.mode == "detail":
            image = add(
                "ImageCompositeMasked",
                destination=original,
                source=image,
                mask=[original[0], 1],
                x=0,
                y=0,
                resize_source=False,
            )
    add("SaveImage", images=image, filename_prefix="LocalAIStudio")
    return graph
