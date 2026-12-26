from base64 import b64decode
from io import BytesIO

import yaml
from PIL import Image

from app.config import Settings
from services.images import export_image, import_image, vision_image
from services.processes import stage_lora_config


def test_lora_directory_is_written_as_comfy_model_config(tmp_path):
    directory = tmp_path / "модели LoRA"
    directory.mkdir()
    settings = Settings(
        output=tmp_path,
        database=tmp_path / "db",
        logs=tmp_path,
        cache=tmp_path / "cache",
        comfy_lora_dir=directory,
    )
    data = yaml.safe_load(stage_lora_config(settings).read_text(encoding="utf-8"))
    assert data == {"local_ai_studio_loras": {"base_path": str(directory), "loras": "."}}


def test_import_mask_and_export_formats(tmp_path):
    source, mask = tmp_path / "source.png", tmp_path / "mask.png"
    Image.new("RGB", (192, 128), "red").save(source)
    Image.new("L", (192, 128), 255).save(mask)
    data = import_image(source, mask, (128, 128))
    with Image.open(BytesIO(data)) as image:
        assert image.size == (128, 128)
        assert image.getchannel("A").getextrema() == (0, 0)
    for extension, image_format in (("png", "PNG"), ("jpg", "JPEG"), ("webp", "WEBP")):
        output = tmp_path / f"export.{extension}"
        export_image(source, output)
        with Image.open(output) as image:
            assert image.format == image_format
            assert image.size == (192, 128)


def test_vision_image_is_bounded_and_preserves_aspect_ratio(tmp_path):
    source = tmp_path / "sample.png"
    Image.new("RGBA", (2304, 1152), (0, 0, 0, 0)).save(source)
    with Image.open(BytesIO(b64decode(vision_image(source)))) as image:
        assert image.format == "JPEG"
        assert image.size == (1536, 768)
        assert image.getpixel((0, 0)) == (255, 255, 255)
