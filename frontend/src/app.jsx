import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./studio.css";

const pages = {
  generation: "Генерация", roleplay: "Ролевой чат", models: "Модели",
  gallery: "Галерея", editor: "Редактор", settings: "Настройки",
  web: "Интернет-справка",
  project: "Проект",
};
const generationStatus = {
  QUEUED: "В очереди", GENERATING_IMAGE: "Генерация изображения", DOWNLOADING: "Получение результата",
};

function useStudio() {
  const [snapshot, setSnapshot] = useState(null);
  const bridge = useRef(null);
  const pending = useRef(0);
  useEffect(() => {
    let active = true;
    let interval;
    if (!window.qt || !window.QWebChannel) return undefined;
    new window.QWebChannel(window.qt.webChannelTransport, (channel) => {
      if (!active) return;
      bridge.current = channel.objects.studio;
      const refresh = () => {
        if (!pending.current) bridge.current.state((raw) => {
          if (active && raw && !pending.current) setSnapshot(JSON.parse(raw));
        });
      };
      refresh();
      interval = setInterval(refresh, 520);
    });
    return () => { active = false; clearInterval(interval); };
  }, []);

  function send(action, value = null, optimistic) {
    if (!bridge.current) return;
    if (optimistic) setSnapshot(optimistic);
    pending.current++;
    bridge.current.dispatch(action, JSON.stringify(value), (raw) => {
      pending.current--;
      if (!pending.current && raw) setSnapshot(JSON.parse(raw));
    });
  }
  function field(key, value) {
    send("field", [key, value], (current) => Object.hasOwn(current.fields, key)
      ? { ...current, fields: { ...current.fields, [key]: value } }
      : { ...current, [key]: value });
  }
  function chat(slot, action, value = "") {
    const optimistic = action==="private" ? (current)=>({...current,chats:current.chats.map(entry=>entry.slot!==slot ? entry :
      {...entry,cast:{...entry.cast,notes:{...entry.cast.notes,[entry.cast.speaker]:value}}})}) : ["draft", "context", "model"].includes(action) ? (current) => ({
      ...current,
      chats: current.chats.map((entry) => entry.slot === slot ? { ...entry, [action]: value } : entry),
    }) : undefined;
    send("chat", [slot, action, value], optimistic);
  }
  function preference(raw,fallback){
    try {const value=JSON.parse(raw);return value && typeof value==="object" && Array.isArray(value)===Array.isArray(fallback)?value:fallback;}
    catch {return fallback;}
  }
  const layout=preference(snapshot?.layout,{});
  const stars=preference(snapshot?.stars,[]);
  function save(changes) {
    const next={...layout,...changes};
    send("layout",next,current=>({...current,layout:JSON.stringify(next)}));
  }
  function star(id) {
    const next=stars.includes(id)?stars.filter(item=>item!==id):[...stars,id];
    send("stars",next,current=>({...current,stars:JSON.stringify(next)}));
  }
  function ranked(list,kind) {
    return [...list].sort((a,b)=>Number(stars.includes(kind+b))-Number(stars.includes(kind+a)));
  }
  return { snapshot, send, field, chat, bridge, layout, save, stars, star, ranked };
}

function Select({ label, value, options, onChange, blank }) {
  return <label className="select-field">
    <span>{label}</span>
    <select value={value ?? ""} onChange={(event) => onChange(event.target.value)}>
      {blank && <option value="">{blank}</option>}
      {options.map((entry) => {
        const [title, key] = Array.isArray(entry) ? entry : [entry, entry];
        return <option key={key} value={key}>{title || "Из checkpoint"}</option>;
      })}
    </select>
  </label>;
}

function TextBox({ label, value, onChange, placeholder, rows = 4, disabled = false }) {
  return <label className="text-field">
    <span>{label}</span>
    <textarea rows={rows} value={value ?? ""} placeholder={placeholder} disabled={disabled}
      onChange={(event) => onChange(event.target.value)} />
  </label>;
}

function Toggle({ label, checked, onChange }) {
  return <label className="check"><input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />{label}</label>;
}

function Star({studio,id}) {
  const active=studio.stars.includes(id);
  const title=active?"Убрать из избранного":"В избранное";
  return <button className="star" title={title} aria-label={title} aria-pressed={active} onClick={()=>studio.star(id)}>{active?"★":"☆"}</button>;
}

