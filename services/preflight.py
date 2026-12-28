from app.prompt_profiles import is_anima
from app.schema import Generation
from services.workflow import Edit, choices, workflow


def inspect_generation(
    settings: Generation, nodes: dict, stats: dict, edit: Edit | None = None
) -> dict:
    errors = []
    warnings = []
    if edit and edit.mode == "upscale":
        if edit.model not in choices(nodes, "UpscaleModelLoader", "model_name"):
            errors.append(f"Модель увеличения недоступна: {edit.model}")
    else:
        for node, key, label, name in (
            (
                "CheckpointLoaderSimple",
                "ckpt_name",
                "Checkpoint",
                "" if is_anima(settings.checkpoint) else settings.checkpoint,
            ),
            ("VAELoader", "vae_name", "VAE", settings.vae),
            ("KSampler", "sampler_name", "Sampler", settings.sampler),
            ("KSampler", "scheduler", "Scheduler", settings.scheduler),
            *(
                ("LoraLoader", "lora_name", "LoRA", item.name)
                for item in settings.loras
                if item.enabled
            ),
        ):
            if name and name not in choices(nodes, node, key):
                errors.append(f"{label}: «{name}» отсутствует в каталоге ComfyUI.")
    graph = {}
    if not errors:
        try:
            graph = workflow(settings, max(settings.seed, 0), nodes, edit)
        except ValueError as error:
            errors.append(str(error))
    for device in stats.get("devices", [])[:1]:
        total = device.get("vram_total", 0) or 0
        if device.get("type") == "cpu":
            warnings.append(
                "ComfyUI работает на CPU. Рендер может занять значительно больше времени."
            )
        elif (
            total
            and settings.width * settings.height * settings.batch_size * settings.hires** 2
            > 1_100_000 * (total / 8_000_000_000)
        ):
            warnings.append(
                "Размер или пакет велики для этой VRAM. При сбое уменьшите размер или число кадров в пакете."
            )
    if settings.vae:
        warnings.append(
            "Выбран отдельный VAE. Если кадр выглядит как шум, проверьте его совместимость или выберите VAE из checkpoint."
        )
    return {"errors": errors, "warnings": warnings, "graph": graph}
