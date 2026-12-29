import random
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, StringConstraints, field_validator


class Prompt(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    positive_prompt: str = Field(min_length=1, max_length=12000)
    negative_prompt: str = Field(max_length=12000)
    style: str = Field(max_length=300)
    _raw_prompt: tuple[str, str] | None = PrivateAttr(default=None)


class ImagePrompt(Prompt):
    description: str = Field(min_length=1, max_length=4000)


AuditDetail = Annotated[str, StringConstraints(min_length=1, max_length=240)]


class PromptAudit(BaseModel):
    model_config = Prompt.model_config
    missing: list[AuditDetail] = Field(max_length=8)
    added: list[AuditDetail] = Field(max_length=8)
    conflicts: list[AuditDetail] = Field(max_length=8)


class TaggedPrompt(BaseModel):
    model_config = Prompt.model_config

    visual_tags: list[Annotated[str, StringConstraints(min_length=1, max_length=80)]] = Field(
        min_length=1, max_length=24
    )
    negative_prompt: str = Field(max_length=12000)
    style: str = Field(max_length=300)

    def as_prompt(self) -> Prompt:
        return Prompt(
            positive_prompt=", ".join(self.visual_tags),
            negative_prompt=self.negative_prompt,
            style=self.style,
        )


class TaggedImagePrompt(TaggedPrompt):
    description: str = Field(min_length=1, max_length=4000)

    def as_image_prompt(self) -> ImagePrompt:
        return ImagePrompt(**self.as_prompt().model_dump(), description=self.description)


class Lora(BaseModel):
    name: str = Field(min_length=1)
    enabled: bool = True
    strength_model: float = Field(1, ge=-10, le=10)
    strength_clip: float = Field(1, ge=-10, le=10)
    description: str = ""
    tags: str = ""
    trigger: str = Field("", max_length=240)


class FrameBox(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(ge=0.05, le=1)
    h: float = Field(ge=0.05, le=1)
    strength: float = Field(ge=0.1, le=2)


class RegionPlan(BaseModel):
    boxes: list[FrameBox] | None = None
    columns: int = Field(ge=1, le=3)
    strength: float = Field(ge=0.1, le=2)
    texts: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=800)]
    ] = Field(min_length=2, max_length=6)

    def model_post_init(self, context):
        if self.boxes is not None and (
            len(self.boxes) != len(self.texts)
            or any(b.x + b.w > 1.000001 or b.y + b.h > 1.000001 for b in self.boxes)
        ):
            raise ValueError("Проверьте границы и число областей кадра.")

    def areas(self):
        if self.boxes:
            for b, text in zip(self.boxes, self.texts, strict=True):
                yield b.x, b.y, b.w, b.h, b.strength, text
            return
        rows = (len(self.texts) + self.columns - 1) // self.columns
        for index, text in enumerate(self.texts):
            row, col = divmod(index, self.columns)
            cells = min(self.columns, len(self.texts) - row * self.columns)
            yield col / cells, row / rows, 1 / cells, 1 / rows, self.strength, text


class Generation(BaseModel):
    checkpoint: str = Field(min_length=1)
    description: str = ""
    positive: str = Field(min_length=1)
    negative: str = ""
    width: int = Field(832, ge=64, le=4096, multiple_of=8)
    height: int = Field(1216, ge=64, le=4096, multiple_of=8)
    steps: int = Field(28, ge=1, le=150)
    cfg: float = Field(5.5, ge=0, le=30)
    sampler: str = "dpmpp_2m"
    scheduler: str = "karras"
    seed: int = Field(-1, ge=-1, le=2**64 - 1)
    batch_size: int = Field(1, ge=1, le=8)
    batch_count: int = Field(1, ge=1, le=100)
    hires: float = Field(1, ge=1, le=2)
    control_strength: float = Field(0.8, ge=0.05, le=1.5)
    control_end: float = Field(1.0, ge=0.1, le=1)
    region_grid: str = Field("", max_length=12000)
    region_left: str = Field("", max_length=800)
    region_right: str = Field("", max_length=800)
    denoise: float = Field(1, gt=0, le=1)
    vae: str = ""
    loras: list[Lora] = Field(default_factory=list)

    @field_validator("region_grid")
    @classmethod
    def validate_regions(cls, value):
        if value:
            RegionPlan.model_validate_json(value)
        return value

    @field_validator("vae")
    @classmethod
    def use_checkpoint_vae_for_legacy_pixel_space(cls, value: str) -> str:
        return "" if value.casefold() == "pixel_space" else value

    def effective_seed(self, index: int) -> int:
        return random.getrandbits(64) if self.seed == -1 else (self.seed + index) % 2**64
