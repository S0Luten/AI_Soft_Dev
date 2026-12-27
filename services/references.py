from dataclasses import dataclass

import httpx

from app.version import VERSION

WIKIPEDIA = {"ru": "https://ru.wikipedia.org", "en": "https://en.wikipedia.org"}
MAX_SELECTION = 2
EXTRACT_LENGTH = 420


@dataclass(frozen=True)
class Reference:
    page_id: int
    title: str
    extract: str
    url: str


async def search_references(http: httpx.AsyncClient, query: str, language: str) -> list[Reference]:
    host = WIKIPEDIA.get(language)
    if not host:
        raise ValueError("Выберите русский или английский раздел Википедии.")
    query = query.strip()
    if not 2 <= len(query) <= 180:
        raise ValueError("Введите поисковый запрос от 2 до 180 символов.")
    reply = await http.get(
        f"{host}/w/api.php",
        headers={"User-Agent": f"LocalAIStudio/{VERSION} (https://github.com/S0Luten/AI_Soft_Dev)"},
        params={
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": 0,
            "gsrlimit": 6,
            "prop": "extracts",
            "exintro": 1,
            "explaintext": 1,
            "exchars": EXTRACT_LENGTH,
            "format": "json",
            "formatversion": 2,
        },
    )
    payload = reply.raise_for_status().json()
    if "error" in payload:
        raise ValueError("Википедия не смогла выполнить этот запрос.")
    pages = payload.get("query", {}).get("pages", [])
    results = []
    for page in sorted(pages, key=lambda value: value.get("index", 999)):
        text = " ".join(page.get("extract", "").split())[:EXTRACT_LENGTH].strip()
        identifier = page.get("pageid")
        if not text or not isinstance(identifier, int) or identifier <= 0 or page.get("ns") != 0:
            continue
        results.append(
            Reference(identifier, page["title"][:180], text, f"{host}/?curid={identifier}")
        )
    return results


def reference_data(references: tuple[Reference, ...]) -> list[dict[str, str]]:
    return [{"title": item.title, "excerpt": item.extract} for item in references[:MAX_SELECTION]]