function Divider({studio,kind}) {
  const start=kind==="generate"?45:30;
  const key=kind+"Width", flip=kind+"Flip";
  const value=studio.layout[key] || start;
  const clamp=x=>Math.max(25,Math.min(68,Math.round(x)));
  function move(e) {
    if(!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const grid=e.currentTarget.parentElement;
    const rect=grid.getBoundingClientRect();
    const x=(e.clientX-rect.left)*100/rect.width;
    grid.style.setProperty("--first",clamp(studio.layout[flip]?100-x:x)+"%");
  }
  return <div className="divider" tabIndex={0} role="separator" aria-label="Ширина панели" aria-orientation="vertical" aria-valuenow={value} aria-valuemin={25} aria-valuemax={68}
    title="Перетащите для изменения ширины · двойной щелчок для сброса"
    onPointerDown={e=>e.currentTarget.setPointerCapture(e.pointerId)} onPointerMove={move}
    onPointerUp={e=>{move(e);studio.save({[key]:parseInt(e.currentTarget.parentElement.style.getPropertyValue("--first"))||start})}}
    onDoubleClick={e=>{e.currentTarget.parentElement.style.setProperty("--first",start+"%");studio.save({[key]:start})}}
    onKeyDown={e=>{if(["ArrowLeft","ArrowRight"].includes(e.key)){e.preventDefault();studio.save({[key]:clamp(value+(e.key==="ArrowLeft"?-2:2)*(studio.layout[flip]?-1:1))})}}}/>;
}

function SwitchPanels({studio,kind}) {
  const key=kind+"Flip";
  const flip=()=>studio.save({[key]:!studio.layout[key]});
  return <button className="swap" title="Поменять панели местами или перетащить в соседнюю панель" aria-label="Поменять панели местами" draggable onDragStart={e=>e.dataTransfer.setData("text/x-studio-panel",kind)} onClick={flip}>⇄</button>;
}

function panelProps(studio,kind) {
  const flipped=studio.layout[kind+"Flip"];
  return {"data-flip":!!flipped,style:{"--first":(studio.layout[kind+"Width"]||(kind==="chat"?30:45))+"%"},
    onDragOver:e=>{if(e.dataTransfer.types.includes("text/x-studio-panel"))e.preventDefault()},
    onDrop:e=>{if(e.dataTransfer.getData("text/x-studio-panel")===kind){e.preventDefault();studio.save({[kind+"Flip"]:!flipped})}}};
}

function LoraPicker({ data, send, bridge, studio }) {
  const [tiles,setTiles] = useState(false);
  const [query, setQuery] = useState("");
  const [unknown, setUnknown] = useState(false);
  const automatic = new Map(data.autoMatches.map((match) => [match.lora.name, match]));
  const enabled = new Set(data.loras.filter((item) => item.enabled).map((item) => item.name));
  for (const name of automatic.keys()) enabled.add(name);
  const triggers = new Map(data.loras.map((item) => [item.name, item.trigger]));
  const tags = new Map(data.loras.map((item) => [item.name, item.tags]));
  const selectable = data.loraCatalog.filter((item) => item.compatible || (!item.family && !item.restricted));
  const active = selectable.filter((item) => enabled.has(item.name));
  const visible = selectable.filter((item) => (item.compatible || unknown || enabled.has(item.name)) &&
    [item.name, triggers.get(item.name) || item.trigger, ...item.aliases, tags.get(item.name)].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  const unverified = selectable.length - data.availableLoras.length;
  return <details className="lora-picker">
    <summary>LoRA{active.length ? " · " + active.length : ""}{automatic.size > 0 && <span className="lora-auto-mark">авто {automatic.size}</span>}</summary>
    <div className="flow">
      <Toggle label="Автоподбор по сцене" checked={data.autoLora} onChange={(value) => send("auto_lora", value)} />
      <p className="muted">{data.checkpointProfile} · подходит {data.availableLoras.length}</p>
      {unverified > 0 && <Toggle label={"Показать без данных о совместимости · " + unverified} checked={unknown} onChange={setUnknown} />}
      {selectable.length > 0 && <input type="search" aria-label="Поиск LoRA" placeholder="Имя, тег или триггер" value={query} onChange={(e) => setQuery(e.target.value)} />}
      <Toggle label="Каталог с обложками" checked={tiles} onChange={setTiles}/>
      <div className={tiles ? "cover-grid" : "flow"}>
      {[...visible].sort((a,b)=>Number(studio.stars.includes("lora:"+b.name))-Number(studio.stars.includes("lora:"+a.name))).map((item) => {
        const match = automatic.get(item.name);
        const trigger = triggers.get(item.name) || item.trigger;
        return <div className="adapter-row" key={item.name}>
          {tiles && <>
            <Thumbnail key={data.adult+item.name+item.coverVersion} bridge={bridge} id={"cover:"+Number(data.adult)+":"+item.coverVersion+":"+item.name}/>
            <button disabled={!data.preview} title="Назначить текущее изображение обложкой этой LoRA в выбранном режиме" onClick={()=>send("cover",item.name)}>Взять из предпросмотра</button>
          </>}
          <div className="row-star"><Star studio={studio} id={"lora:"+item.name}/><Toggle label={item.name} checked={enabled.has(item.name)} onChange={(v) => send("lora", [item.name, "enabled", v])} /></div>
          <small>{item.compatible ? [item.family,item.source].filter(Boolean).join(" · ") : "Семейство неизвестно"}{match && " · авто по «" + match.alias + "»"}{trigger && " · триггер " + trigger}</small>
          {item.compatible && <details><summary>Теги автоподбора</summary>
            <small>{[...new Set(item.aliases.filter(Boolean))].join(" · ") || "Нет встроенных тегов"}</small>
            {item.suggestions.length>0 && <><p className="muted">Частые теги обучения. Нажмите, чтобы добавить в автоподбор.</p>
              <div className="inline">{item.suggestions.map((tag) => {
                const list=(tags.get(item.name)||"").split(",").map(t=>t.trim()).filter(Boolean);
                const chosen=list.includes(tag);
                return <button key={tag} aria-pressed={chosen} onClick={() => send("lora",[item.name,"tags",(chosen ? list.filter(t=>t!==tag) : [...list,tag]).join(", ")])}>{chosen ? "✓ " : "+ "}{tag}</button>;
              })}</div></>}
            <label className="text-field"><span>Добавлять в промпт при подключении</span>
              <input maxLength={240} placeholder={item.trigger || "Триггер из карточки LoRA"} defaultValue={triggers.get(item.name)||""} onBlur={(e) => send("lora",[item.name,"trigger",e.target.value.trim()])} />
            </label>
            <input key={tags.get(item.name)} aria-label={"Теги · " + item.name} maxLength={500} placeholder="Свои теги через запятую" defaultValue={tags.get(item.name) || ""} onBlur={(e) => send("lora", [item.name,"tags",e.target.value.trim()])} />
          </details>}
        </div>;
      })}
      </div>
      {!visible.length && <p className="muted">{query ? "Совпадений нет" : "Добавь LoRA для выбранной модели и обнови список."}</p>}
      {enabled.size > active.length && <p className="muted">Отключено для этой модели · {enabled.size - active.length}</p>}
      <div className="inline">
        <button onClick={() => send("lora_folder")}>Папка LoRA</button>
        <button onClick={() => send("discover")}>Обновить список</button>
      </div>
    </div>
  </details>;
}

function LoraStrength({ data, send }) {
  const enabled = [...data.loras.filter((lora) => lora.enabled && data.loraCatalog.some((item) => item.name === lora.name && (item.compatible || (!item.family && !item.restricted)))), ...data.autoMatches.map(({ lora }) => lora)];
  if (!enabled.length) return null;
  return <section className="flow">
    <h2>Сила LoRA</h2>
    {enabled.map((lora) => <div key={lora.name} className="flow">
      <p className="muted">{lora.name}</p>
      <div className="grid-pair">
        {[["strength_model", "Model"], ["strength_clip", "CLIP"]].map(([key, label]) => (
          <label className="select-field" key={key}><span>{label}</span>
            <input aria-label={label + " · " + lora.name} type="number" step="0.05"
              min="-10" max="10" defaultValue={lora[key]} onInput={(e) => {
                if (e.target.value && e.target.validity.valid) send("lora", [lora.name,key,Number(e.target.value)]);
              }} onBlur={(e) => {
                if (e.target.value !== "" && e.target.validity.valid) {
                  send("lora", [lora.name, key, Number(e.target.value)]);
                } else e.target.value = lora[key];
              }} />
          </label>
        ))}
      </div>
    </div>)}
  </section>;
}

function PromptInspection({ inspection, send }) {
  if (!inspection) return null;
  const { trace, source, offered, submitted, check, audit, auditBusy } = inspection;
  const split = (value) => [...new Set((value || "").split(",").map((part) => part.trim()).filter(Boolean))];
  const difference = (first, second) => first.filter((part) => !second.some((item) => item.toLowerCase() === part.toLowerCase()));
  const raw = trace?.raw ? split(trace.raw[0]) : [];
  const prepared = split(offered?.positive);
  const added = raw.length ? difference(prepared, raw) : [];
  const removed = raw.length ? difference(raw, prepared) : [];
  return <details className="lora-picker inspector">
    <summary>Инспектор промпта и предпроверка</summary>
    <div className="flow">
      <div className="inline">
        <button disabled={!offered} onClick={() => send("preflight")}>Проверить настройки в ComfyUI</button>
        <button disabled={!offered || !source.trim() || auditBusy} onClick={() => send("audit_prompt")}>{auditBusy ? "Сверяю…" : "Сверить со сценой через Ollama"}</button>
      </div>
      {check && <div className="flow" aria-live="polite">
        <p><strong>{check.errors.length ? "Есть ошибки" : "Workflow проверен по каталогу ComfyUI"}</strong></p>
        {[...check.errors, ...check.warnings].map((message) => <p className="muted" key={message}>{message}</p>)}
      </div>}
      {source && <div><h2>Исходное описание</h2><p className="preserve-lines">{source}</p></div>}
      {trace?.raw && <div><h2>Ответ LLM до обработки</h2><p>{trace.raw[0]}</p>{trace.raw[1] && <p className="muted">Negative · {trace.raw[1]}</p>}</div>}
      {added.length > 0 && <p><strong>Добавлено или отредактировано</strong> · {added.join(", ")}</p>}
      {removed.length > 0 && <p><strong>Убрано или заменено</strong> · {removed.join(", ")}</p>}
      {audit && <div className="flow inspect-recipe">
        <h2>Возможные расхождения по оценке Ollama</h2>
        {!Object.values(audit).some((items) => items.length) && <p>Явных расхождений не найдено.</p>}
        {[["missing", "Пропущено"], ["added", "Придумано"], ["conflicts", "Противоречит сцене"]].map(([key, title]) =>
          audit[key].length > 0 && <div key={key}><strong>{title}</strong><ul>{audit[key].map((item, index) => <li key={index}>{item}</li>)}</ul></div>
        )}
      </div>}
      {[["Текущий промпт для ComfyUI", offered], ["Последнее отправленное задание", submitted]].map(([label, recipe]) => recipe &&
        <div className="flow inspect-recipe" key={label}>
          <h2>{label}</h2><p>{recipe.positive}</p><p className="muted">Negative · {recipe.negative || "—"}</p>
          <p className="muted">{recipe.checkpoint} · {recipe.vae || "VAE из checkpoint"} · {recipe.width} × {recipe.height}{recipe.seed >= 0 && " · seed " + recipe.seed}</p>
          {recipe.loras.filter((lora) => lora.enabled).map((lora) => <p className="muted" key={lora.name}>{lora.name} · Model {lora.strength_model} · CLIP {lora.strength_clip}</p>)}
        </div>)}
    </div>
  </details>;
}

function ParameterHelp({ entries, children }) {
  return <details className="lora-picker"><summary>Справка и рекомендации</summary>
    <div className="flow">
      {children}
      <dl className="parameter-help">
        {entries.map(([term, explanation]) => <div key={term}><dt>{term}</dt><dd>{explanation}</dd></div>)}
      </dl>
    </div>
  </details>;
}

function RenderOptions({ data, send, field }) {
  const preset = data.generationPreset;
  const numbers = [
    ["width", "Ширина", 8], ["height", "Высота", 8], ["steps", "Шаги", 1],
    ["cfg", "CFG", 0.1], ["batch_size", "Кадров в пакете", 1],
    ["batch_count", "Пакетов", 1], ["denoise", "Denoise", 0.01],
  ];
  return <section className="editor flow">
    <h2>Графическая модель и рендер</h2>
    <ParameterHelp entries={[
      ["Checkpoint", "Графическая модель задаёт базовый стиль, сильные стороны, подходящий размер кадра и совместимость LoRA. Выбирай LoRA, обученную для того же семейства."],
      ["Текстовая модель, стиль и формат тегов", "Ollama переводит описание в промпт. Стиль задаёт художественное направление. Формат тегов просит короткие признаки через запятую. У Pony и Animagine свои профили тегов."],
      ["Positive и negative prompt", "В positive указывай, что должно быть в кадре. В negative — что исключить. Если модель изменила одежду, позу или место, сравни описание и итог в инспекторе."],
      ["Ширина и высота", "Определяют пропорции кадра и влияют на расход видеопамяти. При ошибке памяти оставь один кадр в пакете и уменьши разрешение."],
      ["Шаги и CFG", "Шаги задают число итераций и влияют на время. CFG задаёт силу следования промпту. Слишком высокий CFG может усилить контраст и артефакты. Сравнивай изменения на одном seed."],
      ["Sampler и Scheduler", "Sampler определяет метод построения изображения. Scheduler распределяет уровни шума по шагам. Начни с пары из пресета модели и меняй по одному параметру."],
      ["VAE", "Преобразует результат из внутреннего представления в изображение и влияет на цвет и детали. Начни с VAE из checkpoint. Если кадр выглядит как шум, проверь совместимость отдельного VAE."],
      ["Seed", "Задаёт начальный шум. −1 выбирает новое значение. «Тот же seed» запускает один кадр с текущими настройками и seed результата. Смена модели или размера может сильно изменить композицию."],
      ["Кадры в пакете и число пакетов", "Кадры в одном пакете считаются вместе и занимают больше видеопамяти. Пакеты идут последовательно. Для нескольких вариантов на ограниченной VRAM оставь один кадр и увеличь число пакетов."],
      ["Denoise", "В img2img и inpainting управляет тем, насколько сильно меняется исходник. Для лёгкой правки начни примерно с 0,25–0,35. Для генерации с нуля оставь 1."],
      ["Сила LoRA · Model и CLIP", "Model влияет на визуальный эффект, CLIP — на то, как модель воспринимает слова промпта. Бери силу из карточки LoRA. Если лицо или стиль искажаются, сначала снизь Model."],
      ["Откровенный рейтинг", "В рабочем пространстве 18+ Studio добавляет тег рейтинга для Pony и Animagine. Эффект зависит от checkpoint и промпта."],
      ["Генерировать после промпта", "Отправляет задание сразу после составления промпта из описания. Оставь выключенным, если хочешь сначала проверить текст или автоподбор LoRA."],
    ]}>
      {preset.steps ? <p><strong>Старт для {data.checkpointProfile}</strong><br />{preset.width} × {preset.height} · {preset.steps} шагов · CFG {preset.cfg} · {preset.sampler} / {preset.scheduler} · VAE из checkpoint. Кнопка «Параметры модели» применяет эти значения.</p>
        : <p>Для этой модели встроенного пресета нет. Возьми значения из её карточки и начни с одного кадра в пакете.</p>}
    </ParameterHelp>
    <Select label="Checkpoint · ComfyUI" value={data.fields.checkpoint} options={studio.ranked(data.checkpoints,"model:")} blank={data.checkpoints.length ? undefined : "Нет модели"} onChange={(v) => field("checkpoint", v)} />
    <Select label="Текстовая модель · Ollama" value={data.promptModel} options={studio.ranked(data.textModels,"text:")} blank="Из настроек Studio" onChange={(v) => field("promptModel", v)} />
    <label className="select-field"><span>Стиль</span><input value={data.style} placeholder="Аниме по умолчанию" onChange={(e) => field("style", e.target.value)} /></label>
    <div className="inline">
      <button onClick={() => send("loras")}>Настроить LoRA</button>
      <button onClick={() => send("lora_folder")}>Папка LoRA</button>
      <button onClick={() => field("preset", true)}>Параметры модели</button>
    </div>
    <LoraStrength data={data} send={send} />
    <details className="lora-picker"><summary>Композиция и второй проход{data.fields.hires > 1 ? " · ×" + data.fields.hires : ""}</summary>
      <div className="flow">
        <Select label="Увеличение с детализацией" value={data.fields.hires} options={[["Выключено",1],["×1,25",1.25],["×1,5",1.5],["×2",2]]} onChange={(v) => field("hires",Number(v))} />
        <p className="muted">Начните с ×1,25 и одного кадра. Второй проход требует больше видеопамяти. Для Inpainting отключите его.</p>
        <div className="grid-pair">{[["region_left","Слева"],["region_right","Справа"]].map(([key,title]) => <label key={key} className="text-field"><span>{title}</span><input maxLength={800} value={data.fields[key]} placeholder="Теги" onChange={(e) => field(key,e.target.value)} /></label>)}</div>
        <p className="muted">Общее описание действует на весь кадр. Здесь укажите отличия двух половин, например day и night.</p>
      </div>
    </details>
    {data.adult && <Toggle label="Откровенный рейтинг" checked={data.explicit} onChange={(v) => field("explicit", v)} />}
    <div className="grid-pair">
      {Object.entries(data.options).map(([key, options]) => <Select key={key} label={{sampler: "Sampler", scheduler: "Scheduler", vae: "VAE"}[key]} value={data.fields[key]} options={options} onChange={(v) => field(key, v)} />)}
      {numbers.map(([key, label, step]) => <label className="select-field" key={key}><span>{label}</span><input type="number" step={step} value={data.fields[key]} onChange={(e) => { if (e.target.value !== "") field(key, Number(e.target.value)); }} /></label>)}
      <label className="select-field"><span>Seed</span><input value={data.fields.seed} onChange={(e) => field("seed", e.target.value)} /></label>
      <button className="end" onClick={() => send("seed_lock")}>Фиксировать seed</button>
    </div>
    <div className="inline">
      <Toggle label="Формат тегов" checked={data.tags} onChange={(v) => field("tags", v)} />
      <Toggle label="Генерировать после промпта" checked={data.automatic} onChange={(v) => field("automatic", v)} />
    </div>
    {(data.queue.length > 0 || data.canRetry) && <details open>
      <summary>Очередь · {data.queue.length}</summary>
      {data.queue.map((task) => <div className="queue-row" key={task.id}>
        <span>{task.mode} · {task.checkpoint}</span>
        <button onClick={() => send("remove_pending", task.id)}>Убрать</button>
      </div>)}
      {data.canRetry && <button onClick={() => send("retry")}>Повторить ошибку</button>}
      {data.queuePaused && data.pending > 0 && <button onClick={() => send("resume_queue")}>Продолжить очередь</button>}
    </details>}
  </section>;
}

function Generation({ studio, goTo }) {
  const data = studio.snapshot;
  const { send, field } = studio;
  const [advanced, setAdvanced] = useState(false);
  const viewer=useRef(null);
  const [preview, setPreview] = useState("");
  useEffect(() => {
    let active = true;
    setPreview("");
    if (data.preview) studio.bridge.current?.preview((src) => { if (active) setPreview(src); });
    return () => { active = false; };
  }, [data.preview, studio.bridge]);
  const size = data.fields.width + " × " + data.fields.height;
  return <>
    <header className="page-title generation-title"><div><h1>Генерация</h1><p>{data.fields.checkpoint ? data.checkpointProfile : "Выбери модель изображения"}</p></div><div className="inline">
      {data.web.enabled && <button className="quiet" onClick={() => goTo("web")}>Источники · {data.web.count}</button>}
      <button className="quiet" onClick={() => send("image_prompt")}>Изображение → промпт</button>
    </div></header>
    <div className="split generation-split adjustable" {...panelProps(studio,"generate")}>
    <section className="panel composer">
      <div className="composer-toolbar">
        <div className="segment" aria-label="Режим настроек">
          <button aria-pressed={!advanced} onClick={() => setAdvanced(false)}>Базовый</button>
          <button aria-pressed={advanced} onClick={() => setAdvanced(true)}>Расширенный</button>
        </div>
        <button className="diamond" title={data.adult ? "Режим 18+ · Ctrl+Shift+F9" : "Режим SFW · Ctrl+Shift+F9"} aria-label="Переключить режим 18+" aria-pressed={data.adult} onClick={() => send("mode")}>{data.adult ? "◆" : "◇"}</button>
      </div>
      <div className="composer-fields" key={advanced ? "advanced" : "basic"}>
      {advanced ? <RenderOptions data={data} send={send} field={field} /> : <div className="editor flow basic-fields">
        <div className="grid-model">
          <Select label="Графическая модель · ComfyUI" value={data.fields.checkpoint} options={data.checkpoints} blank={data.checkpoints.length ? undefined : "Нет модели"} onChange={(v) => field("checkpoint", v)} />
          <Select label="Размер" value={data.resolutions.includes(size) ? size : "Пользовательский"} options={[...data.resolutions, "Пользовательский"]} onChange={(v) => v === "Пользовательский" ? setAdvanced(true) : field("resolution", v)} />
        </div>
        <LoraPicker studio={studio} data={data} send={send} bridge={studio.bridge} />
        <TextBox label="Описание сцены" placeholder="Например, аниме-портрет в свете неона" rows={3} value={data.fields.description} onChange={(v) => field("description", v)} />
        <div className="inline">
          <button disabled={data.promptBusy} onClick={() => send("compose")}>{data.promptBusy ? "Составляю…" : "Составить промпт"}</button>
          {data.adult && <button className="quiet" onClick={() => send("discuss")}>Обсудить</button>}
        </div>
        <TextBox label="Positive prompt" placeholder="Аниме, высокое качество и правильная анатомия применяются по умолчанию" value={data.fields.positive} onChange={(v) => field("positive", v)} />
        <TextBox label="Negative prompt" placeholder="Что исключить из кадра" value={data.fields.negative} onChange={(v) => field("negative", v)} rows={2} />
      </div>}
      <PromptInspection inspection={data.inspection} send={send} />
      </div>
      <footer className="compose-footer">
        <button className="primary" disabled={!data.fields.checkpoint} data-submit="true" onClick={() => send("generate")}>Сгенерировать</button>
        <button className="quiet" disabled={!data.generationBusy} onClick={() => send("cancel")}>Отмена</button>
        {data.pending > 0 && <span className="muted">В очереди {data.pending}</span>}
        {data.queuePaused && data.pending > 0 && <button onClick={() => send("resume_queue")}>Продолжить</button>}
      </footer>
    </section>
    <Divider studio={studio} kind="generate"/><section className="panel preview">
      <div className="preview-heading"><div className="inline"><SwitchPanels studio={studio} kind="generate"/><h2>Предпросмотр</h2></div>{data.details && <span>{data.details}</span>}</div>
      <div className="canvas">
        {preview ? <><img src={preview} alt="Результат генерации" title="Развернуть" onClick={()=>viewer.current.showModal()} />
          <dialog className="image-viewer" ref={viewer} onClick={()=>viewer.current.close()}>
            <img src={preview} alt="Увеличенный результат" /><button>Закрыть · Esc</button>
          </dialog></> : <div className="blank"><span aria-hidden="true">✦</span><p>{data.generationBusy ? "Генерация кадра…" : "Здесь появится изображение"}</p>{!data.checkpoints.length && !data.generationBusy && <><p className="muted">Подключите ComfyUI и основную модель</p><button className="primary" onClick={()=>send("setup_page")}>Настроить генерацию</button></>}</div>}
      </div>
      {data.generationBusy && <progress max={data.progress[1] || 1} {...(data.progress[1] ? {value: Math.max(0, data.progress[0])} : {})} />}
      {data.timing && <p className="muted">{data.timing}</p>}
      <div className="inline preview-actions">
        <button title="Четыре последовательных пакета с разными seed. Сравнить можно в галерее" disabled={!data.fields.positive.trim() || data.promptBusy} onClick={() => send("variants")}>4 варианта</button>
        <button disabled={!preview} onClick={()=>viewer.current.showModal()}>Развернуть</button>
        <button disabled={!data.preview} onClick={() => send("regenerate")}>Перегенерировать</button>
        {data.canReuseSeed && <button title="Один кадр с текущим промптом, настройками и seed результата" onClick={() => send("same_seed_variant")}>Тот же seed</button>}
        <button disabled={!data.canRefine} onClick={() => send("refine")}>Улучшить</button>
        <button title="Для публикации выберите PNG без промпта и метаданных" disabled={!data.preview} onClick={() => send("copy_image")}>Сохранить</button>
        <button disabled={!data.preview} onClick={() => send("open_image")}>Открыть</button>
        {data.canCheckFrame && <button disabled={data.inspection?.auditBusy || data.generationBusy} onClick={() => send("check_frame")}>{data.inspection?.auditBusy ? "Сверяю…" : "Проверить кадр"}</button>}
      </div>
      {data.frameReview && <p className="preserve-lines" role="status">{data.frameReview}</p>}
    </section>
    </div>
  </>;
}

function Roleplay({ studio, goTo }) {
  const slot = studio.snapshot.activeChat;
  const box = useRef(null);
  const entry = studio.snapshot.chats.find((chat) => chat.slot === slot);
  const { chat, field } = studio;
  const [editing, setEditing] = useState(null);
  const [search, setSearch] = useState("");
  const previousHeight = useRef(0);
  const [group, setGroup] = useState([]);
  useEffect(() => setGroup([]), [slot,studio.snapshot.adult]);
  const [picked, setPicked] = useState("");
  useEffect(() => setPicked(entry.character), [slot, entry.character]);
  useEffect(() => {
    if (box.current) box.current.scrollTop = box.current.scrollHeight - previousHeight.current;
    previousHeight.current = 0;
  }, [slot, entry.history.length, entry.history.at(-1)?.content, entry.partial]);
  useEffect(() => { setEditing(null); setSearch(""); }, [slot]);
  return <>
    <header className="page-title"><div><h1>Ролевой чат</h1><p>Каждый диалог хранит свой контекст</p></div><div className="inline">
      {!studio.layout.focus && <SwitchPanels studio={studio} kind="chat"/>}
      <button title="Ctrl + Shift + F" onClick={()=>studio.save({focus:!studio.layout.focus})}>{studio.layout.focus?"Показать настройки":"Только чат"}</button>
      {studio.snapshot.web.enabled && <button className="quiet" onClick={() => goTo("web")}>Источники · {studio.snapshot.web.count}</button>}
      <button className="diamond" title={studio.snapshot.adult ? "Режим 18+" : "Режим SFW"} aria-label="Переключить режим 18+" aria-pressed={studio.snapshot.adult} onClick={() => studio.send("mode")}>{studio.snapshot.adult ? "◆" : "◇"}</button>
    </div></header>
    <div className={"chat-split adjustable"+(studio.layout.focus?" focus-chat":"")} {...panelProps(studio,"chat")}>
      <section className="panel flow chat-context">
        <Select label="Диалог" value={slot} options={studio.snapshot.chats.map(({slot: id, title}) => [title || "Чат " + id, id])} onChange={(v) => chat(Number(v), "open")} />
        <label className="text-field"><span>Название</span><input key={slot} maxLength={70} defaultValue={entry.title} placeholder={"Чат " + slot} onBlur={(e) => chat(slot,"title",e.target.value)} /></label>
        <div className="grid-pair">
          <button onClick={() => studio.send("chat_create")}>Новый чат</button>
          <button disabled={entry.busy || studio.snapshot.archiveBusy} onClick={() => chat(slot,"delete",studio.snapshot.adult)}>Удалить чат</button>
        </div>
        <div className="grid-pair">
          <button disabled={entry.busy || studio.snapshot.archiveBusy} title="Открыть JSON или JSONL в новом чате" onClick={() => chat(slot,"import_json")}>Импорт JSON</button>
          <button disabled={entry.busy || studio.snapshot.archiveBusy} title="Сохранить всю переписку, контекст и память" onClick={() => chat(slot,"export_json")}>Экспорт JSON</button>
        </div>
        <small className="muted">Импорт создаёт новый чат. Экспорт сохраняет всю историю и память открытым текстом.</small>
        <Select label="Модель диалога · Ollama / llama.cpp" value={entry.model} options={entry.models} onChange={(v) => chat(slot, "model", v)} />
        <details className="lora-picker"><summary>Вычисления чата</summary>
          <div className="flow"><Toggle label="Только процессор" checked={entry.chatCpu} onChange={(v)=>chat(slot,"chatCpu",v)}/>
          <small>Отключите для ускорения на GPU. При нехватке видеопамяти во время генерации включите обратно. Настройка действует только для этого диалога.</small></div>
        </details>
        <button disabled={entry.busy} onClick={() => studio.send("import_character",slot)}>Импорт карточки PNG / JSON</button>
        {entry.character && <p className="muted">Персонаж в чате · {entry.character}</p>}
        {(entry.character || studio.snapshot.characters.length > 0) && <>
          <Select label="Карточка персонажа" value={picked} blank="Без карточки" options={[...new Set([...studio.ranked(studio.snapshot.characters.map(({name}) => name),"card:"), ...(entry.character ? [entry.character] : [])])]} onChange={setPicked} />
          <button disabled={entry.busy || picked === entry.character} onClick={() => chat(slot, "character", picked)}>{picked ? "Подключить карточку" : "Отвязать карточку"}</button>
        </>}
        {!!entry.cast?.members.length && <div className="flow">
          <Select label="Кто отвечает" options={entry.cast.members.map(c=>c.name)} blank="Вся группа" value={entry.cast.speaker} onChange={(v)=>chat(slot,"speaker",v)} />
          {entry.cast.speaker && <TextBox label={"Личные заметки · "+entry.cast.speaker} rows={3} value={entry.cast.notes[entry.cast.speaker] || ""} onChange={(v)=>chat(slot,"private",v.slice(0,600))}/>}
          <small>Заметки получает только выбранный персонаж. Переписка общая.</small>
          <button disabled={entry.busy} onClick={()=>chat(slot,"leaveGroup")}>Отключить группу</button>
        </div>}
        {studio.snapshot.characters.length > 1 && <details className="lora-picker"><summary>Групповой диалог</summary><div className="flow">
          {studio.snapshot.characters.map(({name}) => <Toggle key={name} label={name} checked={group.includes(name)} onChange={(v) => setGroup(v ? [...group, name] : group.filter((n) => n !== name))} />)}
          <button disabled={entry.busy || group.length < 2} onClick={() => chat(slot,"group",group)}>Подключить группу</button>
        </div></details>}
        {studio.snapshot.adult && <Toggle label="Откровенный ролевой режим" checked={studio.snapshot.explicit} onChange={(value) => field("explicit", value)} />}
        <TextBox label="Контекст персонажей и мира" value={entry.context} placeholder="Имена, отношения, место и текущая сцена" rows={8} onChange={(v) => chat(slot, "context", v)} />
        <details className="lora-picker"><summary>Долговременная память</summary>
          <div className="flow">
            <Toggle label="Обновлять и учитывать резюме" checked={entry.autoMemory} onChange={(v) => chat(slot,"autoMemory",v)} />
            <small>При накоплении 12 реплик и контексте от 3072 токенов. Обработка идёт локально, ответ может занять больше времени.</small>
            <div className="recap">{entry.recap || "Резюме пока нет"}</div>
            <button disabled={entry.busy || !entry.recap} onClick={() => chat(slot,"forget")}>Сбросить для пересчёта</button>
          </div>
        </details>
        <details className="lora-picker"><summary>Память и книга мира</summary>
          <div className="flow"><p className="muted">Запиши сведения о себе, отношениях и текущей сцене. Для подсказки по ключевым словам используй формат «маяк, башня = здесь живёт смотритель». В ответ попадает до 1000 символов активных записей.</p>
          <textarea key={slot} rows={6} defaultValue={entry.memory} maxLength={4000} onBlur={(e) => chat(slot,"memory",e.target.value)} />
          <small>Сохраняется при выходе из поля</small></div>
        </details>
        <button onClick={() => chat(slot, "save")}>Сохранить контекст</button>
      </section>
      <Divider studio={studio} kind="chat"/><section className="panel chat-room">
        <div className="preview-heading"><h2>{entry.title || "Чат " + slot}</h2><span>{entry.status}</span></div>
        <input type="search" placeholder="Поиск в загруженных репликах" value={search} onChange={(e) => setSearch(e.target.value)} />
        {entry.count > entry.history.length && <button onClick={() => { previousHeight.current = box.current.scrollHeight; chat(slot, "older"); }}>Загрузить предыдущие · {entry.count - entry.history.length}</button>}
        <div ref={box} className="history" aria-live="polite">
          {entry.history.map((turn, i) => {
            const index = entry.count - entry.history.length + i;
            if (!turn.content.toLowerCase().includes(search.toLowerCase())) return null;
            return <article key={index} className={"bubble " + turn.role}>
              <span>{turn.role === "user" ? "Вы" : "Персонаж"}</span>
              {editing?.index === index ? <>
                <textarea rows={4} value={editing.text} onChange={(e) => setEditing({index,text:e.target.value})} />
                <button disabled={!editing.text.trim()} onClick={() => chat(slot,"branch",[index,editing.text])}>Сохранить в новой ветке</button>
                <button onClick={() => setEditing(null)}>Отмена</button>
              </> : <p>{turn.content}</p>}
              <div className="inline">
                <button disabled={entry.busy} onClick={() => setEditing({index,text:turn.content})}>Изменить</button>
                <button disabled={entry.busy} onClick={() => chat(slot,"branch",[index,""])}>Создать ветку</button>
                {turn.role==="assistant" && index>0 && <button disabled={entry.busy} onClick={() => chat(slot,"regenerate",[index,""])}>Другой ответ</button>}
              </div>
            </article>;
          })}
          {!entry.history.length && !entry.busy && <div className="blank"><p>Начните диалог</p></div>}
          {entry.partial && <article className="bubble"><span>Персонаж</span><p>{entry.partial}</p></article>}
        </div>
        <TextBox label="Реплика" value={entry.draft} disabled={entry.busy} rows={3} onChange={(v) => chat(slot, "draft", v)} />
        <div className="inline">
          <button className="primary" disabled={entry.busy || !entry.draft.trim()} data-submit="true" onClick={() => chat(slot, "send")}>{entry.busy ? "Модель отвечает…" : "Отправить"}</button>
          <button disabled={entry.busy || studio.snapshot.promptBusy || !entry.history.length} title="Составить промпт и запустить генерацию с текущими настройками" onClick={() => chat(slot,"illustrate")}>Иллюстрировать</button>
          <button disabled={entry.busy || studio.snapshot.promptBusy || !entry.history.length} onClick={() => chat(slot, "extract")}>{studio.snapshot.promptBusy ? "Составляю промпт…" : "Передать промпт"}</button>
          <button disabled={!entry.history.length || studio.snapshot.seriesBusy} onClick={() => {
            chat(slot, "series");
            goTo("project");
          }}>Черновик серии из чата</button>
        </div>
      </section>
    </div>
  </>;
}

function Resources({stats,short=false}) {
  if(!stats) return null;
  const items=[];
  if(stats.gpu) items.push((short?"GPU":stats.gpu)+" "+stats.load+"% · "+stats.temperature+" °C",
    "VRAM "+(stats.vram/1024).toFixed(1)+" / "+Math.round(stats.vramTotal/1024)+" ГБ");
  if(stats.ramTotal) items.push("RAM "+stats.ram+" / "+stats.ramTotal+" ГБ");
  return <span className={short?"meter-small":"meter"} title={stats.gpu}>{items.join("   ·   ")}</span>;
}

function ModelDownloads({studio}) {
  const {snapshot:d,send}=studio;
  const dl=d.download;
  const memory=d.hardware?.vramTotal || 0;
  const suggested=memory>=12000?"qwen3:14b":memory>=8000?"qwen3:8b":"qwen3:4b";
  return <section className="panel flow model-catalog">
    <div className="preview-heading"><h2>Загрузка моделей</h2><Resources stats={d.hardware}/></div>
    <small>Загрузка через Ollama в библиотеку проекта. Оценка по объёму видеопамяти приблизительная. Для больших моделей часть вычислений может выполняться на CPU.</small>
    {dl.name && <div className="flow setup-result">
      <div className="inline"><strong>{dl.name}</strong><span>{dl.status}</span>
      {d.downloading && <button onClick={()=>send("cancel_download")}>Отменить</button>}</div>
      {d.downloading && <progress max={dl.total||1} {...(dl.total?{value:dl.done}:{})}/>}
      {dl.total>0 && <small>Текущий файл · {Math.round(dl.done/1048576)} / {Math.round(dl.total/1048576)} МБ</small>}
    </div>}
    <div className="model-downloads">{Object.entries(d.catalog).map(([id,[label,use,vram]])=>{
      const installed=d.textModels.includes(id);
      return <div key={id} className="flow download-card">
        <strong>{label}</strong><span>{use}</span>
        <small>{suggested===id && memory ? "Рекомендуется для этого ПК" : "Ориентир · "+vram/1024+" ГБ VRAM"}</small>
        <button disabled={installed || d.downloading} onClick={()=>send("download_model",id)}>{installed?"Установлено":"Скачать"}</button>
      </div>
    })}</div>
  </section>;
}

function Models({ studio }) {
  const { snapshot: data, send, field } = studio;
  return <>
    <header className="page-title"><div><h1>Модели</h1><p>Графические и текстовые веса хранятся локально</p></div><button onClick={() => send("discover")}>Обновить список</button></header>
    <div className="drop-tip">Перетащите файл в окно Studio для импорта весов, карточки персонажа или изображения.</div>
    <div className="model-grid">
      <section className="panel flow model-panel"><h2>Графические</h2><p className="muted">Checkpoints · ComfyUI</p>
        <div className="model-cards">{studio.ranked(data.checkpoints,"model:").map(name=>{
          const id="checkpoint:"+name;
          const thumb="cover:"+Number(data.adult)+":"+(data.coverVersions[id]||0)+":"+id;
          return <article className="weight-card" key={name}>
            <button className="model-row" aria-pressed={name===data.fields.checkpoint} onClick={()=>field("checkpoint",name)}>
              <Thumbnail key={thumb} id={thumb} bridge={studio.bridge}/><strong>{name}</strong>
            </button>
            <div className="row-star"><Star studio={studio} id={"model:"+name}/><button title="Использовать текущий результат как пример" disabled={!data.preview} onClick={()=>send("cover",id)}>Взять пример</button></div>
          </article>})}</div>
        {!data.checkpoints.length && <p className="muted">Добавьте основную модель через стартовую интеграцию.</p>}
      </section>
      <section className="panel flow model-panel"><h2>Текстовые</h2><p className="muted">Промпты и диалоги · Ollama</p>
        {data.textModels.length ? studio.ranked(data.textModels,"text:").map((name) => <div key={name} className="row-star"><Star studio={studio} id={"text:"+name}/><button className="model-row" aria-pressed={name === data.effectivePromptModel} onClick={() => field("promptModel", name)}>{name}</button></div>) : <p className="muted">Текстовая модель не найдена</p>}
        {data.visionModel && <p className="muted">Анализ изображений · {data.visionModel}</p>}
      </section>
    </div>
    <section className="panel flow model-catalog">
      <div className="preview-heading"><h2>llama.cpp · GGUF</h2><button onClick={()=>send("gguf_folder")}>Папка GGUF</button></div>
      <small>Положите одиночный GGUF в папку, обновите список и выберите модель в ролевом чате. Регистрация в Ollama не требуется.</small>
      {data.directModels.map(name=><strong key={name}>{name}</strong>)}
    </section>
    <ModelDownloads studio={studio}/>
    <div className="inline"><button onClick={() => send("models_folder")}>Папка моделей</button><button onClick={() => send("catalogue")}>Управление моделями и пресетами</button></div>
  </>;
}

function Thumbnail({bridge, id}) {
  const box = useRef(null);
  const [url,setUrl] = useState("");
  useEffect(() => {
    const channel = bridge.current;
    const ready = (key,src) => { if (key===id) setUrl(src); };
    channel.thumbnailReady.connect(ready);
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        observer.disconnect();
        channel.requestThumbnail(id);
      }
    });
    observer.observe(box.current);
    return () => { observer.disconnect(); channel.thumbnailReady.disconnect(ready); };
  },[id,bridge]);
  return <div ref={box} className="thumb">{url && <img alt="" src={url} />}</div>;
}

