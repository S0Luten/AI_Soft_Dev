"""Direct, short-lived GGUF sessions on a private loopback endpoint."""

import asyncio
import json
import secrets
import socket
import subprocess
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

from clients.ollama import Ollama
from clients.runtime import adaptive_context, commit_free, text_slot

PREFIX = "llama.cpp · "


def inventory(root: Path | None):
    if not root:
        return {}
    base = (root / "models" / "gguf").resolve()
    return {
        PREFIX + p.name: p
        for p in sorted(base.glob("*.gguf"))
        if p.is_file()
        and p.resolve().parent == base
        and not p.name.lower().startswith("mmproj")
        and "-of-" not in p.stem.lower()[-9:]
    }


class LlamaCpp(Ollama):
    async def chat(self, model, system, messages, *, cpu, schema=None, options=None, on_text=None):
        opts = options or {}
        body = {
            "model": "studio",
            "messages": [{"role": "system", "content": system}, *messages],
            "max_tokens": opts.get("num_predict", 400),
            "temperature": opts.get("temperature", 0.7),
            "stream": bool(on_text),
            "chat_template_kwargs": {"enable_thinking": False},
        }
        if schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "studio", "schema": schema},
            }
        if not on_text:
            r = await self.http.post("/v1/chat/completions", json=body, timeout=300)
            result = r.raise_for_status().json()["choices"][0]["message"]["content"]
        else:
            result = ""
            finished = False
            async with self.http.stream(
                "POST", "/v1/chat/completions", json=body, timeout=300
            ) as r:
                if r.is_error:
                    await r.aread()
                r.raise_for_status()
                async for line in r.aiter_lines():
                    if line == "data: [DONE]":
                        break
                    if line.startswith("data: "):
                        event = json.loads(line[6:])
                        if event.get("error"):
                            raise ValueError("llama.cpp прервала ответ.")
                        if event.get("choices"):
                            choice = event["choices"][0]
                            if choice.get("finish_reason"):
                                self.truncated = choice["finish_reason"] == "length"
                            finished = finished or choice.get("finish_reason") in ("stop", "length")
                            result += (choice.get("delta") or {}).get("content") or ""
                            on_text(result)
                else:
                    if not finished:
                        raise ValueError("Неполный ответ llama.cpp.")
        if not result.strip():
            raise ValueError("llama.cpp вернула пустой ответ.")
        return result.strip()


@asynccontextmanager
async def session(root, settings, selected, fallback, cpu):
    requested = adaptive_context(settings.roleplay_context, commit_free())
    if not selected.startswith(PREFIX):
        async with httpx.AsyncClient(base_url=settings.ollama, trust_env=False, timeout=15) as http:
            client = Ollama(http)
            model = await client.roleplay_model(fallback, selected)
            yield client, model, await client.context_window(model, requested)
        return
    path = inventory(root).get(selected)
    if not path:
        raise ValueError("GGUF отсутствует в models/gguf.")
    exe = (root / "engines" / "llama.cpp" / "llama-server.exe").resolve()
    if not exe.is_file():
        raise ValueError("Установите llama-server.exe и его DLL в engines/llama.cpp.")
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            raise ValueError("Неверный заголовок GGUF.")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    key = secrets.token_urlsafe(24)
    args = [
        str(exe),
        "-m",
        str(path),
        "--alias",
        "studio",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--api-key",
        key,
        "--no-webui",
        "--parallel",
        "1",
        "-c",
        str(requested),
        "-ngl",
        "0" if cpu else "auto",
    ]
    if cpu:
        args += ["--device", "none"]
    process = subprocess.Popen(
        args,
        cwd=exe.parent,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}",
            trust_env=False,
            headers={"Authorization": "Bearer " + key},
            timeout=2,
        ) as http:
            async with asyncio.timeout(150):
                while True:
                    if process.poll() is not None:
                        raise ValueError(
                            "llama.cpp не загрузила GGUF. Проверьте файл и объём памяти."
                        )
                    try:
                        response = await http.get("/health")
                        if response.is_success and response.json().get("status") == "ok":
                            break
                    except httpx.TransportError:
                        pass
                    await asyncio.sleep(0.35)
            yield LlamaCpp(http), "studio", requested
    finally:
        if process.poll() is None:
            process.kill()
        await asyncio.to_thread(process.wait)


@asynccontextmanager
async def prompt_session(window, selected):
    async with window.roleplay.inference, text_slot(window):
        if selected.startswith(PREFIX):
            async with session(
                window.workspace, window.settings, selected, "", window.settings.cpu
            ) as (client, alias, _):
                yield client, alias
        else:
            async with window.http(window.settings.ollama) as http:
                yield Ollama(http), selected
