"""User-initiated downloads only through the workspace-owned Ollama."""

import json

CATALOG = {
    "qwen3:4b": ("Qwen3 4B", "Лёгкая модель для диалогов", 4096),
    "qwen3:8b": ("Qwen3 8B", "Диалоги на русском", 8192),
    "qwen3:14b": ("Qwen3 14B", "Для более мощных ПК", 12288),
    "qwen2.5:7b": ("Qwen 2.5 7B", "Составление промптов", 8192),
    "qwen2.5vl:3b": ("Qwen 2.5 VL 3B", "Описание изображений", 4096),
    "nous-hermes2:10.7b-solar-q4_K_M": ("Hermes 2 Solar", "Ролевой чат", 8192),
}


async def pull(http, name, report):
    if name not in CATALOG:
        raise ValueError("Нет такой модели в каталоге.")
    async with http.stream(
        "POST", "/api/pull", json={"model": name, "stream": True}, timeout=300
    ) as r:
        r.raise_for_status()
        async for line in r.aiter_lines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("error"):
                raise ValueError(str(row["error"])[:220])
            if row.get("status") == "success":
                return
            report(row.get("status", ""), row.get("completed", 0), row.get("total", 0))
    raise ValueError("Загрузка прервана.")