function Gallery({ studio, goTo }) {
  const { snapshot: data, send, field } = studio;
  const [selected, setSelected] = useState("");
  const [grid,setGrid] = useState(true);
  const timed = data.gallery.filter(r => r.hasImage && typeof r.seconds === "number");
  const current = data.gallery.find((row) => row.id === selected);
  const actions = [
    ["open", "Открыть"], ["favorite", current?.favorite ? "Убрать из избранного" : "В избранное"],
    ["json", "Экспорт JSON"], ["repeat", "В генерацию"], ["delete", "Удалить"],
  ];
  return <>
    <header className="page-title"><h1>Галерея</h1><button onClick={() => send("gallery_refresh")}>Обновить</button></header>
    <section className="panel flow">
      <form className="inline" onSubmit={(event) => { event.preventDefault(); send("gallery_refresh"); }}>
        <input aria-label="Поиск по метаданным" className="stretch" value={data.galleryQuery} placeholder="Поиск по метаданным" onChange={(e) => field("galleryQuery", e.target.value)} />
        <button type="submit">Найти</button>
        <Toggle label="Избранное" checked={data.galleryFavorites} onChange={(v) => field("galleryFavorites", v)} />
      </form>
      <Select label="Порядок" options={[["Сначала новые", 0], ["Сначала старые", 1]]} value={data.gallerySort} onChange={(v) => field("gallerySort", Number(v))} />
      <div className="inline"><Toggle label="Сетка" checked={grid} onChange={setGrid} />
        {timed.length > 0 && <span className="muted">{timed.length} с замером · в среднем на пакет {(timed.reduce((sum,row) => sum + row.seconds,0)/timed.length).toFixed(1)} с</span>}</div>
      {data.gallery.length ? <div className={"gallery-list" + (grid ? " tiles" : "")}>
        {data.gallery.map((row) => <button key={row.id} className="model-row gallery-row" aria-pressed={selected === row.id}
          onClick={() => setSelected(row.id)} onDoubleClick={() => send("gallery_action", ["open", row.id])}>
          {grid && row.hasImage && <Thumbnail id={row.id} bridge={studio.bridge} />}
          {grid && <small>Seed {row.seed} {row.seconds && " · " + row.seconds + " с"}</small>}
          <strong>{row.favorite ? "★ " : ""}{row.checkpoint}</strong><span>{row.date} · {row.state}</span>
        </button>)}
      </div> : <p className="muted">Изображения появятся здесь после генерации</p>}
      <div className="inline">
        {actions.map(([key, label]) => <button key={key} disabled={!current} onClick={() => {
          send("gallery_action", [key, current.id]);
          if (key === "repeat") goTo("generation");
        }}>{label}</button>)}
      </div>
    </section>
  </>;
}

