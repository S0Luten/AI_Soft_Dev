import json
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.config import atomic_write
from app.schema import Generation

Job = tuple[str, Generation, tuple | None]


class Character(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    persona: str = Field(default="", max_length=1500)
    visual: str = Field(default="", max_length=500)
    lora: str = Field(default="", max_length=240)
    greeting: str = Field(default="", max_length=2000)
    examples: str = Field(default="", max_length=3000)


class Project(BaseModel):
    characters: list[Character] = Field(default_factory=list, max_length=100)
    series: list[Annotated[str, StringConstraints(min_length=1, max_length=700)]] = Field(
        default_factory=list, max_length=12
    )
    form: dict = Field(default_factory=dict)


def read_json(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def write_json(path: Path, value) -> None:
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8"))


def pack_job(job: Job) -> list:
    identifier, settings, edit = job
    if edit:
        mode, source, mask, model = edit
        edit = [mode, str(source), str(mask) if mask else None, model]
    return [identifier, settings.model_dump(mode="json"), edit]


def unpack_job(data: list) -> Job:
    identifier, settings, edit = data
    if edit:
        mode, source, mask, model = edit
        if mode not in {"img2img", "inpaint", "upscale", "controlnet", "ipadapter", "detail"}:
            raise ValueError("Неизвестный тип задания в очереди.")
        edit = mode, Path(source), Path(mask) if mask else None, model
    return identifier, Generation.model_validate(settings), edit


def load_queue(path: Path) -> tuple[list[Job], Job | None]:
    data = read_json(path, {})
    pending = [unpack_job(row) for row in data.get("pending", [])]
    if data.get("active"):
        pending.insert(0, unpack_job(data["active"]))
    failed = unpack_job(data["failed"]) if data.get("failed") else None
    return pending, failed


def save_queue(path: Path, pending: list[Job], active: Job | None, failed: Job | None) -> None:
    write_json(
        path,
        {
            "pending": [pack_job(job) for job in pending],
            "active": pack_job(active) if active else None,
            "failed": pack_job(failed) if failed else None,
        },
    )
