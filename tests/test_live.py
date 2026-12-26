import os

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
        prompt = await Ollama(http).describe_image(vision_image(path), model)
        assert prompt.positive_prompt


async def test_real_ollama():
    model = os.environ.get("STUDIO_TEST_OLLAMA_MODEL")
    if not model:
        pytest.skip("Set STUDIO_TEST_OLLAMA_MODEL to an installed model.")
    async with httpx.AsyncClient(base_url="http://127.0.0.1:11434", trust_env=False) as http:
        client = Ollama(http)
        assert model in await client.models()
        prompt = await client.compose("Синяя ваза на столе", model)
        assert prompt.positive_prompt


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
