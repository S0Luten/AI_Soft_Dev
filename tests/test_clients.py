import asyncio
import json
from io import BytesIO

import httpx
import pytest
from PIL import Image
from pydantic import ValidationError

from app.schema import Generation
from clients.comfyui import Comfy
from clients.ollama import Ollama
from services.generation import generate
from storage.library import Library


async def test_ollama_retries_and_validates():
    attempts = 0

    def reply(request):
        nonlocal attempts
        attempts += 1
        data = json.loads(request.content)
        assert data["options"]["num_gpu"] == 0
        assert data["format"]["type"] == "object"
        if attempts == 1:
            return httpx.Response(503)
        content = '{"positive_prompt":"blue trees","negative_prompt":"","style":"fantasy"}'
        return httpx.Response(200, json={"message": {"content": content}})

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as http:
        prompt = await Ollama(http).compose("синие деревья", "qwen2.5:7b")
    assert prompt.positive_prompt == "blue trees"
    assert attempts == 2


async def test_ollama_invalid_json():
    def reply(request):
        return httpx.Response(200, json={"message": {"content": "not JSON"}})

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as http:
        with pytest.raises(ValidationError):
            await Ollama(http).compose("example", "qwen2.5:7b")


@pytest.mark.parametrize("adult_art", [False, True])
async def test_adult_art_option_changes_system_instruction(adult_art):
    def reply(request):
        body = json.loads(request.content)
        instruction = body["messages"][0]["content"]
        if adult_art:
            assert "clearly adult fictional characters only" in instruction
            assert "Keep the treatment non-explicit" in instruction
        else:
            assert "general audience" in instruction
        assert "When neither specifies a visual style, use anime illustration" in instruction
        assert json.loads(body["messages"][1]["content"])["description"] == "figure study"
        content = '{"positive_prompt":"figure study","negative_prompt":"","style":"academic"}'
        return httpx.Response(200, json={"message": {"content": content}})

    transport = httpx.MockTransport(reply)
    async with httpx.AsyncClient(base_url="http://localhost", transport=transport) as http:
        await Ollama(http).compose("figure study", "qwen2.5:7b", adult_art=adult_art)


@pytest.mark.parametrize("capabilities", [["completion", "vision"], ["completion"]])
async def test_image_prompt_requires_vision_and_sends_attached_image(capabilities):
    sent = []

    def reply(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5vl:3b"}]})
        body = json.loads(request.content)
        assert body["model"] == "qwen2.5vl:3b"
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"capabilities": capabilities})
        assert request.url.path == "/api/chat"
        sent.append(body)
        content = (
            '{"positive_prompt":"blue vase, ink drawing","negative_prompt":"blur","style":"ink"}'
        )
        return httpx.Response(200, json={"message": {"content": content}})

    transport = httpx.MockTransport(reply)
    async with httpx.AsyncClient(base_url="http://localhost", transport=transport) as http:
        client = Ollama(http)
        if "vision" not in capabilities:
            with pytest.raises(ValueError, match="не поддерживает"):
                await client.describe_image("aW1hZ2U=", "qwen2.5vl:3b")
            assert not sent
            return
        prompt = await client.describe_image("aW1hZ2U=", "qwen2.5vl:3b", tags=True)
    assert prompt.positive_prompt == "blue vase, ink drawing"
    assert sent[0]["messages"][1]["images"] == ["aW1hZ2U="]
    assert sent[0]["options"] == {"num_gpu": 0}


async def test_generation_pipeline_with_mocked_comfyui(tmp_path, nodes):
    buffer = BytesIO()
    Image.new("RGB", (16, 16)).save(buffer, "PNG")
    submitted = []

    def reply(request):
        route = request.url.path
        if route == "/object_info":
            return httpx.Response(200, json=nodes)
        if route == "/prompt":
            data = json.loads(request.content)
            assert data["client_id"]
            params = next(
                node["inputs"]
                for node in data["prompt"].values()
                if node["class_type"] == "KSampler"
            )
            submitted.append(params["seed"])
            return httpx.Response(200, json={"prompt_id": "job"})
        if route == "/history/job":
            return httpx.Response(
                200,
                json={
                    "job": {
                        "outputs": {
                            "7": {"images": [{"filename": "../external.png", "type": "output"}]}
                        }
                    }
                },
            )
        if route == "/view":
            assert request.url.params["filename"] == "../external.png"
            return httpx.Response(200, content=buffer.getvalue())
        raise AssertionError(route)

    library = Library(tmp_path / "library.db")
    found, states = [], []
    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as http:
        await generate(
            Comfy(http),
            Generation(checkpoint="sdxl.safetensors", positive="fox", seed=4, batch_count=2),
            tmp_path / "results",
            library,
            states.append,
            lambda *_: None,
            lambda _: None,
            lambda path, seed: found.append((path, seed)),
            asyncio.Event(),
        )
    assert submitted == [4, 5]
    assert states == ["QUEUED", "GENERATING_IMAGE", "DOWNLOADING"] * 2
    assert len(library.search()) == 2
    for path, seed in found:
        assert path.parent == tmp_path / "results"
        with Image.open(path) as image:
            assert json.loads(image.info["Local AI Studio"])["seed"] == seed


async def test_pending_cancel_is_targeted():
    deleted = []

    def reply(request):
        if request.method == "POST":
            deleted.extend(json.loads(request.content)["delete"])
            return httpx.Response(200)
        return httpx.Response(
            200,
            json={
                "queue_running": [[0, "another"]],
                "queue_pending": [] if deleted else [[1, "own"]],
            },
        )

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as http:
        assert await Comfy(http).cancel("own")
    assert deleted == ["own"]
