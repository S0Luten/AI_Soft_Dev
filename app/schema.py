import random

from pydantic import BaseModel, ConfigDict, Field


class Prompt(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    positive_prompt: str = Field(min_length=1, max_length=12000)
    negative_prompt: str = Field(max_length=12000)
    style: str = Field(max_length=300)


class Lora(BaseModel):
    name: str = Field(min_length=1)
    enabled: bool = True
    strength_model: float = Field(1, ge=-10, le=10)
    strength_clip: float = Field(1, ge=-10, le=10)
    description: str = ""
    tags: str = ""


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
    denoise: float = Field(1, gt=0, le=1)
    vae: str = ""
    loras: list[Lora] = Field(default_factory=list)

    def effective_seed(self, index: int) -> int:
        return random.getrandbits(64) if self.seed == -1 else (self.seed + index) % 2**64
