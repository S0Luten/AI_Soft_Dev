import asyncio
import json
import time
from collections.abc import Callable
from uuid import uuid4

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException


class GenerationError(RuntimeError):
    pass


class OutOfVRAM(GenerationError):
    pass


class Comfy:
    preview = None

    def __init__(self, http: httpx.AsyncClient):
        self.http = http
        self.client_id = str(uuid4())

    async def json(self, method: str, route: str, **kwargs):
        reply = await self.http.request(method, route, **kwargs)
        return reply.raise_for_status().json()

    async def stats(self) -> dict:
        return await self.json("GET", "/system_stats")

    async def nodes(self) -> dict:
        return await self.json("GET", "/object_info")

    async def submit(self, graph: dict) -> str:
        from clients.runtime import commit_free

        reserve = commit_free()
        if reserve is not None and reserve < 0.75:
            raise RuntimeError(
                f"Осталось {reserve:.2f} ГБ резерва памяти Windows. Закройте тяжёлые программы или выгрузите текстовую модель и повторите генерацию."
            )
        result = await self.json(
            "POST", "/prompt", json={"prompt": graph, "client_id": self.client_id}
        )
        return result["prompt_id"]

    async def cancel(self, prompt_id: str, *, allow_interrupt: bool = False) -> bool:
        queue = await self.json("GET", "/queue")
        if any(item[1] == prompt_id for item in queue["queue_pending"]):
            reply = await self.http.post("/queue", json={"delete": [prompt_id]})
            reply.raise_for_status()
            queue = await self.json("GET", "/queue")
            if all(item[1] != prompt_id for item in queue["queue_running"]):
                return True
        if any(item[1] == prompt_id for item in queue["queue_running"]):
            if allow_interrupt and len(queue["queue_running"]) == 1:
                reply = await self.http.post("/interrupt", json={"prompt_id": prompt_id})
                reply.raise_for_status()
            # Wait for the server to finish before starting the next local job.
            return False
        return True

    async def wait(self, prompt_id: str, progress: Callable[[int, int], None]) -> list[dict]:
        url = str(self.http.base_url).rstrip("/").replace("http", "ws", 1)
        url += f"/ws?clientId={self.client_id}"
        async with asyncio.timeout(3600):
            while True:
                try:
                    result = await self.history(prompt_id)
                    if result is not None:
                        return result
                    async with connect(url, proxy=None, open_timeout=2, close_timeout=1) as socket:
                        check_at = time.monotonic() + 1
                        last_preview = 0
                        own = False
                        while True:
                            if time.monotonic() >= check_at:
                                result = await self.history(prompt_id)
                                if result is not None:
                                    return result
                                check_at = time.monotonic() + 1
                            try:
                                raw = await asyncio.wait_for(socket.recv(), 1)
                            except TimeoutError:
                                continue
                            if (
                                isinstance(raw, bytes)
                                and own
                                and self.preview
                                and time.monotonic() - last_preview > 1.5
                                and len(raw) < 400000
                                and raw[:4] == bytes([0, 0, 0, 1])
                                and raw[8:10] == bytes([255, 216])
                            ):
                                self.preview(raw[8:])
                                last_preview = time.monotonic()
                            if isinstance(raw, str):
                                event = json.loads(raw)
                                data = event.get("data", {})
                                if "prompt_id" in data:
                                    own = data["prompt_id"] == prompt_id
                                if event["type"] in (
                                    "execution_success",
                                    "execution_error",
                                    "execution_interrupted",
                                ):
                                    check_at = 0
                                if (
                                    data.get("prompt_id") == prompt_id
                                    and event["type"] == "progress"
                                ):
                                    progress(data["value"], data["max"])
                except (OSError, httpx.TransportError, WebSocketException, TimeoutError):
                    await asyncio.sleep(1)

    async def history(self, prompt_id: str) -> list[dict] | None:
        history = await self.json("GET", f"/history/{prompt_id}")
        if prompt_id not in history:
            return None
        entry = history[prompt_id]
        status = entry.get("status", {})
        if status.get("status_str") == "error":
            for event, details in status.get("messages", []):
                if event == "execution_error":
                    cause = str(
                        details.get("exception_message", "")
                        if isinstance(details, dict)
                        else details
                    ).lower()
                    if any(
                        term in cause
                        for term in (
                            "defaultcpuallocator",
                            "not enough memory",
                            "alloc_cpu",
                            "paging file",
                        )
                    ):
                        raise GenerationError(
                            "ComfyUI: недостаточно системной памяти. Завершите лишние программы и выгрузите модели."
                        )
                    if "hostbuffer.read_file_slice" in cause:
                        raise GenerationError(
                            "ComfyUI: ошибка чтения весов. Проверьте доступность диска, файл модели и свободную память."
                        )
                if event == "execution_error" and any(
                    x in str(details).lower()
                    for x in ("out of memory", "outofmemoryerror", "allocation on device")
                ):
                    raise OutOfVRAM("CUDA: уменьшите разрешение или batch size.")
            raise GenerationError("ComfyUI: ошибка выполнения. Проверьте журнал движка.")
        images = [
            image for output in entry["outputs"].values() for image in output.get("images", [])
        ]
        if not images:
            raise GenerationError("ComfyUI: задача завершилась без изображений.")
        return images

    async def download(self, image: dict) -> bytes:
        params = {key: image[key] for key in ("filename", "subfolder", "type") if key in image}
        reply = await self.http.get("/view", params=params)
        return reply.raise_for_status().content

    async def upload(self, data: bytes) -> str:
        result = await self.json(
            "POST", "/upload/image", files={"image": (f"{uuid4().hex}.png", data, "image/png")}
        )
        return "/".join(filter(None, (result.get("subfolder"), result["name"])))
