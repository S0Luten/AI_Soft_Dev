import pytest


@pytest.fixture
def nodes():
    result = {
        name: {}
        for name in (
            "CLIPTextEncode",
            "EmptyLatentImage",
            "VAEDecode",
            "SaveImage",
            "LoadImage",
            "VAEEncodeForInpaint",
            "VAEEncode",
            "RepeatLatentBatch",
            "ImageUpscaleWithModel",
        )
    }
    for name, fields in {
        "CheckpointLoaderSimple": {"ckpt_name": ["sdxl.safetensors"]},
        "LoraLoader": {"lora_name": ["a.safetensors", "b.safetensors"]},
        "KSampler": {"sampler_name": ["dpmpp_2m"], "scheduler": ["karras"]},
        "VAELoader": {"vae_name": ["vae.safetensors"]},
        "UpscaleModelLoader": {"model_name": ["upscale.pth"]},
    }.items():
        result[name] = {"input": {"required": {key: [value] for key, value in fields.items()}}}
    return result