function Editor({ studio, goTo }) {
  const [control,setControl] = useState("");
  const { snapshot: data, send, field } = studio;
  const item = data.editor;
  return <>
    <header className="page-title"><h1>Редактор</h1></header>
    <div className="model-grid">
      <section className="panel flow">
        <h2>Исходник и маска</h2>
        <button onClick={() => send("pick_source")}>Выбрать исходник</button>
        <p className="muted">{item.source || "Изображение не выбрано"}</p>
        <button disabled={!item.source} onClick={() => send("draw_mask")}>Нарисовать маску кистью</button>
        <button onClick={() => send("pick_mask")}>Выбрать PNG-маску</button>
        <p className="muted">{item.mask || "Белое на маске обозначает область правки"}</p>
        <div className="inline">
          <button disabled={!item.source} onClick={() => send("open_source")}>Открыть исходник</button>
          <button disabled={!item.source || !data.preview} onClick={() => send("compare")}>Сравнить</button>
          <button disabled={!item.source || data.promptBusy} onClick={() => { send("source_prompt"); goTo("generation"); }}>Составить промпт</button>
        </div>
      </section>
      <section className="panel flow">
        <h2>Обработка изображения</h2>
        <div className="inline">
          <button disabled={!item.source} onClick={() => { send("img2img"); goTo("generation"); }}>Img2img</button>
          <button disabled={!item.source || !item.mask} onClick={() => { send("inpaint"); goTo("generation"); }}>Inpainting</button>
        </div>
        <Select label="Модель Upscale" options={item.upscaleOptions} value={item.upscale} blank={item.upscaleOptions.length ? undefined : "Нет модели"} onChange={(v) => field("upscale", v)} />
        <details className="lora-picker"><summary>ControlNet · готовая карта</summary><div className="flow">
          <p className="muted">Выберите карту позы, глубины или контуров как исходник и соответствующую модель. Сила 0,8. Препроцессор не применяется.</p>
          {item.controls.length ? <Select label="ControlNet" options={item.controls} value={control} blank="Выберите модель" onChange={setControl} /> : <p>Положите веса в папку controlnet в каталоге моделей ComfyUI и обновите список.</p>}
          <button disabled={!item.source || !item.controls.includes(control)} onClick={() => {send("controlnet",control); goTo("generation");}}>По карте ControlNet</button>
        </div></details>
        <button disabled={!item.source || !item.upscale} onClick={() => { send("upscale"); goTo("generation"); }}>Upscale</button>
        <label className="select-field"><span>Обрезка</span><input placeholder="x1, y1, x2, y2" value={item.crop} onChange={(e) => field("crop", e.target.value)} /></label>
        <button disabled={!item.source} onClick={() => send("transform")}>Обрезать / изменить размер → PNG</button>
      </section>
    </div>
  </>;
}

