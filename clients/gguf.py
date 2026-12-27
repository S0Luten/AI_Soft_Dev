import hashlib
import re
from pathlib import Path

import httpx

from services.integration import CHUNK, check_stop


def register_gguf(http: httpx.Client, path: Path, stop, report):
    name = re.sub(r"[^a-z0-9._-]+", "-", path.stem.lower()).strip(".-_")[:80]
    if not name or re.search(r"-\d{5}-of-\d{5}$", path.stem):
        raise ValueError("Выберите одиночный GGUF с латинским именем файла.")
    tag = name + ":latest"
    models = http.get("/api/tags").raise_for_status().json()["models"]
    if any(item["name"].casefold() in {name, tag} for item in models):
        raise ValueError(f"{tag} уже установлена. Для другой версии переименуйте файл.")
    size = path.stat().st_size
    with path.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            raise ValueError("Файл не содержит заголовок GGUF.")
        stream.seek(0)
        digest = hashlib.sha256()
        while chunk := stream.read(CHUNK):
            check_stop(stop)
            digest.update(chunk)
            report("Проверка · " + path.name, stream.tell(), size * 2, 0)
        key = "sha256:" + digest.hexdigest()
        stream.seek(0)

        def upload():
            while chunk := stream.read(CHUNK):
                check_stop(stop)
                yield chunk
                report("Загрузка · " + path.name, size + stream.tell(), size * 2, 0)

        check_stop(stop)
        http.post(
            "/api/blobs/" + key, content=upload(), headers={"Content-Length": str(size)}
        ).raise_for_status()
    check_stop(stop)
    report("Регистрация · " + tag, size * 2, size * 2, 0)
    response = http.post(
        "/api/create", json={"model": name, "files": {name + ".gguf": key}, "stream": False}
    )
    if response.raise_for_status().json().get("status") != "success":
        raise ValueError("Ollama не подтвердила создание модели.")
    return tag
