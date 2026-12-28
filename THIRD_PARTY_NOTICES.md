# Third-party notices

Sad0Loje SoftDev source uses MIT. Third-party components retain their own licenses.

- Qt and PySide6 Essentials / Shiboken 6.8.3 provide separate replaceable Qt DLLs under _internal/PySide6. The project selects LGPLv3 where available. Users may modify or replace these libraries and reverse-engineer the combined work to debug those modifications. [PySide6 sources](https://download.qt.io/official_releases/QtForPython/pyside6/) · [Qt 6.8.3 sources](https://download.qt.io/archive/qt/6.8/6.8.3/submodules/) · [Qt notices](https://doc.qt.io/qtforpython-6/licenses.html)
- The React interface uses React and React DOM under MIT. The production bundle includes their license notices. Qt WebEngine is packaged with Qt for Python Addons and has separate Chromium third-party notices and source availability. [React license](https://github.com/facebook/react/blob/main/LICENSE) · [Qt WebEngine licensing](https://doc.qt.io/qt-6/qtwebengine-licensing.html)
- Python 3.12 uses the PSF license. [Python license](https://docs.python.org/3.12/license.html)
- PyInstaller builds the application using its bootloader exception. [PyInstaller license](https://pyinstaller.org/en/stable/license.html)
- Inno Setup compiles the installation package under its own license. [Inno Setup license](https://jrsoftware.org/files/is/license.txt)
- The build collects license files from installed runtime wheel metadata in _internal/licenses.
- The full installer bundles [ComfyUI v0.50.0](https://github.com/Comfy-Org/ComfyUI/tree/v0.50.0), its embedded Python environment including PyTorch CUDA 12.6, and [llama.cpp b13741](https://github.com/ggml-org/llama.cpp/tree/96585a55b). See LICENSE and component notices in the engine directories. Ollama and model weights are installed separately. Consult the license for each model and extension. [ComfyUI](https://github.com/Comfy-Org/ComfyUI/blob/master/LICENSE) · [Ollama](https://github.com/ollama/ollama/blob/main/LICENSE)

Review the exact bundled Qt plugins and corresponding source availability before public distribution. The local build has no Authenticode signature.