const setupGroups = [
  ["Движки", [
    ["comfy","ComfyUI Portable","Распакованная папка с ComfyUI и python_embeded. Встроенные модели и пользовательские данные не переносятся."],
    ["ollama","Ollama","Выберите папку или ollama.exe. Папка lib рядом с ним скопируется вместе с программой.","ollama.exe"],
  ]],
  ["Модели", [
    ["checkpoints","Основная модель","Checkpoint для генерации изображений. Например, Pony или SDXL.","Файлы"],
    ["library","Текст и анализ изображений","Папка с blobs и manifests или один файл GGUF. Для GGUF сначала запустите Ollama из Studio.","Файл GGUF"],
    ["loras","LoRA","Вместе с весами переносятся соседние файлы тегов и правил Studio.","Файлы"],
  ]],
  ["Дополнительные модели", [
    ["diffusion_models","Diffusion models","Отдельные веса, в том числе Anima.","Файлы"],
    ["text_encoders","Текстовые энкодеры","Компоненты графических моделей, например Qwen 0.6B для Anima.","Файлы"],
    ["vae","VAE","Декодирование изображения.","Файлы"],
    ["controlnet","ControlNet","Управление композицией по карте.","Файлы"],
    ["upscale_models","Upscale","Увеличение разрешения.","Файлы"],
    ["embeddings","Embeddings","Текстовые эмбеддинги.","Файлы"],
  ]],
];

