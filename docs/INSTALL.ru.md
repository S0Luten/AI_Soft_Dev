# Local AI Studio — установка с нуля на Windows

Руководство для Windows 10 22H2 / 11 x64 и видеокарты NVIDIA. Все команды выполняются в **PowerShell**. В примерах Studio установлена в `D:\LocalAIStudio`. Если выбрали другой диск или каталог, замените этот путь во всех командах.

## Быстрый старт через «Стартовую интеграцию» · 0.8.0

[Скачайте установщик Windows x64](https://github.com/S0Luten/AI_Soft_Dev/releases/download/v0.8.0/LocalAIStudio_Setup_v0.8.0_x64.exe). После установки откройте START.html в каталоге программы для запуска с SDXL. Ниже показан альтернативный вариант с Pony.

Если Studio уже установлена, откройте **Настройки → Стартовая интеграция**. При первом запуске нажмите **Открыть настройки**. Если Studio ещё нет, сначала выполните раздел 2, затем вернитесь сюда.

### Что подготовить

- Скачайте [ComfyUI Portable для вашей видеокарты](https://docs.comfy.org/installation/comfyui_portable_windows) и [Ollama для Windows x64](https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip). Распакуйте каждый архив отдельно, например в «Загрузки». Используйте только доверенные сборки.
- Скачайте [Pony Diffusion V6 XL](https://huggingface.co/AstraliteHeart/pony-diffusion-v6/blob/main/v6.safetensors). Переименуйте `v6.safetensors` в `ponyDiffusionV6XL.safetensors`, чтобы Studio выбрала профиль Pony.
- Для локального чата подготовьте готовую папку моделей Ollama или одиночный файл текстовой модели в формате GGUF. Если у вас нет ни того ни другого, скачайте Qwen по инструкции в разделе 7. Для первой генерации по английскому промпту достаточно ComfyUI и checkpoint.

### Что выбрать в Проводнике

В таблице приведены пути по умолчанию относительно папки Studio. Фактический путь виден в каждой карточке. Чтобы изменить его, сначала откройте **Настройки → Основные**, укажите каталог и нажмите **Сохранить**.

| Карточка | Кнопка и выбор | Куда попадут файлы |
|---|---|---|
| ComfyUI Portable | **Выбрать папку** → распакованный каталог с `ComfyUI` и `python_embeded` | `engines\ComfyUI` |
| Ollama | **ollama.exe** или **Выбрать папку** → рядом с `ollama.exe` должна быть папка `lib` | `engines\Ollama` |
| Основная модель | **Файлы** → один или несколько checkpoint, либо **Выбрать папку** | `models\checkpoints` |
| Текст и анализ изображений | **Выбрать папку** → каталог с `blobs` и `manifests`, часто `%USERPROFILE%\.ollama\models` | `models\ollama` |
| Текст и анализ изображений | **Файл GGUF** → одиночная модель с латинским именем | Регистрация в локальной Ollama |
| LoRA | **Файлы** или **Выбрать папку** → веса LoRA | `models\loras` |
| VAE | Файлы декодера | `models\vae` |
| ControlNet | Модели управления по карте | `models\controlnet` |
| Upscale | Модели увеличения | `models\upscale_models` |
| Embeddings | Текстовые эмбеддинги | `models\embeddings` |

### Порядок действий

1. Добавьте распакованные движки в пустые каталоги назначения. Если движки уже установлены, оставьте их на месте. Studio пропускает папки моделей, пользовательских данных, изображений и `custom_nodes` из ComfyUI. Веса добавьте отдельно через соответствующие карточки.
2. Нажмите **Запустить движки**. Перед импортом GGUF закройте стороннюю Ollama и запустите сервер из Studio. При регистрации имя `My Model.gguf` превратится в `my-model:latest`. Модели из нескольких частей этим способом не импортируются.
3. Добавьте checkpoint и нужные текстовые модели. Через **Файлы** можно выделить несколько весов клавишей Ctrl. Для папки выбирайте каталог с весами одного типа. Всю папку «Загрузки» со смешанными файлами выбирать не стоит.
4. Дождитесь окончания копирования. **Открыть папку ↗** показывает место назначения. Списки моделей обновляются после импорта. Первый запуск ComfyUI может занять больше минуты. Если список пуст, дождитесь запуска движка и нажмите **Обновить список**.
5. В карточках выберите **Модель для генерации** и **Модель промпта**. При необходимости на вкладке **Основные** выберите vision-модель. Нажмите **Сохранить**, чтобы завершить первый запуск.
6. Перейдите к разделу 9 и сделайте тестовый кадр. Если всё уже подключено, ручные шаги из разделов 3–7 повторять не нужно.

**Как работает копирование.** После выбора сразу начинается фоновый импорт. Оригиналы остаются на месте. Подпапки сохраняются, а совпадения по имени в том же каталоге пропускаются. Для LoRA также копируются соседние одноимённые `.studio.json`, `.civitai.info` и `.json`. Кнопка **Остановить** прерывает копирование. Уже перенесённые целые файлы моделей остаются. Движок появляется в целевом каталоге после завершения копирования всей сборки.

**Если возникла ошибка.** При занятом каталоге движка используйте уже установленную копию или укажите пустой каталог в основных настройках. Если не хватает места, учитывайте размер оригиналов и создаваемых копий. Если вкладки нет, проверьте версию внизу боковой панели и запустите основной React-интерфейс без `--classic`.

## 1. Что потребуется

| Компонент | Для первого запуска | Для комфортной работы |
|---|---|---|
| Видеокарта | NVIDIA с 6–8 ГБ видеопамяти, экономный режим | NVIDIA с 12–16 ГБ видеопамяти |
| Оперативная память | 16 ГБ | 32–64 ГБ |
| Свободное место на SSD | 40–50 ГБ для стартового комплекта и распаковки | От 100 ГБ для нескольких моделей и галереи |
| Процессор | 4 ядра | 8 и более ядер |

Это ориентиры. Расход памяти зависит от разрешения, модели, размера пакета и дополнительных модулей. Для распаковки скачайте [7-Zip](https://www.7-zip.org/). Обновите [драйвер NVIDIA](https://www.nvidia.com/en-us/drivers/).

| Компонент | Что делает |
|---|---|
| Studio и React | Интерфейс, настройки, очередь заданий и галерея |
| ComfyUI | Генерация, увеличение и редактирование изображений |
| Ollama | Запуск локальных языковых моделей для чата, промптов и анализа изображений |
| Checkpoint | Основные веса графической модели |
| LoRA | Дополнительные веса для стиля, персонажа или деталей |
| SQLite | Локальные базы истории и галереи |

Интернет нужен для загрузки программы, движков и моделей. После установки основные функции работают локально. Для интернет-справки потребуется подключение к сети.

## 2. Установите Studio одним из двух способов

### Вариант А. Готовый установщик

Если вам передали `LocalAIStudio_Setup_v0.8.0_x64.exe`, запустите его и выберите доступный для записи каталог `D:\LocalAIStudio`. В готовую сборку входят интерфейс и библиотеки Studio. Движки и модели устанавливаются отдельно. Python и Node.js для запуска готовой Studio устанавливать не нужно.

Эта инструкция рассчитана на версию 0.8.0. Если в [релизах проекта](https://github.com/S0Luten/AI_Soft_Dev/releases) нет нужного установщика, запросите его у автора или используйте вариант Б.

### Вариант Б. Исходный код из GitHub

Установите [Git для Windows](https://git-scm.com/download/win), [Python 3.12 x64](https://www.python.org/downloads/release/python-31210/) с Python Launcher и [Node.js 22 x64](https://nodejs.org/dist/latest-v22.x/). Откройте новое окно PowerShell и проверьте версии.

```powershell
git --version
py -3.12 --version
node --version
npm.cmd --version
```

Для новой установки выберите пустой каталог. Склонируйте [репозиторий](https://github.com/S0Luten/AI_Soft_Dev), создайте окружение Python и соберите интерфейс.

```powershell
git clone https://github.com/S0Luten/AI_Soft_Dev.git D:\LocalAIStudio
Set-Location D:\LocalAIStudio
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
```

При ошибке устраните её перед переходом к следующей команде. Дальше оба варианта установки используют одинаковую структуру каталогов.

## 3. Ручная установка — подготовьте папки

Откройте PowerShell в корне Studio. Если Studio уже запущена, закройте её на время распаковки движков.

```powershell
Set-Location D:\LocalAIStudio
$folders = @(
    'engines\ComfyUI', 'engines\Ollama',
    'models\checkpoints', 'models\loras', 'models\vae',
    'models\controlnet', 'models\embeddings',
    'models\upscale_models', 'models\ollama'
)
foreach ($folder in $folders) {
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
}
```

Итоговая структура после установки и первого запуска выглядит так.

```text
D:\LocalAIStudio\
├── LocalAIStudio.exe                 готовая сборка
├── _internal\                        библиотеки готовой сборки
├── main.py                           запуск из исходников
├── Start-Studio.cmd                  в репозитории
├── engines\
│   ├── ComfyUI\
│   │   ├── ComfyUI\main.py
│   │   └── python_embeded\python.exe
│   └── Ollama\
│       ├── ollama.exe
│       └── lib\
├── models\
│   ├── checkpoints\                 основные графические модели
│   ├── loras\                       дополнительные стили и персонажи
│   ├── vae\                         отдельные VAE
│   ├── controlnet\                  модели для готовых карт
│   ├── embeddings\                  текстовые эмбеддинги
│   ├── upscale_models\              модели увеличения
│   └── ollama\                      текстовые и визуальные модели
└── studio-data\                     создаётся при запуске
    ├── settings.yaml
    ├── interface.ini
    ├── outputs\
    ├── logs\
    └── cache\
```

## 4. Установите ComfyUI Portable

1. Откройте [инструкцию ComfyUI Portable](https://docs.comfy.org/installation/comfyui_portable_windows) или [список сборок](https://github.com/Comfy-Org/ComfyUI/releases).
2. Выберите Windows Portable для вашей NVIDIA. Распакуйте архив через 7-Zip.
3. Перенесите содержимое верхнего каталога архива в `engines\ComfyUI`. Папки `ComfyUI` и `python_embeded` должны находиться рядом. В названии `python_embeded` действительно одна буква d после e.
4. Проверьте два пути. Обе команды должны вывести `True`.

```powershell
Set-Location D:\LocalAIStudio
Test-Path .\engines\ComfyUI\ComfyUI\main.py
Test-Path .\engines\ComfyUI\python_embeded\python.exe
```

Если получили `False`, проверьте, не осталась ли лишняя папка `ComfyUI_windows_portable`. Portable уже включает Python. Studio запускает ComfyUI на `127.0.0.1:8188` и передаёт ему пути к общему каталогу моделей. Отдельно запускать BAT-файл ComfyUI или собирать граф в браузере не требуется.

## 5. Установите Ollama

Скачайте [ollama-windows-amd64.zip](https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip) из [официальных релизов Ollama](https://github.com/ollama/ollama/releases/latest). Для переносимой установки нужен ZIP. Распакуйте всё его содержимое вместе с библиотеками в `D:\LocalAIStudio\engines\Ollama`. Подробности есть в [документации Ollama для Windows](https://docs.ollama.com/windows).

```powershell
Set-Location D:\LocalAIStudio
Test-Path .\engines\Ollama\ollama.exe
```

Ожидаемый результат — `True`. Если на компьютере уже работает системная Ollama, закройте её через значок в области уведомлений перед следующим этапом. Иначе модели могут загрузиться в хранилище другого сервера.

## 6. Скачайте графическую модель

Начните с **Pony Diffusion V6 XL**. Для первого изображения достаточно одного checkpoint. Сохраняйте узнаваемые имена файлов, по ним Studio выбирает профиль промпта и параметры генерации.

| Модель | Примерный размер | Имя в `models\checkpoints` |
|---|---:|---|
| [Pony Diffusion V6 XL](https://huggingface.co/AstraliteHeart/pony-diffusion-v6/blob/main/v6.safetensors) | 6,94 ГБ | `ponyDiffusionV6XL.safetensors` |
| [Animagine XL 4.0 Opt](https://huggingface.co/cagliostrolab/animagine-xl-4.0/blob/main/animagine-xl-4.0-opt.safetensors) | 6,94 ГБ | `animagine-xl-4.0-opt.safetensors` |
| [JANKUN V1.0 Vpred Edition](https://civitai.red/models/1365244/jankun-v10-vpred-edition) | около 7 ГБ | `Jankun v1.0 Noob V-Pred fixed.safetensors` |
| [SDXL Base 1.0](https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0/blob/main/sd_xl_base_1.0.safetensors) | 6,94 ГБ | `sd_xl_base_1.0.safetensors` |

Можно скачать файл вручную по ссылке из таблицы и переименовать его. Альтернативный способ для Pony — выполнить блок ниже. Он скачивает конкретную версию, поддерживает докачку и сверяет SHA-256 перед установкой.

```powershell
Set-Location D:\LocalAIStudio
$model = '.\models\checkpoints\ponyDiffusionV6XL.safetensors'
$url = 'https://huggingface.co/AstraliteHeart/pony-diffusion-v6/resolve/5ec9c05/v6.safetensors?download=true'
$sha256 = '67ab2fd8ec439a89b3fedb15cc65f54336af163c7eb5e4f2acc98f090a29b0b3'
if (!(Test-Path -LiteralPath $model)) {
    curl.exe --fail --location --retry 4 --continue-at - --output "$model.part" $url
    if ($LASTEXITCODE) { throw 'Загрузка прервалась. Повторите блок для докачки.' }
    if ((Get-FileHash -LiteralPath "$model.part" -Algorithm SHA256).Hash -ne $sha256) {
        throw 'Контрольная сумма не совпала. Проверьте файл .part.'
    }
    Move-Item -LiteralPath "$model.part" -Destination $model
} elseif ((Get-FileHash -LiteralPath $model -Algorithm SHA256).Hash -ne $sha256) {
    throw 'Существующий файл отличается от указанной версии Pony.'
}
```

## 7. Загрузите модели Ollama внутрь проекта

| Модель | Назначение | Примерный размер |
|---|---|---:|
| [Qwen2.5 7B](https://ollama.com/library/qwen2.5:7b) | Русский язык, промпты, диалоги | 4,7 ГБ |
| [Qwen2.5-VL 3B](https://ollama.com/library/qwen2.5vl:3b) | Анализ изображений | 3,2 ГБ |
| [Nous Hermes 2 SOLAR](https://ollama.com/library/nous-hermes2:10.7b-solar-q4_K_M) | Ролевые чаты | 6,46 ГБ |
| [MythoMax L2 13B](https://ollama.com/nollama/mythomax-l2-13b:Q4_K_M) | Альтернативная модель диалогов | 7,87 ГБ |

Для начала хватит Qwen2.5 7B. Добавьте Qwen2.5-VL, если хотите составлять промпты по изображениям. За место хранения отвечает **сервер Ollama**, поэтому запустите его с нужными переменными до выполнения `pull`.

### Первое окно PowerShell — локальный сервер

Studio и другие экземпляры Ollama должны быть закрыты.

```powershell
Set-Location D:\LocalAIStudio
$root = (Get-Location).Path
$env:OLLAMA_MODELS = Join-Path $root 'models\ollama'
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
$env:USERPROFILE = Join-Path $root 'studio-data\cache\ollama-profile'
New-Item -ItemType Directory -Force -Path $env:OLLAMA_MODELS,$env:USERPROFILE | Out-Null
.\engines\Ollama\ollama.exe serve
```

Оставьте это окно открытым. Если сервер сообщил, что порт занят, остановите другой экземпляр Ollama и повторите запуск. Переменные действуют только в этом окне и запущенных из него процессах.

### Второе окно PowerShell — загрузка и проверка

```powershell
Set-Location D:\LocalAIStudio
$env:OLLAMA_HOST = '127.0.0.1:11434'
.\engines\Ollama\ollama.exe pull qwen2.5:7b
.\engines\Ollama\ollama.exe pull qwen2.5vl:3b
.\engines\Ollama\ollama.exe list
```

По желанию установите одну или обе дополнительные модели в том же окне.

```powershell
.\engines\Ollama\ollama.exe pull nous-hermes2:10.7b-solar-q4_K_M
.\engines\Ollama\ollama.exe pull nollama/mythomax-l2-13b:Q4_K_M
.\engines\Ollama\ollama.exe list
Get-ChildItem .\models\ollama
```

В каталоге должны появиться `blobs` и `manifests`. После загрузки нажмите **Ctrl+C** в первом окне и закройте его. В дальнейшем сервер будет запускать Studio.

## 8. Запустите и настройте приложение

Для готовой сборки откройте `LocalAIStudio.exe`. Для исходников используйте `Start-Studio.cmd` или команду из корня проекта.

```powershell
Set-Location D:\LocalAIStudio
.\.venv\Scripts\python.exe main.py
```

На первом запуске нажмите **Открыть настройки**. Начальная диагностика может показать отключённые движки до завершения мастера. Проверьте значения и нажмите **Сохранить**.

| Параметр | Значение |
|---|---|
| Адрес ComfyUI | `http://127.0.0.1:8188` |
| Адрес Ollama | `http://127.0.0.1:11434` |
| Каталог ComfyUI | `D:\LocalAIStudio\engines\ComfyUI` |
| Исполняемый файл Ollama | `D:\LocalAIStudio\engines\Ollama\ollama.exe` |
| Модели ComfyUI | `D:\LocalAIStudio\models` |
| Модели Ollama | `D:\LocalAIStudio\models\ollama` |
| Текстовая модель | `qwen2.5:7b` |
| Vision-модель | `qwen2.5vl:3b`, если установлена |
| Контекст чата | 8192 токена |
| Автозапуск движков | Включён |

Если движки ещё не запустились, нажмите **Запустить движки**. Дождитесь загрузки и нажмите **Проверить движки**. В генераторе должны появиться имена установленных моделей.

## 9. Создайте первое изображение

Откройте **Генерация → Базовый** и выберите `ponyDiffusionV6XL.safetensors`. В расширенной вкладке нажмите **Параметры модели**. Первый тест проведите без LoRA, без второго прохода и с одним кадром в пакете.

| Параметр | 6 ГБ VRAM | 8 ГБ VRAM | 12–16 ГБ VRAM |
|---|---:|---:|---:|
| Разрешение | 768 × 768 | 832 × 1216 | 1024 × 1024 |
| Шаги | 20 | 25 | 30 |
| CFG | 5,5 | 5,5 | 6 |
| Кадров в пакете | 1 | 1 | 1 |
| Low VRAM | Вкл. | Вкл. | По необходимости |
| Ollama на CPU | Вкл. | Вкл. | По необходимости |

Для Pony можно начать с `dpmpp_2m`, `karras`, seed `-1` и встроенного VAE. Если меняли режим устройства, перезапустите Studio.

Введите описание сцены, например:

> Взрослая девушка с белыми волосами стоит на балконе футуристического города. Ночное небо, неоновые огни, аниме-иллюстрация.

1. Нажмите **Составить промпт**. Проверьте, что появились английские теги.
2. Нажмите **Сгенерировать**. Дождитесь кадра и откройте галерею.
3. Если установлена vision-модель, нажмите **Проверить кадр**. Для анализа своей картинки используйте **Изображение → промпт**.

При отсутствии текстовой модели можно проверить ComfyUI отдельно. Введите в позитивный промпт `anime landscape, mountain lake, sunrise, soft clouds` и нажмите **Сгенерировать**.

## 10. Установите LoRA и настройте автоподбор

Скачивайте веса в формате `.safetensors` с [Civitai](https://civitai.com/) или [Hugging Face](https://huggingface.co/models). Перед загрузкой проверьте базовую модель, рекомендованную силу, триггеры и условия использования в карточке автора.

| Основная модель | Что искать |
|---|---|
| Pony Diffusion | Pony, PDXL |
| Animagine XL | LoRA для Animagine XL |
| JANKUN | NoobAI с совместимостью V-Pred |
| SDXL Base | SDXL 1.0 |
| HD-19 | SD 1.5 |

**Anima и Animagine — разные семейства.** Распознавание имени LoRA не устанавливает нужный checkpoint и не гарантирует поддержку архитектуры.

1. Добавьте веса через **Настройки → Стартовая интеграция → LoRA** или вручную скопируйте файл в `models\loras`. Можно использовать подпапки для семейств.
2. Откройте **Генерация → Базовый → LoRA → Обновить список**.
3. Выберите подходящий файл. Если семейство неизвестно, проверьте раздел **Показать без данных о совместимости**.
4. В **Расширенный → Сила LoRA** задайте значения Model и CLIP по карточке автора. Если рекомендаций нет, попробуйте 0,7 для обоих и сравните результат при одинаковом seed.
5. Для автоматического подключения включите **Автоподбор по сцене**. В разделе **Теги автоподбора** укажите слова, по которым Studio должна распознать нужную LoRA. В поле **Добавлять в промпт при подключении** задайте триггер автора.

Для точной настройки можно положить рядом с `WinterStyle_Pony.safetensors` файл `WinterStyle_Pony.studio.json` в UTF-8. Пример с условным триггером:

```json
{
  "base": "pony",
  "checkpoints": ["ponyDiffusionV6XL.safetensors"],
  "aliases": ["зимний стиль", "зимняя атмосфера", "winter style"],
  "trigger": "winter_style"
}
```

Замените триггер на реальное слово вызова. Поле `checkpoints` необязательно. Уберите его, если правило должно действовать для всего семейства. После изменений обновите список. Studio автоматически выбирает до двух LoRA. Частые теги обучения служат подсказками и могут отличаться от настоящих триггеров.

## 11. Настройте чат и перенос истории

В разделе **Ролевой чат** создайте диалог. Выберите установленную модель, например Qwen или Nous Hermes. Опишите персонажа и мир, сохраните контекст и отправьте сообщение. Кнопка **Передать промпт** перенесёт описание сцены в генератор.

Studio хранит историю без ограничения по числу сообщений. Интерфейс показывает по 80 реплик, для запроса отбирается до 128 последних сообщений в пределах доступного контекста модели. Начните с 8192 токенов.

**Начиная с версии 0.6.3** кнопка **Экспорт JSON** сохраняет всю переписку, название, контекст, память и имена модели и персонажа. **Импорт JSON** открывает отдельный диалог. Файл содержит личную переписку открытым текстом. Веса и карточки передаются отдельно.

При запуске активен SFW. Ромб **◇** или **Ctrl+Shift+F9** переключает рабочее пространство на 18+. История и галерея разделены. Файл истории Studio импортируйте в том же режиме, в котором его сохранили.

## 12. Найдите данные и сделайте резервную копию

Все пути ниже указаны относительно корня Studio при стандартной установке.

| Данные | Путь |
|---|---|
| Настройки | `studio-data\settings.yaml` |
| Интерфейс и память диалогов | `studio-data\interface.ini` |
| Чаты SFW | `studio-data\library.sfw.roleplay.sqlite3` |
| Чаты 18+ | `studio-data\library.roleplay.sqlite3` |
| Галерея SFW | `studio-data\library.sfw.sqlite3` |
| Галерея 18+ | `studio-data\library.sqlite3` |
| Карточки, проекты и очереди | `studio-data\library.sfw` и `studio-data\library.18plus` |
| Изображения | `studio-data\outputs` |
| Маски | `studio-data\masks` |
| Журналы | `studio-data\logs` |

Для полного переноса своих данных закройте Studio и скопируйте `studio-data` в отдельное место. В исходном проекте также есть команда для резервной копии настроек и баз.

```powershell
Set-Location D:\LocalAIStudio
.\.venv\Scripts\python.exe scripts\backup_workspace.py
```

В `data\backups` появится ZIP. В него не входят веса, изображения и маски. Сохраните их отдельно.

## 13. Если что-то пошло не так

| Симптом | Что проверить |
|---|---|
| Не открывается интерфейс из исходников | Проверьте Node.js 22, повторите `npm.cmd --prefix frontend ci` и `npm.cmd --prefix frontend run build`. |
| ComfyUI не запускается | Проверьте оба пути из раздела 4 и журнал `studio-data\logs\comfy-process.log`. |
| Ollama недоступна | Проверьте путь к `ollama.exe`, порт 11434 и `studio-data\logs\ollama-process.log`. |
| Ollama не видит скачанные модели | Убедитесь, что в `models\ollama` есть `blobs` и `manifests`, а порт обслуживает сервер Studio. |
| Графическая модель отсутствует | Проверьте расширение и папку `models\checkpoints`. Файл `.part` ещё не готов. Нажмите **Проверить движки**. |
| LoRA отсутствует | Обновите список, сверьте семейство и проверьте файлы без данных о совместимости. |
| CUDA Out of Memory | Отключите второй проход, установите один кадр, уменьшите разрешение, включите Low VRAM и Ollama на CPU. Перезапустите Studio. |
| Вместо изображения цветной шум | Отключите LoRA, верните встроенный VAE, проверьте профиль и режим V-Pred для JANKUN. |
| Очень медленная генерация | Проверьте драйвер, сборку ComfyUI и переключатель **ComfyUI на CPU**. |
| Не работает анализ изображения | Установите `qwen2.5vl:3b` и выберите её в настройках vision-модели. |

Для проверки локальных серверов во время работы Studio выполните:

```powershell
Invoke-RestMethod 'http://127.0.0.1:8188/system_stats'
(Invoke-RestMethod 'http://127.0.0.1:11434/api/tags').models | Select-Object name
```

Первая команда должна вернуть сведения о системе и устройствах, вторая — список моделей Ollama.

## 14. Передайте комплект другому человеку

Самый простой вариант — передать установщик и эту инструкцию. Для автономного комплекта закройте Studio и подготовьте отдельную папку со следующим содержимым.

```text
LocalAIStudio-Portable\
├── LocalAIStudio.exe
├── _internal\
├── engines\
├── models\
└── INSTALL.ru.md
```

Проверьте совместимость движков с видеокартой получателя и разрешение на распространение каждого компонента и весов. Если модель нельзя передавать, оставьте ссылку на её карточку для самостоятельной загрузки.

**Не передавайте `studio-data`, `data`, личные JSON-экспорты и резервные копии.** Новая Studio создаст чистое рабочее пространство. После распаковки в доступную для записи папку получателю достаточно открыть `LocalAIStudio.exe` и проверить движки.

Дополнительные материалы проекта — [README](https://github.com/S0Luten/AI_Soft_Dev/blob/main/README.md) и [справочник моделей](https://github.com/S0Luten/AI_Soft_Dev/blob/main/MODELS.md).
