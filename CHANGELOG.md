# Changelog

## 2.0.1 · Композиция, свет и коррекция

- В конструкторе сцен можно перемещать и растягивать зоны мышкой, менять силу каждой подсказки и сохранять разметку вместе со сценой.
- В редакторе поз появились готовые положения тела, отражение скелета и настройки силы и длительности ControlNet.
- Для правки лица, волос, кистей, одежды, фона или предмета можно задать отдельное описание. Область изменения задаётся маской.
- Генератор предлагает освещение по описанию и предупреждает о сильном шуме, заливке и потере деталей в светах или тенях.

Для Windows x64 скачайте `LocalAIStudio_Setup_v2.0.1_x64.exe`. Перед обновлением сохраните резервную копию проектов, закройте Studio и укажите прежнюю папку. Веса OpenPose в комплект не входят. Для управления позой потребуется совместимая с checkpoint модель в `models/controlnet` или в папке `controlnet` выбранного каталога моделей.

[Инструкция по установке](https://github.com/S0Luten/AI_Soft_Dev/blob/v2.0.1/docs/INSTALL.ru.md)

## 2.0.0 · Персонажи и сцены

- Конструктор сцен поддерживает 2–6 областей ComfyUI с отдельными описаниями. Одна обычная генерация использует один проход. Совпадение внешности зависит от модели.
- В чате появились карточка мира, цели, манера речи, перспектива, регулировка инициативы, продолжение по лимиту и перенос сцены в конструктор.
- Оценки кадров сохраняются локально. После пяти оценок модели Studio показывает сочетания параметров, разрешений и LoRA, встречавшиеся минимум в трёх удачных кадрах.
- В редакторе появилась опциональная коррекция небольших деталей по маске. На главной странице доступны замер памяти и выгрузка свободного движка ComfyUI.

### Установка Windows x64

Скачайте `LocalAIStudio_Setup_v2.0.0_x64.exe`. Для обновления сначала сохраните резервную копию проектов и истории, закройте Studio и укажите прежнюю папку. Для новой установки можно выбрать загрузку llama.cpp, ComfyUI и зависимостей Anima. Главные модели устанавливаются отдельно.

[Инструкция и расположение моделей](https://github.com/S0Luten/AI_Soft_Dev/blob/v2.0.0/docs/INSTALL.ru.md)

## 1.1.0 · Память диалогов и генерация

- В ролевом чате появились поиск по истории текущего диалога, редактируемое резюме, оценка контекста и настройка длины ответа.
- Конструктор сцен поддерживает до шести персонажей. Добавлены поиск по тематикам, библиотека образов и профили генерации.
- Для локальной коррекции лиц и кистей можно выбрать силу и ручную маску. Исправлено распознавание моделей увеличения в ComfyUI.
- Улучшены совместимость LoRA, адаптивные негативные промпты и диагностика ошибок чата.

Скачайте `LocalAIStudio_Setup_v1.1.0_x64.exe` для Windows x64. При установке можно выбрать загрузку llama.cpp, ComfyUI и зависимостей Anima. Основные модели добавьте отдельно. При обновлении закройте Studio и выберите действующую папку установки. Перед обновлением сохраните резервную копию проектов и истории чатов.

## 1.0.0

- Восстановление параметров кадра, проверка недостающих файлов, оценки и наборы LoRA.
- История промптов, подсветка конфликтов и распознавание архитектуры Safetensors.
- Память сцены, продолжение ответа и закрепление реплик в ролевом чате.
- Обзор, поиск Ctrl+K, масштаб интерфейса и настройка меню.
- Управление дисковым пространством, мониторинг по запросу и опциональная выгрузка моделей.

## 0.10.3

- Полная офлайн-сборка для NVIDIA с ComfyUI, встроенным Python и llama.cpp. Модели добавляются отдельно в models/checkpoints и models/gguf. Лёгкая сборка содержит только Studio.
- Прямое использование одиночного GGUF в чате, составлении и проверке промпта.

## 0.10.2

- Приложение переименовано в Sad0Loje SoftDev. Сохранены AppId, имена исполняемых файлов и совместимость данных.
- Оформление заголовка Windows и отдельное разрешение на интернет-справку.

## 0.10.0

- Редактирование сообщений и повтор последнего ответа в текущем чате. Лорбук использует строки «ключ = > событие».
- Плитки разделов, порядок тегов, закрепление, отмена правки, режим Zen, темы, сравнение миниатюр.
- Контроль однотонных кадров, подсказка VRAM, оценка времени по checkpoint, режимы анализа, маски лица и кистей.
- Экспорт рабочей копии без личной истории через scripts/Export-Studio.ps1. Режим локальных сервисов.

## 0.9.19

Добавлен контрольный кадр без LoRA. Анализ референса учитывает откровенный режим и согласует описание с визуальными тегами.

## 0.9.18

Упрощён экран генерации. Компактный выбор стиля, очистка рядом с полями и действия по готовности кадра.

## 0.9.17

Добавлены профили рендера, проверка конфликтов и веса тегов, история и похожие теги. Расширен поиск по памяти чата. Обновлены отмена очереди и каталог LoRA.

## 0.9.16

Добавлен раздел «Характер» с шестью категориями и поиском по мужским и женским формам.

## 0.9.15

Добавлены отдельные признаки комплекции и роста взрослых персонажей.

## 0.9.14

Добавлены теги adult и milf в категорию «Взрослые персонажи».

## 0.9.13

Отдельный раздел БДСМ в откровенном режиме каталога 18+.

## 0.9.12

Расширена категория «Хентай · мимика» в каталоге для взрослых.

## 0.9.11

Локальные подсказки по русским названиям и английским тегам в обоих полях промпта.

## 0.9.10

Расширены категории «Ракурс и выражение» и «Соло · позы».

## 0.9.9

Добавлены связанные выпадающие списки разделов и категорий. Поиск учитывает выбранную категорию.

## 0.9.8

Расширены обычный и взрослый каталоги. В режиме 18+ появился отдельный фильтр разделов.

## 0.9.7

Добавлены профили цветной и чёрно-белой манги, новые позы и категории для взрослых, обновлены списки тегов.

## 0.9.6

Добавлены три народа Warcraft и правила подбора LoRA Richy для Illustrious.

## 0.9.5

Добавлен тег «Женщина в центре кадра» рядом с «Мужчина в центре кадра».

## 0.9.4

Добавлены шесть групп аниме-причёсок и украшений в быстрые теги.

## 0.9.3

Светлая и тёмная темы, общий каталог тегов с поиском (Ctrl+K в базовом режиме), избранным и выбором по категориям.

## 0.9.2

Расширены группы фурри, рисовки и сцен для взрослых. Обновлён общий негативный промпт для анатомии кистей и конечностей.

## 0.9.1

Добавлены позы, ракурсы и причёски. Быстрые теги разбираются один раз при загрузке интерфейса.

## 0.9.0

- Опциональные мини-превью и IP-Adapter Plus Face SDXL, маски лица и кистей через MediaPipe на CPU по запросу.
- Один повтор после ошибки памяти с плиточным VAE, ограничение частоты проверки истории, кэш размеров Embedding.
- Редактор OpenPose, сравнение миниатюр, персональные наборы, аватары и применение профиля при смене модели.
- Поиск цитат по векторам символьных триграмм в пределах 256 сообщений.
- Осталось проверить генерацию с весами на GPU и установить совместимую OpenPose-модель. Детектор и IP-Adapter установлены отдельно в локальной копии.

## 0.8.8

Расширен каталог тегов для фэнтези, костюмов, окружения и взрослых сцен.

## 0.8.7

- Профиль NoobAI XL V-Pred, Euler и нулевой конечный SNR. Список тегов в CSV.

## 0.8.6

- Расширен каталог для взрослых, добавлены наборы сценариев и выбор эмбеддингов по модели. До трёх автоматических LoRA разных тематик с пониженной стартовой силой.
- Приоритеты проекта — изображения и текстовые диалоги. Генерация видео и звука исключена из плана.

## 0.8.5

- Восстановлены расширенные настройки. Поиск по группам тегов, общий множитель LoRA, JANKU/NoobAI, ZSA для IL и увеличенная длина ответов. Интернет-справка может искать известное имя и название произведения из локального каталога.

## 0.8.4

- Расширен каталог 18+, добавлены мужские персонажи, поиск по тегам и уточнения перевода для откровенного режима.

## 0.8.3

- В пространстве 18+ добавлены группы поз, ракурсов и жанров для взрослых персонажей. Отдельные группы для откровенного режима.

## 0.8.2

- Строгий и художественный режимы промпта, быстрые теги, подсветка совпадений и подсказка размера для известных моделей.

## 0.8.1

- Переключатель стилистики генерации и уточнение перевода описаний под профиль модели. По умолчанию стиль не задан.

## 0.8.0

- Сворачиваемое меню, история переходов и сочетания клавиш. Изменяемая ширина и порядок панелей генератора и чата, режим «Только чат».
- Цветовые акценты, избранное, примеры для графических моделей, список готовых кадров текущего сеанса.
- Перетаскивание изображений, карточек и весов с выбором назначения. Пошаговая настройка ComfyUI, SDXL и Ollama.
- В установщик включено руководство первого запуска для Windows x64.

## 0.7.2

- Удаление чата с подтверждением в React и классическом интерфейсе. При удалении последнего диалога открывается новый пустой чат.

## 0.7.1

- Запуск GGUF через отдельную llama.cpp в ролевом чате. Сеанс закрывается после ответа.
- Менеджер загрузки выбранных текстовых моделей через локальную Ollama. Подсказка по VRAM.
- Мониторинг памяти Windows и первой NVIDIA через nvidia-smi. Общая очередь для GPU-чата и рендера ComfyUI.

## 0.7.0

- Резюме событий, отношений и эмоций в SQLite по чатам. Отдельный выбор CPU для каждого диалога.
- Группа с выбором говорящего, личными заметками и переносом состава в JSON. Общая история доступна всем участникам.
- Иллюстрация текущего диалога с внешностью из карточки и проверкой LoRA. Обложки LoRA из предпросмотра хранятся отдельно в каждом режиме.
- В режиме 18+ автоматический выбор установленной hydra-rp-ru:latest. Ручной выбор имеет приоритет.

## 0.6.5

- Поддержка отдельных компонентов Anima, восстановление привязки карточек и импорт SillyTavern PNG.
- Обновлены инструкции vision-модели для описания видимых деталей.

## 0.6.4

- Настройки → Стартовая интеграция. Системный выбор папок и файлов для ComfyUI Portable, Ollama, checkpoint, LoRA и дополнительных моделей. Копирование в фоне с отменой и пропуском существующих файлов.
- Добавлены перенос библиотеки Ollama и регистрация одиночного GGUF через локальный сервер, запущенный Studio.

## 0.6.3

- В ролевом чате появились экспорт всей истории и памяти в JSON и импорт JSON/JSONL в отдельный диалог. При переносе истории Studio проверяет режим рабочего пространства.

## 0.6.2

- Распознавание Anima, Illustrious, PDXL, ILXL, полных моделей, некоторых схем LoKr и старых весов SD 1.x. Подсказки из статистики обучения, пользовательский триггер и фоновое чтение списка при обновлении.

- Сверка готового кадра с описанием через Ollama, резервная копия настроек и SQLite из командной строки.

## 0.6.1

- Фильтрация LoRA по семейству и разрешённым checkpoint, триггеры из метаданных, поиск и свои теги.
- Потоковые ответы, постраничная история без удаления старых сообщений, названия, поиск, ветки, книга мира, групповой контекст и импорт SillyTavern JSON.
- Маска кистью, региональные описания, второй проход, ControlNet с готовой картой, четыре варианта, сетка миниатюр и чистый PNG.

## 0.6.0

- Добавлены раздельные рабочие пространства SFW и 18+, карточки персонажей, серии, восстановление очереди, предпроверка и инспектор промпта.
- Добавлены локальный ZIP-экспорт выбранных кадров, рецепта, карточек, чата и весов, а также импорт с проверкой режима проекта.

## 0.5.4

- Добавлен локальный автоподбор LoRA по описанию и позитивному промпту с проверкой семейства модели и ручным отключением.

## 0.5.3

- Генератор подстраивает предпросмотр под высоту окна. Кнопки остаются видимыми, а длинные настройки прокручиваются внутри редактора.
- Установщик Windows включает локальную инструкцию по подключению движков и моделей.

## 0.5.2

- Add an opt-in Wikipedia reference panel for prompt composition and roleplay. Send only the separately entered query to Wikipedia and attach only selected extracts to the local request.

## 0.5.1

- Transfer both prompts from chat and image analysis directly to the basic generator.
- Add checkpoint selection to Advanced and quick LoRA selection to Basic.
- Support creating additional chats, retain up to 1000 messages per chat, and use the selected model's context limit.

## 0.5.0

- Add a local React interface for generation, roleplay, models, gallery, editor and settings.
- Apply checkpoint-aware positive and negative prompt defaults and prefer anime styling.
- Keep the latest scene details across turns and fix the requested Russian glossary translation.

## 0.4.1

- Use checkpoint-specific instructions and response schemas for prompts from text, roleplay and images.
- Keep checkpoint-specific quality tags with their own model families and flag automatic prompts after a checkpoint family change.

## 0.4.0

- Split generation into Basic and Advanced tabs with shared settings and controls.
- Add direct access to the LoRA folder and per-session adult rating controls for Pony and Animagine.

## 0.3.2

- Apply Animagine XL rating tags to generated prompts according to the active mode and scene.

## 0.3.1

- Add persistent checkpoint and prompt model selectors and a separate model selector per roleplay chat.
- Add generation presets and prompt profiles for JANKUN V-Pred and Hentai Diffusion.

## 0.3.0

- Add three persistent roleplay chats with character notes and prompt extraction.
- Format prompts for the selected checkpoint and preserve the supplied scene details.
- Prefer Pony Diffusion V6 XL when installed and use Nous Hermes 2 SOLAR for roleplay.
- Use the checkpoint VAE when saved recipes contain the ComfyUI `pixel_space` placeholder.

## 0.2.3

- Expand the contextual slang dictionary and match common inflected forms and multiword expressions.

## 0.2.2

- Improve context-aware translation of Russian slang and English loanwords, and add an offline dictionary in the adult art discussion dialog.

## 0.2.1

- Add a local discussion dialog for sexuality, consent, relationships and adult themes in art.
- Show a neutral visual description separately from editable generation prompts in image-to-prompt.

## 0.2.0

- Restyle the desktop UI and add a persistent light/dark switch. New workspaces start in light mode.
- Keep engines, models, settings, cache and generation history beside the app by default. Relative paths support moving a portable workspace.
- Document the tested local SDXL and Ollama installation, model locations and download commands.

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
