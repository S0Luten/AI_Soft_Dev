## Установка Sad0Loje SoftDev 2.5.1

[Скачать установщик Windows x64](https://github.com/S0Luten/AI_Soft_Dev/releases/download/v2.5.1/LocalAIStudio_Setup_v2.5.1_x64.exe). Для этой версии нужен только один EXE. Выберите компоненты в мастере установки. Собственный checkpoint для генерации изображений положите в `models/checkpoints`.

**Если зависла распаковка ComfyUI**, установите Studio без загрузок. Затем запустите `Setup-Images.cmd` из папки приложения. Для графики рекомендуется локальный SSD и не менее 10 ГБ свободного места.

## Дополнительно · самостоятельная сборка с движками (.bin)

Сохраните Setup.exe и все части .bin из одной сборки в одной папке. Запустите только EXE. Выберите папку с правами записи. Дождитесь завершения установки. В полном комплекте есть ComfyUI с Python для NVIDIA и llama.cpp для CPU. Веса не включены.

- Изображения → `models/checkpoints` → полный checkpoint .safetensors.
- Чат и промпты → `models/gguf` → одиночный Chat/Instruct .gguf.
- LoRA → `models/loras` (необязательно).

Запустите программу после копирования или нажмите «Подключить модели» в стартовой интеграции. Нужен только один сценарий — вторую папку можно оставить пустой. Ollama по желанию для отдельных функций, включая анализ изображений. Далее приведены инструкции для лёгких и прежних сборок.

# Переносимый комплект Sad0Loje SoftDev

[Графические настройки и диагностика Anima](docs/GRAPHICS.ru.md)

## Добавление через Проводник · версия 2.5.1

Откройте **Настройки → Стартовая интеграция**. Карточка показывает путь назначения. Выбор файлов или папки сразу запускает копирование без перезаписи существующих файлов. Настройте и сохраните нестандартные пути на вкладке «Основные» до начала импорта.

- **ComfyUI Portable** и **Ollama** принимают распакованные сборки. Целевой каталог каждого движка должен быть пустым. Для Ollama можно выбрать сам файл ollama.exe, если рядом лежит lib.
- **Основная модель**, **LoRA**, **VAE**, **ControlNet**, **Upscale** и **Embeddings** принимают несколько файлов или папку с подпапками. Выбирайте папку с моделями одной категории. Рядом с LoRA автоматически переносятся одноимённые файлы правил и тегов.
- **Текст и анализ изображений** принимает папку Ollama с blobs и manifests или один файл GGUF. Для GGUF сначала нажмите «Запустить движки» в Studio. Отдельная установленная в системе Ollama должна освободить используемый порт.
- После импорта проверьте список моделей и выберите нужную. Повторять ручное копирование из следующих разделов для тех же файлов не нужно.

## Структура переносимой установки

Studio создаёт папки рядом с `LocalAIStudio.exe` или рядом с `main.py` при запуске из исходников. Выберите каталог, доступный на запись, например `D:\LocalAIStudio`.

```text
LocalAIStudio/
  LocalAIStudio.exe
  _internal/
  engines/
    ComfyUI/
      ComfyUI/main.py
      python_embeded/python.exe
    Ollama/ollama.exe
  models/
    checkpoints/
    loras/
    vae/
    controlnet/
    embeddings/
    upscale_models/
    ollama/
  studio-data/
    settings.yaml
    interface.ini
    library.sqlite3
    library.roleplay.sqlite3
    library.sfw.sqlite3
    library.sfw.roleplay.sqlite3
    library.sfw/
    library.18plus/
    outputs/sfw/
    outputs/18-plus/
    cache/
    logs/
```

| Назначение | Модель | Примерный размер | Куда установить |
|---|---|---:|---|
| Основная модель аниме | [Pony Diffusion V6 XL](https://huggingface.co/AstraliteHeart/pony-diffusion-v6/blob/main/v6.safetensors) | 6,94 ГБ | `models\checkpoints\ponyDiffusionV6XL.safetensors` |
| Альтернативный checkpoint аниме | [Animagine XL 4.0 Opt](https://huggingface.co/cagliostrolab/animagine-xl-4.0/blob/main/animagine-xl-4.0-opt.safetensors) | 6,94 ГБ | `models\checkpoints` |
| NoobAI V-Pred | [JANKUN v1.0 Vpred Edition](https://civitai.red/models/1365244/jankun-v10-vpred-edition) | 7,1 ГБ | `models\checkpoints\Jankun v1.0 Noob V-Pred fixed.safetensors` |
| Аниме SD 1.x | [Hentai Diffusion HD-19](https://huggingface.co/Delcos/HentaiDiffusion/blob/main/HD-19.ckpt) | 7,7 ГБ исходный файл | `models\checkpoints\Hentai-Diffusion-HD-19.safetensors` после преобразования |
| Базовая генерация SDXL | [Stable Diffusion XL Base 1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/sd_xl_base_1.0.safetensors) | 6,94 ГБ | `models\checkpoints` |
| Текст → промпт | [Qwen2.5 7B](https://ollama.com/library/qwen2.5:7b) | 4,7 ГБ | `models\ollama`, через `ollama pull` |
| Ролевые чаты | [Nous Hermes 2 SOLAR 10.7B Q4_K_M](https://ollama.com/library/nous-hermes2:10.7b-solar-q4_K_M) | 6,46 ГБ | `models\ollama`, через `ollama pull` |
| Ролевые чаты и текстовые промпты | [MythoMax-L2-13B Q4_K_M](https://ollama.com/nollama/mythomax-l2-13b:Q4_K_M) | 7,87 ГБ | `models\ollama`, через `ollama pull` |
| Изображение → промпт | [Qwen2.5-VL 3B](https://ollama.com/library/qwen2.5vl:3b) | 3,2 ГБ | `models\ollama`, через `ollama pull` |

## Автоподбор LoRA

Включите **Базовый → LoRA → Автоподбор по сцене**. Для файла с понятным названием вроде `Mei_Pony_v1.safetensors` Studio распознаёт семейство Pony и слово `Mei`. Если модель называется иначе или нужна русская фраза, создайте рядом с ней файл `Mei_Pony_v1.studio.json` в UTF-8. Например:

```json
{
  "base": "pony",
  "aliases": ["Мэй", "Мэй-Лин Чжоу", "Mei", "Mei-Ling Zhou"],
  "trigger": "mei_ow"
}
```

Это пример. Укажите семейство и триггер из карточки вашей LoRA. Поле `trigger` можно опустить. Studio добавляет триггер при ручном и автоматическом подключении, если его ещё нет в позитивном промпте. Допустимые значения `base` — `pony`, `animagine`, `anima`, `illustrious`, `noobai`, `sdxl`, `sd15`. Ключевые слова сравниваются целиком, поэтому разные варианты имени можно перечислить в `aliases`. Нажмите **Обновить список** после изменений.

Для точной привязки добавьте в объект JSON поле `"checkpoints": ["ponyDiffusionV6XL.safetensors"]`. Используйте имена из списка ComfyUI с подпапками через `/`. Если задано семейство, должны совпасть и семейство, и имя.

Studio читает заголовок safetensors, рядом с весами ищет одноимённый файл `.civitai.info` или `.json` с полями `baseModel` и `trainedWords`. Первый триггер добавляется автоматически, остальные используются для поиска совпадений. Значения из `.studio.json` приоритетнее. В интерфейсе можно добавить русские и английские теги через запятую. Они хранятся в текущем рабочем пространстве.

Anima и Animagine считаются разными семействами. PDXL означает Pony, ILXL — Illustrious. Для некоторых баз учитываются сохранённый хеш обучения и размеры слоёв. Обнаружение семейства LoRA не устанавливает саму базовую модель и не добавляет новый workflow. Частые теги из статистики обучения предлагаются в блоке «Теги автоподбора». Нажмите тег, чтобы использовать его для поиска совпадений. В поле «Добавлять в промпт при подключении» задайте точное слово вызова с карточки автора. Оставьте поле пустым, чтобы использовать встроенный триггер при наличии.

Если семейство определить не удалось, файл доступен вручную через «Показать без данных о совместимости». Автоподбор добавляет максимум две LoRA, пропускает равнозначные варианты с одинаковым тегом и учитывает ручное отключение. Простые отрицания вроде «без снега» проверяются по точному совпадению слов. Это эвристика, которая не проверяет формы тензоров и качество конкретной модели.

## ComfyUI и Pony Diffusion

1. Скачайте x64-архив ComfyUI Portable для вашей видеокарты или CPU и распакуйте его верхний каталог под именем `engines\ComfyUI`. В нём должны оказаться папки `ComfyUI` и `python_embeded`. На этой машине результат проверен с ComfyUI v0.50.0, PyTorch 2.12.1+cu126 и RTX 4060 Ti. [ComfyUI Portable](https://docs.comfy.org/installation/comfyui_portable_windows) · [Релизы ComfyUI](https://github.com/Comfy-Org/ComfyUI/releases)
2. Откройте PowerShell в папке Studio и выполните команды. Файл кладётся в общий каталог Studio, откуда его подхватывает ComfyUI, запущенный приложением.

```powershell
$checkpoints = Join-Path (Get-Location) 'models\checkpoints'
New-Item -ItemType Directory -Force $checkpoints | Out-Null
$model = Join-Path $checkpoints 'ponyDiffusionV6XL.safetensors'
$sha256 = '67ab2fd8ec439a89b3fedb15cc65f54336af163c7eb5e4f2acc98f090a29b0b3'
$url = 'https://huggingface.co/AstraliteHeart/pony-diffusion-v6/resolve/5ec9c05/v6.safetensors?download=true'
if (!(Test-Path -LiteralPath $model)) {
    curl.exe --fail --location --retry 4 --continue-at - --output "$model.part" $url
    if ($LASTEXITCODE) { throw 'Загрузка checkpoint прервалась.' }
    if ((Get-FileHash -LiteralPath "$model.part" -Algorithm SHA256).Hash -ne $sha256) {
        throw 'SHA-256 checkpoint не совпадает.'
    }
    Move-Item -LiteralPath "$model.part" -Destination $model
} elseif ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash -ne $sha256) {
    throw 'Существующий checkpoint не совпадает с опубликованным SHA-256.'
}
```

3. Запустите Studio и нажмите **Проверить движки**. Выберите `ponyDiffusionV6XL.safetensors`. Для первого кадра используйте 832 × 1216 или 1024 × 1024 и VAE из checkpoint (пустое поле **VAE**). Studio задаёт CLIP skip 2 для Pony и добавляет теги качества при составлении промпта. Для NVIDIA с 8 ГБ VRAM при необходимости включите **ComfyUI --lowvram**. Если используете CPU-сборку, включите **ComfyUI на CPU**. После смены устройства перезапустите Studio. [Карточка автора](https://civitai.tech/models/257749/pony-diffusion-v6-xl?modelVersionId=290640)

Для Animagine XL 4.0 Studio добавляет `safe` к автоматически составленному промпту в SFW. Если в режиме 18+ в описании задана художественная нагота взрослого персонажа, Studio использует теги `nsfw, nude`. После переключения режима нажмите **Составить промпт** для нового кадра. [Руководство CagliostroLab](https://cagliostrolab.net/posts/optimizing-animagine-xl-40-in-depth-guideline-and-update)

Кнопка **Папка моделей** открывает `models`. VAE помещайте в `models\vae`, модели для действия **Upscale** в `models\upscale_models`.

### LoRA

1. В **Генерация → Базовый → LoRA** нажмите **Папка LoRA**. В переносимом комплекте это `models\loras`.
2. Скопируйте туда файл LoRA в формате `.safetensors`. Выберите LoRA, обученную для семейства вашего checkpoint. Например, для SD 1.x и Pony XL нужны разные веса.
3. Нажмите **Обновить список** и отметьте файл. Для выбранных файлов в **Расширенный → Сила LoRA** используйте значения Model и CLIP из карточки. Добавьте триггерные слова в промпт, если они указаны автором.
4. Вернитесь в **Базовый** и нажмите **Сгенерировать**. Для отключения LoRA снимите отметку в том же списке.

Для работы с уже запущенным внешним ComfyUI укажите общий каталог в его [extra_model_paths.yaml](https://github.com/Comfy-Org/ComfyUI/blob/master/extra_model_paths.yaml.example). Процесс, запущенный из Studio, получает эту настройку автоматически.

### Альтернативная установка ComfyUI из исходников

При разработке можно установить ComfyUI из Git и использовать обычное виртуальное окружение Python. Такое окружение создайте заново на целевом ПК. Для переноса готового каталога используйте ComfyUI Portable с встроенным Python. [ComfyUI v0.50.0](https://github.com/Comfy-Org/ComfyUI/tree/v0.50.0) · [Сборки PyTorch](https://pytorch.org/get-started/previous-versions/)

```powershell
$comfy = Join-Path (Get-Location) 'engines\ComfyUI'
New-Item -ItemType Directory -Force $comfy | Out-Null
git clone --depth 1 --branch v0.50.0 https://github.com/Comfy-Org/ComfyUI.git "$comfy\ComfyUI"
py -3.12 -m venv "$comfy\python_embeded"
$python = "$comfy\python_embeded\Scripts\python.exe"
& $python -m pip install torch==2.12.1 torchvision==0.27.1 --index-url https://download.pytorch.org/whl/cu126
& $python -m pip install -r "$comfy\ComfyUI\requirements.txt"
```

## JANKUN и HD-19

Для JANKUN войдите в Civitai, скачайте файл версии 1542424 и положите его в `models\checkpoints`. SHA-256 файла по карточке Civitai — `f90059b0e8129c7dc43fc827b3c60deca6a9d821b92b8e538b54c7a8bb0301eb`. После обновления списка выберите JANKUN и нажмите **Параметры модели** для Euler, SGM Uniform, 30 шагов и CFG 5.

Для HD-19 скачайте официальный `HD-19.ckpt` в отдельную папку, например `downloads`. В каталоге исходников выполните команду. Скрипт проверяет SHA-256, загружает только тензоры и помещает результат в `models\checkpoints`.

```powershell
& '.\engines\ComfyUI\python_embeded\python.exe' '.\scripts\import_hd19.py' '.\downloads\HD-19.ckpt'
```

Для HD-19 кнопка **Параметры модели** выбирает стартовое разрешение 512 × 512. Используйте LoRA и VAE, совместимые с SD 1.x.

## Форматы промптов

Выбранный checkpoint определяет формат, который Studio передаёт в Qwen, Hermes, MythoMax или vision-модель. Фиксированные теги добавляет Studio. В поле модели по наведению виден распознанный профиль.

| Checkpoint | Формат автоматического промпта |
|---|---|
| Pony Diffusion V6 XL | Короткие теги сцены, `score_9` и другие теги качества Pony, `source_anime` для аниме, рейтинг режима |
| Animagine XL | Теги Danbooru, собственные теги рейтинга и качества Animagine |
| JANKUN V-Pred | Теги сцены и качества NoobAI |
| Hentai Diffusion HD-19 | Короткие теги для SD 1.x |
| SDXL Base | Короткое описание по-английски, с опцией **Формат тегов** |

Для нераспознанного имени используется общий профиль. Сохраняйте узнаваемое имя checkpoint, например `ponyDiffusionV6XL.safetensors`. Если поменяли семейство графической модели, обновите автоматический промпт перед генерацией.

## Ollama, Qwen, Nous Hermes и MythoMax

Распакуйте `ollama-windows-amd64.zip` в `engines\Ollama`. В получившейся папке должен быть `ollama.exe`. Запустите Studio, чтобы она подняла локальный сервер, и выполните из папки Studio:

```powershell
& '.\engines\Ollama\ollama.exe' pull qwen2.5:7b
& '.\engines\Ollama\ollama.exe' pull qwen2.5vl:3b
& '.\engines\Ollama\ollama.exe' pull nous-hermes2:10.7b-solar-q4_K_M
& '.\engines\Ollama\ollama.exe' pull nollama/mythomax-l2-13b:Q4_K_M
& '.\engines\Ollama\ollama.exe' list
```

В генераторе выберите **Модель промпта**, а в каждом ролевом чате выберите **Модель диалога**. В режиме **Авто** чаты используют Hermes при наличии этого тега. **Ollama на CPU** оставляет видеопамять для ComfyUI. [Официальные релизы Ollama](https://github.com/ollama/ollama/releases/latest) · [Ollama на Windows](https://docs.ollama.com/windows)

Перед загрузкой убедитесь, что порт 11434 обслуживает Ollama, запущенный из папки Studio. Если удобнее поднять локальный сервер вручную, закройте другие экземпляры Ollama и выполните:

```powershell
$root = (Get-Location).Path
$env:OLLAMA_MODELS = Join-Path $root 'models\ollama'
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
$env:USERPROFILE = Join-Path $root 'studio-data\cache\ollama-profile'
New-Item -ItemType Directory -Force $env:OLLAMA_MODELS,$env:USERPROFILE | Out-Null
& '.\engines\Ollama\ollama.exe' serve
```

Держите это окно открытым, а команды `pull` выполняйте во втором окне. Изменения окружения действуют только для этого окна и его дочерних процессов.

## Перенос на другой компьютер

Закройте Studio и её движки и перенесите папку целиком вместе с `engines`, `models` и `studio-data`. Приложение хранит внутренние пути относительными, поэтому букву диска можно поменять. На целевом Windows x64 нужен драйвер, совместимый с выбранным бэкендом ComfyUI. Вариант с CPU тоже возможен при установке соответствующего движка.

Если Studio уже установлена в другой папке, укажите готовый комплект через `LocalAIStudio.exe --workspace "D:\LocalAIStudio"`. Установщик Studio поставляет интерфейс и даёт выбрать каталог. Движки и веса добавляются отдельно и остаются на месте при обновлении или удалении приложения.

## Русскоязычный ролевой чат в 0.7

[Hydra RP RU 12B Q4_K_M](https://huggingface.co/limloop/MN-12B-Hydra-RP-RU-GGUF) — экспериментальная модель для ролевых диалогов на русском. Файл занимает 7,48 ГБ. На видеокарте с 8 ГБ часть вычислений может остаться на CPU. Резервный вариант для более слабого ПК — Qwen3 8B.

Для новой установки сохраните GGUF под именем `hydra-rp-ru.gguf` и импортируйте через «Настройки → Стартовая интеграция → GGUF» с запущенной Ollama. После импорта проверьте список моделей. Команды PowerShell для скачивания и проверки файла из корня проекта доступны ниже.

```powershell
New-Item -ItemType Directory -Force data/gguf-download
curl.exe -fL -C - -o data/gguf-download/hydra-rp-ru.gguf https://huggingface.co/limloop/MN-12B-Hydra-RP-RU-GGUF/resolve/main/MN-12B-Hydra-RP-RU.Q4_K_M.gguf
if ((Get-FileHash data/gguf-download/hydra-rp-ru.gguf).Hash -ne '5170aee1ad06c0b4005b0cc796eca5e2f405d68a8a80631b8cac9cdb70056a3d') { throw 'SHA-256 mismatch' }
```

В ролевом чате нажмите ◇ для перехода в пространство 18+. В списке моделей выберите `hydra-rp-ru:latest` или «Авто». Для взрослых вымышленных персонажей есть отдельный переключатель «Откровенный ролевой режим». Ручной выбор запоминается. В разделе «Вычисления чата» можно снять «Только процессор», чтобы Ollama использовала доступную видеопамять.

Резюме обновляется перед ответом при накоплении 12 необработанных реплик и окне от 3072 токенов. Длинные беседы обрабатываются постепенно. После импорта или создания ветки резюме пересчитывается по её истории. В JSON передаются личные заметки группы, карточки и книга мира открытым текстом. Общая переписка видна всем участникам. Сведения из резюме могут быть неточными. Для постоянных фактов используйте книгу мира.

«Иллюстрировать» заменяет промпт в генераторе и ставит кадр в очередь. При несовместимой LoRA из карточки генерация приостанавливается до ручной проверки. Для назначения обложки раскройте LoRA, включите «Каталог с обложками» и нажмите «Взять из предпросмотра».

## Прямой запуск GGUF в ролевом чате

В комплект установщика движки и веса не входят. Для Windows x64 доступна [сборка llama.cpp b13741](https://github.com/ggml-org/llama.cpp/releases/tag/b13741). Распакуйте архив win-vulkan-x64 вместе с DLL так, чтобы существовал файл `engines/llama.cpp/llama-server.exe`. Одиночный GGUF положите в `models/gguf` в корне проекта. Нажмите «Модели → Обновить список». В ролевом чате выберите строку с префиксом llama.cpp. Для работы этого чата Ollama не нужна. Генератор промптов и анализ изображений продолжают использовать Ollama.

Сервер доступен только на этом ПК. После каждого ответа процесс завершается для освобождения памяти, поэтому при следующем сообщении потребуется время на загрузку весов. Чат на GPU и рендер ComfyUI в приложении выполняются по очереди. Режим «Только процессор» позволяет переписываться во время рендера.

Менеджер во вкладке «Модели» загружает модели из каталога Ollama через запущенный Studio экземпляр движка. Прогресс указывается по файлам. Рекомендация учитывает общий объём видеопамяти первой NVIDIA, без измерения фактического размера контекста и свободной памяти. Для мониторинга GPU необходим nvidia-smi.

## Автоподбор и эмбеддинги в 0.8.6

Автоподбор выбирает максимум три совместимые LoRA. Сначала учитываются ручные назначения. Из одной темы берётся одна автоматическая LoRA. Темы определяются по имени и псевдонимам. Неопознанные варианты объединяются в other. Для ручного задания темы в соседнем файле .studio.json задайте поле `"topic": "lighting"`. Ещё доступны character, clothing, background, style, detail и pose. По умолчанию коэффициенты от 0,4 до 0,8. Значения, вручную изменённые с единицы, сохраняются. Общая сила применяется поверх них.

Файлы .safetensors кладите в models/embeddings. Выберите совместимый checkpoint, затем «Базовый → Эмбеддинги». Укажите позитивный или негативный промпт согласно инструкции автора. Выбор действует в текущем сеансе для конкретного checkpoint и сбрасывается при переходе между SFW и 18+. В интерфейсе ZSA вынесен отдельно для совместимых моделей.
