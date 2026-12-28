import base64
import json

import pytest
from PIL import Image, PngImagePlugin

from app.prompt_profiles import generation_preset, is_anima
from app.schema import Generation
from services.character_cards import read_character_card
from services.lora_matching import Rule
from services.workflow import checkpoints, workflow


def test_anima_workflow_uses_separate_components(nodes):
    model = "anima-turbo-v1.0.safetensors"
    nodes["UNETLoader"] = {"input": {"required": {"unet_name": [[model]]}}}
    nodes["CLIPLoader"] = {"input": {"required": {"clip_name": [["qwen_3_06b_base.safetensors"]]}}}
    nodes["VAELoader"]["input"]["required"]["vae_name"][0].append("qwen_image_vae.safetensors")
    assert model in checkpoints(nodes)
    assert generation_preset(model)["scheduler"] == "simple"
    assert not is_anima("animagine-xl.safetensors")
    assert Rule("style.safetensors", "anima", ("style",)).compatible(model)
    recipe = Generation(checkpoint=model, positive="mountain", scheduler="karras")
    graph = workflow(recipe, 123, nodes)
    assert [node["class_type"] for node in list(graph.values())[:3]] == [
        "UNETLoader",
        "CLIPLoader",
        "VAELoader",
    ]
    del nodes["CLIPLoader"]
    with pytest.raises(ValueError, match="text_encoders"):
        workflow(recipe, 123, nodes)


def test_png_character(tmp_path):
    path = tmp_path / "card.png"
    data = {
        "spec": "chara_card_v3",
        "data": {
            "name": "Алиса",
            "description": "Смотритель",
            "first_mes": "Привет",
            "mes_example": "Пример",
        },
    }
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("ccv3", base64.b64encode(json.dumps(data).encode()).decode())
    Image.new("RGB", (4, 4)).save(path, pnginfo=metadata)
    card = read_character_card(path)
    assert (card.name, card.persona, card.greeting, card.examples) == (
        "Алиса",
        "Смотритель",
        "Привет",
        "Пример",
    )
