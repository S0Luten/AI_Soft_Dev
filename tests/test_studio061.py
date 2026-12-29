import asyncio
import json

import httpx
import pytest
from PIL import Image, PngImagePlugin
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QStackedWidget

from app.config import workspace_defaults
from clients.ollama import Ollama
from services.images import export_image
from services.lora_matching import match_loras, read_rule
from ui.main_window import Window
from ui.mask import Canvas
from ui.react_window import StudioBridge


def test_catalog(tmp_path):
    model = tmp_path / "cobalt.safetensors"
    header = json.dumps(
        {
            "__metadata__": {
                "ss_base_model_version": "sdxl_base_v1-0",
                "ss_trigger_words": "blue_ice",
            }
        }
    ).encode()
    model.write_bytes(len(header).to_bytes(8, "little") + header)
    rule = read_rule(model.name, (tmp_path,))
    assert rule.family == "sdxl" and rule.trigger == "blue_ice"
    model.with_suffix(".civitai.info").write_text(
        json.dumps({"baseModel": "Pony", "trainedWords": ["ice_pony", "стекло"]})
    )
    rule = read_rule(model.name, (tmp_path,))
    pony = "ponyDiffusionV6XL.safetensors"
    assert rule.compatible(pony) and not rule.compatible("sdxl.safetensors")
    assert not match_loras([rule], pony, "", "без стекло", [], set())
    assert match_loras([rule], pony, "", "стекло", [], set())[0].trigger == "ice_pony"
    model.with_suffix(".studio.json").write_text(json.dumps({"checkpoints": [pony]}))
    rule = read_rule(model.name, (tmp_path,))
    assert rule.compatible(pony) and not rule.compatible("pony.safetensors")


def test_mask_and_private_export(tmp_path, qtbot):
    source = tmp_path / "in.png"
    target = tmp_path / "out.png"
    info = PngImagePlugin.PngInfo()
    info.add_text("prompt", "private")
    Image.new("RGB", (213, 141), "red").save(source, pnginfo=info)
    canvas = Canvas(source, (107, 100))
    qtbot.addWidget(canvas)
    qtbot.mouseClick(canvas, Qt.MouseButton.LeftButton, pos=QPoint(45, 34))
    result = canvas.output()
    assert (
        result.size == (213, 141)
        and result.getpixel((90, 68)) == 255
        and result.getpixel((0, 0)) == 0
    )
    canvas.revert()
    assert canvas.output().getbbox() is None
    export_image(source, target, clean=True)
    with Image.open(target) as img:
        assert not img.info and img.getpixel((0, 0)) == (255, 0, 0, 255)


def test_edit_preserves_chat(qtbot, tmp_path):
    window = Window(workspace_defaults(tmp_path), tmp_path / "settings.yaml")
    qtbot.addWidget(window)
    window.react_ready = asyncio.Event()
    bridge = StudioBridge(window, QStackedWidget(window))
    store = window.roleplay.store
    store.append_turn(1, "before", "answer")
    bridge.chat(1, "memory", "persistent")
    slots = store.slots()
    bridge.chat(1, "edit_turn", [0, "after"])
    assert store.history(1) == [
        {"role": "user", "content": "after"},
        {"role": "assistant", "content": "answer"},
    ]
    assert store.slots() == slots
    chat = window.roleplay.chats[0]
    assert window.layout_settings.value(chat.character_key + "_memory") == "persistent"


@pytest.mark.asyncio
async def test_stream():
    updates = []

    def handler(request):
        assert json.loads(request.content)["stream"]
        return httpx.Response(
            200, text='{"message":{"content":"A"}}\n{"message":{"content":"B"},"done":true}\n'
        )

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(handler)
    ) as client:
        assert await Ollama(client).chat("test", "", [], cpu=True, on_text=updates.append) == "AB"
    assert updates == ["A", "AB"]


def test_regional_hires_controlnet(nodes):
    from app.schema import Generation
    from services.workflow import Edit, workflow

    for name in (
        "ConditioningCombine",
        "ConditioningSetAreaPercentage",
        "LatentUpscaleBy",
        "ControlNetApplyAdvanced",
    ):
        nodes[name] = {}
    nodes["ControlNetLoader"] = {"input": {"required": {"control_net_name": [["pose"]]}}}
    settings = Generation(
        checkpoint="sdxl.safetensors",
        positive="sky",
        region_left="sun",
        region_right="moon",
        hires=1.5,
    )
    graph = workflow(settings, 42, nodes, Edit("controlnet", "input.png", "pose"))
    samplers = [node["inputs"] for node in graph.values() if node["class_type"] == "KSampler"]
    assert len(samplers) == 2 and samplers[1]["denoise"] == 0.35
    assert graph[samplers[1]["latent_image"][0]]["class_type"] == "LatentUpscaleBy"
    assert graph[samplers[0]["negative"][0]]["class_type"] == "ControlNetApplyAdvanced"
    assert [
        n["inputs"]["x"]
        for n in graph.values()
        if n["class_type"] == "ConditioningSetAreaPercentage"
    ] == [0, 0.5]


