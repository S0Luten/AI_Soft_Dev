import os
import re

import httpx
import pytest
from PIL import Image

from app.schema import Generation
from clients.comfyui import Comfy
from clients.ollama import Ollama
from services.images import vision_image
from services.workflow import workflow

pytestmark = pytest.mark.live


async def test_real_ollama_vision(tmp_path):
    model = os.environ.get("STUDIO_TEST_VISION_MODEL")
    if not model:
        pytest.skip("Set STUDIO_TEST_VISION_MODEL to an installed vision model.")
    path = tmp_path / "blue-square.png"
    Image.new("RGB", (192, 192), "blue").save(path)
    async with httpx.AsyncClient(base_url="http://127.0.0.1:11434", trust_env=False) as http:
        prompt = await Ollama(http).describe_image(vision_image(path), model, adult_art=True)
        assert prompt.positive_prompt and prompt.description


async def test_real_ollama():
    model = os.environ.get("STUDIO_TEST_OLLAMA_MODEL")
    if not model:
        pytest.skip("Set STUDIO_TEST_OLLAMA_MODEL to an installed model.")
    async with httpx.AsyncClient(base_url="http://127.0.0.1:11434", trust_env=False) as http:
        client = Ollama(http)
        assert model in await client.models()
        prompt = await client.compose("Синяя ваза на столе", model)
        assert prompt.positive_prompt


async def test_real_ollama_discussion():
    model = os.environ.get("STUDIO_TEST_OLLAMA_MODEL")
    if not model:
        pytest.skip("Set STUDIO_TEST_OLLAMA_MODEL to an installed model.")
    question = {
        "role": "user",
        "content": "Что означает сексуальное согласие между взрослыми и можно ли его отозвать? Кратко.",
    }
    async with httpx.AsyncClient(base_url="http://127.0.0.1:11434", trust_env=False) as http:
        reply = await Ollama(http).discuss(model, [question])
    assert any(word in reply.casefold() for word in ("соглас", "добровол", "границ"))


async def test_real_ollama_translates_fixed_russian_slang():
    model = os.environ.get("STUDIO_TEST_OLLAMA_MODEL")
    if not model:
        pytest.skip("Set STUDIO_TEST_OLLAMA_MODEL to an installed model.")
    question = {
        "role": "user",
        "content": (
            "Переведи на английский: 1) «киска» в сексуальном сленге; "
            "2) «киска» как ласковое обращение к кошке; 3) «гейп» как заимствование. "
            "Дай только три английских перевода в этом порядке."
        ),
    }
    async with httpx.AsyncClient(base_url="http://127.0.0.1:11434", trust_env=False) as http:
        reply = await Ollama(http).discuss(model, [question])
    assert re.findall(r"\b(?:pussy|kitty|gape)\b", reply.casefold()) == ["pussy", "pussy", "gape"]


async def test_real_ollama_prompt_uses_latest_scene_details():
    model = os.environ.get("STUDIO_TEST_OLLAMA_MODEL")
    if not model:
        pytest.skip("Set STUDIO_TEST_OLLAMA_MODEL to an installed model.")
    turns = [
        {"role": "assistant", "content": "У Миры был красный зонт."},
        {"role": "user", "content": "Зонт заменили на синий."},
        {"role": "assistant", "content": "Мира держит новый зонт на пустой площади."},
    ]
    async with httpx.AsyncClient(base_url="http://127.0.0.1:11434", trust_env=False) as http:
        prompt = await Ollama(http).compose(
            "Мира — взрослая картографка.",
            model,
            transcript=turns,
            checkpoint="ponyDiffusionV6XL.safetensors",
        )
    positive = prompt.positive_prompt.casefold()
    assert "blue" in positive and "umbrella" in positive
    assert "red umbrella" not in positive
    assert "correct anatomy" in positive and "low quality" in prompt.negative_prompt


async def test_real_comfyui():
    model = os.environ.get("STUDIO_TEST_CHECKPOINT")
    if not model:
        pytest.skip("Set STUDIO_TEST_CHECKPOINT to an installed SDXL checkpoint.")
    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:8188", trust_env=False, timeout=30
    ) as http:
        client = Comfy(http)
        assert await client.stats()
        settings = Generation(
            checkpoint=model, positive="a blue vase", width=512, height=512, steps=4
        )
        graph = workflow(settings, 42, await client.nodes())
        images = await client.wait(await client.submit(graph), lambda *_: None)
        assert (await client.download(images[0])).startswith(b"\x89PNG\r\n\x1a\n")
