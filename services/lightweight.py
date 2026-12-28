import json
import re
from collections import Counter
from functools import lru_cache

from services.lora_matching import checkpoint_family


@lru_cache(maxsize=256)
def widths(path, mtime):
    try:
        with path.open("rb") as f:
            n = int.from_bytes(f.read(8), "little")
            if not 0 < n <= 1048576:
                return set()
            header = json.loads(f.read(n))
            return {
                v["shape"][-1]
                for k, v in header.items()
                if k != "__metadata__" and isinstance(v, dict) and v.get("shape")
            }
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        return set()


def compatibility(path, model):
    try:
        dims = widths(path, path.stat().st_mtime_ns)
    except OSError:
        return "нет файла"
    fam = checkpoint_family(model)
    if fam in {"sdxl", "noobai", "pony", "illustrious", "animagine"}:
        if {768, 1280} <= dims:
            return "SDXL · оба энкодера"
        if dims & {768, 1280}:
            return "только один энкодер"
        if dims:
            return "несовместим"
    if fam == "sd15" and dims:
        return "SD 1.5 · размер совпадает" if 768 in dims else "несовместим"
    return "не проверен"


def recall(rows, query):
    def vector(text):
        words = re.findall(r"[а-яёa-z0-9]{4,}", text.lower()[:1200])
        return Counter(w[i : i + 3] for w in words for i in range(len(w) - 2))

    q = vector(query)
    if not q:
        return ""
    hits = []
    for row in rows:
        text = row["content"][:500]
        v = vector(text)
        score = sum(q[k] * n for k, n in v.items()) / max(
            1, (sum(n * n for n in q.values()) * sum(n * n for n in v.values())) ** 0.5
        )
        if score >= 0.26:
            hits.append((score, text[:180]))
    return " / ".join(dict.fromkeys(t for _, t in sorted(hits, reverse=True)[:2]))
