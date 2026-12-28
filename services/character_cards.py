import base64
import binascii
import json
from pathlib import Path

from PIL import Image

from storage.projects import Character


def read_character_card(path: Path) -> Character:
    try:
        if path.suffix.casefold() == ".png":
            with Image.open(path) as image:
                if image.format != "PNG":
                    raise ValueError
                encoded = image.info.get("ccv3") or image.info.get("chara")
            if not isinstance(encoded, str) or len(encoded) > 2_800_000:
                raise ValueError
            raw = base64.b64decode(encoded, validate=True)
        else:
            with path.open("rb") as stream:
                raw = stream.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError
        document = json.loads(raw)
        if document["spec"] not in {"chara_card_v2", "chara_card_v3"}:
            raise ValueError
        data = document["data"]
        extensions = data.get("extensions") or {}
        return Character(
            name=data["name"].strip()[:80],
            persona="\n".join(
                data[key]
                for key in ("description", "personality", "scenario")
                if isinstance(data.get(key), str)
            )[:1500],
            visual=str(extensions.get("studio_visual", ""))[:500],
            greeting=str(data.get("first_mes") or "")[:2000],
            examples=str(data.get("mes_example") or "")[:3000],
        )
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
        binascii.Error,
        Image.DecompressionBombError,
    ) as error:
        raise ValueError("Нужна карточка SillyTavern V2/V3 в PNG или JSON.") from error
