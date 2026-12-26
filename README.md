# Local AI Studio

Локальное Windows-приложение для генерации изображений в ComfyUI. Поддерживает английские и русские описания, ручные промпты, преобразование через Ollama, SDXL, несколько LoRA, пакетную очередь, PNG с метаданными, SQLite-галерею и обработку изображений.

[English documentation](README.en.md) · [План и статус](ROADMAP.md) · [Лицензии](THIRD_PARTY_NOTICES.md)

![Окно генерации Local AI Studio на Windows](docs/studio.png)

## Запуск

Для готовой сборки запустите `LocalAIStudio_Setup_v0.1.5_x64.exe` и откройте приложение через «Пуск». Для сборки из исходников нужны Git, Python 3.12 x64 и зависимости из `requirements-dev.txt`. Целевые ОС — Windows 10/11 x64. Для SDXL рекомендуются GPU NVIDIA с 8 ГБ VRAM и запуск одного пакета за раз. Требования зависят от движка и выбранных весов.

```powershell
Set-Location E:\AI\LocalAIStudio
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py --config scripts/dev.yaml
```

Команда запуска использует конфигурацию разработчика. В ней заданы каталоги E:\AI\Outputs, E:\AI\ComfyUI_windows_portable и E:\AI\OllamaModels. Обычный запуск из меню «Пуск» использует пользовательский каталог Qt. Для выбора другого файла настроек используйте `--config` или переменную процесса `LOCAL_AI_STUDIO_CONFIG`. Относительные пути в YAML вычисляются от расположения файла.

## Подключение движков