function SetupPanel({ setup, send, archiveBusy, data, field }) {
  const {busy,progress,result,error,paths,kind} = setup;
  const percent = progress.total ? Math.min(100,Math.floor(progress.done*100/progress.total)) : null;
  const disabled = busy || archiveBusy;
  return <section className="setup-panel flow">
    <section className="panel flow onboard">
      <h2>Первый запуск</h2>
      <div className="onboard-grid">
        <article><strong>{data.comfyReady?"✓":"01"} · Движок изображений</strong>
          <p>Распакуйте ComfyUI Portable. Ниже выберите папку с ComfyUI и python_embeded.</p>
          <button onClick={()=>send("download_link","comfy")}>Открыть ComfyUI ↗</button></article>
        <article><strong>{data.checkpoints.length?"✓":"02"} · Основная модель</strong>
          <p>Скачайте sd_xl_base_1.0.safetensors. В блоке «Основная модель» нажмите «Файлы».</p>
          <button onClick={()=>send("download_link","sdxl")}>Открыть SDXL Base ↗</button></article>
        <article><strong>{data.textModels.length?"✓":"03"} · Чат и перевод</strong>
          <p>По желанию распакуйте Ollama, выберите ollama.exe. После запуска в «Моделях» скачайте Qwen.</p>
          <button onClick={()=>send("download_link","ollama")}>Скачать Ollama ZIP ↗</button></article>
      </div>
      <small>Запустите движки и обновите список. Галочки показывают доступные компоненты. Для первой картинки достаточно шагов 1 и 2.</small>
    </section>
    <div className="panel flow setup-summary">
      <div className="preview-heading">
        <h2>Подключение с компьютера</h2>
        <div className="inline">
          <button onClick={() => send("start")} disabled={disabled}>Запустить движки</button>
          <button onClick={() => send("discover")} disabled={disabled}>Обновить список</button>
        </div>
      </div>
      <p className="muted">Выберите файлы или папку одного типа. Копирование начнётся сразу в указанный ниже каталог. Оригиналы останутся на месте, совпадения по имени будут пропущены. Используйте сборки из доверенных источников.</p>
      {setup.first && !busy && <small className="muted">Когда всё готово, перейдите в «Основные» и нажмите «Сохранить», чтобы завершить первый запуск.</small>}
      {busy && <div className="flow">
        <div className="preview-heading"><span>{progress.name} {percent !== null && " · " + percent + "%"}</span>
          <button disabled={percent===100 || !!result} onClick={() => send("stop_integration")}>Остановить</button>
        </div>
        <progress aria-label="Ход импорта" max={100} {...(percent === null ? {} : {value:percent})} />
      </div>}
      {result && <p role="status" className={"setup-result"+(error?" problem":"")}>{result}</p>}
    </div>
    {setupGroups.map(([title,items]) => <section key={title} className="flow">
      <h2>{title}</h2>
      <div className="model-grid">{items.map(([id,label,hint,file]) => <article className="panel setup-item flow" key={id} aria-busy={busy && kind===id}>
        <div className="preview-heading"><strong>{label}</strong>
          <button className="quiet" disabled={!paths[id] || busy} title="Открыть место назначения" onClick={() => send("integrate",[id,"open"])}>Открыть папку ↗</button>
        </div>
        <p className="muted">{hint}</p>
        {id==="checkpoints" && data.checkpoints.length > 0 && <Select label="Модель для генерации" value={data.fields.checkpoint} options={data.checkpoints} onChange={(v) => field("checkpoint",v)} />}
        {id==="library" && data.textModels.length > 0 && <Select label="Модель промпта" value={data.promptModel} options={data.textModels} blank="Из основных настроек" onChange={(v) => field("promptModel",v)} />}
        <code>{paths[id] || "Укажите путь в основных настройках"}</code>
        <div className="inline">
          {file && <button className={id==="checkpoints"?"primary":""} aria-label={label+" · "+file} disabled={disabled || !paths[id]} onClick={() => send("integrate",[id,"file"])}>{file}</button>}
          <button aria-label={label+" · Выбрать папку"} disabled={disabled || !paths[id]} onClick={() => send("integrate",[id,"folder"])}>Выбрать папку</button>
        </div>
      </article>)}</div>
    </section>)}
  </section>;
}

