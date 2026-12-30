"""Shared admission control for the local Studio engines."""

import asyncio
import ctypes
import os
from contextlib import asynccontextmanager

import httpx


def commit_free():
    if os.name != "nt":
        return None
    status = (ctypes.c_uint64 * 8)()
    status[0] = ctypes.sizeof(status)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return status[4] / 2**30
    return None


async def release_idle(http):
    queue = (await http.get("/queue", timeout=2)).raise_for_status().json()
    if (
        not isinstance(queue, dict)
        or queue.get("queue_running") != []
        or queue.get("queue_pending") != []
    ):
        return False
    (
        await http.post("/free", json={"unload_models": True, "free_memory": True}, timeout=4)
    ).raise_for_status()
    return True


@asynccontextmanager
async def text_slot(window):
    if window.gpu_lock.locked():
        window.statusBar().showMessage("Ожидание завершения предыдущей задачи…")
    async with window.gpu_lock:
        free = commit_free()
        if free is not None and free < 14:
            try:
                async with window.http(window.settings.comfy) as http:
                    if await release_idle(http):
                        window.statusBar().showMessage(
                            "Освобождаю память ComfyUI для текстовой модели…", 3500
                        )
                        for _ in range(12):
                            await asyncio.sleep(0.25)
                            if (commit_free() or 0) >= min(14, free + 4):
                                break
            except (httpx.HTTPError, ValueError):
                pass
        yield


def engine_message(engine, detail):
    value = str(detail).lower()
    if any(
        w in value
        for w in (
            "out of memory",
            "not enough memory",
            "requires more system memory",
            "failed to allocate",
            "cannot allocate",
            "kv cache",
            "bad_alloc",
            "paging file",
            "insufficient memory",
            "cuda malloc",
            "cuda error: out of memory",
            "memory available",
        )
    ):
        return f"{engine}: не хватило памяти. Закройте тяжёлые программы или уменьшите контекст чата до 2048–4096 токенов."
    if "context" in value and any(
        w in value for w in ("exceed", "too long", "too large", "truncat")
    ):
        return f"{engine}: запрос превышает окно контекста. Сократите описание или карточку."
    if any(
        w in value
        for w in (
            "runner process",
            "server process",
            "exit status",
            "loading model",
            "unable to load model",
            "error loading model",
        )
    ):
        return f"{engine}: не удалось загрузить модель. Проверьте свободную память и файл модели."
    return ""


def http_message(exc):
    route = exc.request.url.path
    engine = (
        "Ollama"
        if route.startswith("/api/")
        else "llama.cpp"
        if route.startswith("/v1/")
        else "ComfyUI"
        if route.startswith(
            (
                "/prompt",
                "/history",
                "/queue",
                "/upload",
                "/view",
                "/object_info",
                "/system_stats",
                "/free",
            )
        )
        else "API"
    )
    status = exc.response.status_code
    try:
        detail = exc.response.text
    except httpx.ResponseNotRead:
        detail = ""
    hint = engine_message(engine, detail)
    if hint:
        return f"{hint} (HTTP {status})"
    return f"{engine} · HTTP {status}. Проверьте журнал движка."


def adaptive_context(requested, free):
    """Cap new sessions only, never enlarge a user's setting."""
    if free is None:
        return requested
    cap = (
        2048
        if free < 6
        else 4096
        if free < 11
        else 8192
        if free < 18
        else 16384
        if free < 24
        else requested
    )
    return min(requested, cap)
