import asyncio
import json
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from app.config import atomic_write
from app.schema import Generation
from app.version import VERSION
from clients.comfyui import Comfy
from services.images import png
from services.workflow import Edit, workflow
from storage.library import Library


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
            "workflow": graph,
        }
        try:
            state("QUEUED")
            identifier = await client.submit(graph)
            active(identifier)
            if cancelled.is_set() and await client.cancel(identifier):
                return
            state("GENERATING_IMAGE")
            images = await client.wait(identifier, progress)
            if cancelled.is_set():
                return
            state("DOWNLOADING")
            for image in images:
                data = await client.download(image)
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