function Settings({ studio }) {
  const { snapshot: data, send } = studio;
  const [setup,setSetup] = useState(data.setupRevision>0?true:null);
  const showSetup = setup ?? (data.integration?.first || data.integration?.busy || Boolean(data.integration?.result));
  const update = (key, value) => send("setting", [key, value], (current) => ({
    ...current,
    preferences: current.preferences.map((entry) => entry.key === key ? { ...entry, value } : entry),
  }));
  return <>
    <header className="page-title"><h1>Настройки</h1>{!showSetup && <button className="primary" disabled={data.integration?.busy} onClick={() => send("settings_save")}>Сохранить</button>}</header>
    <details className="lora-picker appearance"><summary>Внешний вид и управление</summary>
      <div className="flow"><Select label="Цвет акцента" value={studio.layout.accent||"iris"} options={[["Ирис","iris"],["Море","sea"],["Роза","rose"],["Сапфир","blue"]]} onChange={accent=>studio.save({accent})}/>
      <Toggle label="Без анимации" checked={!!studio.layout.still} onChange={still=>studio.save({still})}/>
      <p>Ctrl + B — боковое меню · Alt + 1…8 — разделы · Alt + ← / → — история · Ctrl + Enter — отправить или сгенерировать · Ctrl + Shift + F — только чат.</p>
      <button onClick={()=>send("layout",{})}>Сбросить расположение и оформление</button></div>
    </details>
    <div className="segment setup-tabs" aria-label="Раздел настроек">
      <button aria-pressed={!showSetup} onClick={() => setSetup(false)}>Основные</button>
      <button aria-pressed={showSetup} onClick={() => setSetup(true)}>Стартовая интеграция</button>
    </div>
    {showSetup && data.integration ? <SetupPanel data={data} field={studio.field} setup={data.integration} send={send} archiveBusy={data.archiveBusy} /> : <section className="panel flow">
      <div className="grid-pair">
        {data.preferences.map((entry) => {
          if (entry.kind === "flag") return <Toggle key={entry.key} label={entry.label} checked={entry.value} onChange={(v) => update(entry.key, v)} />;
          if (entry.kind === "select" && !["text_model", "vision_model"].includes(entry.key)) return <Select key={entry.key} label={entry.label} options={entry.options} value={entry.value} onChange={(v) => update(entry.key, v)} />;
          const suggestions = "settings-model-" + entry.key;
          return <label className="select-field" key={entry.key}><span>{entry.label}</span>
            <input value={entry.value} list={entry.options ? suggestions : undefined} onChange={(e) => update(entry.key, e.target.value)} />
            {entry.options && <datalist id={suggestions}>{entry.options.map((name) => <option key={name}>{name}</option>)}</datalist>}
          </label>;
        })}
      </div>
      <ParameterHelp entries={[
        ["ComfyUI и Ollama API", "Адреса локальных движков. При встроенном запуске оставь значения по умолчанию. Если движки запущены отдельно, укажи их локальные порты."],
        ["Текстовая и vision-модель", "Текстовая модель составляет промпты, vision-модель анализирует изображения. Выбирай установленные модели. Чат может использовать отдельную модель."],
        ["Контекст чата", "Число токенов, которое Studio запрашивает у модели. Большее окно вмещает больше недавних реплик, но требует памяти. Начни с 8192. Studio учитывает предел модели."],
        ["Ollama на CPU, ComfyUI на CPU и lowvram", "Ollama на CPU освобождает видеопамять для генерации. ComfyUI на CPU работает без GPU и обычно заметно медленнее. При нехватке видеопамяти попробуй lowvram и один кадр в пакете."],
        ["Пути к моделям и движкам", "Каталоги ComfyUI и путь к ollama.exe нужны для запуска из Studio. Основная папка моделей содержит checkpoints, LoRA и VAE. Дополнительная папка LoRA и extra_model_paths.yaml позволяют подключить существующие каталоги."],
        ["Изображения, SQLite, журналы и кэш", "Это пути результатов, истории, диагностики и временных файлов. При переносе Studio перенеси историю вместе с изображениями. Для работы в обоих режимах оставь раздельные папки, которые Studio создаёт внутри каталога вывода."],
        ["Тема, язык, автозапуск и обновления", "Тема и язык меняют интерфейс. Автозапуск поднимает локальные движки при входе. Адрес GitHub Releases задаётся в формате owner/repo и используется для ручной проверки версии."],
      ]} />
      <div className="inline">
        <button onClick={() => send("browse_loras")}>Обзор папки LoRA</button>
        <button onClick={() => send("settings_diagnostics")}>Диагностика</button>
        <button onClick={() => send("settings_update")}>Проверить обновления</button>
      </div>
    </section>}
  </>;
}

function References({ studio }) {
  const { snapshot: { web }, send } = studio;
  const [query, setQuery] = useState("");
  const [language, setLanguage] = useState("ru");
  return <>
    <header className="page-title"><div><h1>Интернет-справка</h1><p>Поиск справочных фактов в Википедии</p></div></header>
    <section className="panel flow">
      <Toggle label="Включить интернет-справку для этой сессии" checked={web.enabled} onChange={(v) => send("web_toggle", v)} />
      {web.enabled && <>
        <p className="muted">Википедия получает только запрос ниже. Выбранные статьи используются локально в промптах по тексту и в ролевых ответах.</p>
        <form className="reference-search" onSubmit={(event) => {
          event.preventDefault();
          if (!web.busy && query.trim().length >= 2) send("web_search", [query, language]);
        }}>
          <label className="select-field"><span>Поисковый запрос</span>
            <input maxLength={180} placeholder="Например, архитектура венского модерна" value={query} onChange={(e) => setQuery(e.target.value)} />
          </label>
          <Select label="Язык Википедии" value={language} options={[["Русский", "ru"], ["English", "en"]]} onChange={setLanguage} />
          <button type="submit" className="primary end" disabled={web.busy || query.trim().length < 2}>{web.busy ? "Ищу…" : "Найти"}</button>
        </form>
        {web.status && <p className="muted" aria-live="polite">{web.status}</p>}
        {web.results.length > 0 && <p className="muted">Выбрано {web.count} из {web.limit}</p>}
        {web.results.map((item) => <article key={item.id} className="reference-card flow">
          <label className="check"><input type="checkbox" checked={item.checked} disabled={!item.checked && web.count >= web.limit} onChange={(e) => send("web_select", [item.id, e.target.checked])} /><strong>{item.title}</strong></label>
          <p>{item.extract}</p>
          <button className="quiet" onClick={() => send("web_source", item.id)}>Открыть в Википедии ↗</button>
        </article>)}
      </>}
    </section>
  </>;
}

const blankCharacter = { name: "", persona: "", visual: "", lora: "" };

function Projects({ studio }) {
  const { snapshot: data, send } = studio;
  const [card, setCard] = useState(blankCharacter);
  const [notice, setNotice] = useState("");
  async function importCard(file) {
    if (!file) return;
    try {
      if (file.size > 2000000) throw new Error();
      const raw = JSON.parse(await file.text());
      if (!["chara_card_v2","chara_card_v3"].includes(raw.spec)) throw new Error();
      const {name,description,personality,scenario,extensions} = raw.data;
      if (typeof name !== "string" || !name.trim()) throw new Error();
      const persona = [description,personality,scenario].filter((s) => typeof s === "string").join("\n");
      setOriginal("");
      setCard({name:name.trim().slice(0,80), persona:persona.slice(0,1500), visual:String(extensions?.studio_visual || "").slice(0,500), lora:""});
      setNotice("Проверьте черновик перед сохранением. " + (persona.length > 1500 ? "Описание сокращено до 1500 символов. " : "") + "Одноимённая карточка будет заменена.");
    } catch { setNotice("Нужна JSON-карточка V2 или V3 размером до 2 МБ."); }
  }
  const [original, setOriginal] = useState("");
  const [scenes, setScenes] = useState(() => data.series.join("\n"));
  const [sceneCard, setSceneCard] = useState("");
  const [sameSeed, setSameSeed] = useState(true);
  const [options, setOptions] = useState({});
  const [frames, setFrames] = useState([]);
  const [importWeights, setImportWeights] = useState(false);
  const names = studio.ranked(data.characters.map(({name}) => name),"card:");
  const activeChat = data.activeChat;
  useEffect(() => setScenes(data.series.join("\n")), [JSON.stringify(data.series)]);
  const setCardField = (key, value) => setCard((current) => ({...current, [key]: value}));
  function choose(name) {
    setOriginal(name);
    setCard(data.characters.find((item) => item.name === name) || blankCharacter);
  }
  const exportOptions = [
    ["characters", "Карточки персонажей"], ["series", "Сцены серии"],
    ["recipe", "Текущий рецепт генератора"], ["chat", "История чата " + activeChat],
    ["weights", "Включить веса карточек и рецептов из папки моделей"],
  ];
  return <>
    <header className="page-title"><div><h1>Проект</h1><p>{data.adult ? "Рабочее пространство 18+" : "Рабочее пространство SFW"}</p></div></header>
    <div className="model-grid">
      <section className="panel flow">
        <h2>Карточки персонажей</h2>
        <button onClick={() => send("import_character")}>Импорт PNG / JSON</button>
        {data.otherCards.length > 0 && <details className="lora-picker"><summary>Карточки из {data.adult ? "SFW" : "18+"}</summary>
          <div className="flow">{data.otherCards.map((name) => <button key={name}
            disabled={names.some((entry) => entry.toLowerCase()===name.toLowerCase())}
            onClick={() => send("copy_character",name)}>Копировать «{name}»</button>)}</div>
        </details>}
        <details className="lora-picker"><summary>Импорт SillyTavern · JSON V2 / V3</summary>
          <div className="flow"><p className="muted">Загрузятся имя, описание, характер и сценарий.</p>
          <input type="file" accept=".json" onChange={(e) => { importCard(e.target.files[0]); e.target.value = ""; }} />
          {notice && <small role="status">{notice}</small>}</div>
        </details>
        <div className="row-star">{original && <Star studio={studio} id={"card:"+original}/>}<Select label="Карточка" value={original} blank="Новая карточка" options={names} onChange={choose} /></div>
        <label className="text-field"><span>Имя</span><input value={card.name} maxLength={80} onChange={(e) => setCardField("name", e.target.value)} /></label>
        <TextBox label="Роль и характер" value={card.persona} onChange={(v) => setCardField("persona", v)} />
        <TextBox label="Постоянные детали внешности" value={card.visual} rows={3} onChange={(v) => setCardField("visual", v)} />
        <Select label="LoRA персонажа" value={card.lora} blank="Без LoRA" options={[...new Set([...data.availableLoras, ...(card.lora ? [card.lora] : [])])]} onChange={(v) => setCardField("lora", v)} />
        <button className="primary" disabled={!card.name.trim()} onClick={() => {
          send("save_character", [card, original]);
          setOriginal(card.name);
        }}>Сохранить карточку</button>
      </section>
      <section className="panel flow">
        <h2>Серия кадров</h2>
        <TextBox label="Одна сцена на строку" value={scenes} rows={8} onChange={setScenes} placeholder="До 12 сцен. Можно начать с черновика из ролевого чата." />
        <Select label="Персонаж серии" value={sceneCard} blank="Без карточки" options={names} onChange={setSceneCard} />
        <Toggle label="Один seed для всей серии" checked={sameSeed} onChange={setSameSeed} />
        <div className="inline">
          <button onClick={() => send("save_series", scenes)}>Сохранить сцены</button>
          <button className="primary" disabled={data.seriesBusy || !data.series.length || data.series.join("\n") !== scenes.trim()} onClick={() => send("start_series", [sceneCard, sameSeed])}>{data.seriesBusy ? "Составляю промпты…" : "Поставить серию в очередь"}</button>
        </div>
      </section>
    </div>
    <section className="panel flow">
      <h2>Архив выбранных данных</h2>
      <p className="muted">У выбранных PNG сохраняются метаданные с промптами.</p>
      {exportOptions.map(([key, label]) => <Toggle key={key} label={label} checked={Boolean(options[key])} onChange={(value) => setOptions((current) => ({...current, [key]: value}))} />)}
      {data.gallery.some((row) => row.hasImage) && <details className="lora-picker">
        <summary>Выбрать кадры · {frames.length}</summary>
        <div className="flow gallery-list">
          {data.gallery.filter((row) => row.hasImage).slice(0, 200).map((row) => <Toggle
            key={row.id} label={row.date + " · " + row.checkpoint + " · " + row.id.slice(0, 8)}
            checked={frames.includes(row.id)} onChange={(value) => setFrames((current) => value ? [...current, row.id] : current.filter((id) => id !== row.id))}
          />)}
        </div>
      </details>}
      <button disabled={data.archiveBusy || (!frames.length && !exportOptions.some(([key]) => key !== "weights" && options[key]))} onClick={() => send("export_project", {...options, frames})}>Экспортировать ZIP</button>
      <div className="inline">
        <button disabled={data.archiveBusy} onClick={() => send("import_project", {weights: importWeights})}>Импортировать ZIP</button>
        <Toggle label="Импортировать включённые веса" checked={importWeights} onChange={setImportWeights} />
      </div>
      {data.archiveBusy && <p aria-live="polite">Обрабатываю архив…</p>}
      {data.archiveReport.length > 0 && <div><h2>Модели, которых не хватает</h2><ul>{data.archiveReport.map((name) => <li key={name}>{name}</li>)}</ul></div>}
    </section>
  </>;
}

