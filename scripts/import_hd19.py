import argparse
import hashlib
from pathlib import Path

import torch
from safetensors.torch import save_file

CHECKSUM = "d2068674074f18de7434baae9c30280974c018df3b83219616374d7001636f07"
PREFIXES = ("model.diffusion_model.", "first_stage_model.", "cond_stage_model.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Delcos HD-19 as safetensors.")
    parser.add_argument("checkpoint", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    target = root / "models/checkpoints/Hentai-Diffusion-HD-19.safetensors"
    if target.exists():
        parser.exit(message=f"Already installed: {target}\n")
    with args.checkpoint.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != CHECKSUM:
        parser.error("The checkpoint does not match the SHA-256 published by Delcos.")
    if unsupported := torch.serialization.get_unsafe_globals_in_checkpoint(args.checkpoint):
        parser.error(f"The checkpoint contains unsupported serialized objects: {unsupported}")
    raw = torch.load(args.checkpoint, map_location="cpu", weights_only=True, mmap=True)
    state = raw.get("state_dict", raw)
    tensors = {
        name: tensor.contiguous()
        for name, tensor in state.items()
        if isinstance(tensor, torch.Tensor) and name.startswith(PREFIXES)
    }
    if not all(any(name.startswith(prefix) for name in tensors) for prefix in PREFIXES):
        parser.error("Could not find all three model components: diffusion, VAE and CLIP.")
    target.parent.mkdir(parents=True, exist_ok=True)
    staged = target.with_suffix(".incomplete")
    save_file(
        tensors,
        str(staged),
        {"format": "pt", "source_sha256": digest, "modelspec.architecture": "stable-diffusion-v1"},
    )
    staged.rename(target)
    print(target)


if __name__ == "__main__":
    main()
