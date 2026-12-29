# Sad0Loje SoftDev

[Download Windows x64 installer · 1.0.0](https://github.com/S0Luten/AI_Soft_Dev/releases/download/v1.0.0/LocalAIStudio_Setup_v1.0.0_x64.exe)

The standard setup installs the app and creates folders for optional engines and models. For the optional offline bundle, keep Setup.exe and every .bin part together. Run Setup.exe, place full image checkpoints in models/checkpoints and standalone Chat/Instruct GGUF files in models/gguf. Use the first-run panel to refresh models or restart the app. ComfyUI with embedded Python and llama.cpp are bundled in Full only. Weights and GPU drivers are not included. See [build instructions](docs/BUILD-FULL.md).

## Where to put model files

Start in the folder containing `LocalAIStudio.exe`. These are the default paths. Create missing folders if needed. Many file types share the `.safetensors` extension, so check the model type on the download page.

| Folder | Contents | Example files |
|---|---|---|
| `models/gguf/` | Text models for llama.cpp | `hydra-rp-ru.gguf`, `qwen2.5-0.5b-instruct-q4_k_m.gguf` |
| `models/checkpoints/` | Full SD 1.x and SDXL checkpoints including Pony, Illustrious, NoobAI and Jankun | `sd_xl_base_1.0.safetensors`, `Illustrious-XL-v1.0.safetensors`, `NoobAI-XL-Vpred-v1.0.safetensors` |
| `models/diffusion_models/` | Anima diffusion weights | `anima-turbo-v1.0.safetensors` |
| `models/text_encoders/` | Anima text encoder | `qwen_3_06b_base.safetensors` |
| `models/vae/` | Anima decoder or compatible standalone VAE | `qwen_image_vae.safetensors` |
| `models/loras/` | Character, style and pose adapters | `style_sdxl.safetensors` |
| `models/embeddings/` | Prompt embeddings | `ZSA_IL_POS_V2.safetensors` |
| `models/controlnet/` | Pose or edge guidance models | `controlnet_openpose_sdxl.safetensors` |
| `models/upscale_models/` | Upscaling models | `RealESRGAN_x4plus_anime_6B.pth` |
| `models/ollama/` | Storage managed by Ollama when launched by Studio | `blobs/`, `manifests/` |

### Example setup with Hydra, SDXL and Anima

```text
Sad0Loje SoftDev/
├── LocalAIStudio.exe
├── engines/
└── models/
    ├── gguf/hydra-rp-ru.gguf
    ├── checkpoints/sd_xl_base_1.0.safetensors
    ├── diffusion_models/anima-turbo-v1.0.safetensors
    ├── text_encoders/qwen_3_06b_base.safetensors
    └── vae/qwen_image_vae.safetensors
```

- **Hydra** requires llama.cpp and one GGUF file. Keep raw GGUF files out of Ollama storage.
- **SDXL** requires ComfyUI and a full checkpoint. Optional adapters must match the base model.
- **Anima** uses the last three files in the tree. Keep the encoder and VAE filenames unchanged. If the installer downloaded them, add only the main weights. Anima weights already in `checkpoints` do not need a second copy.

Restart Studio and refresh the engine list. Select the text model in chat and the image model in Generation.

## Hydra for Russian roleplay

[Download Hydra RP RU 12B · Q4_K_M · 7.48 GB](https://huggingface.co/limloop/MN-12B-Hydra-RP-RU-GGUF/resolve/7a11c680fccfda789be8201e41e5d2ed6c3c95e8/MN-12B-Hydra-RP-RU.Q4_K_M.gguf) · [Model page](https://huggingface.co/limloop/MN-12B-Hydra-RP-RU-GGUF)

With llama.cpp installed, save the file under `models/gguf` in the application folder. Restart Studio and select Hydra in the roleplay chat model list. Ollama is optional.

To download with resume support and SHA-256 verification, run this PowerShell block from the folder containing `LocalAIStudio.exe`.

```powershell
$dir = New-Item -ItemType Directory -Force -Path './models/gguf'
$file = Join-Path $dir.FullName 'hydra-rp-ru.gguf'
if (Test-Path -LiteralPath $file) { throw "Already installed: $file" }
curl.exe -fL -C - -o "$file.part" 'https://huggingface.co/limloop/MN-12B-Hydra-RP-RU-GGUF/resolve/7a11c680fccfda789be8201e41e5d2ed6c3c95e8/MN-12B-Hydra-RP-RU.Q4_K_M.gguf'
if ($LASTEXITCODE) { throw 'Download interrupted. Run again to resume.' }
if ((Get-FileHash -LiteralPath "$file.part" -Algorithm SHA256).Hash -ne '5170aee1ad06c0b4005b0cc796eca5e2f405d68a8a80631b8cac9cdb70056a3d') { throw 'SHA-256 mismatch' }
Move-Item -LiteralPath "$file.part" -Destination $file
```

## Overview

Sad0Loje SoftDev is a native Windows app for SDXL through a local ComfyUI instance. Use English or Russian descriptions with Ollama or edit prompts directly. The app supports chained LoRAs, sequential batches, PNG metadata, SQLite history, img2img, inpainting and model-based upscaling.

## Run

Install the Windows x64 setup or create a Python 3.12 x64 virtual environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py
```

Use **Dark theme** or **Light theme** in the top bar. Light is the default. Keep engine binaries under `engines`, checkpoints and Ollama weights under `models`, and application settings and output under `studio-data`. Studio starts its local engines on loopback. Inpainting uses an imported grayscale mask. White pixels mark the region to edit. [Model setup and folders](MODELS.md)

The generator's **Базовый** tab contains the checkpoint, resolution preset, scene description, and editable prompt. The **Расширенный** tab contains LoRA, custom dimensions, the text model, and rendering parameters. Use the folder button next to LoRA to open `models/loras`. Studio starts in SFW. Select **◇** beside the generator tabs or press **Ctrl+Shift+F9** to enable 18+ mode for the current session. Pony and Animagine support the optional explicit rating in the advanced tab for clearly adult fictional scenes. **Save a copy** in the preview menu supports PNG, JPEG and WebP.

The adult art mode reveals **Обсудить** for factual conversation about adult sexuality, consent, relationships and sexual themes in art. Image-to-prompt displays a separate visual description. Only the editable positive and negative prompts are sent back to the generation form.

Enable **Автоподбор по сцене** in the Basic LoRA picker to select up to two matching local LoRAs for the current checkpoint family. Studio checks the scene description and positive prompt. You can uncheck a suggested LoRA for the session and set its strengths in Advanced. [LoRA aliases and triggers](MODELS.md#автоподбор-lora)

The discussion dialog supports context-aware English translations of Russian slang and loanwords. Its **Словарь** button shows verified meanings of known terms from the question.

The generation timer estimates the current batch once ComfyUI reports step progress. Regenerate runs one variation with a fresh seed. Refine runs img2img with low denoise at the original resolution and saves a separate output. For an approximate prompt from an image, install a local vision model such as `qwen2.5vl:3b`, choose it in Settings, and open the image-to-prompt action below the preview. [Ollama vision documentation](https://docs.ollama.com/capabilities/vision)

Create additional independent conversations in **Roleplay**. Each chat saves its own notes and latest 1000 messages locally. A request sends the notes and recent messages that fit the selected model's context window. Prompts transferred from chat or image analysis fill the Basic generator, ready to edit or generate. [Prompt profiles](MODELS.md#форматы-промптов)

Open **Интернет-справка** (Web reference) to enable Wikipedia search for the current session. Enter a separate query and select up to two excerpts from Russian or English Wikipedia. Studio sends your search query to Wikipedia. Local Ollama can use the selected excerpts in its next prompt or roleplay response. Your scene, images and chat history stay local. Turning the mode off clears the results and selections.

SFW and 18+ have separate drafts, chats, galleries, cards and queues. Studio opens in SFW. The 18+ workspace retains the shared gallery and chats created by earlier Studio versions. **Проект** (Project) manages character cards, storyboards and selective ZIP export. Chats, images and model weights can be chosen independently. The prompt inspector previews the final request and validates the current recipe against ComfyUI. Restored tasks start after you resume the queue.

For development, use `scripts/setup.ps1` and `scripts/build.ps1`. Build the installer with Inno Setup 6 and `scripts/build_installer.ps1`. The app uses PySide6/QAsync, HTTPX/WebSockets, Pydantic/YAML and SQLite. For a different workspace, use `LocalAIStudio.exe --workspace "D:\LocalAIStudio"`. Copy the app and its three subdirectories to relocate a portable setup. English UI coverage is partial. The local installer is unsigned.

[Russian documentation](README.md) · [Model setup and folders](MODELS.md) · [Roadmap](ROADMAP.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
