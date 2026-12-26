# Local AI Studio

Local AI Studio is a native Windows app for SDXL through a local ComfyUI instance. Use English or Russian descriptions with Ollama or edit prompts directly. The app supports chained LoRAs, sequential batches, PNG metadata, SQLite history, img2img, inpainting and model-based upscaling.

## Run

Install the Windows x64 setup or create a Python 3.12 x64 virtual environment:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py
```

Install [ComfyUI Portable](https://docs.comfy.org/installation/comfyui_portable_windows) separately and add an SDXL checkpoint. Connect through port 8188 on loopback. Optionally install [Ollama](https://ollama.com/download/windows) and pull a local model such as `qwen2.5:7b`. Ollama defaults to CPU and port 11434. Inpainting uses an imported grayscale mask. White pixels mark the region to edit.

Choose resolution from presets or enter dimensions manually. Use **LoRA** to check available models and edit strengths. The extra LoRA folder applies the next time Studio starts ComfyUI. Ollama prompt composition defaults to anime when you leave the style unspecified. Studio starts in SFW. Select the **◇** button next to Style or press **Ctrl+Shift+F9** to toggle non-explicit adult art mode for the current session. A filled purple **◆** indicates that mode is enabled. **Save a copy** supports PNG, JPEG and WebP.

The generation timer estimates the current batch once ComfyUI reports step progress. Regenerate runs one variation with a fresh seed. Refine runs img2img with low denoise at the original resolution and saves a separate output. For an approximate prompt from an image, install a local vision model such as `qwen2.5vl:3b`, choose it in Settings, and open the image-to-prompt action below the preview. [Ollama vision documentation](https://docs.ollama.com/capabilities/vision)

For development, use `scripts/setup.ps1` and `scripts/build.ps1`. Build the installer with Inno Setup 6 and `scripts/build_installer.ps1`. The app uses PySide6/QAsync, HTTPX/WebSockets, Pydantic/YAML and SQLite. The user data directory is resolved via Qt. English UI coverage is partial. Real-engine tests require explicitly selected local models. The local installer is unsigned.

[Russian documentation](README.md) · [Roadmap](ROADMAP.md) · [MIT](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