1. Установите [ComfyUI Portable](https://docs.comfy.org/installation/comfyui_portable_windows). Положите совместимый SDXL checkpoint в `ComfyUI/models/checkpoints`, LoRA в `ComfyUI/models/loras`. Для разнесения каталогов используйте `extra_model_paths.yaml` в ComfyUI.
2. Запустите ComfyUI на `127.0.0.1:8188`. Приложение также умеет запускать Portable по указанному пути с `--lowvram` при необходимости.
3. Для автоматических промптов установите [Ollama](https://ollama.com/download/windows). По умолчанию используется `qwen2.5:7b`. Загрузите модель самостоятельно командой `ollama pull qwen2.5:7b` или выберите установленную локальную модель. Для ранее запущенного Ollama задайте каталог весов в окружении его процесса. При запуске из Studio используется выбранный `OLLAMA_MODELS`.
4. Нажмите «Проверить движки». Выберите checkpoint. Введите описание и составьте промпт или заполните Positive prompt вручную. Нажмите «В очередь». Когда оба движка и веса установлены, работа с приложением выполняется локально.
5. Откройте «Настроить LoRA» и отметьте нужные файлы в списке ComfyUI. Силу model и CLIP можно задать отдельно. Порядок и параметры сохраняются в YAML-пресете. Обычная папка LoRA находится в `ComfyUI/models/loras`. Дополнительную папку можно выбрать в настройках. ComfyUI, запущенный из приложения, подхватит её при следующем запуске. Для отдельно запущенного ComfyUI добавьте путь в его [extra_model_paths.yaml](https://github.com/Comfy-Org/ComfyUI/blob/master/extra_model_paths.yaml.example).
6. Выберите пресет разрешения или задайте ширину и высоту вручную. Img2img и inpainting используют тот же размер. Для inpainting выберите маску размера исходного изображения, где белые пиксели отмечают область изменения. Denoise редактируется на вкладке генерации. «Сохранить копию» экспортирует PNG, JPEG или WebP.

По умолчанию Ollama составляет аниме-промпты. Стиль, указанный в описании или поле «Стиль», имеет приоритет. Для генерации выберите в ComfyUI совместимый аниме-checkpoint SDXL.

При каждом запуске активен обычный режим SFW. Ромб **◇** справа от поля стиля переключает режим на текущий сеанс. Заполненный фиолетовый ромб **◆** означает художественный режим 18+ для сцен с явно взрослыми вымышленными персонажами. Сочетание **Ctrl+Shift+F9** переключает тот же режим. Переключатель меняет инструкцию Ollama для составления промпта по тексту или изображению.

## Первая проверка на Windows

1. Распакуйте версию ComfyUI Portable для NVIDIA в `E:\AI\ComfyUI_windows_portable`. Для контрольного запуска положите один файл `sd_xl_base_1.0.safetensors` в подпапку `ComfyUI\models\checkpoints`. Для теста подойдёт и выбранный вами совместимый аниме-checkpoint SDXL. [ComfyUI Portable](https://docs.comfy.org/installation/comfyui_portable_windows) · [Файл контрольного checkpoint](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/sd_xl_base_1.0.safetensors)
2. Запустите `run_nvidia_gpu.bat`. В Studio выберите **Проверить движки**, укажите checkpoint, задайте ширину и высоту 512, 16 шагов и один кадр. Введите в **Positive prompt** строку `anime illustration of a hillside village at sunrise, soft clouds, warm colors` и нажмите **В очередь**.
3. Чтобы проверить автоматические промпты, установите Ollama для Windows. Если хотите хранить модели на E:, настройте каталог по инструкции ниже перед загрузкой. Выполните `ollama pull qwen2.5:7b` для текста или `ollama pull qwen2.5vl:3b` для изображения. Затем обновите список моделей в Studio. [Установщик Ollama](https://ollama.com/download/windows) · [Текстовая модель](https://ollama.com/library/qwen2.5:7b) · [Vision-модель](https://ollama.com/library/qwen2.5vl:3b)

Для хранения весов на E: закройте Ollama из системного трея и запустите сервер в PowerShell. Держите окно открытым, а команды `ollama pull` выполняйте во втором окне. [Настройка Ollama](https://docs.ollama.com/faq)

```powershell
$env:OLLAMA_MODELS = 'E:\AI\OllamaModels'
ollama serve
```

## Таймер и действия с результатом

- Под предпросмотром отображается прошедшее время. Оценка остатка появляется после нескольких событий прогресса от ComfyUI и относится к текущему пакету. Ожидание в очереди, декодирование и сохранение могут увеличить фактическое время.
- **Перегенерировать** запускает один вариант с новым seed и параметрами последней генерации.
- **Улучшить качество** ставит последний результат в очередь на img2img с низким denoise (0,28), дополнительными шагами и тем же разрешением. Исходный PNG сохраняется, новый вариант получает отдельный файл.

## Промпт по изображению

1. Выберите локальную модель с поддержкой изображений в поле **Vision-модель Ollama**. По умолчанию используется `qwen2.5vl:3b`. Её можно загрузить командой `ollama pull qwen2.5vl:3b`. Для этого тега требуется Ollama 0.7 или новее. [Qwen2.5-VL в Ollama](https://ollama.com/library/qwen2.5vl)
2. Нажмите **Изображение → промпт…** и выберите локальный PNG, JPEG, WebP или другое поддерживаемое Pillow растровое изображение.
3. Прочитайте или отредактируйте positive и negative prompt. Кнопка **В генерацию** переносит текст в поля Studio. Модель составляет приблизительное описание видимых деталей. Исходные параметры и seed из изображения она не восстанавливает.

## Проверки и сборка

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm packaging/LocalAIStudio.spec
& 'E:\AI\BuildTools\InnoSetup\ISCC.exe' /DStudioVersion=0.1.5 installer/LocalAIStudio.iss
```

На системах, где локальные PowerShell-скрипты разрешены, `scripts/release.ps1` связывает проверки, сборку, установщик и SHA-256. Живые тесты запускаются с `STUDIO_TEST_CHECKPOINT`, `STUDIO_TEST_OLLAMA_MODEL` и `STUDIO_TEST_VISION_MODEL`. Тест ComfyUI записывает результат в выходной каталог движка. Без переменных тесты пропускаются.

## Архитектура и ограничения

`app` содержит схемы и настройки, `clients` — асинхронный протокол движков, `services` — workflow, генерацию, операции с PNG и процессы, `storage` — SQLite, `ui` — нативный Qt. PyInstaller собирает onedir. Inno Setup хранит файлы приложения отдельно от пользовательских данных.

Доступность SDXL определяется установленными пользователем весами и узлами. Интерфейс **en** сейчас переводит только часть элементов. Маски импортируются из файла. Отмена ожидающей задачи адресная. Для активной задачи требуется подтверждение, поскольку поведение `/interrupt` зависит от версии ComfyUI. Локальная сборка без Authenticode. Загрузка обновлений выполняется по запросу и требует имени репозитория.

Исходный код распространяется по [MIT](LICENSE).
