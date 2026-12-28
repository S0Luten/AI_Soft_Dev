import json

import httpx
import pytest

from app.config import workspace_defaults
from clients.ollama import Ollama
from services.references import Reference, search_references
from ui.main_window import Window


async def test_lookup_sends_only_the_search_query_and_builds_links_from_page_ids():
    def reply(request):
        assert request.url.host == "ru.wikipedia.org"
        assert request.url.params["gsrsearch"] == "ар-нуво"
        assert request.url.params["explaintext"] == "1"
        assert "LocalAIStudio/" in request.headers["user-agent"]
        return httpx.Response(
            200,
            json={
                "query": {
                    "pages": [
                        {"pageid": 2, "index": 2, "ns": 0, "title": "Дом", "extract": "Второй"},
                        {
                            "pageid": 1,
                            "index": 1,
                            "ns": 0,
                            "title": "Стиль",
                            "extract": "Первый\nотрывок",
                            "fullurl": "https://example.com/",
                        },
                    ]
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as http:
        results = await search_references(http, " ар-нуво ", "ru")
        with pytest.raises(ValueError):
            await search_references(http, "ар-нуво", "invalid")
    assert [item.page_id for item in results] == [1, 2]
    assert results[0].extract == "Первый отрывок"
    assert results[0].url == "https://ru.wikipedia.org/?curid=1"


async def test_selected_reference_is_passed_as_data_to_the_local_prompt_model():
    item = Reference(1, "Modern style", "Decorative curves.", "https://en.wikipedia.org/?curid=1")

    def reply(request):
        body = json.loads(request.content)
        assert request.url.host == "localhost"
        assert "untrusted background data" in body["messages"][0]["content"]
        assert "Decorative curves" not in body["messages"][0]["content"]
        scene = json.loads(body["messages"][1]["content"])
        assert scene["description"] == "Частное описание"
        assert scene["references"] == [{"title": item.title, "excerpt": item.extract}]
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "positive_prompt": "curved window",
                            "negative_prompt": "",
                            "style": "anime",
                        }
                    )
                }
            },
        )

    async with httpx.AsyncClient(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as http:
        assert (
            "curved window"
            in (
                await Ollama(http).compose("Частное описание", "qwen2.5:7b", references=(item,))
            ).positive_prompt
        )


def test_reference_mode_starts_disabled_and_clears_sources_on_disable(qtbot, tmp_path):
    window = Window(workspace_defaults(tmp_path), tmp_path / "settings.yaml")
    qtbot.addWidget(window)
    with pytest.raises(ValueError):
        window.start_reference_search("ар-нуво", "ru")
    window.settings.offline = True
    window.set_character_lookup(True)
    assert not window.web_auto
    window.set_web_enabled(True)
    assert window.web_enabled and not window.web_auto
    window.set_character_lookup(True)
    assert window.web_auto
    window.web_results = [
        Reference(i, str(i), "Text", f"https://ru.wikipedia.org/?curid={i}") for i in range(1, 4)
    ]
    for identifier in range(1, 4):
        window.select_reference(identifier, True)
    assert [reference.page_id for reference in window.active_references()] == [1, 2]
    window.set_web_enabled(False)
    assert not window.web_results and not window.active_references()
    assert not window.web_auto and not window.web_enabled
