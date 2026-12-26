# Changelog

## 0.1.5

- Start in SFW on every launch. The discreet diamond beside Style toggles the session's Ollama prompt mode.

## 0.1.4

- Add a visible 18+ toggle next to Style. The button and existing shortcut share the same state.

## 0.1.3

- Show elapsed time and a current-batch ETA based on ComfyUI step events.
- Regenerate with a fresh seed or refine the last result using low-denoise img2img.
- Suggest editable SDXL prompts from a local image using an installed Ollama vision model.

## 0.1.2

- Ollama prompt composition defaults to anime illustration and starts in non-explicit adult art mode. Explicit style requests still take precedence over the anime default.

## 0.1.1

- Discover available LoRAs each time the selection dialog opens. Toggle, search and order LoRAs, and choose a separate folder for managed ComfyUI.
- Synchronize resolution presets with manual dimensions. Apply dimensions to img2img and inpainting. Export PNG, JPEG and WebP copies.
- Add a session-only Ctrl+Shift+F9 shortcut for composing artistic, non-explicit adult prompts with Ollama.

## 0.1.0

- Desktop generation with local ComfyUI and optional prompt composition using Ollama.
- Sequential batches, LoRA chaining, YAML presets and a SQLite gallery.
- Image-to-image, imported masks, model-based upscaling and local PNG operations.
- Windows onedir build and bilingual Inno Setup wizard.