const glyphs={
  generation:"M3 5h18v14H3z M3 16l5-5 4 4 3-3 6 6 M16 8h1",
  roleplay:"M4 4h16v13H9l-5 4z M8 9h8 M8 12h5",
  models:"M12 3l10 5-10 5L2 8z M2 12l10 5 10-5 M2 16l10 5 10-5",
  gallery:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  editor:"M4 16L17 3l4 4L8 20H4z M14 6l4 4 M12 20h9",
  settings:"M3 7h4m4 0h10 M3 17h10m4 0h4 M7 5h4v4H7z M13 15h4v4h-4z",
  web:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M3 12h18 M12 3q-8 9 0 18 8-9 0-18",
  project:"M3 6h7l2 3h9v11H3z M3 12h18",
  theme:"M20 15a9 9 0 0 1-11-11 9 9 0 1 0 11 11z",
  start:"M6 4v16l14-8z",menu:"M3 5h18v14H3z M9 5v14",
  bell:"M4 17h16l-2-3V9a6 6 0 0 0-12 0v5z M10 20h4"
};
function Icon({name}) {
  return <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" strokeLinecap="round" aria-hidden="true"><path d={glyphs[name]}/></svg>
}

function App() {
  const studio=useStudio();
  const data=studio.snapshot;
  const view=data?.page || "generation";
  const {compact,accent,still,focus}=studio.layout;
  const seenTransfer=useRef(0);
  const trail=useRef({list:[],index:-1});
  const positions=useRef({});
  const content=useRef(null);
  const notices=useRef(null);
  const [read,setRead]=useState("");
  const latest=data?.completed[0]?.join("/")||"";
  function goTo(section) {
    if(Object.hasOwn(pages,section) && section!==view) studio.send("page",section);
  }
  function travel(delta){
    const t=trail.current;
    if(t.list[t.index+delta]) goTo(t.list[t.index+=delta]);
  }
  useEffect(()=>{
    document.documentElement.dataset.theme=data?.theme||"light";
    document.documentElement.dataset.accent=accent||"iris";
    document.documentElement.dataset.still=!!still;
  },[data?.theme,accent,still]);
  useEffect(()=>{
    if(!content.current)return;
    const t=trail.current;
    if(t.list[t.index]!==view){
      t.list=t.list.slice(0,t.index+1).concat(view).slice(-40);
      t.index=t.list.length-1;
    }
    const el=content.current;
    el.scrollTop=positions.current[view]||0;
    const remember=()=>{positions.current[view]=el.scrollTop};
    el.addEventListener("scroll",remember);
    return ()=>el.removeEventListener("scroll",remember);
  },[data?.page]);
  useEffect(()=>{
    if(data?.promptTransfer && data.promptTransfer!==seenTransfer.current){
      seenTransfer.current=data.promptTransfer;
      positions.current.generation=0;
      goTo("generation");
    }
  },[data?.promptTransfer]);
  useEffect(()=>{if(data?.openSetup) studio.send("page","settings")},[data?.openSetup]);
  useEffect(()=>{
    function key(e){
      if(e.repeat || e.isComposing || document.querySelector("dialog[open]"))return;
      if(e.ctrlKey && e.code==="KeyB")studio.save({compact:!compact});
      else if(e.ctrlKey && e.shiftKey && e.code==="KeyF" && view==="roleplay") studio.save({focus:!focus});
      else if(e.ctrlKey && e.key==="Enter" && ["generation","roleplay"].includes(view)) document.querySelector("[data-submit]")?.click();
      else if(e.altKey && /^Digit[1-8]$/.test(e.code)) goTo(Object.keys(pages)[Number(e.code.at(-1))-1]);
      else if(e.altKey && ["ArrowLeft","ArrowRight"].includes(e.key)) travel(e.key==="ArrowLeft"?-1:1);
      else return;
      e.preventDefault();
    }
    window.addEventListener("keydown",key);
    return ()=>window.removeEventListener("keydown",key);
  });
  if(!data)return <div className="loading">Открываю Local AI Studio…</div>;
  const theme=data.theme==="light"?"Тёмная тема":"Светлая тема";
  return <div className={"workspace"+(compact?" compact":"")}>
    <aside className="sidebar">
      <div className="brand"><div className="mark">✦</div><div>Local AI<br/><strong>Studio</strong></div></div>
      <button title="Боковое меню · Ctrl+B" aria-label="Боковое меню" aria-expanded={!compact} onClick={()=>studio.save({compact:!compact})}><Icon name="menu"/><span>Свернуть</span></button>
      <nav aria-label="Разделы">
        {Object.entries(pages).map(([key,label],i)=><button key={key} aria-label={label} title={label+" · Alt+"+(i+1)} aria-current={key===view?"page":undefined} onClick={()=>goTo(key)}><Icon name={key}/><span>{label}</span></button>)}
      </nav>
      <div className="sidebar-bottom">
        <button title="Уведомления" aria-label="Уведомления" className={latest && latest!==read?"unread":""} onClick={()=>{setRead(latest);notices.current.showModal()}}><Icon name="bell"/><span>Уведомления</span></button>
        <button title={theme} aria-label={theme} onClick={()=>studio.send("theme")}><Icon name="theme"/><span>{theme}</span></button>
        <button title="Запустить движки" aria-label="Запустить движки" onClick={()=>studio.send("start")}><Icon name="start"/><span>Запустить движки</span></button>
        <span className="version">{data.version}</span>
      </div>
    </aside>
    <dialog className="notices" ref={notices}>
      <div className="preview-heading"><h2>Готовые кадры · {data.adult?"18+":"SFW"}</h2><button onClick={()=>notices.current.close()}>Закрыть</button></div>
      {!latest && <p>Здесь появятся результаты текущего сеанса.</p>}
      {data.completed.map(([time,name,seed],i)=><div className="notice" key={i}><strong>{time} · Кадр готов</strong><p>{name}</p><small>Seed {seed}</small></div>)}
      <button onClick={()=>{notices.current.close();goTo("gallery")}}>Открыть галерею</button>
    </dialog>
    <main className="area">
      <div className="scroller" ref={content}>
      <div key={view} className={"content route"+(view==="generation"?" generation-layout":view==="roleplay"?" chat-layout":"")}>
        {view === "generation" && <Generation key={data.promptTransfer} studio={studio} goTo={goTo} />}
        {view === "roleplay" && <Roleplay key={data.adult} studio={studio} goTo={goTo} />}
        {view === "models" && <Models studio={studio} />}
        {view === "gallery" && <Gallery studio={studio} goTo={goTo} />}
        {view === "editor" && <Editor studio={studio} goTo={goTo} />}
        {view === "settings" && <Settings key={data.setupRevision} studio={studio} />}
        {view === "web" && <References studio={studio} />}
        {view === "project" && <Projects key={data.adult} studio={studio} />}
      </div>
      </div>
      <footer className="status" aria-live="polite"><div className="route-controls"><button title="Назад · Alt + ←" onClick={()=>travel(-1)}>←</button><button title="Вперёд · Alt + →" onClick={()=>travel(1)}>→</button><span>{generationStatus[data.status] ?? data.status}</span></div><Resources stats={data.hardware} short/><button className="quiet" onClick={() => studio.send("discover")}>Проверить движки</button></footer>
    </main>
  </div>;
}

createRoot(document.getElementById("root")).render(<App />);
