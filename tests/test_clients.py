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
    assert prompt.positive_prompt.startswith("blue trees,")
    assert "correct anatomy" in prompt.positive_prompt
    assert "low quality" in prompt.negative_prompt
    assert attempts == 2


async def test_ollama_invalid_json():
    def reply(request):
        return httpx.Response(200, json={"message": {"content": "not JSON"}})

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as http:
        with pytest.raises(ValidationError):
            await Ollama(http).compose("example", "qwen2.5:7b")


async def test_explicit_option_rates_the_prompt_only_in_adult_mode():
    def reply(request):
        assert json.loads(request.content)["format"]["properties"].get("visual_tags")
        content = '{"visual_tags":["adult woman","back view"],"negative_prompt":"","style":"anime"}'
        return httpx.Response(200, json={"message": {"content": content}})

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as http:
        client = Ollama(http)
        args = {"checkpoint": "ponyDiffusionV6XL.safetensors", "explicit": True}
        adult = await client.compose("adult woman", "qwen2.5:7b", adult_art=True, **args)
        safe = await client.compose("adult woman", "qwen2.5:7b", **args)
    assert "rating_explicit" in adult.positive_prompt
    assert "rating_safe" in safe.positive_prompt
    assert "rating_explicit" not in safe.positive_prompt


@pytest.mark.parametrize("adult_art", [False, True])
async def test_adult_art_option_changes_system_instruction(adult_art):
    def reply(request):
        body = json.loads(request.content)
        instruction = body["messages"][0]["content"]
        if adult_art:
            assert "clearly adult fictional characters only" in instruction
            assert "Keep the treatment non-explicit" in instruction
            assert "→ pussy" in instruction and "→ kitty" not in instruction
        else:
            assert "general audience" in instruction
            assert "→ pussy" not in instruction
        assert "Never invent a style" in instruction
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
            '{"visual_tags":["blue vase","ink drawing"],"negative_prompt":"blur",'
            '"style":"ink","description":"Синяя ваза."}'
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
        prompt = await client.describe_image(
            "aW1hZ2U=",
            "qwen2.5vl:3b",
            checkpoint="animagine-xl-4.0-opt.safetensors",
            adult_art=True,
        )
    assert prompt.positive_prompt.startswith(
        "blue vase, ink drawing, masterpiece, high score, great score,"
    )
    assert prompt.description == "Синяя ваза."
    assert sent[0]["messages"][1]["images"] == ["aW1hZ2U="]
    assert sent[0]["options"]["num_gpu"] == 0
    assert sent[0]["options"]["num_predict"] == 480
    assert "description" in sent[0]["format"]["required"]
    assert sent[0]["format"]["properties"]["visual_tags"]["maxItems"] == 20
    assert "Animagine XL" in sent[0]["messages"][0]["content"]
    assert "a sexual theme in direct" in sent[0]["messages"][0]["content"]


@pytest.mark.parametrize(
    ("checkpoint", "profile", "limit", "prefix"),
    [
        (
            "Jankun v1.0 Noob V-Pred fixed.safetensors",
            "JANKUN V-Pred",
            20,
            "masterpiece, best quality, safe, ",
        ),
        ("Hentai-Diffusion-HD-19.safetensors", "Hentai Diffusion (SD 1.x)", 12, ""),
        ("sd_xl_base_1.0.safetensors", "SDXL Base", None, ""),
    ],
)
async def test_composer_applies_selected_checkpoint_profile(checkpoint, profile, limit, prefix):
    def reply(request):
        body = json.loads(request.content)
        assert profile in body["messages"][0]["content"]
        fields = body["format"]["properties"]
        if limit is None:
            assert "visual_tags" not in fields
            result = {"positive_prompt": "A red umbrella on a wooden bench."}
        else:
            assert fields["visual_tags"]["maxItems"] == limit
            result = {"visual_tags": ["red umbrella", "wooden bench", "score_9", "source_anime"]}
        result.update(style="anime", negative_prompt="")
        return httpx.Response(200, json={"message": {"content": json.dumps(result)}})

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as http:
        prompt = await Ollama(http).compose(
            "Красный зонтик на деревянной лавке.", "qwen2.5:7b", checkpoint=checkpoint
        )
    expected = "A red umbrella on a wooden bench" if limit is None else "red umbrella, wooden bench"
    assert prompt.positive_prompt.startswith(prefix + expected + ",")
    assert "correct anatomy" in prompt.positive_prompt
    assert "low quality" in prompt.negative_prompt


async def test_discussion_returns_text_and_keeps_follow_up_context():
    turns = [
        {"role": "user", "content": "Что означает согласие в интимных отношениях?"},
        {"role": "assistant", "content": "Оно должно быть добровольным."},
        {"role": "user", "content": "Можно ли передумать?"},
    ]

    def reply(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b"}]})
        body = json.loads(request.content)
        assert request.url.path == "/api/chat"
        assert "format" not in body
        assert "adult sexuality, consent" in body["messages"][0]["content"]
        assert "→ pussy" in body["messages"][0]["content"]
        assert "→ kitty" not in body["messages"][0]["content"]
        assert "«гейп» → gape" in body["messages"][0]["content"]
        assert body["messages"][1:] == turns
        return httpx.Response(200, json={"message": {"content": "Да, в любой момент."}})

    transport = httpx.MockTransport(reply)
    async with httpx.AsyncClient(base_url="http://localhost", transport=transport) as http:
        assert await Ollama(http).discuss("qwen2.5:7b", turns) == "Да, в любой момент."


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
    assert states[3].startswith("Почти однотонный кадр")
    assert states == ["QUEUED", "GENERATING_IMAGE", "DOWNLOADING", states[3]] * 2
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


async def test_low_memory_recovery():
    import json

    from clients.ollama import Ollama
    from clients.runtime import release_idle

    attempts = []

    def handler(request):
        if request.url.path == "/queue":
            return httpx.Response(200, json={"queue_running": [1], "queue_pending": []})
        assert request.url.path == "/api/chat"
        body = json.loads(request.content)
        attempts.append(body["options"]["num_ctx"])
        if len(attempts) == 1:
            return httpx.Response(500, json={"error": "failed to allocate buffer for kv cache"})
        return httpx.Response(200, json={"message": {"content": "ok"}, "done": True})

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(handler)
    ) as http:
        assert not await release_idle(http)
        assert (
            await Ollama(http).chat(
                "test", "short", [], cpu=True, options={"num_ctx": 4096}, on_text=lambda t: None
            )
            == "ok"
        )
    assert attempts == [4096, 2048]
