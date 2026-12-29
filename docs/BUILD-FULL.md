# Сборка Sad0Loje SoftDev с локальными движками

Эта инструкция нужна сборщику. Пользователь открывает Setup.exe и добавляет свои модели.

## Что подготовить

Используйте чистую копию репозитория и проверенные дистрибутивы. В папках движков не должно быть пользовательских файлов, ключей, сторонних узлов и моделей. Для сборки нужны Python 3.12 x64, Node 22 и Inno Setup 6. Веса скачивать не требуется.

- `engines/ComfyUI/ComfyUI/main.py` и исходники [ComfyUI](https://github.com/Comfy-Org/ComfyUI/tree/v0.50.0) с LICENSE.
- `engines/ComfyUI/python_embeded/python.exe`, `python312._pth` и автономная среда с зависимостями ComfyUI. Проверяемый вариант использует Python 3.12 и PyTorch CUDA 12.6 для NVIDIA. Системное виртуальное окружение с абсолютными путями не подходит.
- `engines/llama.cpp/llama-server.exe`, llama-server-impl.dll, llama.dll, необходимые DLL из одной [CPU-сборки llama.cpp](https://github.com/ggml-org/llama.cpp/releases/tag/b13741) и [LICENSE-llama.cpp](https://github.com/ggml-org/llama.cpp/blob/96585a55b/LICENSE) в этой же папке.

## Как собрать

Запускайте из корня проекта в PowerShell. Предыдущий дистрибутив предварительно перенесите в отдельную папку, чтобы не смешать части разных версий.

```powershell
.\scripts\setup.ps1
.\scripts\release.ps1 -WithEngines -Compiler "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
```

Для варианта с движками нужны оба комплекта. Если EXE студии уже собран, достаточно scripts/build_installer.ps1 с теми же параметрами WithEngines и Compiler. Результат в release/Full. Сохраните все .bin, .exe и SHA256SUMS.txt вместе. Сверьте хеши через Get-FileHash. Проверьте лицензии и требования распространения конкретных бинарных сборок перед публикацией.

Обычная сборка и GitHub Actions создают базовый установщик. Ключ `-WithEngines` включает движки по запросу. Автоматический поиск обновлений относится к лёгкому пакету, для обновления движков используйте полный комплект.

Движки устанавливаются локально, без служб, изменения системного PATH и загрузки моделей. Ollama для визуального анализа, внешние плагины и драйверы в комплект не входят.
