import json
import sqlite3

import httpx

from app.prompt_profiles import PONY_CHECKPOINT, PONY_SCORES, format_prompt
from app.schema import Generation, Prompt
from clients.ollama import ROLEPLAY_MODEL, Ollama
from services.workflow import choices, workflow
from storage.roleplay import RoleplayStore


def test_chat_storage_retains_old_messages(tmp_path):
    MEMORY = 1000
    path = tmp_path / "library.sqlite3"
    store = RoleplayStore(path)
    store.save_context(1, "Лаборатория")
    store.save_context(2, "Обсерватория")
    store.append_turn(2, "Где телескоп?", "У окна.")
    for index in range(MEMORY // 2 + 1):
        store.append_turn(1, f"Question {index}", f"Answer {index}")
    reopened = RoleplayStore(path)
    assert len(reopened.history(1)) == MEMORY + 2
    assert reopened.history(1)[0]["content"] == "Question 0"
    assert reopened.history(1, 2) == reopened.history(1)[-2:]
    assert reopened.history(1)[-1]["content"] == f"Answer {MEMORY // 2}"
    assert reopened.context(1) == "Лаборатория"
    assert reopened.context(2) == "Обсерватория"
    assert reopened.history(2)[-1]["content"] == "У окна."
    assert reopened.context(3) == "" and reopened.history(3) == []


def test_legacy_chat_migration_keeps_dialogue_and_allows_adding_chats(tmp_path):
    library = tmp_path / "library.sqlite3"
    with sqlite3.connect(library.with_suffix(".roleplay.sqlite3")) as db:
        db.executescript("""
            CREATE TABLE contexts (slot INTEGER PRIMARY KEY CHECK(slot BETWEEN 1 AND 3), context TEXT);
            CREATE TABLE messages (id INTEGER PRIMARY KEY, slot INTEGER CHECK(slot BETWEEN 1 AND 3), role TEXT, content TEXT);
            CREATE INDEX messages_slot ON messages(slot, id);
            INSERT INTO contexts VALUES (3, 'Archive');
            INSERT INTO messages VALUES (17, 3, 'user', 'Old turn');
        """)
    store = RoleplayStore(library)
    assert store.path.with_suffix(".before-v1.bak").is_file()
    assert store.context(3) == "Archive"
    assert store.history(3) == [{"role": "user", "content": "Old turn"}]
    for _ in range(10):
        created = store.create()
    store.append_turn(created, "Question", "Answer")
    reopened = RoleplayStore(library)
    assert reopened.slots() == list(range(1, 14))
    assert reopened.history(13)[-1]["content"] == "Answer"


async def test_roleplay_and_pony_extraction_use_separate_systems():
    turns = [{"role": "user", "content": "Мира поднимает красный зонтик."}]

    def reply(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": ROLEPLAY_MODEL}]})
        body = json.loads(request.content)
        messages = body["messages"]
        if "format" in body:
            assert "Pony Diffusion V6 XL" in messages[0]["content"]
            scene = json.loads(messages[1]["content"])
            assert scene["recent_dialogue"] == turns
            content = json.dumps(
                {
                    "visual_tags": ["score_9", "adult woman", "red umbrella", "rating_explicit"],
                    "negative_prompt": "",
                    "style": "anime",
                }
            )
        else:
            assert body["model"] == ROLEPLAY_MODEL
            assert messages[1:] == turns
            assert "Мира — картограф." in messages[0]["content"]
            assert "general audience" in messages[0]["content"]
            content = "Мира раскрыла зонт."
        return httpx.Response(200, json={"message": {"content": content}})

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as http:
        client = Ollama(http)
        roleplay_model = await client.roleplay_model("qwen2.5:7b")
        assert (
            await client.roleplay(
                roleplay_model, turns, "Мира — картограф.", cpu=True, adult_art=False
            )
            == "Мира раскрыла зонт."
        )
        prompt = await client.compose(
            "Мира — картограф.", "qwen2.5:7b", checkpoint=PONY_CHECKPOINT, transcript=turns
        )
    assert prompt.positive_prompt.split(", ") == [
        *PONY_SCORES,
        "rating_safe",
        "adult woman",
        "red umbrella",
        "correct anatomy",
        "natural proportions",
        "high quality",
    ]


def test_legacy_pixel_space_uses_checkpoint_vae_and_pony_clip_skip(nodes):
    nodes["VAELoader"]["input"]["required"]["vae_name"][0].append("pixel_space")
    nodes["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0].append(PONY_CHECKPOINT)
    nodes["CLIPSetLastLayer"] = {}
    settings = Generation(checkpoint=PONY_CHECKPOINT, positive="vase", vae="pixel_space")
    graph = workflow(settings, 42, nodes)
    assert "pixel_space" not in choices(nodes, "VAELoader", "vae_name")
    assert not any(node["class_type"] == "VAELoader" for node in graph.values())
    decoder = next(node for node in graph.values() if node["class_type"] == "VAEDecode")
    assert decoder["inputs"]["vae"] == ["1", 2]
    clip = next(node for node in graph.values() if node["class_type"] == "CLIPSetLastLayer")
    assert clip["inputs"]["stop_at_clip_layer"] == -2


def test_jankun_uses_v_prediction(nodes):
    filename = "Jankun v1.0 Noob V-Pred fixed.safetensors"
    nodes["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0].append(filename)
    nodes["ModelSamplingDiscrete"] = {}
    graph = workflow(Generation(checkpoint=filename, positive="red umbrella"), 42, nodes)
    key, patch = next(
        (key, node) for key, node in graph.items() if node["class_type"] == "ModelSamplingDiscrete"
    )
    assert patch["inputs"] == {"model": ["1", 0], "sampling": "v_prediction", "zsnr": True}
    sampler = next(node for node in graph.values() if node["class_type"] == "KSampler")
    assert sampler["inputs"]["model"] == [key, 0]


def test_animagine_sets_rating_for_scene_and_mode():
    checkpoint = "animagine-xl-4.0-opt.safetensors"
    study = Prompt(
        positive_prompt="adult woman, safe, fully naked, no clothing, back view",
        negative_prompt="blur",
        style="figure study",
    )
    adult = format_prompt(study, checkpoint, adult_art=True)
    quality = ", masterpiece, high score, great score"
    assert adult.positive_prompt == "adult woman, nsfw, nude, back view" + quality
    assert adult.negative_prompt == "blur"
    assert format_prompt(study, checkpoint, adult_art=False).positive_prompt == (
        "adult woman, safe, back view" + quality
    )
    clothed = study.model_copy(update={"positive_prompt": "adult woman, explicit, green coat"})
    assert (
        format_prompt(clothed, checkpoint, adult_art=True).positive_prompt
        == "adult woman, green coat" + quality
    )
    assert (
        format_prompt(clothed, checkpoint, adult_art=False).positive_prompt
        == "adult woman, safe, green coat" + quality
    )


def test_upscale_combo_options():
    model = "RealESRGAN.pth"
    for value in ([[model]], ["COMBO", {"options": [model]}]):
        nodes = {"UpscaleModelLoader": {"input": {"required": {"model_name": value}}}}
        assert choices(nodes, "UpscaleModelLoader", "model_name") == [model]
