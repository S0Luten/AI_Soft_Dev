# Changelog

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
