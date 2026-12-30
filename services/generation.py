import asyncio
import json
import time
from collections.abc import Callable
from datetime import datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageChops, ImageFilter, ImageStat

from app.config import atomic_write
from app.schema import Generation
from app.version import VERSION
from clients.comfyui import Comfy, OutOfVRAM
from services.images import png
from services.workflow import Edit, workflow
from storage.library import Library


def check_frame(data):
    with Image.open(BytesIO(data)) as frame:
        frame.load()
        sample = frame.resize((128, 128)).convert("RGB")
        hist = sample.convert("L").histogram()
        pixels = 128 * 128
        if (
            max(ImageStat.Stat(sample).stddev) < 1.5
            and max(
                ImageStat.Stat(
                    frame.resize((64, 64), Image.Resampling.NEAREST).convert("RGB")
                ).stddev
            )
            < 3
        ):
            return "Почти однотонный кадр. Проверьте LoRA, CFG и VAE."
        if sum(hist[:6]) > pixels * 0.945:
            return "Почти весь кадр чёрный. Если это не задумано, проверьте VAE и экспозицию."
        if sum(hist[-6:]) > pixels * 0.945:
            return "Почти весь кадр белый. Возможен пересвет, проверьте CFG и VAE."
        if sum(hist[:12]) > pixels * 0.80:
            return (
                "Больше 80% кадра в глубоких тенях. Если это не ночная сцена, проверьте освещение."
            )
        if sum(hist[-12:]) > pixels * 0.80:
            return "Больше 80% кадра почти белые. Проверьте освещение, если не планировали светлый фон."
        if max(ImageStat.Stat(sample).stddev) < 6:
            return "Очень низкий контраст. Проверьте VAE и силу LoRA, если кадр выглядит выцветшим."
        if min(frame.size) >= 96:
            x, y = frame.width // 2, frame.height // 2
            tile = frame.crop((x - 48, y - 48, x + 48, y + 48)).convert("RGB")
            residual = ImageChops.difference(tile, tile.filter(ImageFilter.MedianFilter(3)))
            if sum(ImageStat.Stat(residual).mean) / 3 > 42:
                return "В центре кадра сильный пиксельный шум. Проверьте тип предсказания, VAE и сэмплер."
    return ""


async def generate(
    client: Comfy,
    settings: Generation,
    output: Path,
    library: Library,
    state: Callable[[str], None],
    progress: Callable[[int, int], None],
    active: Callable[[str], None],
    image_ready: Callable[[Path, int], None],
    cancelled: asyncio.Event,
    edit: Edit | None = None,
) -> None:
    nodes = await client.nodes()
    for index in range(settings.batch_count):
        if cancelled.is_set():
            return
        started = time.monotonic()
        created = datetime.now().astimezone().isoformat()
        seed = settings.effective_seed(index)
        graph = workflow(settings, seed, nodes, edit)
        metadata = settings.model_dump(mode="json") | {
            "seed": seed,
            "version": VERSION,
            "operation": edit.mode if edit else "txt2img",
            "workflow": graph,
        }
        try:
            state("QUEUED")
            identifier = await client.submit(graph)
            active(identifier)
            if cancelled.is_set() and await client.cancel(identifier):
                return
            state("GENERATING_IMAGE")
            try:
                images = await client.wait(identifier, progress)
            except OutOfVRAM:
                if cancelled.is_set():
                    return
                if "VAEDecodeTiled" not in nodes or not any(
                    n["class_type"] == "VAEDecode" for n in graph.values()
                ):
                    raise
                state("VRAM · повтор с декодированием по частям")
                queue = await client.json("GET", "/queue")
                if queue.get("queue_running") or queue.get("queue_pending"):
                    raise
                (
                    await client.http.post(
                        "/free", json={"free_memory": True, "unload_models": True}
                    )
                ).raise_for_status()
                for node in graph.values():
                    if node["class_type"] == "VAEDecode":
                        node["class_type"] = "VAEDecodeTiled"
                        node["inputs"].update(
                            tile_size=384, overlap=64, temporal_size=64, temporal_overlap=8
                        )
                metadata["recovery"] = "tiled_vae"
                if cancelled.is_set():
                    return
                identifier = await client.submit(graph)
                active(identifier)
                if cancelled.is_set() and await client.cancel(identifier):
                    return
                images = await client.wait(identifier, progress)
            if cancelled.is_set():
                return
            state("DOWNLOADING")
            for image in images:
                data = await client.download(image)
                if edit and edit.patch:
                    from services.images import restore_detail

                    data = await asyncio.to_thread(restore_detail, data, edit.patch)
                warning = await asyncio.to_thread(check_frame, data)
                if warning:
                    metadata["warning"] = warning
                else:
                    metadata.pop("warning", None)
                key = uuid4().hex
                path = output / f"{key}.png"
                metadata["seconds"] = round(time.monotonic() - started, 2)
                encoded = json.dumps(metadata, ensure_ascii=False)

                def persist() -> None:
                    atomic_write(path, png(data, metadata))
                    try:
                        library.save(key, created, "COMPLETED", str(path.resolve()), encoded)
                    except Exception:
                        path.unlink(missing_ok=True)
                        raise

                await asyncio.to_thread(persist)
                image_ready(path, seed)
                if warning:
                    state(warning)
        except Exception as error:
            if cancelled.is_set():
                return
            metadata["seconds"] = round(time.monotonic() - started, 2)
            metadata["error"] = type(error).__name__
            await asyncio.to_thread(
                library.save,
                uuid4().hex,
                created,
                "FAILED",
                None,
                json.dumps(metadata, ensure_ascii=False),
            )
            raise
        finally:
            active("")