def test_training_identification_and_override(tmp_path):
    from app.schema import Lora
    from services.lora_matching import TRAINING_BASES, filename_family, tensor_family

    assert filename_family("test_ILXL_v1") == "illustrious"
    assert filename_family("test_PDXL_v1") == "pony"
    assert filename_family("test_Anima") == "anima"
    assert filename_family("test_Animagine") == "animagine"
    assert (
        tensor_family({"lora_unet_a_attn2_to_k.lora_down.weight": {"shape": [16, 768]}}) == "sd15"
    )
    assert tensor_family({"first_stage_model.decoder.conv_in.weight": {}}) == "checkpoint"
    model = tmp_path / "test.safetensors"
    meta = {
        "ss_new_sd_model_hash": next(k for k, v in TRAINING_BASES.items() if v == "pony"),
        "ss_tag_frequency": json.dumps({"x": {"lake": 20}}),
    }
    header = json.dumps({"__metadata__": meta}).encode()
    model.write_bytes(len(header).to_bytes(8, "little") + header)
    rule = read_rule(model.name, (tmp_path,))
    assert rule.family == "pony" and rule.suggestions == ("lake",)
    assert not match_loras([rule], "pony.safetensors", "lake", "", [], set())
    custom = Lora(name=model.name, tags="lake", trigger="lake_style", enabled=False)
    assert (
        match_loras([rule], "pony.safetensors", "lake", "", [custom], set())[0].trigger
        == "lake_style"
    )


def test_lora_editor_keeps_trigger(qtbot):
    from app.schema import Lora
    from ui.lora import LoraEditor

    config = Lora(name="test", trigger="my_trigger")
    editor = LoraEditor(["test"], [config])
    qtbot.addWidget(editor)
    assert editor.values() == [config]


@pytest.mark.asyncio
async def test_frame_check():
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "test:latest"}]})
        if request.url.path == "/api/show":
            return httpx.Response(200, json={"capabilities": ["vision"]})
        message = json.loads(request.content)["messages"][-1]
        assert message["images"] == ["image"] and message["content"] == "scene"
        return httpx.Response(200, json={"message": {"content": "ok"}})

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(handler)
    ) as client:
        assert await Ollama(client).check_frame("test:latest", "image", "scene", cpu=True) == "ok"


def test_grid_one_pass(nodes):
    import json

    from app.schema import Generation
    from services.workflow import workflow

    nodes["ConditioningSetAreaPercentage"] = {}
    nodes["ConditioningCombine"] = {}
    for n in range(2, 7):
        grid = json.dumps(dict(columns=3, strength=0.8, texts=[str(i) for i in range(n)]))
        g = workflow(
            Generation(checkpoint="sdxl.safetensors", positive="sky", region_grid=grid), 42, nodes
        )
        areas = [
            v["inputs"] for v in g.values() if v["class_type"] == "ConditioningSetAreaPercentage"
        ]
        assert len(areas) == n
        assert abs(sum(a["width"] * a["height"] for a in areas) - 1) < 1e-6
        assert sum(v["class_type"] == "KSampler" for v in g.values()) == 1


def test_detail_patch_keeps_background(tmp_path):
    from io import BytesIO

    from PIL import Image, ImageDraw

    from services.images import detail_patch, restore_detail

    src = tmp_path / "img.png"
    mask = tmp_path / "mask.png"
    Image.new("RGB", (960, 720), "red").save(src)
    m = Image.new("L", (960, 720))
    ImageDraw.Draw(m).rectangle((0, 0, 50, 50), fill=255)
    m.save(mask)
    data, patch = detail_patch(src, mask)
    assert Image.open(BytesIO(data)).size == (512, 512)
    buf = BytesIO()
    Image.new("RGB", (512, 512), "blue").save(buf, "PNG")
    out = Image.open(BytesIO(restore_detail(buf.getvalue(), patch)))
    assert out.size == (960, 720)
    assert out.getpixel((1, 1))[:3] == (0, 0, 255)
    assert out.getpixel((51, 51))[:3] == (255, 0, 0)
