import {readScene} from "./scene-language.mjs";
import React, { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { createRoot } from "react-dom/client";
import "./studio.css";

const pages = {
  generation: "Генерация", roleplay: "Ролевой чат", models: "Модели",
  gallery: "Галерея", editor: "Редактор", settings: "Настройки",
  web: "Интернет-справка",
  project: "Шаблоны", home:"Обзор",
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
  const stars=[...new Set(preference(snapshot?.stars,[]).map(id=>id.startsWith("tag:")?"tag:"+canonicalTag(id.slice(4)):id))];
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
  const book=preference(snapshot?.notebook,{});
  function record(changes){
    const value={...book,...changes};
    send("notebook",value,current=>({...current,notebook:JSON.stringify(value)}));
  }
  return { snapshot, send, field, chat, bridge, layout, save, stars, star, ranked, book, record };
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

function TextBox({ clear, label, value, onChange, placeholder, rows = 4, disabled = false }) {
  const id=React.useId();
  return <div className="text-field">
    <div className="field-caption"><label htmlFor={id}>{label}</label>{clear}</div>
    <textarea id={id} rows={rows} value={value ?? ""} placeholder={placeholder} disabled={disabled}
      onChange={(event) => onChange(event.target.value)} />
  </div>;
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
    [item.label, item.name, triggers.get(item.name) || item.trigger, ...item.aliases, tags.get(item.name)].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  const unverified = selectable.length - data.availableLoras.length;
  return <details className="lora-picker">
    <summary>LoRA{active.length ? " · " + active.length : ""}{automatic.size > 0 && <span className="lora-auto-mark">авто {automatic.size}</span>}</summary>
    <div className="flow">
      <small>Авто · до трёх LoRA, одна на тему. Ручной выбор имеет приоритет.</small>
      <Toggle label="Автоподбор по сцене" checked={data.autoLora} onChange={(value) => send("auto_lora", value)} />
      <p className="muted">{data.checkpointProfile} · подходит {data.availableLoras.length}</p>
      {unverified > 0 && <Toggle label={"Показать без данных о совместимости · " + unverified} checked={unknown} onChange={setUnknown} />}
      {selectable.length > 0 && <input type="search" aria-label="Поиск LoRA" placeholder="Имя, тег или триггер" value={query} onChange={(e) => setQuery(e.target.value)} />}
      <Toggle label="Каталог с обложками" checked={tiles} onChange={setTiles}/>
      <div className={tiles ? "cover-grid" : "flow"}>
      {[...visible].sort((a,b)=>Number(enabled.has(b.name))-Number(enabled.has(a.name)) || Number(studio.stars.includes("lora:"+b.name))-Number(studio.stars.includes("lora:"+a.name))).map((item) => {
        const match = automatic.get(item.name);
        const trigger = triggers.get(item.name) || item.trigger;
        return <div className="adapter-row" key={item.name}>
          {tiles && <>
            <Thumbnail key={data.adult+item.name+item.coverVersion} bridge={bridge} id={"cover:"+Number(data.adult)+":"+item.coverVersion+":"+item.name}/>
            <button disabled={!data.preview} title="Назначить текущее изображение обложкой этой LoRA в выбранном режиме" onClick={()=>send("cover",item.name)}>Взять из предпросмотра</button>
          </>}
          <div className="row-star"><Star studio={studio} id={"lora:"+item.name}/><Toggle label={item.label || item.name} checked={enabled.has(item.name)} onChange={(v) => send("lora", [item.name, "enabled", v])} /></div>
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

function Calibration({studio}){
  const {field,snapshot:d,book,record}=studio;
  const f=d.fields, base=book.calibration;
  const same=base&&base.checkpoint===f.checkpoint;
  function capture(){
    const seed=String(f.seed||"").trim();
    const fixed=/^[0-9]+$/.test(seed)?seed:String(crypto.getRandomValues(new Uint32Array(1))[0]);
    const setup={checkpoint:f.checkpoint,cfg:f.cfg,steps:f.steps,seed:fixed,width:f.width,height:f.height};
    record({calibration:setup});
    apply(setup,0);
  }
  function apply(setup,delta){
    const {steps,seed,width,height}=setup;
    const cfg=Math.max(0,Math.min(30,Number(setup.cfg)+delta));
    for(const [k,v] of Object.entries({seed,width,height,steps,cfg,hires:1,batch_size:1,batch_count:1}))field(k,v);
  }
  return <details className="lora-picker"><summary>Калибровка CFG · один кадр за раз</summary><div className="flow">
    <small>Зафиксируйте размер, шаги и seed. При случайном seed будет выбран новый. Пакет и второй проход сбросятся до одного кадра. Не меняйте промпт и LoRA между проверками.</small>
    <button disabled={!f.checkpoint||d.generationBusy} onClick={capture}>Зафиксировать текущие значения</button>
    {same&&<><small>Seed {base.seed} · {base.steps} шагов · {base.width} × {base.height}</small>
      <div className="inline">{[-0.5,0,0.5].map(delta=><button key={delta} disabled={d.generationBusy||base.cfg+delta<0||base.cfg+delta>30} onClick={()=>apply(base,delta)}>{delta===0?"Исходный":"CFG"} {(Number(base.cfg)+delta).toFixed(2)}</button>)}</div>
      <small>Каждый вариант запускайте вручную. Сравните результаты в галерее, затем сохраните удачные параметры в личном профиле.</small></>}
  </div></details>
}

function RenderOptions({ data, send, field, studio }) {
  const preset = data.generationPreset;
  const numbers = [
    ["width", "Ширина", 8], ["height", "Высота", 8], ["steps", "Шаги", 1],
    ["cfg", "CFG", 0.1], ["batch_size", "Кадров в пакете", 1],
    ["batch_count", "Пакетов", 1], ["denoise", "Denoise", 0.01],
  ];
  return <section className="editor flow">
    <h2>Графическая модель и рендер</h2>
    <div className="inline">{[["eco","Экономия"],["balanced","Профиль модели"],["quality","Больше шагов"]].map(([id,label])=><button key={id} onClick={()=>field("performance",id)}>{label}</button>)}<button disabled={data.generationBusy} onClick={()=>send("release_vram")}>Выгрузить модели ComfyUI</button></div>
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
      ["Откровенный рейтинг Pony / Animagine", "В рабочем пространстве 18+ Studio добавляет тег рейтинга для Pony и Animagine. Эффект зависит от checkpoint и промпта."],
      ["Генерировать после промпта", "Отправляет задание сразу после составления промпта из описания. Оставь выключенным, если хочешь сначала проверить текст или автоподбор LoRA."],
    ]}>
      {preset.steps ? <p><strong>Старт для {data.checkpointProfile}</strong><br />{preset.width} × {preset.height} · {preset.steps} шагов · CFG {preset.cfg} · {preset.sampler} / {preset.scheduler} · {data.architecture==="Anima"?"отдельный Qwen Image VAE":"встроенный VAE"}. Для возврата используйте «Сбросить к стартовым».</p>
        : <p>Для этой модели встроенного пресета нет. Возьми значения из её карточки и начни с одного кадра в пакете.</p>}
    </ParameterHelp>
    <Select label="Checkpoint · ComfyUI" value={data.fields.checkpoint} options={studio.ranked(data.checkpoints,"model:")} blank={data.checkpoints.length ? undefined : "Нет модели"} onChange={(v) => field("checkpoint", v)} />
    <Select label="Текстовая модель · GGUF / Ollama" value={data.promptModel} options={studio.ranked(data.textModels,"text:")} blank="Из настроек Studio" onChange={(v) => field("promptModel", v)} />
    <label className="select-field"><span>Стиль</span><input value={data.style} placeholder="Без заданного стиля" onChange={(e) => field("style", e.target.value)} /></label>
    <div className="inline">
      <button onClick={() => send("loras")}>Настроить LoRA</button>
      <button onClick={() => send("lora_folder")}>Папка LoRA</button>
    </div>
    <Calibration studio={studio}/>
    <div className="model-profile">
      <strong>{data.personalProfile?.steps?"Личный профиль":"Стартовые настройки"}</strong>
      <small>Настройки записываются только по кнопке. При переключении загружается профиль этой модели с одним кадром. Seed, текст и LoRA в профиль не входят.</small>
      <div className="inline">
        <button disabled={!data.fields.checkpoint} onClick={()=>field("saveRender",true)}>Сохранить для этой модели</button>
        {data.personalProfile?.steps&&<button onClick={()=>field("loadRender",true)}>Вернуть сохранённые</button>}
        <button disabled={!data.fields.checkpoint} onClick={()=>{if(!data.personalProfile?.steps||window.confirm("Удалить личный профиль только этой модели и применить стартовые параметры?"))field("preset",true)}}>Сбросить к стартовым</button>
      </div>
      {!data.personalProfile?.steps&&preset.steps&&<small>Рекомендация · {preset.width} × {preset.height} · {preset.steps} шагов · CFG {preset.cfg} · {preset.sampler} / {preset.scheduler}</small>}
      {data.personalProfile?.steps&&<small>Сохранено · {data.personalProfile.width} × {data.personalProfile.height} · {data.personalProfile.steps} шагов · CFG {data.personalProfile.cfg} · {data.personalProfile.sampler} / {data.personalProfile.scheduler}</small>}
    </div>
    <LoraStrength data={data} send={send} />
    <details className="lora-picker"><summary>Композиция и второй проход{data.fields.hires > 1 ? " · ×" + data.fields.hires : ""}</summary>
      <div className="flow">
        <Select label="Увеличение с детализацией" value={data.fields.hires} options={[["Выключено",1],["×1,25",1.25],["×1,5",1.5],["×2",2]]} onChange={(v) => field("hires",Number(v))} />
        <p className="muted">Начните с ×1,25 и одного кадра. Второй проход требует больше видеопамяти. Для Inpainting отключите его.</p>
        {data.fields.region_grid&&<button onClick={()=>field("region_grid","")}>Отключить карту конструктора для ручной разметки</button>}
        <div className="grid-pair">{[["region_left","Слева"],["region_right","Справа"]].map(([key,title]) => <label key={key} className="text-field"><span>{title}</span><input disabled={!!data.fields.region_grid} maxLength={800} value={data.fields[key]} placeholder="Теги" onChange={(e) => field(key,e.target.value)} /></label>)}</div>
        <p className="muted">Общее описание действует на весь кадр. Здесь укажите отличия двух половин, например day и night.</p>
      </div>
    </details>
    {data.adult && <Toggle label="Откровенный рейтинг Pony / Animagine" checked={data.explicit} onChange={(v) => field("explicit", v)} />}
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
      <QueueRows data={data} send={send}/>
    </details>}
  </section>;
}

// Groups include both model tags and descriptive prompt phrases.
const adultTags=[
  ["Соло · позы",[
    ["Соло","solo"],["На четвереньках","all fours"],["Наклон вперёд","bent over"],
    ["Грудь внизу, бёдра подняты","top-down bottom-up"],["Прогиб спины","arched back"],
    ["На спине","on back"],["На животе","on stomach"],
    ["На боку","on side"],["Ноги подняты","legs up"],["Ноги врозь","spread legs"],...tagList("На одном колене:one knee on ground|Сидя с разведёнными коленями:knees apart|Колени вместе, стопы врозь:knees together feet apart|Лёжа с согнутыми ногами:lying with bent knees|Ноги у стены:legs against wall|Ноги на спинке дивана:legs over couch|Одна нога поднята:one leg up|Одна нога выпрямлена:one leg extended|Лодыжки скрещены:crossed ankles|Колени подтянуты к плечам:knees to shoulders|Высоко поднятые бёдра:hips raised|Упор на локти:on elbows|Наклон через стол:bent over table|Наклон через край кровати:bent over bed|Опора на стену руками:hands on wall|Опора на зеркало:hands on mirror|На коленях спиной к зрителю:kneeling from behind|На краю ванны:sitting on bathtub edge|Верхом на стуле:straddling chair|Лёжа поперёк кровати:lying across bed|Сидя на пятках в профиль:kneeling in profile|Поза мостика:bridge pose|Поза бабочки:butterfly stretch|Поза голубя:pigeon pose|Сидя на столешнице:sitting on counter|Лёжа с руками над головой:arms above head|Поворот бёдер:hip tilt|Бёдра назад:ass up"),
    ...tagList("Сидя с опорой на одну руку:sitting supported by one arm|Сидя с ногами в сторону:legs folded to one side|На коленях с поворотом корпуса:kneeling with torso twist|На животе с поднятыми стопами:lying on stomach feet up|На спине с одной согнутой ногой:lying on back with one knee bent|На боку с рукой под головой:side lying with hand under head|Стоя со скрещёнными лодыжками:standing with ankles crossed|Полусидя у изголовья:reclining against headboard")]],
  ["Ракурс и выражение",[
    ["Взгляд через плечо","looking back"],["Акцент на ягодицах","ass focus"],
    ["Румянец","blush"],["Высунутый язык","tongue out"],["Обнажённая фигура","nude"],["Распахнутая одежда","open clothes"],
    ...tagList("Сзади сверху:from above and behind|Сзади снизу:from below and behind|Спереди сверху:high angle front view|Спереди снизу:low angle front view|Сбоку сверху:high angle side view|Сбоку снизу:low angle side view|Строгий профиль слева:left profile|Строгий профиль справа:right profile|Три четверти спереди:front three-quarter view|Через левое плечо:over the left shoulder|Через правое плечо:over the right shoulder|Камера на уровне бёдер:hip level shot|Камера на уровне груди:chest level shot|Камера у щиколоток:ankle level shot|От ног к лицу:view from the feet|От головы к ногам:view from above the head|От первого лица лёжа:lying down pov|Камера на подушке:pillow level shot|Вид от изножья кровати:view from the foot of the bed|Сквозь приоткрытую дверь:through a half-open door|Через отражение в окне:window reflection shot|Лицо в боковом зеркале:face reflected in side mirror|Профиль на фоне света:backlit profile|Крупный план через плечо:over-the-shoulder close-up|Кадр от губ до ключиц:lips to collarbone crop|Кадр от талии до колен:waist to knees crop|Акцент на линии плеч:shoulder focus|Акцент на лопатках:shoulder blade focus|Взгляд сверху на зрителя:looking down at viewer|Взгляд через ресницы:looking through eyelashes")]],
  ["Персонажи и жанры",[
    ["Футанари","futanari","Вымышленный персонаж с сочетанием женских и мужских половых признаков"],
    ["Юри","yuri","Романтическая или интимная сцена между взрослыми женщинами"],
    ["Яой","yaoi","Романтическая или интимная сцена между взрослыми мужчинами"],["Поцелуй","kiss"]]],
  ["Взрослые персонажи",[
    ["Взрослый персонаж","adult"],["Зрелая женщина · MILF","milf"],
    ["Миниатюрная взрослая женщина","petite adult woman"],["Невысокий рост","short stature"],
    ["Мускулистый мужчина","muscular male"],["Мускулистая женщина","muscular female"],["Борода","beard"],["Щетина и борода","facial hair"],
    ["Волосы на теле","body hair"],["Волосы на груди","chest hair"]]],
  ["Интимные действия и игрушки",[
    ["Женская мастурбация","female masturbation"],["Ласки пальцами","fingering"],["Вибратор","vibrator"],["Фаллоимитатор","dildo"],...tagList("Вагинальная стимуляция:vaginal stimulation|Ласки через бельё:masturbation through panties|Ласки двумя руками:two-handed fingering|Стимуляция ладонью:palm rubbing|Мастурбация игрушкой:masturbation with sex toy|Стимуляция струёй воды:shower masturbation|Трение о подушку:pillow humping|Трение бёдер:thigh rubbing|Вибратор с пультом:remote control vibrator|Вибратор-кролик:rabbit vibrator|Виброкольцо:vibrating cock ring|Вибратор для клитора:clitoral vibrator|Вакуумный стимулятор:clitoral suction toy|Вагинальные шарики:ben wa balls|Анальный вибратор:anal vibrator|Анальный фаллоимитатор:anal dildo|Изогнутый фаллоимитатор:curved dildo|Рельефная игрушка:ribbed dildo|Силиконовая игрушка:silicone dildo|Двусторонний вибратор:double-ended vibrator|Вибратор в белье:vibrator in panties|Игрушка в руке:holding sex toy|Использование фаллоимитатора:dildo insertion|Демонстрация игрушки:presenting sex toy|Игрушки на постели:sex toys on bed")]],
  ["Парные позы и действия",[["Сзади на четвереньках","doggystyle"],["Наездница","cowgirl position"],["Миссионерская","missionary"],["Куннилингус","cunnilingus"],["Минет","fellatio"],["Трибадизм","tribadism"],["Пеггинг","pegging","Проникновение страпоном в партнёра"],["Стимуляция рукой","handjob"],["Анилингус","anilingus"],["Двойное проникновение","double penetration"],["Секс сзади","sex from behind"]]],
  ["Вульва и вагинальная стимуляция",[
    ["Киска","pussy"],["Фокус на вульве","pussy focus"],["Раздвинутые половые губы","spread pussy"],
    ["Клитор","clitoris"],["Стимуляция клитора","clitoral stimulation"],["Естественная смазка","pussy juice"],
    ["Вагинальное проникновение","vaginal"],["Семяизвержение во влагалище","cum in pussy"]]],
  ["Анальная стимуляция",[
    ["Анус","anus"],["Анальное проникновение","anal"],["Анальные ласки пальцами","anal fingering"],
    ["Раздвинутые ягодицы","spread ass"],["Раскрытый анус","spread anus"],["Анальная пробка","butt plug"],
    ["Анальные шарики","anal beads"],["Массажёр простаты","prostate massager"],["Страпон","strap-on"],
    ["Семяизвержение в анус","cum in ass"]]],
  ["Мужская анатомия и соло",[
    ["Мужская мастурбация","male masturbation"],["Пенис","penis"],["Фокус на пенисе","penis focus"],
    ["Эрекция","erection"],["Яички","testicles"],["Захват рукой","penis grab"],["Эрекционное кольцо","cock ring"]]],
  ["Бельё и аксессуары",[["Корсет","corset"],["Кружевное бельё","lace lingerie"],["Подвязки","garter straps"],["Чулки","stockings"],["Трусики в сторону","panties aside"],["Прозрачное бельё","see-through lingerie"],["Стринги","thong"],["Латекс","latex"],["Сетка","fishnets"],["Руки за спиной","arms behind back"]]],
  ["Грудь и прикосновения",tagList("Маленькая грудь:small breasts|Средняя грудь:medium breasts|Большая грудь:large breasts|Обнажённая грудь:breasts out|Одна грудь открыта:one breast out|Прикрывает грудь:covering breasts|Сжимает грудь:breasts squeezed together|Приподнимает грудь:breast lift|Грудь у стекла:breasts on glass|Соски:nipples|Пирсинг сосков:nipple piercing|Связанная грудь:breast bondage|Сжимает свою грудь:grabbing own breast|Между грудей:between breasts|Сосание груди:breast sucking")],
  ["Соло и крупный план",tagList("Мастурбация:masturbation|Футанари соло:futanari masturbation|Раздвигает губы сама:spreading own pussy|Вагинальная игрушка:vaginal object insertion|Анальная игрушка:anal object insertion|След смазки:pussy juice trail|Пятно смазки:pussy juice stain|Влажная кожа:wet skin|Пот:sweat|Масло на теле:oiled skin|Облизывает губы:licking lips|Прикусывает губу:biting lip|Приоткрытый рот:parted lips|Прикрытые глаза:half-closed eyes|Закрытые глаза:closed eyes|Ахэгао:ahegao|Слюна:drooling|Покрасневшее лицо:flushed face|Дрожь:trembling|Игрушка:sex toy")],
  ["Парные сцены",tagList("Наездница на корточках:squatting cowgirl position|Обратная наездница:reverse cowgirl position|Стоя:standing sex|На боку:sideways sex|Лицом к лицу:face-to-face|На коленях партнёра:sitting on lap|Глубокий поцелуй:french kiss|Объятие сзади:hug from behind|Взаимная мастурбация:mutual masturbation|Между грудей:paizuri|Между бёдер:thigh sex|Поза 69:69|Оральные ласки:oral|После вагинального секса:after vaginal|На груди:cum on breasts") ]
,
  ["Хентай · мимика",tagList("Прикусывает губы:lip biting|Смущение:embarrassed|Тяжёлое дыхание:heavy breathing|Пар от дыхания:visible breath|Прищур:narrowed eyes|Взгляд вверх:looking up|Закатывание глаз:rolling eyes|Подмигивание:one eye closed|Зрачки-сердца:heart-shaped pupils|Сердца в глазах:heart in eye|Высунутый язык вбок:tongue out to side|Кусает перчатку:glove biting|Соблазнительная улыбка:seductive smile|Облизывает палец:finger licking|Палец у губ:finger to mouth|Палец во рту:finger in mouth|Манга-эффекты:sound effects|Пар:steam|Линии движения:motion lines|Сердечки:heart|Торогао · томное выражение:torogao|Гэсугао · злорадная гримаса:gesugao|Доягао · самодовольная улыбка:doyagao|Ошалевшее выражение:fucked silly|Стон:moaning|Затуманенный взгляд:dazed|Растерянность от смущения:flustered|Глаза сведены к переносице:cross-eyed|Пустой взгляд:empty eyes|Приподнятые уголки глаз:upturned eyes|Глаза на мокром месте:tearing up|Искры в глазах:sparkling eyes|Суженные зрачки:constricted pupils|Расширенные зрачки:dilated pupils|Без зрачков:no pupils|Розовые зрачки:pink pupils|Светлые сияющие зрачки:bright pupils|Зрачки в форме крестиков:x-shaped pupils|Зрачки-цветочки:flower-shaped pupils|Зрачки-ромбы:diamond-shaped pupils|Зрачки разной формы:mismatched pupils|Лёгкий румянец:light blush|Краснеет всё лицо:full-face blush|Румянец на носу:nose blush|Покрасневшие уши:ear blush|Румянец на плечах:shoulder blush|Румянец по телу:body blush|Стилизованный румянец:blush stickers|Лицо в тени:shaded face|Дрожащая линия рта:wavy mouth|Губы бантиком:pursed lips|Открытый рот:open mouth|Капля слюны:saliva drip|Прикусывает свой палец:biting own finger|Закусывает ткань одежды:biting clothes|Пирсинг языка:tongue piercing|Вздрагивание:twitching|Видимый выдох:breath|Сердечко в облачке речи:spoken heart|Многоточие в облачке:spoken ellipsis|Знак восклицания в облачке:spoken exclamation mark|Стиснутые зубы:clenched teeth|Видны верхние зубы:upper teeth only|Видны клыки:fang out|Прикрывает рот рукой:hand over own mouth")],
  ["Откровенные наряды",tagList("Боди:bodysuit|Прозрачное боди:see-through bodysuit|Сетчатое боди:fishnet bodysuit|Латексный костюм:latex bodysuit|Кожаная сбруя:leather harness|Открытая промежность:crotchless panties|Бельё без чашек:cupless bra|Пояс для чулок:garter belt|Микробикини:micro bikini|Верёвочное бикини:string bikini|Слинг-бикини:sling bikini|Наклейки на соски:pasties|Мокрая рубашка:wet shirt|Прозрачная рубашка:see-through shirt|Голое тело под фартуком:naked apron|Халат нараспашку:open robe|Поднятая юбка:skirt lift|Открытая спина:backless dress|Платье с разрезом:high slit|Без бюстгальтера:no bra|Без трусиков:no panties|Спущенное бельё:panties down|Бельё на одной ноге:panties around one leg|Сапоги до бедра:thighhigh boots|Каблуки:high heels")],
  ["Эротические ракурсы",tagList("Из-под юбки:upskirt|Вырез сверху:downblouse|С уровня бёдер:hip focus|Между ног:between legs|Фокус на промежности:crotch focus|Грудь крупно:breast focus|Бёдра крупно:thigh focus|Живот:navel focus|Ягодицы крупно:butt focus|Фокус на белье:panty focus|Вид снизу:from below|Сверху вниз:from above|Через зеркало:mirror selfie|Субъективный ракурс:pov hands|На стекле:pressed against glass|Частичный кадр:cropped torso|Ноги к зрителю:feet towards viewer|На краю кровати:sitting on bed|На коленях спиной:back view kneeling|На столе:on table|У поручня:holding railing|На диване:on couch")],
  ["Ласки и игрушки",tagList("Стимуляция сосков:nipple stimulation|Щипки сосков:nipple tweak|Зажимы на соски:nipple clamps|Игра с грудью:breast play|Пальцы в себе:self fingering|Пальцы во влагалище:fingers in pussy|Мастурбация через одежду:masturbation through clothes|Массажёр-вибратор:hitachi magic wand|Вибратор-пуля:bullet vibrator|Двусторонний фаллоимитатор:double dildo|Прозрачная игрушка:transparent dildo|Фаллоимитатор на присоске:suction cup dildo|Машина для секса:sex machine|Смазка:lubricant|Пробка с хвостом:tail plug|Анальный хвост:anal tail|Вибрирующая пробка:vibrating butt plug|Мастурбатор:onahole|Дрочка двумя руками:two-handed masturbation|Эякуляция:ejaculation|Предэякулят:precum|Оргазм:orgasm|Сквирт:squirting")],
  ["Парные · близость",tagList("Глубокое проникновение:deep penetration|Поза ложек:spooning|Сидя лицом к лицу:sitting sex|На столе:sex on table|У стены:sex against wall|Поднятая нога:leg lift|Ноги на плечах:legs over shoulders|Сцепленные ноги:legs around waist|Поцелуй в шею:neck kiss|Ласка уха:ear licking|Касание языками:tongue kiss|Объятия в постели:bed hug|Ласки грудью:breast smother|Лицо между бёдер:face between thighs|Лицом к промежности:face to crotch|Сидение на лице:facesitting|Ласки ногами:footjob|Стимуляция яичек:ball fondling|Оральные ласки яичек:ball licking|Глубокий минет:deepthroat|Минет через презерватив:condom fellatio|Стимуляция пальцами партнёра:fingering another|Взаимные ласки:mutual oral|Поза ножницы:scissoring|Презерватив:condom|Использованный презерватив:used condom|После секса:after sex|Эякуляция на живот:cum on stomach|Эякуляция на ягодицы:cum on ass|Эякуляция на лицо:facial|Во рту:cum in mouth|На теле:cum on body")]
,
    ["Фэнтези · 18+",tagList("Суккуб:succubus|Инкуб:incubus|Метка суккуба:succubus tattoo|Метка на животе:womb tattoo|Сердце на хвосте:heart-tipped tail|Ремни поверх белья:lingerie harness|Доспех-бикини:bikini armor|Цепочки на теле:body chain|Золотые украшения на груди:gold nipple jewelry|Полупрозрачная мантия:see-through robe|Кружевная подвязка:lace garter|Корсет под грудью:underbust corset")],
    ["Хентай · детали",tagList("Сердечки вокруг лица:floating hearts|Прикушенная губа:biting own lip|Нить слюны:saliva trail|Следы поцелуев:lipstick marks|Засос:hickey|Сбившееся дыхание:panting|Капли пота:sweatdrop|Следы от белья:clothing imprint|Спущенная бретелька:strap slip|Приподнятый подол:dress lift")],
    ["Бельё · материалы",tagList("Кружевное боди:lace bodysuit|Бюстгальтер с открытыми чашками:open cup bra|Стринги на завязках:side-tie panties|Прозрачные трусики:see-through panties|Шёлковый пеньюар:silk negligee|Сбившиеся чулки:thighhighs pulled down|Латексные перчатки:latex gloves")],
    ["Парные · взрослые",tagList("Взаимные оральные ласки:69 position|В объятиях стоя:standing carry sex|На коленях партнёра:lap sex|Ручная стимуляция сзади:handjob from behind|Поцелуй в грудь:breast kiss|Взаимные прикосновения:mutual groping")],
    ["Соло · аксессуары",tagList("Массажёр-палочка:wand massager|Стеклянный фаллоимитатор:glass dildo|Цепочка между сосками:nipple chain|Бутылочка смазки:lube bottle|Зеркало в руке:hand mirror")],
    ["Будуар · образы",tagList("Шёлковый халат:silk robe|Неглиже:negligee|Бэбидолл:babydoll lingerie|Корсет на шнуровке:lace-up corset|Бельё с ремешками:strappy lingerie|Вышитое бельё:embroidered lingerie|Сетчатые чулки:fishnet thighhighs|Чулки со швом:seamed stockings|Высокие подвязки:thigh garters|Пеньюар с перьями:feather-trimmed robe|Атласные перчатки:satin gloves|Маска из кружева:lace mask")],
    ["Будуар · настроение",tagList("Будуарная съёмка:boudoir photography|Интимный портрет:intimate portrait|Манящий жест:beckoning gesture|Томный взгляд:bedroom eyes|Влажная кожа:dewy skin|Капли масла:oil droplets|Слегка взъерошенные волосы:bedhead|След помады на шее:lipstick on neck|Зеркальный потолок:mirrored ceiling")],
    ["Обнажение · детали",tagList("Обнажённая спина:bare back|Открытые плечи:bare shoulders|Обнажённые бёдра:bare thighs|Грудь сбоку:sideboob|Грудь снизу:underboob|Рубашка нараспашку:open shirt|Спущенное платье:dress falling off shoulders|Слегка спущенное бельё:partially removed underwear|Простыня на теле:sheet cover|Полотенце на бёдрах:towel around waist|Без одежды под пальто:naked coat|Только украшения:nude with jewelry")],
    ["Тематические образы · 18+",tagList("Латексная кошка:latex catsuit|Корсет из винила:vinyl corset|Бурлеск:burlesque dancer|Танец у шеста:pole dancing|Костюм кролика:bunny suit|Прозрачная сорочка:sheer nightgown|Открытый купальник:slingshot swimsuit|Купальник с вырезами:cutout swimsuit|Боди с высоким вырезом:highleg leotard")],
    ["Кинк · аксессуары",[["Атласные ленты","satin ribbons"],["Перьевой веер","feather fan"],["Латексные чулки","latex thighhighs"],["Корсетный пояс","corset belt"],["Цепочка на талии","waist chain"]]],
  ["Соло · чувственные позы",tagList("Прижимает грудь руками:breast hold|Прикрывает бёдра:covering crotch|Приподнимает рубашку:shirt lift|Приспускает трусики:pulling panties down|Поправляет бюстгальтер:adjusting bra|Снимает чулки:removing stockings|Расстёгивает пуговицы:unbuttoning shirt|Палец под бретелькой:strap pull|Рука под рубашкой:hand under shirt|Рука в белье:hand in panties|Выгибается на кровати:arched back on bed")],
    ["Парные · прикосновения",[["Рука на талии","hand on another's waist"],["Рука на бедре","hand on another's thigh"],["Поцелуй в плечо","shoulder kiss"],["Поцелуй в живот","stomach kiss"],["Поцелуй в бедро","thigh kiss"],["Сплетённые пальцы","interlocked fingers"],["Верхом на партнёре","straddling another"],["Вместе в ванне","bathing together"]]],
  ["Интимная обстановка",tagList("Студия с красным светом:red-lit studio|Комната с зеркалами:mirrored room|Шёлковые простыни:silk sheets|Мятые простыни:rumpled bedsheets|Лепестки роз на кровати:rose petals on bed|Кровать с балдахином:canopy bed|Полупрозрачная занавеска:sheer curtain|Ванна с пеной:bubble bath|Запотевшее зеркало:fogged mirror|Душевая кабина:shower stall|Частный горячий источник:private onsen|Силуэт за ширмой:silhouette behind screen")],
    ["Соло · зеркало и камера",tagList("Зеркало в полный рост:full-length mirror|Съёмка со штатива:tripod shot|Селфи сверху:selfie from above|Селфи со спины:rear view selfie|Снимок в примерочной:fitting room selfie|Отражение спины:back reflected in mirror|Взгляд на своё отражение:looking at own reflection|Сидя перед зеркалом:sitting in front of mirror|На коленях перед зеркалом:kneeling in front of mirror|Фотография в ванной:bathroom selfie|Камера между коленями:camera between knees|Лицо вне кадра:head out of frame")],
    ["Соло · мужские позы",tagList("Мускулистая спина:muscular back|Напрягает мышцы:flexing|Поза двойной бицепс:double biceps pose|Видны мышцы пресса:defined abs|Рука за поясом:hand in waistband|Спускает боксёры:pulling down boxers|Расстёгивает ремень:unbuckling belt|Распахнутая рубашка:open dress shirt|Приподнимает полотенце:towel lift|В боксерах:boxer briefs|Только галстук:naked necktie|Демонстрирует торс:showing abs")],
    ["Парные · близкий контакт",tagList("Объятие лицом к лицу:face-to-face hug|Прижимается грудью:breasts pressed against another|Объятие за талию:arms around waist|Обхватывает шею руками:arms around neck|Держит за бёдра:holding another's hips|Приподнимает подбородок:chin lift|Касание лбами:forehead touch|Поцелуй у стены:kiss against wall|Поцелуй лёжа:lying kiss|Поцелуй под душем:shower kiss|Сидя друг напротив друга:sitting face-to-face|Лёжа лицом к лицу:lying face-to-face")],
    ["Парные · варианты поз",tagList("Обратная миссионерская:reverse missionary|Наездница с наклоном:leaning forward cowgirl|Боком на партнёре:sideways cowgirl|Сидя в кресле:chair sex|Лёжа на животе:prone bone|Колени на плечах:knees on shoulders|Поза лотоса:lotus position|Лёжа на боку:side lying sex|Стоя лицом к лицу:standing face-to-face sex|На краю кровати:sex on edge of bed|Сидя спиной к партнёру:reverse sitting sex|В душе:shower sex")],
    ["Бельё · фасоны",tagList("Пояс-корсет:waist cincher|Кружевная комбинация:lace slip|Бюстгальтер балконет:balconette bra|Бюстгальтер без бретелей:strapless bra|Бралетт:bralette|Бельё из сетки:mesh lingerie|Кружевные трусики:lace panties|Атласные трусики:satin panties|Трусики с высокой талией:high-waist panties|Боди с вырезами:cutout bodysuit|Прозрачные чулки:sheer thighhighs|Только чулки:naked thighhighs")],
    ["Будуар · свет и детали",tagList("Контровой свет на коже:backlit skin|Блики на влажной коже:wet skin highlights|Свет сквозь жалюзи:venetian blind shadows|Силуэт за стеклом:silhouette behind glass|Мягкий свет от лампы:bedside lamp lighting|Тени от кружева:lace shadows|Свет свечей на коже:candlelit skin|Запотевшее стекло душа:steamy shower glass|Капли на шее:water droplets on neck|Следы от бретелей:bra strap marks|Следы от чулок:stocking marks|Мягкий фокус:soft focus")],
    ["Соло · лёжа и полулёжа",tagList("Лёжа на спине по диагонали:lying diagonally on bed|На боку с согнутой ногой:lying on side with bent knee|На спине с поднятыми коленями:lying on back knees up|На животе со скрещёнными лодыжками:lying prone ankles crossed|На боку с опорой на локоть:side reclining pose|Свесив голову с кровати:head hanging off bed|Полулёжа в кресле:reclining in armchair|Полулёжа на шезлонге:reclining on sun lounger|Подушка между коленями:pillow between knees|Прижимает подушку к груди:hugging pillow|Ноги на подушках:legs on pillows|Одеяло до талии:blanket around waist|Одна рука под головой:hand behind head")],
    ["Соло · у стены и мебели",tagList("Спиной к стене:back against wall|Нога на стуле:foot on chair|Одна нога на кровати:one foot on bed|Упор лопатками в стену:shoulders against wall|Сидя на подлокотнике:sitting on armrest|Сидя на туалетном столике:sitting on vanity|На коленях на диване:kneeling on couch|Поза на высоком табурете:sitting on bar stool|Ладони на столешнице:hands on counter|Опора на изголовье:leaning on headboard|В дверном проёме:leaning against doorframe|Прогиб у перил:arching against railing")],
    ["Соло · пластика тела",tagList("Перенос веса на бедро:hip pop|Изгиб силуэта:s-curve pose|Вытянутая шея:neck stretched|Голова запрокинута:head back|Подбородок приподнят:chin up|Одна рука над головой:one arm up|Руки в волосах:hands in hair|Пальцы у ключицы:hand on collarbone|Рука на пояснице:hand on lower back|Ладонь на животе:hand on own stomach|Касание бёдер:hand on own thigh|Ладони на ягодицах:hands on own ass|Разводит колени руками:holding knees apart|Прижимает грудь предплечьями:arm bra")],
    ["Соло · раздевание",tagList("Снимает футболку:removing shirt|Стягивает платье:pulling dress down|Развязывает халат:untying robe|Расстёгивает молнию:unzipping clothes|Расстёгивает лифчик:unhooking bra|Снимает лифчик:removing bra|Держит бельё в руке:holding underwear|Снимает перчатку:removing gloves|Снимает колготки:removing pantyhose|Спускает шорты:pulling shorts down|Развязывает бикини:untying bikini|Поправляет подвязку:adjusting garter|Одежда у ног:clothes around feet|Рубашка на одном плече:shirt off one shoulder")],
    ["Соло · ласки",tagList("Ласкает грудь:massaging own breasts|Сжимает соски:nipple pinch|Ласки через ткань:rubbing through clothes|Ладонь между бёдер:hand between thighs|Ласки под одеялом:masturbation under covers|Ласки перед зеркалом:mirror masturbation|Ласки в ванной:bathtub masturbation|Сидя с игрушкой:seated masturbation|Ласки лёжа на боку:sideways masturbation|Ласки стоя:standing masturbation|Одновременная стимуляция:dual stimulation|Вибратор между бёдер:vibrator between thighs|Вибратор у груди:vibrator on breasts")],
    ["Игрушки · варианты",tagList("Массажёр с круглой головкой:wand vibrator|Мини-вибратор:mini vibrator|Носимый вибратор:wearable vibrator|Вибратор в виде яйца:vibrating egg|Пульт в руке:holding vibrator remote|Вибрирующий фаллоимитатор:vibrating dildo|Реалистичный фаллоимитатор:realistic dildo|Фаллоимитатор на стене:wall mounted dildo|Игрушка на присоске к зеркалу:dildo on mirror|Надувная пробка:inflatable butt plug|Пробка с кристаллом:jeweled butt plug|Пробка с бантом:bow butt plug|Стеклянная пробка:glass butt plug|Смазка на игрушке:lubricated dildo")],
    ["Парные · ласки и поцелуи",tagList("Поцелуй в спину:back kiss|Поцелуй в ключицу:collarbone kiss|Поцелуй в ухо:ear kiss|Поцелуй в поясницу:lower back kiss|Ласки языком у шеи:licking neck|Лёгкое покусывание губы:lip biting kiss|Касание языками:tongue touching|Ладонь на затылке:hand on another's head|Ладонь на щеке:hand on another's cheek|Пальцы в волосах:hand in another's hair|Объятие под одеялом:cuddling under blanket|Массаж спины:back massage|Массаж с маслом:oil massage")],
    ["Парные · ручная стимуляция",tagList("Ласки партнёра рукой:manual stimulation|Стимуляция через бельё:fingering through panties|Ласки груди партнёра:breast fondling|Стимуляция обеими руками:two-handed handjob|Стимуляция со смазкой:lubricated handjob|Стимуляция между бёдрами:intercrural sex|Совместная игра с игрушкой:shared sex toy|Вибратор у партнёра:using vibrator on another|Ласки сзади:fingering from behind|Взаимные ласки пальцами:mutual fingering|Стимуляция сосков партнёра:playing with another's nipples")],
    ["Парные · положение тел",tagList("На коленях лицом друг к другу:kneeling face-to-face|На боку в объятиях:side embrace|Сидя на бёдрах партнёра:sitting on another's thighs|Соприкасаются грудью:chest to chest|Партнёр приподнимает ногу:holding another's leg|Удерживает за талию:holding another's waist|Держит за ягодицы:grabbing another's ass|Верхом лицом к партнёру:face-to-face straddling|Верхом спиной к партнёру:reverse straddling|Поза у окна:sex against window|На диване:sex on couch|На столешнице:sex on counter|В ванной:bathtub sex")],
    ["Парные · оральные ласки и позы",tagList("Оральные ласки сидя:seated fellatio|Оральные ласки стоя:standing fellatio|Оральные ласки сбоку:sideways fellatio|Ласки языком у груди:licking breasts|Ласки сосков языком:nipple licking|Ласки внутренней стороны бедра:licking inner thigh|Ласки клитора языком:clitoral licking|Куннилингус со спины:cunnilingus from behind|Куннилингус сидя:seated cunnilingus|Взаимные ласки на боку:sideways 69|Лицо у паха:face near crotch|Рука на бедре партнёра:holding another's thigh")],
    ["Парные · юри и яой",tagList("Две взрослые женщины:two adult women|Двое взрослых мужчин:two adult men|Женская пара:female couple|Мужская пара:male couple|Соприкосновение грудью:breast to breast|Взаимные ласки груди:mutual breast play|Взаимная стимуляция руками:mutual handjob|Трение пенисами:frottage|Двойная игрушка для пары:shared double dildo|Партнёрша со страпоном:woman wearing strap-on|Объятие мускулистых мужчин:muscular male couple")],
    ["Мужские образы · 18+",tagList("Атлетическое телосложение:athletic male|Широкие плечи:broad shoulders|Узкая талия:narrow waist|Дорожка волос на животе:happy trail|Рельефные руки:muscular arms|Расстёгнутые брюки:open pants|Брюки спущены:pants down|Боксёры на бёдрах:boxers pulled down|Мужские плавки:swim briefs|Мужские стринги:male thong|Мужская портупея:male chest harness|Голый торс под пиджаком:bare chest under jacket")],
    ["Бельё · комплекты",tagList("Кружевной комплект:lace lingerie set|Шёлковый комплект:silk lingerie|Корсет и чулки:corset and stockings|Прозрачный лифчик:see-through bra|Бюстгальтер с вырезами:cutout bra|Чулки с бантами:bow thighhighs|Колготки с вырезом:crotchless pantyhose|Чулки с кружевным верхом:lace-trimmed thighhighs|Бельё с жемчугом:pearl lingerie|Жемчужные трусики:pearl panties|Бикини из ремней:strap bikini|Цепочки вместо бикини:chain bikini|Мокрое бельё:wet underwear")],
    ["Фэнтези · костюмы 18+",[["Суккуб в корсете","succubus in corset"],["Открытая мантия ведьмы","open witch robe"],["Сетчатая кольчуга","chainmail bikini"],["Золотые доспехи-бикини","gold bikini armor"],["Танцовщица в вуали","veiled dancer"],["Прозрачные крылья","translucent wings"],["Боди с рунами","runic bodysuit"],["Золотые кольца на бёдрах","gold thigh bands"],["Украшения на рогах","horn jewelry"],["Магическая метка на бедре","glowing thigh tattoo"],["Полупрозрачная туника","sheer tunic"]]],
  ["Будуар · тематические сцены",tagList("Гримёрка кабаре:burlesque dressing room|Спальня в пентхаусе:penthouse bedroom|Шёлковый шатёр:silk pavilion|Ванна у окна:bathtub by window|Комната с татами и футоном:futon on tatami|Ночной бассейн:pool at night|Сауна при свечах:candlelit sauna|Тропический душ:outdoor shower|Красный бархатный диван:red velvet couch|Постель под звёздами:outdoor canopy bed|Камин у кровати:bedroom fireplace|Неон за жалюзи:neon through blinds")],
    ["Будуар · ракурсы",tagList("Камера у изголовья:headboard view|С края матраса:mattress level shot|Сквозь прозрачную ткань:through sheer fabric|Кадр из отражения:mirror shot|Фокус на ключицах:collarbone focus|Фокус на шее:neck focus|Фокус на талии:waist focus|Фокус на изгибе спины:lower back focus|Фокус на внутренней стороне бёдер:inner thigh focus|Акцент на чулках:stocking focus|Вид на спину через зеркало:rear mirror view|Крупный план губ:lips focus")],
    ["БДСМ · Роли и динамика",[["БДСМ","bdsm"],["Женское доминирование","femdom"],["Мужское доминирование","maledom"],["Доминантка","dominatrix"],["Доминирующая поза","dominant pose"],["Подчинённая поза","submissive pose"],["Уверенный взгляд","commanding gaze"],["Опущенный взгляд","downcast eyes"],["Ролевая игра по согласию","consensual roleplay"],["Забота после сцены","aftercare"]]],
    ["БДСМ · Бондаж и шибари",[["Бондаж","bondage"],["Шибари","shibari"],["Верёвки","rope"],["Декоративная обвязка","rope harness"],["Обвязка лентами","ribbon bondage"],["Красная верёвка","red rope"],["Чёрная верёвка","black rope"],["Белая верёвка","white rope"],["Джутовая верёвка","jute rope"],["Узор ромбами","diamond rope pattern"],["Обвязка торса","chest harness"],["Верёвочный корсет","rope corset"],["Обвязка бёдер","thigh harness"],["Декоративные узлы","decorative knots"]]],
    ["БДСМ · Манжеты и фиксация",[["Наручники","handcuffs"],["Кожаные манжеты","leather cuffs"],["Связанные руки","bound arms"],["Связанные запястья","bound wrists"],["Связанные лодыжки","bound ankles"],["Руки связаны спереди","hands tied in front"],["Руки связаны за спиной","hands tied behind back"],["Манжеты на запястьях","wrist cuffs"],["Манжеты на щиколотках","ankle cuffs"],["Мягкие манжеты","padded cuffs"],["Меховые наручники","fuzzy handcuffs"],["Руки в лентах","wrists tied with ribbon"],["Декоративные цепочки","decorative chains"]]],
    ["БДСМ · Ошейники и маски",[["Ошейник","collar"],["Поводок","leash"],["Ошейник с кольцом","o-ring collar"],["Ошейник с колокольчиком","bell collar"],["Кожаный ошейник","leather collar"],["Ошейник с шипами","spiked collar"],["Ошейник с сердцем","heart collar"],["Ошейник с замком","padlock collar"],["Цепочка-поводок","chain leash"],["Поводок в руке","holding leash"],["Повязка на глазах","blindfold"],["Шёлковая повязка","silk blindfold"],["Кружевная повязка","lace blindfold"],["Кожаная полумаска","leather half mask"],["Кляп","gag"],["Кляп-шар","ball gag"]]],
    ["БДСМ · Образы и материалы",[["Латексный корсет","latex corset"],["Кожаный корсет","leather corset"],["Лакированная кожа","patent leather"],["Глянцевый латекс","shiny latex"],["Латексный капюшон","latex hood"],["Латексное платье","latex dress"],["Кожаное боди","leather bodysuit"],["Кожаные перчатки","leather gloves"],["Длинные латексные перчатки","elbow-length latex gloves"],["Кожаные ботфорты","thighhigh leather boots"],["Ремни с пряжками","buckled straps"],["Металлические кольца","metal rings"],["Ботинки на платформе","platform boots"]]],
    ["БДСМ · Реквизит и интерьер",[["Стек","riding crop"],["Стек в руке","holding riding crop"],["Флоггер","flogger"],["Плеть","whip"],["Плеть в руке","holding whip"],["Пэддл","paddle"],["Щекоталка из перьев","feather tickler"],["Скамья для бондажа","bondage bench"],["Андреевский крест","st. andrew's cross"],["БДСМ-студия","bdsm dungeon"],["Кожаное кресло","leather armchair"],["Бархатные портьеры","velvet curtains"],["Красная подсветка","red accent lighting"],["Зеркальная стена","mirrored wall"]]],
  ["Будуар · бельё и детали",tagList("Прозрачный пеньюар:sheer negligee|Мокрый шёлк:wet silk|Полупрозрачное бельё:sheer lingerie")],
  ["Флирт · близость",tagList("След помады:lipstick mark|Шёпот на ухо:whispering in ear|Касание бёдер:hand on thigh|Объятие за талию:arm around waist|Переплетённые ноги:intertwined legs")],
  ["Будуар · позы и ракурсы",tagList("Расстёгивает блузку:unbuttoning blouse|Снимает перчатку зубами:removing glove with teeth|Прижимает простыню:holding sheet over chest|У зеркала:posing in front of mirror|Ракурс у края кровати:bedside view|Взгляд из-под ресниц:half-lidded gaze|Расстёгнутый корсет:unlaced corset")],
    ["Интимные ласки · снаружи",tagList("Ладонь на киске:hand on pussy|Прикрывает киску рукой:covering pussy|Поглаживание вульвы:vulva caress|Растирание киски:pussy rubbing|Массаж клитора:clitoral massage|Трёт клитор пальцем:clitoral rubbing|Щиплет клитор:clitoral pinching|Раздвигает половые губы:spreading labia|Тянет половые губы:labia pulling|Ласки через бельё:rubbing through panties")],
    ["Интимные ласки · пальцы",tagList("Вагинальные ласки пальцами:vaginal fingering|Один палец внутри:one finger in pussy|Два пальца внутри:two fingers in pussy|Три пальца внутри:three fingers in pussy|Глубокие ласки пальцами:deep fingering|Пальцы в смазке:wet fingers|Пальцы в перчатках:gloved fingering|Ласки двумя руками:both hands on pussy|Пальцы у входа:fingers at vaginal entrance|Вагинальный фистинг:vaginal fisting")],
    ["Анальные ласки · пальцы и позы",tagList("Касание ануса:touching anus|Массаж ануса:anal massage|Трёт анус:anal rubbing|Палец у ануса:finger on anus|Палец в анусе:finger in anus|Два пальца в анусе:two fingers in anus|Самостоятельные анальные ласки:anal masturbation|Соло пальцами сзади:anal self fingering|Анальный фистинг:anal fisting|Акцент на анусе:anus focus|Анальное раскрытие:anal gape|Раздвигает свои ягодицы:spreading own ass")],
    ["Игрушки · положение и действие",tagList("Вибратор на клиторе:vibrator on clitoris|Вибратор поверх белья:vibrator over panties|Вибратор внутри:vibrator in pussy|Анальный вибратор внутри:vibrator in anus|Игрушка у входа:dildo at vaginal entrance|Вагинальный фаллоимитатор:dildo in pussy|Фаллоимитатор в анусе:dildo in anus|Сидит на игрушке:sitting on dildo|Пробка под бельём:butt plug under panties|Вставляет пробку:butt plug insertion|Вынимает пробку:butt plug removal|Вытягивает анальные бусы:anal beads removal")],
    ["Парные · интимные ласки",tagList("Партнёр ласкает клитор:partner clitoral stimulation|Кунилингус лёжа на боку:sideways cunnilingus|Язык внутри влагалища:tongue in pussy|Язык в анусе:tongue in anus|Анилингус сзади:anilingus from behind|Анальные ласки партнёру:anal fingering another|Совместная стимуляция:mutual stimulation|Ласки рукой и языком:fingering and licking")],
  ["Анальные ласки · раскрытие и движение",tagList("Раскрытие пальцами:manual anal gaping|Раскрытие обеими руками:two-handed anal spread|Раскрытие после игрушки:anal gape after toy removal|Вид на раскрытие сзади:anal gape from behind|Раскрытие на корточках:squatting anal gape|Раскрытие лёжа на спине:supine anal gape|Массаж вокруг ануса:perianal massage|Смазка на анусе:lubricated anus|Растяжение ануса:anal stretching|Разведение ягодиц одной рукой:one-handed ass spread|Сжимает пробку ягодицами:clenching butt plug|Анальная цепочка:anal bead chain")],
  ["Ягодицы · прикосновения",tagList("Сжимает свои ягодицы:squeezing own ass|Разминает ягодицы:butt massage|Похлопывание по ягодицам:patting ass|Трясёт ягодицами:ass shaking|Приподнимает ягодицы:lifting own buttocks|Следы пальцев на ягодицах:finger marks on ass|Отпечаток ладони на ягодицах:handprint on buttocks|Ягодицы прижаты к стеклу:buttocks pressed against glass|Масло на ягодицах:oiled buttocks|Раздвигает ягодицы в наклоне:bent over ass spread")],
  ["Грудь · прикосновения",tagList("Поддерживает грудь снизу:cupping breasts from below|Сжимает грудь вместе:pressing breasts together|Массаж груди:breast massage|Ласкает свою грудь:fondling own breasts|Ладони на сосках:palms over nipples|Трёт соски:nipple rubbing|Зажимает соски пальцами:pinching own nipples|Тянет соски:nipple pulling|Вибратор на соске:vibrator on nipple|Зажимы с цепочкой:chained nipple clamps|Масло на груди:oiled breasts")],
  ["Интимные ласки · вульва и клитор",tagList("Стимуляция через ткань:clitoral stimulation through fabric|Массаж половых губ:labia massage|Раскрытие вульвы двумя руками:two-handed pussy spread|Растягивание половых губ:labia stretching|Ласки ладонью:palm rubbing vulva|Пальцы на клиторе:fingers on clitoris|Круговые движения пальцем:circular clitoral rubbing|Ласки душевой струёй:shower head masturbation|Фаллоимитатор и вибратор:dildo and clitoral vibrator|Игрушка между половыми губами:toy between labia|Смазка на вульве:lubricated vulva")],
  ["Групповые · взрослые партнёры",tagList("Секс втроём:threesome|Секс вчетвером:foursome|Групповой секс:group sex|Групповая мастурбация:group masturbation|Поцелуй втроём:three-way kiss|Двое ласкают одного:two partners caressing one adult|Оральные ласки втроём:oral threesome|Одновременная стимуляция груди и клитора:simultaneous breast and clitoral stimulation|Поцелуи с двух сторон:kissed from both sides|Цепочка оральных ласк:oral sex chain|Несколько рук на теле:multiple hands on body")],
    ["Парные · состав пары",tagList("Фута и женщина:futa with female|Фута и мужчина:futa with male|Две футы:futa with futa|Две женщины:adult lesbian couple")],
    ["Парные · роли фута",tagList("Фута активна с женщиной:futa on female|Женщина активна с футой:female on futa|Фута активна с мужчиной:futa on male|Мужчина активен с футой:male on futa|Фута с футой:futa on futa|Фута сверху:futanari on top|Фута снизу:futanari on bottom|Фута сидит на коленях партнёра:futanari on partner's lap|Взаимные ласки двух фут:mutual futanari masturbation")],
    ["Парные · страпон",tagList("Партнёрша надевает страпон:putting on a strap-on|Поправляет ремни страпона:adjusting strap-on harness|Страпон на женщине сверху:woman on top wearing strap-on|Партнёрша со страпоном сзади:woman wearing strap-on from behind|Женщина со страпоном и женщина:female on female strap-on|Женщина со страпоном и мужчина:female on male strap-on|Фута со страпоном:futanari wearing strap-on|Двусторонний страпон:double-ended strap-on|Вагинальное проникновение страпоном:vaginal strap-on penetration|Анальное проникновение страпоном:anal strap-on penetration|Пеггинг на боку:sideways pegging|Пеггинг лицом к лицу:face-to-face pegging|Пеггинг сзади:pegging from behind|Вид от лица партнёрши со страпоном:strap-on wearer pov")],
    ["Парные · юри и близость",tagList("Женский поцелуй:lesbian kiss|Две женщины в объятиях:two women embracing|Грудь к груди:breasts pressed together|Касание грудью партнёрши:breast-to-breast contact|Юри взаимная мастурбация:lesbian mutual masturbation|Юри взаимные ласки пальцами:lesbian mutual fingering|Юри кунилингус:lesbian cunnilingus|Взаимный кунилингус:mutual cunnilingus|Юри поза 69:lesbian 69|Юри ножницы:lesbian scissoring|Юри верхом на бедре:lesbian thigh riding|Трение вульвами лицом к лицу:face-to-face tribadism|Поцелуй во время ласк:kissing while fingering|Вместе используют вибратор:shared vibrator")],
    ["Интимные ласки · направление и контакт",tagList("Касание входа во влагалище:touching vaginal opening|Массаж вокруг входа:vaginal entrance massage|Один палец у входа:fingertip at vaginal opening|Вагинальные ласки сбоку:vaginal fingering from side|Вагинальные ласки сзади:vaginal fingering from behind|Вагинальное раскрытие:vaginal gape|Раскрытие пальцами обеих рук:spreading labia with both hands|Растяжение игрушкой:vaginal stretching with toy|Массаж промежности:perineum massage|Чередование ласк:alternating clitoral and vaginal stimulation|Одновременная стимуляция обеих зон:simultaneous anal and vaginal stimulation|Две игрушки одновременно:simultaneous anal and vaginal toys")],
    ["Анальные ласки · дополнительные варианты",tagList("Пальцы вокруг ануса:fingers around anus|Массаж промежности и ануса:perineal and anal massage|Круговые движения пальцем вокруг ануса:circular anal rubbing|Раскрытие большими пальцами:anal spread with thumbs|Анальное раскрытие на боку:side-lying anal gape|Раскрытие в наклоне:bent over anal gape|Анальное раскрытие на четвереньках:anal gape on all fours|Анальная пробка с хвостом:tail butt plug|Анальная пробка наполовину:partially inserted butt plug|Массажёр простаты внутри:inserted prostate massager|Одновременные ласки ануса и клитора:simultaneous anal and clitoral stimulation")],
    ["Ракурсы · детали и пары",tagList("Между бёдер вид снизу:low angle between thighs|Крупный план сзади:rear close-up|Вид с уровня таза:pelvis-level shot|По диагонали сверху:diagonal overhead view|Снизу от края кровати:low angle from foot of bed|Вид от лица лежащего партнёра:reclining partner pov|Вид от лица партнёра сверху:top partner pov|Отражение пары в зеркале:couple reflected in mirror|Профиль обоих партнёров:both partners in profile|Симметричный парный кадр:symmetrical two-shot|Макро точки контакта:contact point close-up|Фокус на пальцах:fingertip focus|Фокус на движении бёдер:hip movement focus")],
    ["Парные · фембои и томбои",tagList("Фембой и томбой:adult femboy with adult tomboy|Два фембоя:two adult femboys|Две девушки-томбоя:two adult tomboys|Фембой и женщина:adult femboy with adult woman|Фембой и мужчина:adult femboy with adult man|Томбой и женщина:adult tomboy with adult woman|Томбой и мужчина:adult tomboy with adult man|Футанари и фембой:futanari with adult femboy|Футанари и томбой:futanari with adult tomboy")],
    ["Парные · роли и динамика",tagList("Фембой сверху:adult femboy on top|Фембой снизу:adult femboy on bottom|Томбой сверху:adult tomboy on top|Томбой снизу:adult tomboy on bottom|Доминирующий фембой:dominant adult femboy|Подчинённый фембой:submissive adult femboy|Доминирующая томбой:dominant adult tomboy|Подчинённая томбой:submissive adult tomboy|Томбой со страпоном:adult tomboy wearing strap-on|Смена ролей:consensual role reversal")],
    ["БДСМ · аксессуары и ощущения",tagList("Фиксация к изголовью:wrists cuffed to headboard|Наручники за спиной:hands cuffed behind back|Мягкие манжеты:padded restraints|Сбруя из ремней:leather bondage harness|Фиксация бёдер:thigh restraints|Распорка между ног:ankle spreader bar|Зажимы на сосках с грузиками:weighted nipple clamps|Следы верёвок на бёдрах:rope marks on thighs|Капли воска на груди:wax droplets on chest|Кубик льда на соске:ice cube on nipple|Перо на внутренней стороне бедра:feather on inner thigh")],
    ["Анальные ласки · игрушки и раскрытие",tagList("Раскрытие после извлечения пробки:anal gape after plug removal|Вид на пробку между ягодицами:butt plug between spread buttocks|Держит пробку за основание:holding butt plug base|Бусы наполовину внутри:partially inserted anal beads|Анальный крюк с цепочкой:anal hook with chain|Анальная пробка на присоске:suction cup butt plug|Вибропробка под бельём:vibrating plug under panties|Анальная стимуляция пальцем в перчатке:gloved anal fingering|Пробка и вибратор одновременно:butt plug and clitoral vibrator|Анальная стимуляция во время мастурбации:anal stimulation during masturbation")],
    ["Интимные ласки · одновременные действия",tagList("Дилдо внутри и пальцы на клиторе:dildo in vagina and fingers on clitoris|Вибратор и вагинальные ласки пальцами:clitoral vibrator and vaginal fingering|Пальцы в обеих зонах:simultaneous vaginal and anal fingering|Ласки груди при мастурбации:breast fondling during masturbation|Щиплет соски при мастурбации:nipple pinching during masturbation|Игрушка прижата бёдрами:sex toy held between thighs|Ласки через разрез белья:fingering through crotchless panties|Раздвигает губы перед зеркалом:spreading labia in mirror|Пальцы в смазке крупно:lubricated fingers close-up|Вибратор между половыми губами:vibrator between labia")],
    ["Парные · оральные ласки крупным планом",tagList("Минет с ласками рукой:handjob during fellatio|Слюна на члене:saliva on penis|Нить слюны между губами:saliva string between lips|Поцелуй головки:glans kiss|Ласки языком по стволу:licking shaft|Кунилингус с пальцами:cunnilingus with fingering|Римминг на боку:side-lying anilingus|Ласки груди языком:licking partner's nipples")],
    ["Ракурсы · интимные детали",tagList("Вид из-за бедра:over the thigh view|С уровня матраса:mattress level angle|Крупный план рук партнёров:partners hands close-up|Акцент на натянутых ремнях:taut straps close-up|Акцент на следах от верёвок:rope marks close-up|Отражение в зеркале у кровати:bedside mirror reflection|Ракурс между коленями:between knees pov|Снизу через стекло:from below through glass|Вид со стороны поясницы:lower back view|Фокус на каплях смазки:lubricant droplets close-up")],
  ["Игрушки · детали и ракурсы",tagList("Пробка с лисьим хвостом:fox tail butt plug|Вид сзади на хвостик:tail plug from behind|Рука на основании игрушки:hand on dildo base")],
  ["Парные · игры с бельём",tagList("Чулки снимают зубами:removing stockings with teeth|Снимает бельё зубами:pulling panties down with teeth|Тянет резинку белья:pulling underwear waistband|Ласки груди через ткань:fondling breasts through clothes|Массаж груди с маслом:oiled breast massage|Поцелуй через кружево:kissing through lace|Приподнимает подвязку:pulling garter strap")],
  ["Фетиш · латекс и аксессуары",tagList("Латексные чулки:latex stockings|Портупея поверх латекса:harness over latex|Полировка латекса:latex polishing|Поводок в зубах:leash in mouth|Перчатки-лапки:paw mittens")],
  ["БДСМ · декоративная обвязка",tagList("Обвязка ромбами:diamond rope harness|Обвязка груди:rope breast bondage|Пояс из верёвок:rope hip harness|Обвязка бёдер:thigh ropes|Запястья за спиной:wrists tied behind back|Ленты вокруг груди:ribbon bondage around breasts|Следы верёвок:rope marks|Верёвочная сеть на теле:rope body harness")],
  ["БДСМ · сенсорные игры",tagList("Игра с температурой:temperature play|Лёд на животе:ice cube on stomach|Лёд на груди:ice cube on breasts|Перо на коже:feather tickling|Массаж свечой:massage candle|Капли воска на спине:wax on back|Меховые манжеты:fur cuffs|Массажная перчатка:massage glove")],
  ["Игрушки · сочетания",tagList("Двойное проникновение игрушками:double penetration with toys|Вагинальный фаллоимитатор:vaginal dildo")],
  ["Соло · одновременная стимуляция",tagList("Верхом на подушке:straddling pillow|Сжимает свою грудь:squeezing own breasts|Контроль кульминации:edging|Верхом на фаллоимитаторе:riding dildo")],
  ["Парные · крупный план",tagList("После анального секса:after anal sex|Взаимный орал:mutual oral sex|Бёдра вокруг головы:thighs around head|Сперма на руках:cum on hands|Соприкосновение бёдер:hips touching|Анал стоя:standing anal sex")],
  ["Групповые · сочетания",tagList("Двойной анал:double anal penetration|Два страпона:two strap-ons|Одновременный орал и вагинальный секс:simultaneous oral and vaginal sex|Лесбийское трио:lesbian threesome|Две пары:two couples")],
  ["Фетиш · фантастика",tagList("Щупальца из слизи:slime tentacles|Кольца из щупалец:tentacle cuffs|Светящиеся верёвки:glowing ropes|Магическая печать на животе:glowing womb tattoo|Живая латексная одежда:living latex suit|Прозрачные щупальца:transparent tentacles|Демонический хвост между бёдер:demon tail between thighs|Неоновая сбруя:neon harness")],
  ["Игрушки · механика",tagList("Две механические игрушки:dual dildo machine|Вибратор с креплением на бедре:thigh strapped vibrator|Вакуумные присоски для сосков:nipple suction cups|Механические щупальца:mechanical tentacles|Моторизированный фаллоимитатор:motorized dildo|Вибрирующая анальная пробка:vibrating anal plug|Насадка на язык:tongue vibrator")],
  ["БДСМ · сцена",tagList("Распорка для ног:spreader bar|Латексный вакуумный матрас:latex vacuum bed|Цепочка между зажимами:nipple clamp chain|Подвесная конструкция:bondage frame|Перчатки для фиксации:bondage mittens|Корсет с открытой грудью:open bust corset")],
  ["Фетиш · влажные детали",tagList("Пот между грудей:sweat between breasts|Размазанная помада на шее:lipstick smears on neck|Следы помады на члене:lipstick marks on penis|Сперма на чулках:cum on stockings|Сперма на языке:cum on tongue|Стекающая смазка:dripping lubricant|Мокрый латекс:wet latex|Прозрачное мокрое бельё:wet see-through lingerie")],
  ["Соло · игры с бельём",tagList("Трётся о свёрнутое полотенце:humping rolled towel|Стимуляция через колготки:masturbation through pantyhose|Вибратор под трусиками:vibrator inside panties|Пальцы под кружевом:hand inside lace panties|Задранная латексная юбка:latex skirt lifted|Раздвигает половые губы пальцами:spreading labia with fingers|Сжимает бёдрами вибратор:vibrator squeezed between thighs")],
  ["Парные · клубные игры",tagList("Пеггинг на скамье:pegging on a bench|Страпон под юбкой:strap-on under skirt|Трение грудью о грудь:breast rubbing|Поцелуй с передачей спермы:cum swapping kiss|Взаимная стимуляция игрушками:mutual toy play|Ласки языком через бельё:cunnilingus through panties|Римминг в позе 69:mutual anilingus|Секс на массажном столе:sex on massage table")],
["Фетиш · камера и аксессуары", [["Зеркало между бёдер", "mirror between thighs"], ["Камера под стеклом", "camera under glass"], ["Помада на страпоне", "lipstick on strap-on"], ["Цепочка от ошейника к соскам", "collar to nipple chain"], ["Анальная пробка на цепочке", "butt plug with chain"], ["Мокрый виниловый корсет", "wet vinyl corset"], ["Вибратор на ремнях", "strap-on vibrator"], ["Латексные перчатки в смазке", "lubricated latex gloves"], ["Отпечатки губ на ягодицах", "lipstick kisses on buttocks"]]],
  ["Парные · поцелуи и ласки",tagList("Поцелуй в ямочку на пояснице:kiss on back dimple|Поцелуй под грудью:underboob kiss|Целует внутреннюю сторону запястья:inner wrist kiss|Целует линию бикини:bikini line kiss|Прикусывает мочку уха:earlobe nibbling|Проводит языком по ключице:licking collarbone")],
  ["Соло · бельё и раздевание",tagList("Расстёгивает пояс для чулок:unfastening garter belt|Снимает чулок зубами:removing stocking with teeth|Стягивает мокрое бельё:pulling down wet panties|Приподнимает край комбинации:lifting slip hem|Спускает бретель бюстгальтера:sliding bra strap off shoulder|Расшнуровывает корсет:unlacing corset")],
  ["Фетиш · украшения тела",tagList("Жемчужная цепочка между сосками:pearls connecting nipple rings|Подвеска на соске:dangling nipple jewelry|Цепочка вокруг бёдер:hip chain|Трусики из цепочек:chainmail panties|Золотые зажимы на сосках:gold nipple clamps|Кружевная сбруя на груди:lace breast harness")],
  ["БДСМ · детали позы",tagList("Запястья связаны перед грудью:wrists bound in front of chest|Руки в манжетах над головой:cuffed hands overhead|Бёдра обвязаны верёвкой:rope around thighs|Локти связаны за спиной:elbows tied behind back|Колени разведены распоркой:knees apart with spreader bar|Лента на глазах с бантом:blindfold with bow")],
  ["Анальные ласки · ракурсы",tagList("Крупный план ануса:anus close-up|Вид на анус снизу:low angle anus focus|Анальный гейп перед зеркалом:anal gape in mirror|Анальный гейп стоя на коленях:kneeling anal gape|Анальный гейп с поднятыми ногами:anal gape with legs raised|Анальный гейп сидя:seated anal gape")],
  ["Анальные ласки · соло и пальцы",tagList("Анальный самомассаж:anal self massage|Анальная стимуляция большим пальцем:thumb in anus|Анальная стимуляция тремя пальцами:three fingers in anus|Анальные ласки пальцами на боку:side-lying anal fingering|Анальные ласки пальцами на корточках:squatting anal fingering|Анальные ласки пальцами перед зеркалом:anal fingering in mirror")],
  ["Анальные игрушки · пробки и шарики",tagList("Металлическая анальная пробка:metal butt plug|Анальная пробка с кольцом:butt plug with ring handle|Анальная пробка с кошачьим хвостом:cat tail butt plug|Анальная пробка с кроличьим хвостом:bunny tail butt plug|Стеклянные анальные шарики:glass anal beads|Вибрирующие анальные шарики:vibrating anal beads")],
  ["Парные · анал и римминг",tagList("Римминг стоя:standing anilingus|Римминг лёжа на спине:supine anilingus|Римминг на четвереньках:anilingus on all fours|Анальный секс на боку:side-lying anal sex|Анальный секс в позе наездницы:anal cowgirl position|Анальный секс в обратной наезднице:anal reverse cowgirl position")],
  ["Парные · ласки вульвы",tagList("Целует половые губы:kissing labia|Водит языком по половым губам:tracing labia with tongue|Ласкает клитор кончиком языка:tongue tip on clitoris|Ласкает вульву ладонью:cupping partner's vulva|Раздвигает половые губы партнёрши:spreading partner's labia|Куннилингус у края кровати:cunnilingus at edge of bed")],
  ["Парные · анальные ласки",tagList("Анальные ласки на коленях партнёра:anal fingering on partner's lap|Римминг у края кровати:anilingus at edge of bed|Римминг с поднятыми ногами:anilingus with legs raised|Поцелуй ануса:kissing anus|Водит языком вокруг ануса:circling anus with tongue|Анальный массаж большим пальцем:anal massage with thumb")],
  ["Парные · губы и язык",tagList("Касание кончиками языков:touching tongue tips|Посасывает язык партнёра:sucking partner's tongue|Целует внутреннюю сторону бедра:kissing inner thigh|Посасывает нижнюю губу:sucking lower lip|Лижет пальцы партнёра:licking partner's fingers|Обхватывает губами головку члена:lips around glans")],
  ["Парные · одновременные ласки",tagList("Куннилингус с анальной пробкой:cunnilingus with butt plug|Римминг и ласки клитора:anilingus with clitoral rubbing|Минет с анальной пробкой:fellatio with butt plug|Куннилингус с анальными шариками:cunnilingus with anal beads|Анальные ласки пальцами во время минета:anal fingering during fellatio|Вибратор на клиторе во время минета:clitoral vibrator during fellatio")],
  ["Соло · анальные ласки и позы",tagList("Анальные ласки сидя на пятках:anal self fingering while sitting on heels|Анальные ласки стоя у стены:standing anal self fingering against wall|Анальные ласки лёжа на животе:prone anal self fingering|Анальные ласки на спине с поднятыми ногами:anal self fingering with legs raised|Анальные ласки на коленях перед зеркалом:kneeling anal self fingering in mirror|Анальные ласки на краю кровати:anal self fingering on bed edge")],
  ["Соло · анальные пробки и шарики",tagList("Самостоятельно вставляет анальную пробку:inserting own butt plug|Вынимает пробку перед зеркалом:removing butt plug in mirror|Поправляет основание анальной пробки:adjusting butt plug base|Тянет за кольцо анальной пробки:pulling butt plug ring|Самостоятельно вводит анальные шарики:inserting own anal beads|Медленно вынимает анальные шарики:slowly pulling out anal beads")],
  ["Соло · анальные игрушки и сочетания",tagList("Сидит верхом на анальном фаллоимитаторе:riding anal dildo|Анальный вибратор перед зеркалом:using anal vibrator in mirror|Анальная пробка и ласки сосков:nipple play with butt plug|Анальные шарики и ласки клитора:clitoral rubbing with anal beads|Анальный вибратор и ласки груди:breast massage with anal vibrator|Анальная пробка и самостоятельная вагинальная стимуляция:vaginal self fingering with butt plug")],
  ["Соло · губы и язык",tagList("Посасывает собственный палец:sucking own finger|Облизывает костяшки пальцев:licking own knuckles|Проводит языком по верхней губе:tongue on upper lip|Прикусывает кончик языка:biting tongue tip|Облизывает собственное запястье:licking own wrist|Зажимает ленту губами:ribbon between lips")],
  ["Соло · оральные игрушки",tagList("Облизывает фаллоимитатор:licking dildo|Сосёт фаллоимитатор:sucking dildo|Целует кончик фаллоимитатора:kissing dildo tip|Обводит языком основание игрушки:tongue around dildo base|Фаллоимитатор между губами:dildo between lips|Оральные ласки игрушки перед зеркалом:sucking dildo in mirror")],
  ["Соло · оральные сочетания",tagList("Сосёт свой сосок:sucking own nipple|Облизывает собственную грудь:licking own breast|Самофелляция:autofellatio|Сосёт палец во время мастурбации:sucking own finger while masturbating|Облизывает фаллоимитатор с анальной пробкой:licking dildo with butt plug|Сосёт фаллоимитатор и ласкает клитор:sucking dildo while rubbing clitoris")],
  ["Фетиш · живые куклы",tagList("Живая фарфоровая кукла:living porcelain doll|Латексная маска куклы:latex doll mask|Заводной ключ на спине:wind-up key on back|Кукольные шарниры на теле:doll joint body paint|Поза манекена в витрине:mannequin pose in display case|Марионетка на атласных лентах:marionette with satin strings")],
  ["Фетиш · ролевые образы",tagList("Пони-плей:pony play|Маска пони из кожи:leather pony mask|Сапоги-копыта:hoof boots|Латексная маска щенка:latex puppy mask|Латексные перчатки с подушечками лап:latex paw gloves with pads|Ошейник с именной пластиной:collar with engraved nameplate")],
  ["БДСМ · сенсорный театр",tagList("Сенсорная игра:sensation play|Восковая игра:wax play|Цветные капли воска на бёдрах:colored wax on thighs|Кисточка на ключицах:soft brush on collarbones|След льда на животе:ice trail on stomach|Атласная повязка и наушники:satin blindfold and headphones")],
  ["Фетиш · латекс и обёртывание",tagList("Латексная мумификация:latex mummification|Прозрачный латексный кокон:transparent latex cocoon|Латексный спальный мешок:latex sleepsack|Латексный костюм с надувными секциями:inflatable latex catsuit|Узор шнуровки на латексе:lace-up latex suit|Двойной латексный корсет:layered latex corsets")],
  ["Парные · поклонение и роли",tagList("Поклонение сапогам:boot worship|Поцелуй носка сапога:kissing boot toe|Облизывает каблук:licking high heel|Целует руку в латексной перчатке:kissing latex gloved hand|Подносит ошейник на коленях:kneeling with collar offering|Партнёр на поводке перед зеркалом:leashed partner in mirror")],
  ["Соло · Hardcore",tagList("Седло с двойной стимуляцией:dual stimulation riding machine|Тройная стимуляция игрушками:triple stimulation with sex toys|Анальная пробка и оральная игра с игрушкой:sucking dildo with butt plug|Игра с собственным двойным фаллоимитатором:solo double-ended dildo play|Мастурбация в костюме с открытой промежностью:masturbation in crotchless catsuit|Вибратор в латексной кукле:latex doll vibrator play|Самоласки несколькими парами рук:multi-arm self stimulation|Стимуляция собственными щупальцами:self pleasure with own tentacles")],
  ["Парные · Hardcore",tagList("Взаимное управление игрушками:mutual remote controlled vibrator play|Одновременный взаимный пеггинг:mutual pegging|Взаимный римминг с вибраторами:mutual anilingus with vibrators|Обратная доминация во время пеггинга:dominant partner receiving pegging|Поклонение телу в позе трона:human throne body worship|Взаимные ласки в одинаковых латексных масках:mutual masturbation in matching latex masks|Игра с партнёром в роли секс-куклы:partner as living sex doll|Оральные ласки страпона с вибропробкой:strap-on blowjob with vibrating butt plug")],
];

const everydayPacks=[
  ["Прогулка на пляже", "walking, beach, barefoot, footprints in sand, sea breeze, golden hour"],
  ["Кофейня в дождь", "cafe, sitting by window, coffee cup, rain, reflections"],
  ["Поездка в поезде", "train interior, window seat, countryside, motion blur"],
  ["Пикник в парке", "picnic, checkered blanket, basket, dappled sunlight"],
  ["Ночная прогулка по Токио", "city street, walking, neon signs, wet pavement, night"],
  ["Праздник сакуры", "cherry blossoms, falling petals, spring, riverbank"],
  ["Горячие источники", "outdoor hot spring, bathrobe, steam, snowy mountains"],
  ["Утро дома", "kitchen, cooking breakfast, morning sunlight, casual clothes"],
  ["Уютная библиотека", "library, reading book, armchair, warm lighting"],
  ["Тренировка в зале", "gym, sportswear, lifting weights, mirror"],
  ["Велосипед у моря", "riding bicycle, coastal road, ocean, summer"],
  ["Зимний лес", "snowy forest, winter coat, visible breath, snowfall"],
  ["Мастерская художника", "painting, easel, art studio, paint stains"],
  ["Волшебная лавка", "potion shop, glowing bottles, candlelight, fantasy"],
  ["Охота на дракона", "dragon, mountain peak, drawn sword, epic fantasy"],
  ["Киберпанк на крыше", "cyberpunk, rooftop, megacity, hologram, night"],
  ["Космическая станция", "space station, spacesuit, planet, stars"],
  ["Концерт на сцене", "singing, microphone, spotlight, stage, crowd"],
  ["Пара · танго", "two people, tango, ballroom, dramatic lighting"],
  ["Пара · под зонтом", "two people, shared umbrella, rain, walking together"],
  ["Группа · поход", "three people, camping, campfire, forest, wide shot"],
  ["Группа · таверна", "four people, fantasy tavern, wooden table, laughing"],
  ["Группа · селфи", "three people, group selfie, smiling, distinct faces"],
  ["Группа · рок-группа", "four people, rock band, guitar, drums, stage lights"],
];
const hardcorePacks=[
  [
    "Соло · Hardcore · Киберседло",
    "solo, adult, dual stimulation riding machine, straddling sex machine, latex thighhighs, neon reflections, side view"
  ],
  [
    "Соло · Hardcore · Три точки",
    "solo, adult, triple stimulation with sex toys, vaginal dildo, vibrating butt plug, nipple clamps, reclining"
  ],
  [
    "Соло · Hardcore · Зеркальная кабина",
    "solo, adult, sucking dildo with butt plug, kneeling in front of mirror, rear three-quarter view, mirror reflection"
  ],
  [
    "Соло · Hardcore · Петля обратной связи",
    "solo, adult, solo double-ended dildo play, simultaneous anal and vaginal stimulation, seated, overhead view"
  ],
  [
    "Соло · Hardcore · Латексный автомат",
    "solo, adult, masturbation in crotchless catsuit, black latex, riding dildo, mirrored floor, low angle"
  ],
  [
    "Соло · Hardcore · Кукла на зарядке",
    "solo, adult, latex doll vibrator play, adult woman, latex doll mask, vibrator between labia, charging cables, sci-fi alcove"
  ],
  [
    "Соло · Hardcore · Многорукая форма",
    "solo, adult, multi-arm self stimulation, adult four-armed woman, grabbing own breasts, anal self fingering, clitoral rubbing, symmetrical composition"
  ],
  [
    "Соло · Hardcore · Собственные щупальца",
    "solo, adult, self pleasure with own tentacles, adult humanoid, tentacles growing from back, nipple play, anal stimulation, bioluminescence"
  ],
  [
    "Пара · Hardcore · Обоюдный контроль",
    "two people, adults, mutual remote controlled vibrator play, two remote controls, matching latex harnesses, seated face to face, split lighting"
  ],
  [
    "Пара · Hardcore · Двойной страпон",
    "two people, adults, mutual pegging, two strap-ons, side by side, mirrored pose, overhead shot"
  ],
  [
    "Пара · Hardcore · Зеркальный римминг",
    "two people, adults, mutual anilingus with vibrators, sideways 69, mirrored wall, purple rim light"
  ],
  [
    "Пара · Hardcore · Обмен ролями",
    "two people, adults, dominant partner receiving pegging, leather harness, wrist cuffs, commanding gaze, side view"
  ],
  [
    "Пара · Hardcore · Живой трон",
    "two people, adults, human throne body worship, adult dominatrix, kneeling partner, boot worship, velvet throne, low angle"
  ],
  [
    "Пара · Hardcore · Латексные двойники",
    "two people, adults, mutual masturbation in matching latex masks, adult couple, mirrored pose, glossy black latex, red backlight"
  ],
  [
    "Пара · Hardcore · Живой манекен",
    "two people, adults, partner as living sex doll, adult couple, doll joint body paint, posing partner, vibrator, display pedestal"
  ],
  [
    "Пара · Hardcore · Страпон и пробка",
    "two people, adults, strap-on blowjob with vibrating butt plug, kneeling partner, lipstick on strap-on, mirror reflection, profile view"
  ]
];
const scenePacks=[
  ["Соло · у зеркала","solo, nude, mirror selfie, kneeling, looking back, soft lighting"],
  ["Соло · неоновая студия","solo, squatting, from below, lingerie, neon lighting, parted lips"],
  ["Соло · в постели","solo, on back, spread legs, female masturbation, vibrator, bedroom, soft lighting"],
  ["Соло · игрушка","solo, all fours, from behind, butt plug, looking back, arched back"],
  ["Соло · мужчина","solo, adult man, male focus, male masturbation, sitting on bed, dim lighting"],
  ["Соло · ванная","solo, nude, bathtub, wet skin, self fingering, steam, candlelight"],
  ["Соло · фотосессия","solo, leather harness, thighhigh boots, legs apart, studio lighting, full body"],
  ["Пара · ночь в отеле","hotel room, french kiss, sitting sex, legs around waist, night, city lights"],
  ["Пара · пеггинг","pegging, strap-on, anal, doggystyle, side view, bedroom"],
  ["Пара · юри","yuri, tribadism, french kiss, on bed, warm lighting"],
  ["Пара · яой","yaoi, male focus, mutual masturbation, sitting, soft lighting"],
  ["Пара · наездница","cowgirl position, hands on hips, from below, backlighting"],
  ["Пара · у стены","standing sex, against wall, leg lift, side view, rim lighting"],
  ["Пара · оральные ласки","cunnilingus, face between thighs, on back, bedroom"],
  ["Пара · утро","spooning, after sex, bed sheet, window light"],
  ["Пара · латекс","femdom, latex bodysuit, collar, kneeling, low angle"],
  ["Соло · мастурбация всех дырочек", "solo, double penetration with toys, vaginal dildo, anal vibrator, clitoral stimulation, on back"],
  ["Соло · двойное проникновение пальцами", "solo, simultaneous vaginal and anal fingering, spread legs, sitting, front view"],
  ["Соло · анальная мастурбация у зеркала", "solo, anal masturbation, anal beads, mirror reflection, rear view"],
  ["Соло · наездница на игрушке", "solo, riding dildo, suction cup dildo, squatting, low angle"],
  ["Соло · вибратор и пробка", "solo, clitoral vibrator, anal plug, legs apart, from above"],
  ["Соло · трение о подушку", "solo, pillow humping, straddling pillow, side view, bedroom"],
  ["Соло · самоудовлетворение грудью", "solo, squeezing own breasts, nipple play, mirror, waist up"],
  ["Соло · мужская стимуляция", "solo, adult man, prostate massager, male masturbation, reclined"],
  ["Соло · фембой в чулках", "solo, adult femboy, thighhighs, anal fingering, looking back"],
  ["Соло · футанари", "solo, futanari, self-fellatio, flexible, side view"],
  ["Соло · эджинг", "solo, edging, wand vibrator, trembling, satin sheets"],
  ["Соло · эксгибиционизм перед камерой", "solo, webcam, spreading labia, pov, bedroom"],
  ["Соло · бондаж", "solo, decorative rope bondage, breast harness, kneeling, studio lighting"],
  ["Пара · пеггинг наездником", "pegging, strap-on, reverse cowgirl position, male receiver, low angle"],
  ["Пара · пеггинг у стены", "pegging, standing anal sex, strap-on, against wall, from side"],
  ["Пара · двойной страпон", "yuri, double ended strap-on, facing each other, hips touching"],
  ["Пара · лесбийский римминг", "yuri, anilingus, on all fours, ass focus, rear view"],
  ["Пара · ножницы", "yuri, scissoring, pussy rubbing, intertwined legs, overhead view"],
  ["Пара · взаимные ласки пальцами", "mutual fingering, yuri, face to face, sitting"],
  ["Пара · фистинг", "vaginal fisting, spread legs, lubricant, close-up"],
  ["Пара · анальный фистинг", "anal fisting, bent over, lubricant, rear view"],
  ["Пара · анальный гейп", "anal gaping, spreading buttocks, after anal sex, from behind"],
  ["Пара · глубокий орал", "deepthroat, fellatio, kneeling, pov"],
  ["Пара · взаимный орал 69", "69 position, mutual oral sex, side view"],
  ["Пара · на лице", "facesitting, cunnilingus, thighs around head, low angle"],
  ["Пара · между грудей", "paizuri, breast squeeze, cleavage focus, pov"],
  ["Пара · ногами", "footjob, soles, stockings, low angle"],
  ["Пара · руками", "handjob, cum on hands, penis focus, close-up"],
  ["Пара · сквирт", "squirting, fingering, clitoral stimulation, on back"],
  ["Пара · футанари и женщина", "futa on female, mating press, vaginal sex, from above"],
  ["Пара · футанари и мужчина", "futa on male, anal sex, doggystyle, side view"],
  ["Пара · две футанари", "futa on futa, frottage, mutual masturbation, standing"],
  ["Пара · БДСМ и контроль оргазма", "femdom, orgasm control, remote controlled vibrator, blindfold, collar"],
  ["Пара · латекс и поводок", "pet play, latex catsuit, leash, on all fours, high heels"],
  ["Пара · шибари", "shibari, rope harness, nipple clamps, kneeling, candlelight"],
  ["Пара · игра с воском", "wax play, candle wax on breasts, blindfold, reclining"],
  ["Группа · двойное проникновение", "three people, threesome, double penetration, vaginal sex, anal sex, side view"],
  ["Группа · двойной анал", "three people, threesome, double anal penetration, from behind"],
  ["Группа · два страпона", "three people, lesbian threesome, two strap-ons, double penetration"],
  ["Группа · оральная цепочка", "three people, oral sex chain, cunnilingus, wide shot"],
  ["Группа · втроём в постели", "three people, threesome, simultaneous oral and vaginal sex, bed, side view"],
  ["Группа · две пары", "four people, foursome, two couples, group sex, wide shot"],
  ["Соло · киберпанк и секс-машина", "solo, cyberpunk, fucking machine, riding dildo, neon harness, neon lighting"],
  ["Соло · двойная механическая стимуляция", "solo, dual dildo machine, double penetration with toys, spreader bar, side view"],
  ["Соло · щупальца из слизи", "solo, slime tentacles, tentacle masturbation, tentacle cuffs, fantasy cave"],
  ["Соло · суккуб и хвост", "solo, succubus, demon tail between thighs, tail masturbation, glowing womb tattoo"],
  ["Соло · живой латекс", "solo, living latex suit, nipple suction cups, glossy skin, mirror"],
  ["Соло · магическое шибари", "solo, glowing ropes, rope corset, kneeling, magic circle"],
  ["Соло · андроид и механические щупальца", "solo, android, mechanical tentacles, vibrating anal plug, sci-fi laboratory"],
  ["Соло · вакуумная кровать", "solo, latex vacuum bed, breathing tube, overhead view, red lighting"],
  ["Пара · пеггинг под зеркальным потолком", "pegging, strap-on, mirrored ceiling, bed, high angle"],
  ["Пара · вибратор на бедре", "yuri, thigh strapped vibrator, thigh riding, face to face, couch"],
  ["Пара · футанари и неоновая сбруя", "futa on female, neon harness, double penetration with toys, nightclub, side view"],
  ["Пара · орал с вибронасадкой", "cunnilingus, tongue vibrator, spread legs, pov"],
  ["Пара · БДСМ в зеркальной комнате", "bondage frame, spreader bar, nipple clamp chain, femdom, mirror room"],
  ["Пара · контроль игрушек в невесомости", "zero gravity, remote controlled vibrator, floating hair, space station, full body"],
  ["Группа · три суккуба", "three people, three succubi, lesbian threesome, mutual fingering, glowing ropes, wide shot"],
  ["Группа · киберклуб двух пар", "four people, two couples, group sex, neon harness, cyberpunk, wide shot"],
  ["Соло · вибратор под кружевом", "solo, vibrator inside panties, hand inside lace panties, sitting, close-up"],
  ["Соло · мокрая примерочная", "solo, wet see-through lingerie, masturbation through pantyhose, fitting room, mirror reflection"],
  ["Соло · на полотенце после душа", "solo, humping rolled towel, wet hair, bathroom, side view"],
  ["Соло · латекс и смазка", "solo, latex skirt lifted, spreading labia with fingers, dripping lubricant, low angle"],
  ["Пара · пеггинг на клубной скамье", "pegging on a bench, strap-on, wet latex, red lighting, side view"],
  ["Пара · секрет под юбкой", "yuri, strap-on under skirt, skirt lift, french kiss, private lounge"],
  ["Пара · между бёдер в чулках", "intercrural sex, thighhighs, cum on stockings, from behind"],
  ["Пара · орал сквозь кружево", "cunnilingus through panties, wet see-through lingerie, sitting on table, low angle"],
  ["Пара · следы помады после орала", "lipstick marks on penis, cum on tongue, kneeling, pov"],
  ["Пара · поцелуй после минета", "cum swapping kiss, saliva string between lips, smeared lipstick, close-up"],
  ["Пара · взаимный римминг 69", "mutual anilingus, 69 position, side view, satin sheets"],
  ["Пара · эротический массаж с маслом", "sex on massage table, body oil, sweat between breasts, warm light"],
  ["Пара · юри в мокром латексе", "yuri, breast rubbing, wet latex, lipstick smears on neck, shower"],
  ["Группа · трио с игрушками в лаунже", "three people, lesbian threesome, mutual toy play, velvet couch, wide shot"],
  ["Группа · две пары в зеркальной студии", "four people, two couples, group sex, intercrural sex, mirror wall, wide shot"],
["Соло · зеркало между бёдер", "solo, mirror between thighs, self fingering, reflection, overhead view"],
["Соло · камера под стеклом", "solo, squatting, glass floor, camera under glass, strap-on vibrator"],
["Соло · винил и цепочки", "solo, wet vinyl corset, collar to nipple chain, butt plug with chain, looking back"],
["Пара · помада на страпоне", "yuri, strap-on blowjob, lipstick on strap-on, close-up"],
["Пара · перчатки и распорка", "anal fingering, lubricated latex gloves, ankle spreader bar, rear view"],
["Пара · поцелуи на ягодицах", "lipstick kisses on buttocks, ass kissing, bent over, side view"],
  ...hardcorePacks,
];

function tagList(line){return line.split("|").map(pair=>pair.split(":"))}
function Cloud(){
  return <svg viewBox="0 0 64 48" width="64" height="48" fill="none" aria-hidden="true">
    <path d="M17 40a12 12 0 0 1-2-24 16 16 0 0 1 31 3 10.5 10.5 0 1 1 1 21Z" fill="currentColor" fillOpacity=".14" stroke="currentColor" strokeWidth="2.3"/>
    <path fill="currentColor" d="M31 15q1 10 10 11-9 1-10 11-1-10-10-11 9-1 10-11M52 0q1 7 7 8-6 1-7 8-1-7-7-8 6-1 7-8"/>
  </svg>
}

const tidy=text=>text.toLowerCase().replaceAll("_"," ").replaceAll("ё","е").trim();
const tagAliases={
  "Вид сзади": "from behind",
  "Ремни на бёдрах": "thigh harness",
  "Корсет со шнуровкой": "lace-up corset",
  "След поцелуя": "hickey",
  "Сидя на коленях партнёра": "sitting on lap",
  "Выгибает спину": "arched back",
  "Двойной вибратор": "double-ended vibrator",
  "Латекс до локтя": "elbow-length latex gloves",
  "Страпон с двумя концами": "double-ended strap-on",
  "double ended vibrator": "double-ended vibrator",
  "elbow length latex gloves": "elbow-length latex gloves",
  "double ended strap-on": "double-ended strap-on",
  "nipple pasties": "pasties",
  "sheer bodysuit": "see-through bodysuit",
  "slipping strap": "strap slip",
  "breasts against glass": "breasts on glass",
  "remote controlled vibrator": "remote control vibrator",
  "nipple play": "nipple stimulation",
  "after anal": "after anal sex",
  "fucking machine": "sex machine"
};
const canonicalTag=value=>Object.hasOwn(tagAliases,value)?tagAliases[value]:value;
const aliasesByTag=new Map();
for(const [alias,tag] of Object.entries(tagAliases)){
  aliasesByTag.set(tag,[...(aliasesByTag.get(tag)||[]),alias]);
}
function tagTopic({title,adult}){
  const rules=adult?[
    [/^Групповые/,"Групповые сцены"],[/^Анальн|^Ягодицы|^Грудь|^Интимные ласки/,"Интимные ласки"],
    [/^БДСМ/,"БДСМ"],[/^Фетиш/,"Фетиши"],
    [/^Соло/,"Соло"],[/^Парные/,"Парные сцены"],[/Бельё|наряды|образы|Фэнтези|Кинк/,"Образы и аксессуары"],
    [/игрушки|Игрушки|стимуляция|прикосновения|анатомия/,"Интимные категории"],
    [/Будуар|обстановка|ракурсы|Ракурс/,"Атмосфера и ракурсы"]
  ]:[
    [/^Группа/,"Групповые сцены"],
    [/^Характер/,"Характер"],
    [/Причёски|Цвет волос/,"Волосы и причёски"],[/Фурри/,"Фурри"],[/^Места|Комната|погода/,"Места и окружение"],
    [/Фэнтези|Фантастика/,"Фэнтези и фантастика"],[/Позы|Занятия/,"Позы и действия"],
    [/Одежда|Образ|Аксессуары/,"Одежда и образы"],[/Рисовка|Манга|Палитра/,"Рисовка и цвет"],
    [/Кадр|Камера|Ракурсы|Свет/,"Камера и свет"]
  ];
  return (adult?"18+ · ":"")+(rules.find(([re])=>re.test(title))?.[1]||"Персонажи и внешность");
}

function searchableTag(group,label,tag,adult){
  const words=[group,label,tag,...(aliasesByTag.get(tag)||[])];
  if(/femboy/.test(tag))words.push("фембой фембои фембоя фембоем fem boy");
  if(/tomboy/.test(tag))words.push("томбой томбои томбоя томбоем пацанка tom boy");
  if(adult){
    const pairAlias={"futa with female":"futa-female futa female фута-женщина фута девушка футанари","futa with male":"futa-male futa male фута-мужчина фута парень футанари","futa with futa":"futa-futa futa futa фута-фута две футанари"};
    if(pairAlias[tag])words.push(pairAlias[tag]);
    if(/futa/.test(tag))words.push("фута футанари");
    if(/strap-on|pegging/.test(tag))words.push("страпон страпоном страп он strap on strapon");
    if(/lesbian|tribadism|yuri|female on female/.test(tag))words.push("лесби лесбийские юри yuri");
    if(/gape/.test(tag))words.push("гейп зияние раскрытие");
    if(/pussy|vulv|vagin|labia/.test(tag))words.push("киска киску киске киски вульва влагалище половые губы");
    if(/anus|anal|anilingus|butt plug/.test(tag))words.push("анал анус анальный анальные попа задний проход");
    if(/breast|nipple|paizuri|titfuck|underboob/.test(tag))words.push("грудь груди грудью сиськи сиськами соски");
    if(group.startsWith("Соло · анальн"))words.push("соло solo самостоятельно самомассаж");
    if(/clitor/.test(tag))words.push("клитор клитора клитору киска");
    if(/^Соло · (губы и язык|оральные)/.test(group))words.push("соло solo рот ротик ротиком ртом оральные");
    if(/mouth|oral|fellatio|blowjob|cunnilingus|anilingus|tongue|licking|kissing|lips around|sucking/.test(tag))words.push("рот ротик ротиком ртом губы оральные oral");
    if(/tongue|licking|cunnilingus|anilingus/.test(tag))words.push("язык языком лизать");
    if(/fellatio|blowjob|lips around glans/.test(tag))words.push("минет минета фелляция blowjob fellatio");
    if(/finger/.test(tag))words.push("пальцы пальцами пальцем фингеринг");
    if(/dildo/.test(tag))words.push("дилдо фаллоимитатор");
    if(/butt plug|anal plug|tail plug/.test(tag))words.push("пробка пробки плаг анальный butt plug");
    if(/anal beads/.test(tag))words.push("шарики бусы цепочка бусины");
    if(/anal gape/.test(tag))words.push("гейпинг гапинг gaping");
    if(/anilingus/.test(tag))words.push("риминг rimming rimjob");
    if(/anilingus/.test(tag))words.push("римминг анилингус");
    if(/cunnilingus/.test(tag))words.push("куни кунилингус куннилингус киска вульва");
  }
  return tidy(words.join(" "));
}
const specialGroup=title=>title.endsWith(" · Hardcore")||/^(БДСМ · |Фетиш · |Соло · (губы и язык|оральные)|Парные · поклонение и роли)/.test(title);
function HardcorePicker({apply}){
  const [pair,setPair]=useState(false),[index,pick]=useState(0);
  const items=hardcorePacks.filter(([name])=>name.startsWith(pair?"Пара":"Соло"));
  const [,text]=items[index];
  return <section className="hardcore-picker flow">
    <div className="inline"><strong>Hardcore · сценарии</strong>
    {[false,true].map(v=><button key={String(v)} aria-pressed={pair===v} onClick={()=>{setPair(v);pick(0)}}>{v?"Пара":"Соло"}</button>)}</div>
    <select aria-label="Сценарий Hardcore" value={index} onChange={e=>pick(Number(e.target.value))}>{items.map(([label],i)=><option value={i} key={label}>{label.split(" · ").at(-1)}</option>)}</select>
    <small>{text}</small>
    <div className="inline"><button className="primary" onClick={()=>apply(text)}>Применить сцену</button><small>18+ · Взрослые по согласию. До ручной правки следующий выбор заменяет предыдущую сцену.</small></div>
  </section>
}
function TagLibrary({studio,has,toggle,adultToggle,toolbar,applyScene}){
  const {adult,explicit}=studio.snapshot;
  const [opened,open]=useState(false),[query,search]=useState(""),[section,select]=useState("");
  const [limit,more]=useState(60);
  const [cursor,move]=useState(0);
  const compact=!!studio.book.compactTags;
  const box=useRef(null),input=useRef(null),results=useRef(null);
  const [scope,setScope]=useState("all");
  const groups=React.useMemo(()=>{
    const source=[...quickGroups,...(adult?adultTags:[])];
    const counts=new Map();
    for(const [,items] of source)for(const [label] of items)counts.set(label,(counts.get(label)||0)+1);
    return source.map(([title,items],i)=>({
    title,adult:i>=quickGroups.length,items:items.map(([label,tag,hint])=>({
      label:counts.get(label)>1?label+" · "+title:label,tag,hint,adult:i>=quickGroups.length,
      key:searchableTag(title,label,tag,i>=quickGroups.length)
    }))
  }))},[adult,explicit]);
  const [topic,setTopic]=useState("");
  const scoped=React.useMemo(()=>groups.filter(g=>scope==="special"?g.adult&&specialGroup(g.title):scope==="all"||g.adult===(scope==="adult")),[groups,scope]);
  const topics=React.useMemo(()=>[...new Set(scoped.map(tagTopic))],[scoped]);
  const visibleGroups=React.useMemo(()=>topic?scoped.filter(g=>tagTopic(g)===topic):scoped,[scoped,topic]);
  const all=React.useMemo(()=>[...new Map(visibleGroups.flatMap(g=>g.items).map(t=>[t.tag,t])).values()],[visibleGroups]);
  const catalog=React.useMemo(()=>[...new Map(groups.flatMap(g=>g.items).map(t=>[t.tag,t])).values()],[groups]);
  const chosen=React.useMemo(()=>catalog.filter(t=>has(t.tag)),[catalog,studio.snapshot.fields.positive,studio.snapshot.style]);
  function launch(){open(true);box.current.showModal()}
  useEffect(()=>{if(opened)input.current?.focus()},[opened]);
  useEffect(()=>{more(60);if(results.current)results.current.scrollTop=0},[section,query,scope,topic]);
  function change(id){if(["related","recent"].includes(id))setTopic("");select(id);search("")}
  const picked=visibleGroups.find(g=>g.title===section);
  const visibleChosen=React.useMemo(()=>scope==="all"&&!topic?chosen:all.filter(t=>has(t.tag)),[scope,topic,chosen,all]);
  const favorites=opened?all.filter(t=>studio.stars.includes("tag:"+t.tag)):[];
  const recent=(opened?studio.snapshot.recentTags||[]:[]).map(tag=>all.find(t=>tidy(t.tag)===canonicalTag(tidy(tag)))).filter(Boolean);
  const related=opened&&chosen.length?scoped.filter(g=>g.items.some(t=>has(t.tag))).flatMap(g=>g.items.filter(t=>!has(t.tag))).slice(0,12):[];
  const base=section==="recent"?recent:section==="related"?related:section==="★"?favorites:section==="✓"?visibleChosen:picked?.items||all;
  const showTopics=!query&&!section&&!topic;
  const term=tidy(query);
  const hits=React.useMemo(()=>{
    if(!opened)return [];
    const unique=[...new Map(base.map(t=>[t.tag,t])).values()];
    if(!term)return unique;
    const words=term.split(/\s+/), buckets=[[],[],[],[]];
    for(const t of unique){
      if(!words.every(w=>t.key.includes(w)))continue;
      const names=[tidy(t.label),tidy(t.tag)];
      const rank=names.includes(term)?0:names.some(n=>n.startsWith(term))?1:words.every(w=>names.some(n=>n.includes(w)))?2:3;
      buckets[rank].push(t);
    }
    return buckets.flat();
  },[opened,term,base]);
  const active=Math.min(cursor,hits.length-1);
  useEffect(()=>move(0),[section,term,scope,topic,opened]);
  useEffect(()=>{
    if(term&&opened)results.current?.querySelector('[data-current="true"]')?.scrollIntoView({block:"nearest"});
  },[active,term,opened]);
  function navigate(e){
    if(e.nativeEvent.isComposing)return;
    if(e.key==="Escape"&&query){e.preventDefault();e.stopPropagation();search("");return}
    if(!term||!hits.length)return;
    if(e.key==="Enter"){e.preventDefault();apply(hits[active]);return}
    if(!["ArrowUp","ArrowDown"].includes(e.key))return;
    e.preventDefault();
    const next=Math.max(0,Math.min(hits.length-1,active+(e.key==="ArrowDown"?1:-1)));
    if(next>=limit)more(limit+60);
    move(next);
  }
  const apply=t=>{
    if(!has(t.tag))studio.send("recent_tag",t.tag);
    if(term)input.current?.focus();
    (t.adult?adultToggle:toggle)(t.tag);
  };
  const tab=(id,name,n)=><button key={id} aria-pressed={section===id||(id===""&&!!picked)} onClick={()=>change(id)}><span>{name}</span><small>{n}</small></button>;
  return <>
    {toolbar&&createPortal(<button className="tag-launch" title={"Каталог тегов · "+catalog.length+" · Ctrl+Shift+K"} onClick={launch}>Теги{chosen.length?" · "+chosen.length:" ＋"}</button>,toolbar)}
    <dialog className="library" aria-label="Каталог тегов" ref={box} onClose={()=>open(false)} onClick={e=>{if(e.target===box.current)box.current.close()}}>
      {opened&&<div className="library-body">
        <header><h2>Каталог тегов</h2>
          {adult&&<div className="segment" aria-label="Раздел каталога">{[["all","Все"],["basic","Обычные"],["adult","18+"],["special","Суперизвращения"]].map(([id,label])=><button key={id} aria-pressed={scope===id} onClick={()=>{setScope(id);setTopic("");change("")}}>{label}</button>)}</div>}<button aria-label="Закрыть" onClick={()=>box.current.close()}>×</button></header>
        <div className="library-search"><input type="search" ref={input} placeholder="Поиск в разделе · коса, fox, акварель…" aria-label="Поиск по каталогу" value={query} onChange={e=>search(e.target.value)} onKeyDown={navigate} aria-describedby="tag-nav"/><small id="tag-nav" title="Стрелки выбирают тег, Enter переключает, Esc очищает поиск">{term?"↑ ↓ Enter · ":""}{hits.length}</small>
          <button aria-pressed={compact} onClick={()=>studio.record({compactTags:!compact})}>Компактно</button>
          {(query||section||topic||scope!=="all")&&<button onClick={()=>{setScope("all");setTopic("");change("");input.current?.focus()}}>Сбросить фильтры</button>}</div>
        <div className="library-grid">
          <div className="tag-filters">
            <label>Раздел<select value={topic} onChange={e=>{setTopic(e.target.value);change("")}}>
              <option value="">Все разделы</option>
              {topics.map(name=><option key={name}>{name}</option>)}
            </select></label>
            <label>Категория<select value={picked?.title||""} onChange={e=>change(e.target.value)}>
              <option value="">Все категории</option>
              {topics.filter(name=>!topic||topic===name).map(name=><optgroup label={name} key={name}>
                {visibleGroups.filter(g=>tagTopic(g)===name).map(g=><option key={g.title} value={g.title}>{g.title} · {g.items.length}</option>)}
              </optgroup>)}
            </select></label>
            <div className="segment">{tab("","Все",all.length)}{tab("★","★ Избранное",favorites.length)}{tab("✓","✓ Выбранные",visibleChosen.length)}{tab("recent","Недавние",recent.length)}{tab("related","Похожие",related.length)}</div>
          </div>
          <div className="library-results" data-compact={compact} ref={results}>
            {scope==="special"&&showTopics&&<HardcorePicker apply={applyScene}/>}
            {scope==="special"&&showTopics&&<div className="subtopics">
              {scoped.filter(g=>g.title.startsWith("Соло · ")||g.title.endsWith(" · Hardcore")).map(g=><button key={g.title} onClick={()=>change(g.title)}>{g.title}</button>)}
            </div>}
            {showTopics&&<div className="topic-shelf">
              {topics.map(name=>{
                const subgroups=scoped.filter(g=>tagTopic(g)===name);
                const count=subgroups.reduce((sum,g)=>sum+g.items.length,0);
                return <button key={name} onClick={()=>{setTopic(name);change("")}}>
                  <strong>{name.replace("18+ · ","")}</strong>
                  <small>{name.startsWith("18+")?"18+ · ":""}{count} тегов</small>
                </button>
              })}
            </div>}
            {topic&&!query&&!section&&<div className="subtopics">
              <button onClick={()=>setTopic("")}>← Разделы</button>
              {visibleGroups.map(g=><button key={g.title} onClick={()=>change(g.title)}>{g.title.split(" · ").at(-1)}</button>)}
            </div>}
            {!hits.length&&<div className="mist-empty"><Cloud/><p>{query?"Совпадений нет. Попробуйте другое слово.":section==="recent"?"Выбирайте теги в каталоге, чтобы добавить их в недавние.":section==="related"?"Выберите тег из раздела с несколькими вариантами.":section==="★"?"Отмечайте звёздочкой любимые теги.":"Выберите теги, чтобы увидеть их здесь."}</p></div>}
            {hits.slice(0,limit).map((t,i)=><div key={t.tag} data-current={!!term&&i===active} className="tag-tile" data-on={has(t.tag)}>
              <button title={t.hint||t.tag} aria-pressed={has(t.tag)} onClick={()=>apply(t)}><strong>{has(t.tag)?"✓ ":""}{t.label}</strong><small>{t.tag}</small></button>
              <Star studio={studio} id={"tag:"+t.tag}/>
            </div>)}
            {hits.length>limit&&<button className="more-tags" onClick={()=>more(limit+60)}>Показать ещё · {hits.length-limit}</button>}
          </div>
        </div>
        <footer><div>{chosen.length?[...chosen].sort((a,b)=>studio.snapshot.fields.positive.lastIndexOf(b.tag)-studio.snapshot.fields.positive.lastIndexOf(a.tag)).map(t=><button key={t.tag} title={"Убрать "+t.label} onClick={()=>apply(t)}>{t.label} ×</button>):<small>Теги сразу добавляются в промпт. Повторный клик снимает выбор.</small>}</div>
          <button className="primary" onClick={()=>box.current.close()}>Готово{chosen.length?" · "+chosen.length:""}</button></footer>
      </div>}
    </dialog>
  </>
}

const quickGroups=[
  ["Группа · число персонажей",tagList("Три человека:three people|Четыре человека:four people|Пять человек:five people|Шесть человек:six people|Три женщины:three women|Три мужчины:three men|Две женщины и мужчина:two women and one man|Двое мужчин и женщина:two men and one woman|Две женщины и двое мужчин:two women and two men|Четыре женщины:four women|Четыре мужчины:four men")],
  ["Группа · композиция",tagList("Групповой портрет:group portrait|Групповое селфи:group selfie|Стоят полукругом:standing in a semicircle|Два ряда людей:people in two rows|Сидят за круглым столом:seated around a round table|Общее объятие:group hug|Групповой танец:group dance|Общая беседа:group conversation|Разные лица:distinct faces|Все смотрят в камеру:everyone looking at camera|Снимок команды:team photo")],

    ["Персонажи",[["Мужчина","adult man"],["Женщина","adult woman"],["Мужчина в центре кадра","male focus"],["Женщина в центре кадра","female focus"]]],
    ["Цвет волос",tagList("Чёрные:black hair|Каштановые:brown hair|Светлые:blonde hair|Белые:white hair|Серебристые:silver hair|Седые:grey hair|Красные:red hair|Рыжие:orange hair|Розовые:pink hair|Голубые:light blue hair|Синие:blue hair|Бирюзовые:aqua hair|Зелёные:green hair|Фиолетовые:purple hair|Два цвета:two-tone hair|Градиент:gradient hair|Пряди:streaked hair")],
    ["Причёски · длина и форма",tagList("Очень короткие:very short hair|Короткие:short hair|До подбородка:chin-length hair|До плеч:shoulder-length hair|Средней длины:medium hair|Длинные:long hair|До талии:waist-length hair|Очень длинные:very long hair|Сверхдлинные:absurdly long hair|Прямые:straight hair|Волнистые:wavy hair|Кудрявые:curly hair|Пышные:fluffy hair|Растрёпанные:messy hair|Взъерошенные пряди:spiky hair|Локоны спиралями:drill hair")],
    ["Причёски · стрижки",tagList("Каре:bob cut|Асимметричное каре:asymmetrical bob|Пикси:pixie cut|Волчья стрижка:wolf cut|Химэ:hime cut|Маллет:mullet|Андеркат:undercut|Выбритый висок:shaved side|Ёжик:buzz cut|Ирокез:mohawk|Афро:afro|Многослойная:layered hair|Дреды:dreadlocks|Зачёс назад:slicked back hair")],
    ["Причёски · хвосты и косы",tagList("Хвост:ponytail|Высокий хвост:high ponytail|Низкий хвост:low ponytail|Хвост сбоку:side ponytail|Два хвоста:twintails|Низкие хвостики:low twintails|Половина волос собрана:half updo|Одна коса:single braid|Две косы:twin braids|Коса набок:side braid|Французская коса:french braid|Коса вокруг головы:crown braid|Рыбий хвост:fishtail braid|Пучок:hair bun|Два пучка:double bun|Небрежный пучок:messy bun|Высокий узел:topknot")],
    ["Причёски · чёлка и пряди",tagList("Открытый лоб:forehead|Ровная чёлка:blunt bangs|Чёлка набок:swept bangs|Разделённая чёлка:parted bangs|Чёлка между глаз:hair between eyes|Закрывает один глаз:hair over one eye|Закрывает оба глаза:hair over eyes|Пряди у лица:sidelocks|Пробор по центру:middle part|Боковой пробор:side part|За ухом:hair tucked behind ear|Торчащая прядь:ahoge|Две пряди-антенны:antenna hair|Волосы на ветру:windblown hair|Мокрые волосы:wet hair")],
    ["Причёски · аниме-классика",tagList("Два спиральных локона:twin drills|Короткие спиральные локоны:short drill hair|Локоны у лица:curled sidelocks|Длинные боковые пряди:long sidelocks|Пряди до подбородка:chin-length sidelocks|Пряди поверх плеч:hair over shoulders|Волосы на одном плече:hair over one shoulder|Волосы за плечами:hair behind shoulders|Кончики наружу:flipped hair|Пряди как кошачьи ушки:hair ears|Волосы в форме банта:hair bow hairstyle|Петля из волос:hair loop|Две петли из волос:hair rings")],
    ["Причёски · аниме-хвостики",tagList("Высокие хвостики:high twintails|Короткие хвостики:short twintails|Длинные хвостики:long twintails|Пышные хвостики:fluffy twintails|Два хвостика с распущенными волосами:two side up|Один хвостик с распущенными волосами:one side up|Хвост на макушке:top ponytail|Короткий хвост:short ponytail|Длинный хвост:long ponytail|Пышный хвост из волос:bushy ponytail|Хвост с перехватами:segmented ponytail|Хвостики с перехватами:segmented twintails|Хвост через плечо:ponytail over shoulder|Низкий хвост набок:low side ponytail")],
    ["Причёски · пучки и плетение",tagList("Один пучок:single hair bun|Пучок сбоку:side bun|Низкий пучок:low bun|Два низких пучка:low double buns|Пучок с распущенными волосами:half-up bun|Два пучка с хвостиками:bun and twintails|Пучок из косы:braided bun|Косичка в распущенных волосах:braid in long hair|Тонкие косички:small braids|Косички у лица:braided sidelocks|Заплетённая чёлка:braided bangs|Ободок из косы:braided headband|Коса через плечо:braid over shoulder|Коса из хвоста:braided ponytail")],
    ["Причёски · чёлка и ахогэ",tagList("Короткая чёлка:short bangs|Длинная чёлка:long bangs|Неровная чёлка:uneven bangs|Асимметричная чёлка:asymmetrical bangs|Редкая чёлка:wispy bangs|Чёлка шторками:curtain bangs|Чёлка зачёсана вверх:bangs pinned back|Чёлка закрывает брови:hair over eyebrows|Брови видны сквозь чёлку:eyebrows visible through hair|Прядь на лице:hair across face|Ахогэ сердечком:heart ahoge|Ахогэ петлёй:looped ahoge|Большая ахогэ:large ahoge|Завиток на макушке:curly ahoge")],
    ["Причёски · короткие аниме-стрижки",tagList("Стрижка под горшок:bowl cut|Стрижка под мальчика:boyish short hair|Короткое каре:short bob|Удлинённое каре:long bob|Каре с прямой чёлкой:bob cut with blunt bangs|Короткая стрижка с длинными прядями:short hair with long locks|Отросший затылок:long hair at nape|Торчащие кончики:outward curls|Взъерошенные короткие волосы:messy short hair|Колючие пряди вверх:upright spiky hair|Помпадур:pompadour|Зачёс на одну сторону:side-swept hair")],
    ["Причёски · украшения",tagList("Лента в волосах:hair ribbon|Бант в волосах:hair bow|Большой бант сзади:large hair bow|Два бантика:double hair bow|Заколка:hairclip|Заколки крестиком:crossed hairpins|Заколка-звезда:star hair ornament|Заколка-сердечко:heart hair ornament|Цветок в волосах:hair flower|Японская шпилька:kanzashi|Палочки для волос:hair stick|Резинка с оборкой:scrunchie|Ободок:hairband|Ленточный ободок:ribbon hairband")],
    ["Одежда",tagList("Повседневная:casual|Деловая:formal|Спортивная:sportswear|Уличная:streetwear|Готика:gothic fashion|Кимоно:kimono|Платье:dress|Вечернее платье:evening gown|Костюм:suit|Рубашка:shirt|Худи:hoodie|Джинсы:jeans|Свитер:sweater|Кожаная куртка:leather jacket|Юбка:skirt|Высокие сапоги:thigh boots|Очки:glasses|Перчатки:gloves")],
    ["Комната",tagList("Спальня:bedroom|Гостиная:living room|Кухня:kitchen|Ванная:bathroom|Отель:hotel room|Кабинет:office|Уют:cozy room|Минимализм:minimalist interior|Беспорядок:messy room|Растения:potted plant|Свечи:candlelight|Гирлянды:string lights|Сумерки:dim lighting|Свет из окна:window light|Лунный свет:moonlight|Дождь за окном:rainy window|Тёплый свет:warm lighting|Зеркало:mirror|Занавески:curtains")],
    ["Ракурсы",tagList("От первого лица:pov|Через плечо:over shoulder|Отражение:mirror reflection|Рыбий глаз:fisheye|Диагональ:dutch angle|С высоты:bird's-eye view|С уровня пола:worm's-eye view|Сбоку:from side|Сзади:from behind|Анфас:facing viewer|Три четверти:three-quarter view|Очень близко:extreme close-up|По пояс:upper body|До бёдер:cowboy shot|Нижняя часть тела:lower body|В кадре ноги:feet focus|Со спины:back focus|Перспектива:foreshortening")],
    ["Позы",tagList("На корточках:squatting|Сидя:sitting|Стоя:standing|Лёжа:lying|Нога на ногу:crossed legs|На коленях:kneeling|Наклон назад:leaning back|Наклон вперёд:leaning forward|Руки вверх:arms up|У стены:against wall|На кровати:on bed|На стуле:sitting on chair|На полу:on floor|На цыпочках:tiptoes")],
    ["Позы · стоя",tagList("Вес на одной ноге:contrapposto|На одной ноге:standing on one leg|Широкая стойка:wide stance|Ноги вместе:legs together|Согнутое колено:bent knee|Поднятое колено:knee up|Шаг вперёд:stepping forward|Опора на перила:leaning on railing|Наклон вбок:leaning sideways|Поворот корпуса:torso twist|Спиной к зрителю:back to viewer|Руки на бёдрах:hands on hips")],
    ["Позы · отдых",tagList("По-турецки:indian style|Сидя на пятках:seiza|Сидя боком:yokozuwari|Обнимает колени:hugging knees|Колени к груди:knees to chest|Свесив ноги:dangling legs|Сидя на ступенях:sitting on stairs|На подоконнике:sitting on windowsill|В кресле:sitting in armchair|На краю кровати:sitting on edge of bed|Опора на руки:leaning on hands|Голова на подушке:head on pillow|Опора на локоть:propped up on elbow|Свернувшись калачиком:curled up")],
    ["Позы · движение",tagList("Ходьба:walking|Бег:running|Спринт:sprinting|Прыжок:jumping|В воздухе:midair|Приземление:landing|Танец:dancing|Вращение:spinning|Пируэт:pirouette|Растяжка:stretching|Выпад:lunge|Боевая стойка:fighting stance|Стойка на руках:handstand|Шпагат:splits|Парение:levitating|Падение:falling")],
    ["Позы · жесты",tagList("Скрещённые руки:crossed arms|Руки за головой:arms behind head|Руки в карманах:hands in pockets|Ладонь на щеке:hand on own cheek|Подбородок на ладони:chin rest|Поправляет волосы:adjusting hair|Завязывает волосы:tying hair|Поправляет очки:adjusting eyewear|Тянется к зрителю:reaching towards viewer|Машет рукой:waving|Жест победы:v|Сердце руками:heart hands|Сложенные ладони:palms together|Прикрывает глаза:covering eyes")],
    ["Ракурсы · камера",tagList("На уровне глаз:eye level|На уровне плеч:shoulder level shot|С уровня талии:waist level shot|С уровня колен:knee level shot|Строго вертикально сверху:directly above|В три четверти со спины:rear three-quarter view|Из-за спины персонажа:over-the-shoulder shot|Через окно:through window|Через стекло:through glass|Сквозь листву:through foliage|Из дверного проёма:framed by doorway|Подводная камера:underwater shot")],
    ["Ракурсы · композиция",tagList("Дальний план:extreme wide shot|Средний план:medium shot|По плечи:head and shoulders|До колен:knees up|Акцент на глазах:eye focus|Акцент на руках:hand focus|Акцент на волосах:hair focus|Акцент на лице:face focus|Симметрия:symmetrical composition|По центру:centered composition|Правило третей:rule of thirds|Свободное пространство:negative space|Размытый передний план:blurry foreground|Динамичная перспектива:dynamic perspective|Широкоугольный объектив:wide-angle lens|Телеобъектив:telephoto lens")],
    ["Кадр",[["Портрет","portrait"],["Крупный план","close-up"],["В полный рост","full body"],["Общий план","wide shot"]]],
    ["Свет",[["Мягкий","soft lighting"],["Контровой","rim lighting"],["Закатный","golden hour"],["Неон","neon lighting"]]],
    ["Камера",[["Сверху","high angle"],["Снизу","low angle"],["В профиль","side view"],["Размытие фона","shallow depth of field"]]],
    ["Фэнтези · народы",tagList("Эльф:elf|Дренеи (Warcraft):draenei|Ночные эльфы (Warcraft):night elf|Кровавые эльфы (Warcraft):blood elf|Тёмный эльф:dark elf|Высший эльф:high elf|Лесной эльф:wood elf|Полуэльф:half-elf|Орк:orc|Полуорк:half-orc|Гном:dwarf|Тифлинг:tiefling|Дроу:drow|Они:oni|Кицунэ:kitsune|Тэнгу:tengu|Юки-онна:yuki-onna|Джинн:djinn")],
    ["Фэнтези · существа",tagList("Дриада:dryad|Наяда:naiad|Сирена:siren|Русалка:mermaid|Ламия:lamia|Гарпия:harpy|Вампир:vampire|Ангел:angel|Падший ангел:fallen angel|Валькирия:valkyrie|Феникс:phoenix|Горгона:gorgon|Драконид:dragon humanoid|Медуза:medusa")],
    ["Черты персонажа",tagList("Заострённые уши:pointy ears|Длинные уши:long ears|Витые рога:curled horns|Оленьи рога:antlers|Крылья ангела:angel wings|Крылья демона:demon wings|Чешуя:scales|Хвост дракона:dragon tail|Лисий хвост:fox tail|Девять хвостов:nine tails|Вертикальные зрачки:slit pupils|Светящиеся глаза:glowing eyes|Разные глаза:heterochromia|Веснушки:freckles|Шрам на лице:scar on face|Клыки:fangs")],
    ["Образ · приключения",tagList("Пластинчатая броня:plate armor|Кольчуга:chainmail|Кожаная броня:leather armor|Наплечники:pauldrons|Наручи:bracers|Плащ с капюшоном:hooded cloak|Дорожный плащ:travel cloak|Мантия мага:mage robe|Шляпа ведьмы:witch hat|Жреческое облачение:priestess robes|Пояс с сумками:utility belt|Сапоги до колен:knee boots|Меховой воротник:fur collar|Перчатки без пальцев:fingerless gloves")],
    ["Образ · город и бал",tagList("Брючный костюм:pantsuit|Смокинг:tuxedo|Рубашка с жилетом:waistcoat over shirt|Плащ-тренч:trench coat|Куртка пилота:bomber jacket|Косуха:biker jacket|Широкие брюки:wide-leg pants|Плиссированная юбка:pleated skirt|Бальное платье:ball gown|Шёлковое кимоно:silk kimono|Ципао:china dress|Кружевная вуаль:lace veil|Маска для бала:masquerade mask")],
    ["Места · фэнтези",tagList("Зал с троном:throne room|Магическая библиотека:magic library|Лавка алхимика:alchemy shop|Таверна:tavern|Кузница:blacksmith shop|Зачарованный лес:enchanted forest|Парящие острова:floating islands|Руины храма:temple ruins|Пещера кристаллов:crystal cave|Подводный дворец:underwater palace|Крыши города:rooftops|Готический собор:gothic cathedral")],
    ["Эффекты и погода",tagList("Лунные лучи:moonbeams|Светлячки:fireflies|Искры:embers|Объёмный свет:volumetric lighting|Луч сквозь листву:dappled sunlight|Цветные тени:colored shadows|Блики объектива:lens flare|Снежная буря:blizzard|Туман над землёй:ground fog|Лепестки на ветру:falling petals|Сияющие руны:glowing runes|Магический круг:magic circle")],
    ["Фурри · основные",[
    ["Фурри","furry","Антропоморфный персонаж со звериными чертами"],
    ["Фурри · женский персонаж","furry female"],["Звериные ушки","animal ears"],["Хвост","tail"],
    ["Человек","human"],["Кэмономими · человек со звериными ушами","kemonomimi"]]],
    ["Фурри · типаж",tagList("Антропоморфный персонаж:anthro|Кэмоно:kemono|Мужской типаж:anthro male|Женский типаж:anthro female|Зверочеловек:beastfolk|Гибрид видов:hybrid species|Пушистый дракон:fluffy dragon|Скэйли:scalie|Пернатый персонаж:avian humanoid|Мифический грифон:anthro gryphon|Протоген:protogen|Синтетический зверь:robotic anthro")],
    ["Фурри · псовые",tagList("Серый волк:anthro wolf|Белый волк:anthro white wolf|Гривистый волк:anthro maned wolf|Лис:anthro fox|Фенек:anthro fennec fox|Песец:anthro arctic fox|Чернобурка:anthro silver fox|Шакал:anthro jackal|Койот:anthro coyote|Хаски:anthro husky|Овчарка:anthro german shepherd|Доберман:anthro doberman|Сиба-ину:anthro shiba inu")],
    ["Фурри · кошачьи",tagList("Кот:anthro cat|Мейн-кун:anthro maine coon|Сиамская кошка:anthro siamese cat|Рысь:anthro lynx|Каракал:anthro caracal|Сервал:anthro serval|Лев:anthro lion|Тигр:anthro tiger|Белый тигр:anthro white tiger|Пантера:anthro panther|Гепард:anthro cheetah|Барс:anthro snow leopard|Ягуар:anthro jaguar")],
    ["Фурри · другие виды",tagList("Енот:anthro raccoon|Малая панда:anthro red panda|Выдра:anthro otter|Хорёк:anthro ferret|Скунс:anthro skunk|Барсук:anthro badger|Медведь:anthro bear|Панда:anthro panda|Олень:anthro deer|Кролик:anthro rabbit|Заяц:anthro hare|Белка:anthro squirrel|Мышь:anthro mouse|Летучая мышь:anthro bat|Гиена:anthro hyena|Коза:anthro goat|Лошадь:anthro horse")],
    ["Фурри · крылья и чешуя",tagList("Дракон:anthro dragon|Ящерица:anthro lizard|Геккон:anthro gecko|Змея:anthro snake|Крокодил:anthro crocodile|Акула:anthro shark|Косатка:anthro orca|Сова:anthro owl|Ворон:anthro raven|Сокол:anthro falcon|Орёл:anthro eagle|Павлин:anthro peacock|Мотылёк:anthro moth|Светящиеся чешуйки:glowing scales")],
    ["Фурри · силуэт",tagList("Вытянутая морда:long muzzle|Короткая мордочка:short muzzle|Подушечки лап:paw pads|Когти:claws|Пальцеходящие ноги:digitigrade legs|Стопоходящие ноги:plantigrade legs|Висячие уши:floppy ears|Кисточки на ушах:ear tufts|Грива:mane|Пушистые щёки:cheek fluff|Пушистая грудь:chest fluff|Усы:whiskers|Пышный хвост:fluffy tail|Полосатый хвост:ringed tail|Раздвоенный хвост:forked tail|Короткий хвост:stubby tail")],
    ["Фурри · окрас",tagList("Двухцветная шерсть:two-tone fur|Пятнистая шерсть:spotted fur|Полосатая шерсть:striped fur|Пёстрая шерсть:calico fur|Тигровые полосы:tiger stripes|Леопардовые пятна:leopard spots|Белая грудка:white chest fur|Белый кончик хвоста:white tail tip|Тёмные лапы:black paws|Светящиеся узоры:bioluminescent markings|Переливчатая чешуя:iridescent scales|Короткая шерсть:short fur|Длинная шерсть:long fur|Детальная шерсть:detailed fur")],
    ["Рисовка · аниме и манга",tagList("Аниме 80-х:1980s anime style|Аниме 90-х:1990s anime style|Аниме нулевых:2000s anime style|Кадр из аниме:anime screencap|Целлулоидная анимация:cel animation|Сэл-шейдинг:cel shading|Скринтоны:screentones|Манга тушью:manga ink drawing|Цветная манга:colored manga|Чёрно-белая манга (ЧБ):monochrome|Вебтун:webtoon style|Манхва:manhwa style|Визуальная новелла:visual novel cg|Обложка ранобэ:light novel cover|Ретро OVA:retro ova style")],
    ["Рисовка · линии",tagList("Чистый контур:clean lineart|Толстый контур:thick outlines|Тонкий контур:thin lineart|Цветной контур:colored lineart|Без контура:lineless art|Штриховка:hatching|Перекрёстная штриховка:crosshatching|Точечная техника:stippling|Чернильный рисунок:ink drawing|Карандаш:pencil sketch|Уголь:charcoal drawing|Гравюра:engraving|Линогравюра:linocut|Ксилография:woodblock print")],
    ["Рисовка · краски",tagList("Акварель:watercolor|Гуашь:gouache|Масло:oil painting|Акрил:acrylic painting|Пастель:soft pastel drawing|Плотные мазки:impasto|Видимые мазки:visible brushstrokes|Сухая кисть:dry brush|Аэрография:airbrush|Тушь и размывка:ink wash painting|Цифровая живопись:digital painting|Живописная техника:painterly|Мягкие тени:soft shading|Плоская заливка:flat colors")],
    ["Рисовка · стилизация",tagList("Полуреализм:semi-realistic|Европейский комикс:european comic style|Пин-ап:pin-up art|Поп-арт:pop art|Арт-нуво:art nouveau|Арт-деко:art deco|Укиё-э:ukiyo-e|Витраж:stained glass art|Бумажный коллаж:paper collage|Векторная графика:vector art|Пиксель-арт:pixel art|Изометрия:isometric art|Низкополигональная:low poly|Глиняная фигурка:clay render|Диорама:diorama|Трёхмерная стилизация:stylized 3d")],
    ["Глаза · цвет",tagList("Голубые:blue eyes|Зелёные:green eyes|Серые:grey eyes|Карие:brown eyes|Ореховые:hazel eyes|Янтарные:amber eyes|Красные:red eyes|Золотые:golden eyes|Фиолетовые:purple eyes|Бирюзовые:aqua eyes|Розовые:pink eyes|Серебряные:silver eyes|Чёрные:black eyes|Радужные:rainbow eyes|Двухцветные:multicolored eyes")],
    ["Глаза · форма и взгляд",tagList("Миндалевидные:almond eyes|Взгляд исподлобья:looking up at viewer|Прищур:squinting|Взгляд вдаль:looking afar|Вниз:looking down|В сторону:looking to the side|На зрителя:looking at viewer|Звёзды в глазах:star-shaped pupils|Длинные ресницы:long eyelashes|Густые брови:thick eyebrows")],
    ["Характер · Сдержанность",tagList("Скромный / скромная:modest|Застенчивый / застенчивая:shy|Робкий / робкая:timid|Сдержанный / сдержанная:reserved|Молчаливый / молчаливая:quiet|Замкнутый / замкнутая:withdrawn|Осторожный / осторожная:cautious|Серьёзный / серьёзная:serious|Хладнокровный / хладнокровная:cool-headed|Невозмутимый / невозмутимая:stoic")],
    ["Характер · Дерзость и уверенность",tagList("Наглый / наглая:brazen|Дерзкий / дерзкая:cheeky|Самоуверенный / самоуверенная:cocky|Уверенный в себе / уверенная в себе:confident|Надменный / надменная:haughty|Высокомерный / высокомерная:arrogant|Самодовольный / самодовольная:smug|Гордый / гордая:proud|Непокорный / непокорная:defiant|Бунтарский / бунтарская:rebellious|Упрямый / упрямая:stubborn|Бесстрашный / бесстрашная:fearless")],
    ["Характер · Теплота и общение",tagList("Добрый / добрая:kind|Заботливый / заботливая:caring|Нежный / нежная:gentle|Ласковый / ласковая:affectionate|Дружелюбный / дружелюбная:friendly|Общительный / общительная:outgoing|Весёлый / весёлая:cheerful|Жизнерадостный / жизнерадостная:lively|Мечтательный / мечтательная:dreamy|Романтичный / романтичная:romantic|Доверчивый / доверчивая:trusting|Чуткий / чуткая:empathetic")],
    ["Характер · Игривость и хитрость",tagList("Игривый / игривая:playful|Озорной / озорная:mischievous|Кокетливый / кокетливая:flirtatious|Любопытный / любопытная:curious|Хитрый / хитрая:sly|Коварный / коварная:devious|Насмешливый / насмешливая:mocking|Саркастичный / саркастичная:sarcastic|Загадочный / загадочная:mysterious|Беззаботный / беззаботная:carefree|Авантюрный / авантюрная:adventurous")],
    ["Характер · Темперамент",tagList("Вспыльчивый / вспыльчивая:hot-tempered|Импульсивный / импульсивная:impulsive|Нетерпеливый / нетерпеливая:impatient|Ревнивый / ревнивая:jealous|Подозрительный / подозрительная:suspicious|Холодный / холодная:aloof|Суровый / суровая:stern|Мрачный / мрачная:brooding|Меланхоличный / меланхоличная:melancholic|Энергичный / энергичная:energetic|Ленивый / ленивая:lazy|Независимый / независимая:independent")],
    ["Характер · Аниме-типажи",tagList("Цундэрэ:tsundere|Куудэрэ:kuudere|Дандэрэ:dandere|Дэрэдэрэ:deredere|Химэдэрэ:himedere|Яндэрэ:yandere|Гэнки:genki")],
    ["Эмоции · настроение",tagList("Спокойствие:serene expression|Задумчивость:thoughtful expression|Мечтательность:dreamy expression|Лёгкая улыбка:gentle smile|Ухмылка:smirk|Смех:laughing|Восторг:excited|Изумление:surprised|Недоверие:skeptical|Сосредоточенность:focused expression|Настороженность:wary expression|Решимость:determined|Раздражение:annoyed|Ярость:furious|Печаль:sad|Слёзы:tears|Зевок:yawning")],
    ["Внешность · детали",tagList("Смуглая кожа:dark skin|Загар:tan|Светлая кожа:pale skin|Оливковая кожа:olive skin|Витилиго:vitiligo|Родинка под глазом:mole under eye|Ямочки на щеках:dimples|Курносый нос:upturned nose|Выраженные скулы:high cheekbones|Острый подбородок:pointed chin|Круглое лицо:round face|Густая борода:full beard|Усы на лице:mustache|Лёгкая щетина:stubble")],
    ["Аксессуары · лицо",tagList("Круглые очки:round eyewear|Очки без оправы:rimless eyewear|Солнцезащитные очки:sunglasses|Монокль:monocle|Повязка на глазу:eyepatch|Наушники:headphones|Серьги-кольца:hoop earrings|Серьги-подвески:dangle earrings|Прокол брови:eyebrow piercing|Кольцо в носу:nose ring|Блеск для губ:lip gloss|Стрелки:winged eyeliner|Тени для век:eyeshadow")],
    ["Одежда · повседневная",tagList("Свитер крупной вязки:cable knit sweater|Худи оверсайз:oversized hoodie|Кардиган:cardigan|Водолазка:turtleneck|Майка:tank top|Клетчатая рубашка:plaid shirt|Джинсовка:denim jacket|Брюки карго:cargo pants|Комбинезон:overalls|Сарафан:sundress|Шарф:scarf|Берет:beret|Шапка бини:beanie|Высокие кеды:high-top sneakers")],
    ["Занятия · повседневность",tagList("Читает:reading book|Пишет в блокноте:writing in notebook|Готовит:cooking|Заваривает чай:pouring tea|Поливает цветы:watering plants|Играет на гитаре:playing guitar|Пишет картину:painting on canvas|Печатает за компьютером:typing|Фотографирует:taking a photo|Едет на велосипеде:riding bicycle|Держит зонт:holding umbrella|Гладит кота:petting cat|Несёт букет:holding bouquet")],
    ["Места · Япония",tagList("Ворота тории:torii|Синтоистский храм:shinto shrine|Бамбуковая роща:bamboo forest|Сад камней:zen garden|Магазин у дома:convenience store|Автомат с напитками:vending machine|Лавка рамена:ramen shop|Тихий переулок:quiet alley|Перрон:train platform|Салон поезда:train interior|Мостик над прудом:japanese garden bridge|Летний фестиваль:summer festival|Бумажные фонарики:paper lanterns|Татами:tatami")],
    ["Места · природа",tagList("Альпийский луг:alpine meadow|Побережье со скалами:rocky coast|Морская пещера:sea cave|Лавандовое поле:lavender field|Лесной ручей:forest stream|Горное озеро:mountain lake|Заснеженные сосны:snowy pine forest|Водопад:waterfall|Пустынные дюны:sand dunes|Тропический остров:tropical island|Цветущая сакура:cherry blossoms|Осенний лес:autumn forest|Коралловый риф:coral reef")],
    ["Места · город",tagList("Мансарда:attic room|Уютная кофейня:cozy cafe|Художественная студия:art studio|Книжный магазин:bookstore|Оранжерея:greenhouse|Музыкальный клуб:live music venue|Порт:harbor|Подземный переход:underpass|Пустая улица:empty street|Мокрый асфальт:wet pavement|Зал музея:museum interior|Балкон с видом на город:city view from balcony|Карусель:carousel")],
    ["Фантастика · космос и киберпанк",tagList("Орбитальная станция:space station|Кабина звездолёта:spaceship cockpit|Космопорт:spaceport|Кольца планеты:ringed planet|Звёздная туманность:nebula|Два солнца:binary suns|Киберпанк:cyberpunk|Соларпанк:solarpunk|Стимпанк:steampunk|Голограммы:hologram|Механическая рука:mechanical arm|Экзоскелет:exoskeleton|Светящиеся импланты:glowing cybernetics|Меха:mecha")],
    ["Свет · время суток",tagList("Рассвет:dawn|Синий час:blue hour|Сумерки:twilight|Белая ночь:midnight sun|Лунная ночь:moonlit night|Звёздное небо:starry sky|Северное сияние:aurora borealis|Утренний туман:morning mist|Свет от экрана:screen glow|Рассеянный свет:diffused lighting|Жёсткие тени:hard shadows|Двойной контровой свет:dual rim lighting|Длинные тени:long shadows")],
    ["Палитра · цвет",tagList("Пастель:pastel colors|Приглушённые оттенки:muted colors|Землистая гамма:earth tones|Холодные тона:cool colors|Тёплые тона:warm colors|Бирюзовый и оранжевый:teal and orange|Розовый и голубой:pink and blue palette|Лавандовая гамма:lavender color palette|Ограниченная палитра:limited palette|Яркие акценты:accent colors|Высокий контраст:high contrast|Низкий контраст:low contrast|Сепия:sepia")],
    ["Манга · оформление",tagList("Разворот:double-page spread|Один кадр:single panel|Несколько кадров:multiple panels|Вертикальные панели:vertical panels|Рамка кадра:panel border|Панель без рамки:borderless panel|Выход за рамку:out of frame panel effect|Линии скорости:speed lines|Радиальные линии:emphasis lines|Растровые точки:halftone dots|Заливка тушью:solid blacks|Сухая тушь:dry ink brush|Пустое облачко реплики:empty speech bubble|Без текста:no text|Обложка манги:manga cover")],
    ["Типажи · фембои",tagList("Взрослый фембой:adult femboy|Андрогинный мужчина:androgynous adult man|Женственный мужчина:feminine adult man|Стройный фембой:slim adult femboy|Спортивный фембой:athletic adult femboy|Фембой с макияжем:adult femboy wearing makeup|Готический фембой:goth adult femboy|Фембой в юбке:adult femboy in skirt|Фембой в оверсайз худи:adult femboy in oversized hoodie|Фембой с длинными волосами:long-haired adult femboy")],
    ["Типажи · томбои",tagList("Взрослая девушка-томбой:adult tomboy|Андрогинная женщина:androgynous adult woman|Женщина в мужском стиле:masculine adult woman|Спортивная томбой:athletic adult tomboy|Мускулистая томбой:muscular adult tomboy|Короткая стрижка томбой:short-haired adult tomboy|Томбой в костюме:adult tomboy in tailored suit|Томбой в кожаной куртке:adult tomboy in leather jacket|Томбой в майке:adult tomboy in tank top|Томбой с андеркатом:adult tomboy with undercut")],
  ];
const groupCounts=new Set(quickGroups[0][1].map(x=>x[1]));
const groupActions=new Set(adultTags.filter(([name])=>name.startsWith("Групповые")).flatMap(([,items])=>items.map(x=>x[1])));
const groupScenes=new Set(quickGroups[1][1].map(x=>x[1]).filter(x=>x!=="distinct faces"));
const coupleTypes=new Map([
  ["futa with female","ff"],["futa on female","ff"],["female on futa","ff"],
  ["futa with male","fm"],["futa on male","fm"],["male on futa","fm"],
  ["futa with futa","ft"],["futa on futa","ft"],["adult lesbian couple","ww"]
]);
for(const [,items] of adultTags.filter(([title])=>title==="Парные · фембои и томбои")){
  for(const [,tag] of items)coupleTypes.set(tag,tag);
}
const partnerTags=new Set(adultTags.filter(([name])=>name.startsWith("Парные")).flatMap(([,items])=>items.map(x=>x[1])));
function compatibleCount(old,added){
  const key=normalTag(old);
  if(key===added)return true;
  for(const subject of ["adult femboy","adult tomboy"]){
    if([subject+" on top",subject+" on bottom"].every(t=>t===key||t===added))return false;
    if(["dominant "+subject,"submissive "+subject].every(t=>t===key||t===added))return false;
  }
  if((partnerTags.has(added)&&key==="solo")||(added==="solo"&&partnerTags.has(key)))return false;
  if(coupleTypes.has(key)&&coupleTypes.has(added)){
    if(coupleTypes.get(key)!==coupleTypes.get(added))return false;
    if(key.includes(" on ")&&added.includes(" on "))return false;
  }
  if((added==="futanari on top"&&key==="futanari on bottom")||(added==="futanari on bottom"&&key==="futanari on top"))return false;
  const count=t=>groupCounts.has(t)||/^[3-9](girls|boys)$/.test(t);
  const pair=t=>coupleTypes.has(t)||["couple","duo","two people","2girls","2boys","1girl","1boy"].includes(t);
  const group=t=>count(t)||groupActions.has(t)||groupScenes.has(t);
  if(added==="solo")return !group(key)&&!["couple","duo","two people","2girls","2boys"].includes(key);
  if(group(added)&&(key==="solo"||pair(key)))return false;
  if(count(added)&&count(key))return false;
  const size=t=>/^(three |two women and one|two men and one|threesome|3)/.test(t)?3:/^(four |two women and two|foursome|4)/.test(t)?4:count(t)?5:0;
  if(size(added)&&size(key)&&size(added)!==size(key))return false;
  return !(pair(added)&&group(key));
}
function PromptTools({data,field,studio,toolbar,pinTags}) {
  function prepare(tag){
    pinTags(prev=>prev.filter(t=>compatibleCount(t,tag)));
    return tags.filter(t=>compatibleCount(t,tag));
  }
  const clean=s=>canonicalTag(tidy(s.replace(/^\(([^()]+):[0-9.]+\)$/,"$1")));
  const split=s=>s.split(",").map(t=>t.trim()).filter(Boolean);
  const tags=split(data.fields.positive);
  const excluded=new Set(split(data.fields.negative).map(clean));
  const overlap=tags.filter(t=>excluded.has(clean(t)));
  const manga=t=>["colored manga","monochrome"].includes(t);
  const selectedKeys=new Set(tags.map(clean));
  const has=t=>(manga(t)&&data.style===t)||selectedKeys.has(clean(t));
  const toggle=t=>{
    if(manga(t))return studio.send("field",["presetStyle",has(t)?"":t]);
    if(has(t))pinTags(prev=>prev.filter(tag=>clean(tag)!==clean(t)));
    field("positive",(has(t)?tags.filter(tag=>clean(tag)!==clean(t)):[...prepare(t),t]).join(", "));
  };
  const pairs=new Set(["yuri","yaoi","kiss","femdom","maledom",...adultTags[5][1].map(item=>item[1]),...adultTags.filter(([name])=>name.startsWith("Парные")).flatMap(([,items])=>items.map(item=>item[1]))]);
  const [query,setQuery]=useState(""),[picked,setPicked]=useState(""),[look,setLook]=useState("");
  const [mature,setMature]=useState(data.adult);
  const adultScene=data.adult&&mature;
  const packs=adultScene?scenePacks:everydayPacks;
  const words=tidy(query).replaceAll("ё","е").split(/[, ]+/).filter(Boolean);
  const matches=packs.filter(row=>words.every(w=>tidy(row.join(" ")).replaceAll("ё","е").includes(w)));
  const scene=matches.find(([name])=>name===picked)||matches[0];
  const translate=t=>{
    for(const [,items] of (adultScene?[...quickGroups,...adultTags]:quickGroups)){
      const item=items.find(([label])=>tidy(label)===tidy(t));
      if(item)return item[1];
    }
    return (adultScene&&matureLexicon.get(tidy(t)))||baseLexicon.get(tidy(t))||t;
  };
  const pack=scene?[...new Set(split(scene[1]).map(canonicalTag))]:[];
  if(scene?.[0].startsWith("Пара")&&!pack.includes("two people"))pack.unshift("two people");
  const lastScene=useRef(null);
  function insertPack(pack,extra,adultScene){
  const special=hardcorePacks.some(([,text])=>text===pack.join(", "));
  const previous=lastScene.current;
  const replace=special&&previous?.mode===data.adult&&previous.positive===data.fields.positive;
  const baseTags=replace?tags.filter(t=>!previous.added.has(t)):tags;
  const count=pack.find(t=>groupCounts.has(t)||["solo","two people"].includes(t));
  const keep=t=>(!count||(!groupCounts.has(normalTag(t))&&!["solo","two people","couple"].includes(normalTag(t))))&&
    !(count==="solo"&&pairs.has(normalTag(t)))&&pack.every(v=>compatibleCount(t,v));

    const next=baseTags.filter(keep);
    const original=new Set(next);
    pinTags(prev=>prev.filter(keep));
    for(const t of [...extra.filter(keep),...pack])if(!next.some(v=>clean(v)===clean(t)))next.push(t);
    if(adultScene&&!next.some(t=>/\badults?\b/i.test(t)))next.unshift("adult");
    const positive=next.join(", ");
    lastScene.current=special?{positive,mode:data.adult,added:new Set(next.filter(t=>!original.has(t)))}:null;
    field("positive",positive);
  }
  const extra=split(look).map(translate);
  function addPack(){insertPack(pack,extra,adultScene)}
  const adultToggle=tag=>{
    const remove=has(tag);
    if(remove)pinTags(prev=>prev.filter(t=>clean(t)!==clean(tag)));
    const next=(remove?tags:prepare(tag)).filter(t=>{
      const key=clean(t);
      if(key===clean(tag))return false;
      if(remove)return true;
      if(pairs.has(tag) && key==="solo" || tag==="solo" && pairs.has(key))return false;
      if(["adult man","adult woman"].includes(tag) && (key==="adult" || has("solo") && ["adult man","adult woman"].includes(key)))return false;
      return true;
    });
    if(!remove) next.push(tag);
    if(!(remove && tag==="adult") && next.length && !next.some(t=>/\badults?\b/i.test(t))) next.unshift("adult");
    field("positive",next.join(", "));
  };

  return <>
    <TagLibrary applyScene={text=>{if(data.adult)insertPack(split(text),[],true)}} key={String(data.adult)} toolbar={toolbar} studio={studio} has={has} toggle={toggle} adultToggle={adultToggle}/>
    <details className="lora-picker themes"><summary>Тематики и сценарии · {packs.length}</summary><div className="flow">
      {data.adult&&<div className="inline">{[false,true].map(m=><button key={String(m)} className={m===adultScene?"primary":""} onClick={()=>{setMature(m);setPicked("");setQuery("");setLook("")}}>{m?"18+":"Обычные"}</button>)}</div>}
      <input type="search" aria-label="Поиск тематики" placeholder={adultScene?"Пеггинг, соло, шибари…":"Пляж, прогулка, фэнтези…"} value={query} onChange={e=>setQuery(e.target.value)}/>
      {scene?<><Select label={"Найдено · "+matches.length} options={matches.map(([name])=>name)} value={scene[0]} onChange={setPicked}/>
        <input aria-label="Теги персонажа" placeholder="Теги персонажа через запятую" value={look} onChange={e=>setLook(e.target.value)}/>
        <small>Названия из каталога переведутся автоматически. Остальные теги лучше вводить на английском.</small>
        <small>{[...extra,...pack].join(", ")}</small>
        <button onClick={addPack}>Добавить в позитивный промпт</button>
        <small>Сохранит остальные детали. Проверьте прежние позы и фон.</small></>:<small>Нет совпадений. Попробуйте часть названия или английский тег.</small>}
    </div></details>
    {data.adult && <>
      {has("adult man") && has("adult woman") && has("solo") && <small>Для соло оставьте одного персонажа.</small>}
    </>}
    <details className="lora-picker"><summary>Проверка промпта и веса</summary><div className="flow">
      {[
        ["standing","sitting","lying","kneeling","squatting"],
        ["monochrome","colored manga","full color"],
        ["solo","two adult women","two adult men"],
        ["full body","extreme close-up"]
      ].map(group=>group.filter(has)).filter(group=>group.length>1).map(group=><small key={group[0]}>Возможный конфликт · {group.join(", ")}</small>)}
      {new Set(tags.map(clean)).size<tags.length&&<button onClick={()=>field("positive",tags.filter((t,i)=>tags.findIndex(x=>clean(x)===clean(t))===i).join(", "))}>Убрать повторяющиеся теги</button>}
      <label>Тег и вес <select id="weighted-tag" defaultValue=""><option value="">Выбери тег</option>{[...new Set(tags.map(clean))].map(t=><option key={t}>{t}</option>)}</select></label>
      <div className="inline">{[0.8,1,1.2,1.5].map(weight=><button key={weight} onClick={()=>{
        const target=document.getElementById("weighted-tag").value;
        if(target)field("positive",tags.map(t=>clean(t)===target?(weight===1?target:"("+target+":"+weight+")"):t).join(", "));
      }}>{weight}</button>)}</div>
    </div></details>
    {overlap.length>0 && <small role="status">В обоих промптах есть одинаковые теги — {overlap.join(", ")}. Проверьте, что оставить.</small>}
    {tags.length>35 && <small>Длинный промпт. Перенесите главные детали в начало.</small>}
  </>;
}

function tagCompletions(index,text,pos){
  const start=Math.max(text.lastIndexOf(",",pos-1),text.lastIndexOf("\n",pos-1))+1;
  const query=tidy(text.slice(start,pos));
  if(query.length<2||query.length>64||/[():<>]/.test(query))return [];
  const rest=text.slice(pos).split(/[,\n]/,1)[0];
  if(rest.trim())return [];
  const used=new Set((text.slice(0,start)+","+text.slice(pos)).split(/[,\n]/).map(tidy));
  const matches=[[],[],[],[]];
  const words=query.split(/\s+/);
  for(const entry of index){
    const {ru,en}=entry;
    if(used.has(en))continue;
    if(ru===query||en===query)matches[0].push(entry);
    else if(ru.startsWith(query)||en.startsWith(query))matches[1].push(entry);
    else if(ru.includes(query)||en.includes(query))matches[2].push(entry);
    else if(words.length>1&&words.some(w=>ru.includes(w)||en.includes(w))&&words.every(w=>entry.search.includes(w)))matches[3].push(entry);
  }
  return matches.flat().slice(0,5);
}

function PromptInput({warnings=[],clear,label,value="",onChange,placeholder,rows=4,index,onAccept}){
  const ref=useRef(null),menu=useRef(null),id=React.useId();
  const [caret,setCaret]=useState(null),[active,highlight]=useState(0);
  const close=()=>setCaret(null);
  const hits=React.useMemo(()=>caret&&caret.text===value?tagCompletions(index,value,caret.pos):[],[index,caret,value]);
  const current=active<hits.length?active:0;
  function refresh(el){
    highlight(0);
    setCaret(el.selectionStart===el.selectionEnd?{pos:el.selectionStart,text:el.value}:null);
  }
  React.useLayoutEffect(()=>{
    if(!hits.length)return;
    const node=menu.current;
    function place(){
      const r=ref.current.getBoundingClientRect();
      const below=innerHeight-r.bottom;
      const up=below<215&&r.top>below;
      node.style.left=Math.max(6,Math.min(r.left,innerWidth-r.width-6))+"px";
      node.style.width=Math.min(r.width,innerWidth-12)+"px";
      node.style.maxHeight=Math.max(60,(up?r.top:below)-12)+"px";
      node.style.top=(up?r.top-node.offsetHeight-4:r.bottom+4)+"px";
    }
    place();
    window.addEventListener("resize",place);
    function scroll(e){if(!node.contains(e.target))close()}
    document.addEventListener("scroll",scroll,true);
    return ()=>{window.removeEventListener("resize",place);document.removeEventListener("scroll",scroll,true)};
  },[hits]);
  function accept(item){
    const el=ref.current,pos=caret.pos;
    const prefix=value.slice(0,pos);
    const start=Math.max(prefix.lastIndexOf(","),prefix.lastIndexOf("\n"))+1;
    const before=prefix.slice(0,start)+prefix.slice(start).match(/^\s*/)[0];
    const after=value.slice(pos);
    const left=before+item.tag+(after.trim()?"":", ");
    const next=left+(after.trim()?after:"");
    close();onChange(onAccept?next.split(",").filter(t=>compatibleCount(t,item.tag)).join(","):next);onAccept?.(item.tag);
    requestAnimationFrame(()=>{if(el.isConnected&&el.value===next)el.setSelectionRange(left.length,left.length)});
  }
  function key(e){
    if(e.nativeEvent.isComposing||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey||!hits.length)return;
    if(!["ArrowUp","ArrowDown","Enter","Escape","Tab"].includes(e.key))return;
    e.preventDefault();e.stopPropagation();
    if(e.key==="Escape")return close();
    if(e.key==="Enter"||e.key==="Tab")return accept(hits[current]);
    const n=(current+(e.key==="ArrowDown"?1:-1)+hits.length)%hits.length;
    highlight(n);menu.current.children[n].scrollIntoView({block:"nearest"});
  }
  return <div className="text-field">
    <div className="field-caption"><label title="Подсказки от двух букв" htmlFor={id}>{label}</label>{clear}</div>
    <div className="prompt-layer">
    <textarea onScroll={e=>{const overlay=e.target.nextElementSibling;if(overlay)overlay.scrollTop=e.target.scrollTop}} id={id} ref={ref} rows={rows} value={value} placeholder={placeholder}
      aria-autocomplete="list" aria-controls={hits.length?id+"-list":undefined}
      aria-activedescendant={hits.length?id+"-"+current:undefined}
      onBlur={close} onKeyDown={key} onClick={e=>refresh(e.target)}
      onKeyUp={e=>{if(["ArrowLeft","ArrowRight","Home","End"].includes(e.key))refresh(e.target)}}
      onChange={e=>{onChange(e.target.value);if(!e.nativeEvent.isComposing)refresh(e.target);else close()}}
      onCompositionEnd={e=>refresh(e.target)}/>
    {warnings.length>0&&<div aria-hidden="true" className="prompt-overlay" ref={node=>{if(node&&ref.current){node.style.width=ref.current.clientWidth+"px";node.scrollTop=ref.current.scrollTop}}}>
      {value.split(/(,)/).map((chunk,i)=>warnings.includes(normalTag(chunk))?<mark key={i}>{chunk}</mark>:chunk)}
    </div>}</div>
    {hits.length>0&&createPortal(<div ref={menu} className="tag-suggest" id={id+"-list"} role="listbox" aria-label="Подсказки тегов">
      {hits.map((item,i)=><button key={item.tag} id={id+"-"+i} tabIndex={-1} role="option" aria-selected={current===i}
        onMouseDown={e=>e.preventDefault()} onClick={()=>accept(item)}>{item.label}<small>{item.tag}</small></button>)}
    </div>,document.body)}
  </div>
}

const styles = [
  ["Акварель","watercolor, translucent washes, soft edges","#efc199","#7dbfb7"],
  ["Манга","monochrome, manga, screentone, ink lines","#fff","#34343e"],
  ["Аниме","anime illustration, cel shading, clean lineart","#ffc288","#897adf"],
  ["Ночь","cinematic lighting, neon reflections, night","#ec65c3","#182651"],
  ["Пастель","pastel colors, diffuse light, soft shading","#ffe8db","#c2beef"],
  ["Гравюра","engraving, crosshatching, detailed ink","#fee6ae","#614435"]
];
function ZoneCanvas({rows,boxes,setBoxes,ratio}){
  const [picked,select]=useState(0),drag=useRef(null),board=useRef(null);
  const index=Math.min(picked,rows.length-1);
  function edit(i,patch){setBoxes(boxes.map((b,j)=>j===i?{...b,...patch}:b))}
  function move(e){
    const g=drag.current;
    if(!g||g.pointer!==e.pointerId)return;
    const r=board.current.getBoundingClientRect(),dx=(e.clientX-g.x)/r.width,dy=(e.clientY-g.y)/r.height;
    const b=g.box,clip=(v,min,max)=>Math.max(min,Math.min(max,v));
    edit(g.i,g.resize?{w:clip(b.w+dx,.08,1-b.x),h:clip(b.h+dy,.08,1-b.y)}:{x:clip(b.x+dx,0,1-b.w),y:clip(b.y+dy,0,1-b.h)});
  }
  return <div className="flow">
    <div className="inline">{rows.map((r,i)=><button key={i} aria-pressed={index===i} onClick={()=>select(i)}>{i+1} · {r.name||"Зона"}</button>)}</div>
    <div ref={board} className="frame-map" style={{aspectRatio:ratio,width:"min(100%, "+Math.round(320*ratio)+"px)"}}>
      {boxes.map((b,i)=><div key={i} className="frame-box" style={{left:b.x*100+"%",top:b.y*100+"%",width:b.w*100+"%",height:b.h*100+"%",zIndex:index===i?3:1,"--hue":(216+i*64)%360}}
        onPointerDown={e=>{select(i);e.currentTarget.setPointerCapture(e.pointerId);drag.current={i,pointer:e.pointerId,x:e.clientX,y:e.clientY,resize:e.target.tagName==="B",box:b}}}
        onPointerMove={move} onLostPointerCapture={()=>drag.current=null}>
        <span>{i+1} · {rows[i].name||"Зона"}</span><b title="Изменить размер">↘</b></div>)}
    </div>
    <small>Перетащите область или потяните за угол ↘. В местах пересечения действуют обе подсказки.</small>
    <label>Сила зоны {index+1} · {boxes[index].strength.toFixed(2)}<input type="range" min="0.1" max="1.5" step="0.05" value={boxes[index].strength} onChange={e=>edit(index,{strength:Number(e.target.value)})}/></label>
    <button onClick={()=>setBoxes(null)}>Вернуть ровную сетку</button>
  </div>
}

function Lighting({data,field}){
  const source=(data.fields.description+" "+data.fields.positive).toLowerCase();
  const options=[
    [/неон|neon|киберпанк|cyberpunk/,"Неон","neon lighting, colored rim light"],
    [/лун|ночь|ночн|moon|night/,"Лунный свет","moonlight, cool rim light"],
    [/рассвет|закат|пляж|sunset|sunrise|beach/,"Золотой час","golden hour, warm backlighting"],
    [/дожд|туман|rain|fog|mist/,"Рассеянный свет","diffused lighting, soft shadows"],
    [/свеч|камин|candle|fireplace/,"Свечи","candlelight, warm glow"],
    [/лес|деревья|forest|woods/,"Листва","dappled sunlight, light rays"],
    [/комнат|спальн|интерьер|indoor|bedroom|window/,"Свет из окна","soft window light, ambient occlusion"],
    [/портрет|portrait|face focus/,"Портрет","soft key light, catchlight"],
    [/./,"Мягкий свет","soft lighting, subtle shadows"]
  ];
  const [choice,choose]=useState(""),[undo,remember]=useState(null);
  const auto=options.find(([re])=>re.test(source))||options.at(-1);
  const active=options.find(o=>o[1]===choice)||auto;
  const tags=data.fields.positive.split(",").map(x=>x.trim()).filter(Boolean);
  const known=new Set(options.flatMap(o=>o[2].split(", ")));
  const existing=tags.filter(t=>known.has(normalTag(t)));
  return <details className="lora-picker"><summary>Освещение · {active[1]}</summary><div className="flow">
    <Select label="Свет в кадре" value={choice} blank={"По описанию · "+auto[1]} options={options.map(o=>o[1])} onChange={choose}/>
    <small>{active[2]}</small>
    {existing.length>0&&<small>В промпте уже есть свет · {existing.join(", ")}. Проверьте сочетание.</small>}
    <button onClick={()=>{remember(data.fields.positive);field("positive",[...tags,...active[2].split(", ").filter(t=>!tags.some(v=>normalTag(v)===t))].join(", "))}}>Добавить свет</button>
    {undo!==null&&<button onClick={()=>{field("positive",undo);remember(null)}}>Вернуть промпт до добавления</button>}
  </div></details>
}

const sceneLexicon=groups=>new Map(groups.flatMap(([,items])=>items.flatMap(([label,tag])=>[[tidy(label),tag],[tidy(tag),tag]])));
const baseLexicon=sceneLexicon(quickGroups), matureLexicon=sceneLexicon(adultTags);
for(const [alias,tag] of Object.entries(tagAliases)){
  const dict=baseLexicon.has(tag)?baseLexicon:matureLexicon;
  dict.set(tidy(alias),tag);
}
const directionLabels=["Персонажи и внешность","Поза и эмоции","Камера","Окружение","Свет и стиль","Другие детали"];
const directions=new Map();
for(const [group,items] of quickGroups){
  const n=/Позы|Эмоции|Занятия|Характер/.test(group)?1:/Ракурс|композиция/.test(group)?2:/Комната|Места|космос/.test(group)?3:/Свет|Палитра|Рисовка|Манга/.test(group)?4:0;
  for(const [,tag] of items)directions.set(tag,n);
}
function direction(tag){
  return directions.get(tag)??(/lighting|sunset|sunrise|moonlight|illustration/.test(tag)?4:/rain|forest|lake|beach|snow|night/.test(tag)?3:/hair|eyes|dress|shirt/.test(tag)?0:5);
}
function RussianScene({data,field,pinTags,pinned}){

  const f=data.fields;
  const source=React.useMemo(()=>{
    const text=f.description||"", result=readScene(text);
    for(const part of text.split(/[,;.\n]+/)){
      const term=tidy(part), key=term.replace(/^(без|не|no|without)\s+/,"");
      const tag=baseLexicon.get(key)||(data.adult&&matureLexicon.get(key));
      if(!tag||result.texts||tag.includes(","))continue;
      const list=key===term?result.yes:result.no;
      if(!list.some(t=>normalTag(t)===normalTag(tag)))list.push(tag);
    }
    return result;
  },[f.description,data.adult]);
  const [draft,setDraft]=useState(null);
  const editing=draft!=null&&draft.description===f.description;
  const fields=editing?draft:{description:f.description,yes:source.yes.join(", "),no:source.no.join(", "),texts:source.texts};
  const split=v=>[...new Set(v.split(",").map(t=>t.trim()).filter(Boolean))];
  const parsed={yes:split(fields.parts?fields.parts.join(", "):fields.yes),no:split(fields.no),texts:fields.texts};
  const blocked=new Set(parsed.no.map(normalTag));
  const conflict=parsed.yes.some(t=>blocked.has(normalTag(t)));
  const invalid=conflict||parsed.texts?.some(t=>!t.trim());
  const [backup,setBackup]=useState(null);
  if(!source.yes.length&&!source.no.length&&!backup)return null;
  function apply(){
    setBackup({pins:pinned,positive:f.positive,negative:f.negative,region_grid:f.region_grid||"",region_left:f.region_left||"",region_right:f.region_right||""});
    const old=f.positive.split(",").map(t=>t.trim()).filter(t=>t&&!blocked.has(normalTag(t)));
    if(parsed.texts){
      field("region_grid",JSON.stringify({columns:2,strength:.85,texts:parsed.texts}));
      field("region_left","");field("region_right","");
    }
    pinTags(prev=>prev.filter(t=>!blocked.has(normalTag(t))&&(!parsed.texts||normalTag(t)!=="solo")));
    field("positive",[...new Set([...parsed.yes,...old.filter(t=>!parsed.texts||normalTag(t)!=="solo")])].join(", "));
    field("negative",[...new Set([...f.negative.split(",").map(t=>t.trim()).filter(Boolean),...parsed.no])].join(", "));
  }
  return <details className="lora-picker"><summary>Разбор описания · {parsed.texts?"две области":parsed.yes.length+" признаков"}</summary><div className="flow">
    <small>Локальный словарь распознаёт часть выражений. Проверьте найденные признаки перед применением.</small>
    <button aria-pressed={!!fields.parts} onClick={()=>setDraft(fields.parts?
      {...fields,parts:null,yes:parsed.yes.join(", ")}:
      {...fields,parts:directionLabels.map((_,i)=>parsed.yes.filter(t=>direction(t)===i).join(", "))})}>
      {fields.parts?"Собрать в одну строку":"Режиссёр сцены · разделить по смыслу"}</button>
    {fields.parts&&<div className="director-grid">{fields.parts.map((v,i)=><label key={i}>{directionLabels[i]}<textarea rows={2} placeholder="Теги через запятую" value={v} onChange={e=>setDraft({...fields,parts:fields.parts.map((p,j)=>i===j?e.target.value:p)})}/></label>)}</div>}
    {(fields.parts?["no"]:["yes","no"]).map(k=><label key={k}>{k==="yes"?"В кадре":"Исключить"}<textarea rows={2} value={fields[k]} onChange={e=>setDraft({...fields,[k]:e.target.value})}/></label>)}
    {fields.texts?.map((t,i)=><label key={i}>{i?"Справа":"Слева"}<textarea rows={2} value={t} onChange={e=>setDraft({...fields,texts:fields.texts.map((v,j)=>j===i?e.target.value:v)})}/></label>)}
    {fields.texts&&<small>Применение заменит разметку. Заполните обе области.</small>}
    {conflict&&<small role="alert">Один и тот же тег указан в обоих полях.</small>}
    {editing&&<button onClick={()=>setDraft(null)}>Сбросить правки разбора</button>}
    <button disabled={invalid||(!parsed.yes.length&&!parsed.no.length&&!parsed.texts)} onClick={apply}>{parsed.texts?"Добавить теги и заменить зоны":"Применить теги и исключения"}</button>
    {backup&&<button onClick={()=>{const {pins,...values}=backup;pinTags(pins);Object.entries(values).forEach(([k,v])=>field(k,v));setBackup(null)}}>Вернуть промпты и зоны</button>}
  </div></details>
}

function Relations({summary}){
  const pairs=(summary||"").split("\n").map(line=>line.match(/^Связь · (.+?) · (\d+)\/(\d+)\/(\d+) · (.+)$/)).filter(Boolean);
  return <details className="lora-picker"><summary>Отношения · {pairs.length}</summary><div className="flow">
    <small>Оценки модели по событиям чата. Обновляются вместе с автоматическим резюме.</small>
    {pairs.map(([line,name,...rest],i)=><article key={i}><strong>{name}</strong>{["Доверие","Симпатия","Напряжение"].map((k,j)=><label className="bond-line" key={k}>{k}<meter min="0" max="100" value={Number(rest[j])}/>{rest[j]}</label>)}<small>{rest[3]}</small></article>)}
  </div></details>
}

function SceneBuilder({studio,pinTags}){
  const {book,record,field,snapshot:d}=studio;
  const [initial]=useState(()=>studio.transfer?.current?.adult===d.adult?studio.transfer.current:null);
  useEffect(()=>{if(studio.transfer)studio.transfer.current=null},[]);
  const [rows,setRows]=useState(initial?.rows||[{},{}]),[setting,setSetting]=useState(initial?.setting||""),[title,setTitle]=useState(initial?.title||"");
  const [layout,setLayout]=useState(initial?.layout||"auto"),[strength,setStrength]=useState(initial?.strength||0.85);
  const [custom,setBoxes]=useState(initial?.boxes||null);
  const columns=layout==="auto"?(rows.length<=3?rows.length:rows.length===4?2:3):Number(layout);
  const boxes=custom?.length===rows.length?custom:rows.map((_,i)=>{
    const y=Math.floor(i/columns),n=Math.ceil(rows.length/columns),width=Math.min(columns,rows.length-y*columns);
    return {x:(i%columns)/width,y:y/n,w:1/width,h:1/n,strength};
  });
  const texts=rows.map(r=>[r.visual,r.action].filter(Boolean).join(", ").trim());
  const ready=rows.length>1&&texts.every(t=>t&&t.length<=800);
  function regions(){
    field("region_left","");field("region_right","");
    field("region_grid",JSON.stringify({columns,strength,texts,boxes}));
  }
  const actors=book.sceneActors||[], scenes=book.sceneLibrary||[], cards=[...actors,...d.characters];
  const update=(i,patch)=>setRows(rows.map((row,j)=>i===j?{...row,...patch}:row));
  const count=["","solo","two people","three people","four people","five people","six people"][rows.length];
  const text=[setting,...rows.flatMap(r=>Object.values(r)),d.fields.description,d.fields.positive].join(" ").toLowerCase();
  const suggestions=rows.length>2?["wide shot","full body","standing in a row","from above"]:
    /сидит|sitting|kneeling|колен/.test(text)?["from side","three-quarter view","from above"]:
    /портрет|portrait|лицо/.test(text)?["eye level","looking at viewer","close-up"]:
    rows.length===2?["face to face","back-to-back","side by side","medium shot"]:["contrapposto","looking back","from below"];
  const rules=[
    [/фурри|furry|anthro/,/furry|anthro/i,"антропоморфные персонажи"],
    [/аниме|anime|манга|manga/,/noob|janku|animagine|illustrious/i,"аниме и манга"],
    [/реализм|фото|realistic|photo/,/realism|realistic|photoreal/i,"реализм"],
    ...(d.adult?[[/хентай|hentai|nsfw/,/truehentai|unholydesire|pornmaster/i,"18+"]]:[])
  ];
  const recommended=d.checkpoints.map(file=>[file,rules.find(([cue,model])=>cue.test(text)&&model.test(file))]).filter(([,rule])=>rule);
  const positions=rows.map(r=>r.position?.trim().toLowerCase()).filter(Boolean);
  function apply(){
    const description=[setting.trim(),"Взрослых персонажей: "+rows.length,...rows.map((r,i)=> (i+1)+". "+[r.name,r.position,r.visual,r.action].filter(Boolean).join(" · "))].filter(Boolean).join("\n");
    const keep=t=>!groupCounts.has(normalTag(t))&&!["solo","two people","couple"].includes(normalTag(t));
    pinTags(prev=>prev.filter(keep));
    field("description",description);
    field("positive",[count,...d.fields.positive.split(",").map(t=>t.trim()).filter(t=>t&&keep(t))].join(", "));
  }
  return <details open={!!initial||undefined} className="lora-picker scene-builder"><summary>Конструктор сцены · {rows.length} из 6</summary>
    <div className="flow">
      <input placeholder="Обстановка и общий сюжет" value={setting} onChange={e=>setSetting(e.target.value)}/>
      {rows.map((r,i)=><fieldset key={i}><legend>Персонаж {i+1}</legend>
        <select value="" onChange={e=>{const c=cards[Number(e.target.value)];if(c)update(i,{name:c.name,visual:c.visual})}}>
          <option value="" disabled>Из библиотеки или чата</option>
          {cards.map((c,j)=><option key={j} value={j}>{c.name} · {j<actors.length?"мой":"чат"}</option>)}
        </select>
        {Object.entries({name:"Имя",position:"Где в кадре",visual:"Внешность и одежда",action:"Что делает и с кем"}).map(([k,label])=><input key={k} placeholder={label} aria-label={label} value={r[k]||""} onChange={e=>update(i,{[k]:e.target.value})}/>)}
        <button disabled={!r.name?.trim()||!r.visual?.trim()} onClick={()=>record({sceneActors:[{name:r.name.trim(),visual:r.visual},...actors.filter(a=>a.name!==r.name.trim())]})}>Сохранить облик</button>
        <button disabled={rows.length===1} onClick={()=>{setBoxes(null);setRows(rows.filter((_,j)=>j!==i))}}>Убрать из кадра</button>
      </fieldset>)}
      <button disabled={rows.length>=6} onClick={()=>{setBoxes(null);setRows([...rows,{}])}}>+ Персонаж</button>
      {new Set(positions).size<positions.length&&<small>Позиции совпадают. Уточните, кто на переднем плане.</small>}
      {rows.length>1&&/solo|close-up|крупный план|одиночный/.test(text)&&<small>Для группы проверьте одиночные теги и крупный план.</small>}
      <small>Поза и ракурс · добавить в позитивный промпт</small>
      <div className="inline">{suggestions.map(t=><button key={t} disabled={d.fields.positive.split(",").map(normalTag).includes(t)} onClick={()=>field("positive",[d.fields.positive,t].filter(Boolean).join(", "))}>{t}</button>)}</div>
      {recommended.length>0&&<small>По стилю и названию модели · нажмите для выбора</small>}
      {recommended.map(([file,rule])=><button key={file} disabled={file===d.fields.checkpoint} onClick={()=>field("checkpoint",file)}>{rule[2]} · {file}</button>)}
      {rows.length>1&&<details className="zones"><summary>Области кадра · {rows.length}</summary>
        <Select label="Расположение по порядку карточек" value={layout} options={[["Автоматически","auto"],["Сверху вниз","1"],["Два столбца","2"],["Три столбца","3"]]} onChange={v=>{setLayout(v);setBoxes(null)}}/>
        <ZoneCanvas rows={rows} boxes={boxes} setBoxes={setBoxes} ratio={d.fields.width/d.fields.height}/>
        <label>Сила всех зон · {strength.toFixed(2)}<input type="range" min="0.1" max="1.5" step="0.05" value={strength} onChange={e=>{const n=Number(e.target.value);setStrength(n);setBoxes(boxes.map(b=>({...b,strength:n})))}}/></label>
        {d.fields.region_grid&&<button onClick={()=>{const g=JSON.parse(d.fields.region_grid);setRows(g.texts.map(visual=>({visual})));setBoxes(g.boxes||null);setStrength(g.strength);setLayout(String(g.columns))}}>Загрузить активную карту вместо карточек</button>}
        <small>Для каждой зоны заполните внешность или действие английскими тегами до 800 символов. Общий промпт задаёт фон и стиль. Применение заменит предыдущую разметку.</small>
        <button disabled={!ready} onClick={regions}>Применить зоны к кадру</button>
      </details>}
      <button className="primary" onClick={apply}>Заменить описание и число персонажей</button>
      <input placeholder="Название сцены" value={title} onChange={e=>setTitle(e.target.value)}/>
      <button disabled={!title.trim()} onClick={()=>record({sceneLibrary:[{title:title.trim(),rows,setting,layout,strength,boxes},...scenes.filter(x=>x.title!==title.trim())]})}>{scenes.some(x=>x.title===title.trim())?"Обновить сцену":"Сохранить сцену"}</button>
      {scenes.map(x=><div className="inline" key={x.title}><button onClick={()=>{setRows(x.rows);setTitle(x.title);setSetting(x.setting);setLayout(x.layout||"auto");setStrength(x.strength||0.85);setBoxes(x.boxes||null)}}>{x.title}</button><button onClick={()=>record({sceneLibrary:scenes.filter(a=>a!==x)})}>Удалить</button></div>)}
      {!!actors.length&&<details><summary>Мои облики</summary>{actors.map(a=><button key={a.name} onClick={()=>record({sceneActors:actors.filter(x=>x!==a)})}>Удалить · {a.name}</button>)}</details>}
    </div>
  </details>
}

function CreativeTools({studio,pinTags}){
  const {book,record,field,snapshot:d,send}=studio;
  const [name,setName]=useState("");
  const [parts,setParts]=useState(["","",""]);
  const add=tags=>field("positive",[...new Set([...tags,...d.fields.positive.split(",")].map(x=>x.trim()).filter(Boolean))].join(", "));
  const selected=[...d.loras.filter(x=>x.enabled),...d.autoMatches.map(x=>x.lora)];
  const bundles=book.bundles||[];
  return <details className="lora-picker"><summary>Стиль · внешность · наборы LoRA · история</summary>
    <div className="flow">
      <div className="style-library">{styles.map(([label,tags,sky,land],i)=><button key={label} title={tags} onClick={()=>add(tags.split(","))}>
        <svg viewBox="0 0 120 62" aria-hidden="true"><rect width="120" height="62" fill={sky}/><circle cx={83} cy={20} r="12" fill="white"/>
        <path d="M0 52L31 12 55 38 72 24 120 54V62H0Z" fill={land} opacity=".7"/><path d="M0 44Q43 69 120 32V62H0Z" fill={land}/>
        {[1,5].includes(i)&&Array.from({length:24},(_,n)=><path key={n} stroke="white" opacity=".4" d={`M${n*6} 43l-14 20`}/>)}</svg>{label}</button>)}</div>
      <small>Палитры стилей. Нажмите, чтобы добавить теги.</small>
      <div className="inline">{["Волосы","Глаза и лицо","Одежда"].map((label,i)=><input key={label} className="stretch" aria-label={label} placeholder={label} value={parts[i]} onChange={e=>setParts(parts.map((x,j)=>i===j?e.target.value:x))}/>)}</div>
      <button onClick={()=>{const tags=parts.join(",").split(",").map(x=>x.trim()).filter(Boolean);add(tags);pinTags(prev=>[...new Set([...prev,...tags])])}}>Закрепить внешность</button>
      {d.characters.map(c=><button key={c.name} onClick={()=>{add(c.visual.split(","));if(c.lora)send("lora",[c.lora,"enabled",true])}}>Применить карточку · {c.name}</button>)}
      <div className="inline"><input placeholder="Имя набора LoRA" maxLength={70} value={name} onChange={e=>setName(e.target.value)}/>
      <button disabled={!name.trim()||!selected.length} onClick={()=>{record({bundles:[{name:name.trim(),items:selected,scale:d.loraScale},...bundles.filter(b=>b.name!==name.trim())]});setName("")}}>Сохранить набор</button></div>
      {bundles.map(b=><div key={b.name} className="inline"><button onClick={()=>send("lora_bundle",b)}>{b.name} · {b.items.length}</button><button onClick={()=>record({bundles:bundles.filter(x=>x!==b)})}>Убрать</button></div>)}
      <strong>Последние промпты</strong>
      {(book.history||[]).map((item,i)=><button key={i} title={item.positive} onClick={()=>{pinTags([]);for(const [k,v] of Object.entries(item))field(k,v)}}>{item.positive.slice(0,90)}</button>)}
    </div>
  </details>
}
const normalTag=t=>t.trim().toLowerCase().replace(/^\(|:[\d.]+\)$/g,"").replaceAll("_"," ");
function conflictTags(value,negative){
  const norm=normalTag;
  const tags=value.split(",").map(norm);
  const excluded=new Set(negative.split(",").map(norm));
  const result=new Set(tags.filter(x=>x&&excluded.has(x)));
  for(const group of [["day","night"],["solo","2girls","2boys"],["monochrome","full color"],["standing","sitting","lying"],["open eyes","closed eyes"]]){
    const hits=group.filter(t=>tags.includes(t));
    if(hits.length>1)hits.forEach(t=>result.add(t));
  }
  return [...result];
}
function FrameRating({studio,id}){
  const [score,reason]=studio.snapshot.feedback?.scores?.[id]||[studio.book.ratings?.[id]||0,""];
  function rate(n,why=""){
    studio.send("rate_image",[id,n,why]);
    if(studio.book.ratings?.[id]){
      const ratings={...studio.book.ratings};
      delete ratings[id];studio.record({ratings});
    }
  }
  return <div className="inline feedback-row">
    <button title="Удачный кадр · 5 звёзд" aria-pressed={score===5} onClick={()=>rate(score===5?0:5)}>👍</button>
    <button title="Неудачный кадр · 1 звезда" aria-pressed={score===1} onClick={()=>rate(score===1?0:1)}>👎</button>
    {[1,2,3,4,5].map(n=><button key={n} aria-label={n+" из 5"} aria-pressed={n<=score} onClick={()=>rate(n===score?0:n)}>{n<=score?"★":"☆"}</button>)}
    {score>0&&score<4&&<select aria-label="Что улучшить" value={reason} onChange={e=>rate(score,e.target.value)}><option value="">Что улучшить?</option>{["Анатомия","Лицо","Кисти","Стиль","Композиция","Артефакты","Соответствие описанию"].map(x=><option key={x}>{x}</option>)}</select>}
  </div>
}

function SharedScenes({studio,entry}){
  const scenes=studio.book.sceneLibrary||[];
  const cards=entry?.cast?.members?.length?entry.cast.members:studio.snapshot.characters.filter(c=>c.name===entry?.character);
  function fromChat(){
    const rows=cards.slice(0,6).map(({name,visual})=>({name,visual}));
    studio.openScene({title:entry.title||"Диалог "+entry.slot,setting:entry.scene||entry.history.at(-1)?.content||entry.context,rows:rows.length?rows:[{}]});
  }
  return <details className="lora-picker"><summary>Библиотека сцен · {scenes.length}</summary><div className="flow">
    {entry&&<button onClick={fromChat}>Из чата в конструктор · до 6 героев</button>}
    {!scenes.length&&<small>Именованные сцены из конструктора появятся здесь. Библиотеки обычного и взрослого режимов разделены.</small>}
    {scenes.map(scene=><div className="scene-link" key={scene.title}>
      <strong>{scene.title}</strong><small>{scene.rows.map(r=>r.name).filter(Boolean).join(" · ")||scene.setting.slice(0,80)}</small>
      <div className="inline"><button onClick={()=>studio.openScene(scene)}>В конструктор</button>
      {entry&&<button disabled={entry.busy} onClick={()=>studio.chat(entry.slot,"scene",[scene.setting,...scene.rows.map(r=>[r.name,r.position,r.visual,r.action].filter(Boolean).join(" · "))].join("\n").slice(0,4000))}>Заменить состояние сцены</button>}</div>
    </div>)}
  </div></details>
}

function ResultsGuide({studio}){
  const {snapshot:d,field}=studio, f=d.fields;
  const active=new Set([...d.loras.filter(l=>l.enabled),...d.autoMatches.map(m=>m.lora)].map(l=>l.name));
  const pairs=[...(d.feedback?.pairs||[])].sort((a,b)=>Number(active.has(b[0])&&active.has(b[1]))-Number(active.has(a[0])&&active.has(a[1])));
  const sizes=d.feedback?.performance||[];
  const reliable=sizes.filter(([w,h,n,fail,warn])=>n>=3&&!fail&&!warn&&d.resolutions.includes(w+" × "+h)).sort((a,b)=>b[0]*b[1]-a[0]*a[1])[0];
  const advice={"Анатомия":"Упростите позу или подключите карту позы.","Лицо":"Откройте редактор и выберите исправление лица.","Кисти":"Попробуйте локальную правку кистей в редакторе.","Стиль":"Сравните со снимком без стилевых LoRA.","Композиция":"Уточните ракурс и области персонажей.","Артефакты":"Проверьте VAE и попробуйте один кадр без LoRA.","Соответствие описанию":"Проверьте исключения и сократите второстепенные теги."};
  if(!f.checkpoint)return null;
  return <details className="lora-picker"><summary>Результаты модели · скорость и пары LoRA</summary><div className="flow">
    <small>До 200 последних записей галереи. Одиночные кадры без второго прохода. В старых записях может учитываться редактор. Время зависит от числа шагов.</small>
    {sizes.slice(0,8).map(([w,h,n,fail,warn,sec])=><small key={w+"x"+h}>{w} × {h} · {n} готово · {sec==null?"без замера":"медиана "+sec+" с"} · ошибок {fail} · предупреждений {warn}</small>)}
    {!sizes.length&&<small>Нет замеров для выбранной модели.</small>}
    {reliable&&<button disabled={d.generationBusy} title="Максимальная площадь среди доступных размеров с тремя и более успехами без ошибок и предупреждений" onClick={()=>field("resolution",reliable[0]+" × "+reliable[1])}>Проверенный размер · {reliable[0]} × {reliable[1]}</button>}
    <strong>Карта сочетаний LoRA</strong>
    <small>По оценкам этой модели. Совместное использование не доказывает конфликт.</small>
    {!pairs.length&&<small>Оцените кадр с двумя LoRA, чтобы увидеть статистику.</small>}
    {pairs.slice(0,10).map(([a,b,n,w,why])=><div key={a+"|"+b} className="pair-result"><b>{active.has(a)&&active.has(b)?"Сейчас · ":""}{a} + {b}</b><small>4–5 ★ у {w} из {n} · {n<3?"мало данных":w/n>=.75?"часто удачно":w/n<=.25?"проверьте по отдельности":"смешанные оценки"} {why[0]?.[0]||""}</small></div>)}
    {d.feedback?.reasons?.map(([reason,n])=>advice[reason]&&<small key={reason}>{reason} ({n}) · {advice[reason]}</small>)}
  </div></details>
}
function ResourcePanel({studio}){
  const {snapshot:d,send}=studio,h=d.hardware||{};
  const free=h.ramTotal-h.ram;
  const pixels=d.fields.width*d.fields.height*d.fields.batch_size*d.fields.hires**2;
  return <details className="lora-picker"><summary>Ресурсы · {(pixels/1e6).toFixed(2)} Мп на пакет</summary><div className="flow">
    <Resources stats={h}/>
    {h.commitFree!=null&&<small>Резерв памяти Windows · {h.commitFree} ГиБ. Лимит контекста при таком резерве · {h.chatCap} токенов.</small>}
    {d.recentErrors?.length>0&&<><strong>Последние ошибки сеанса</strong>{d.recentErrors.map((e,i)=><small key={i}>{e.at} · {e.text}</small>)}<button onClick={()=>send("clear_errors")}>Очистить список</button></>}
    {Object.entries(d.recoveries||{}).map(([name,n])=><small key={name}>{name} · попыток восстановления {n}</small>)}
    {h.vramTotal>0&&h.vramTotal-h.vram<1024&&<small>Осталось меньше 1 ГиБ VRAM. При смене модели можно выгрузить свободный ComfyUI.</small>}
    {Number.isFinite(free)&&<small>Свободно RAM по последнему замеру · {free.toFixed(1)} ГиБ{free<2?" · закройте лишние программы перед запуском модели":""}</small>}
    {(pixels>1400000||d.fields.batch_count>1)&&<button onClick={()=>{for(const key of ["batch_count","batch_size","hires"])studio.field(key,1)}}>Один кадр без второго прохода</button>}
    <div className="inline"><button onClick={()=>send("measure")}>Обновить замер</button><button disabled={d.generationBusy} onClick={()=>send("release_vram")}>Выгрузить модели ComfyUI</button></div>
  </div></details>
}

function StoryControls({entry,slot,chat}){
  const story=entry.cast?.story;
  if(!story)return null;
  const save=(k,v)=>chat(slot,"story",[k,v]);
  return <details className="lora-picker"><summary>Мир и поведение персонажей</summary>
    <fieldset className="story-settings" disabled={entry.busy}>
      {Object.entries({world:"Мир · правила, время и локации",goal:"Цели и мотивация",voice:"Манера речи и привычки"}).map(([k,label])=><label key={k}>{label}<textarea key={slot+k+story[k]} rows={k==="world"?4:2} maxLength={{world:1800,goal:500,voice:400}[k]} defaultValue={story[k]} onBlur={e=>{if(e.target.value!==story[k])save(k,e.target.value)}}/></label>)}
      <Select label="Повествование" value={story.perspective} options={[["Как в диалоге","auto"],["От первого лица","first"],["От третьего лица","third"],["Рассказчик","narrator"]]} onChange={v=>save("perspective",v)}/>
      {Object.entries({initiative:["Инициативность","Реагирует","Предлагает действия","Ведёт сюжет"],emotion:["Эмоции","Сдержанные","Естественные","Выразительные"],pace:["Темп","Медленный","Умеренный","Быстрый"]}).map(([k,[label,...names]])=><Select key={k} label={label} value={story[k]} options={names.map((n,i)=>[n,i*50])} onChange={v=>save(k,Number(v))}/>)}
      <Toggle label="Завершать оборванные ответы" checked={story.continuation} onChange={v=>save("continuation",v)}/>
      <small>До одного дополнительного запроса при достижении лимита. Собственный лимит токенов имеет приоритет.</small>
    </fieldset></details>
}

function FrameCheck({data,field,pinned,studio,pinTags}){
  const model=data.fields.checkpoint;
  const dictionaries=studio.book.dictionaries||{};
  const [rules,setRules]=useState(dictionaries[model]||"");
  const pairs=rules.split(/\r?\n/).filter(s=>s.trim()).map(s=>s.split("=").map(t=>t.trim()));
  const valid=pairs.every(p=>p.length===2&&p.every(t=>t&&!/[,()[\]<>:;]/.test(t)));
  const glossary=new Map(valid?pairs.map(([a,b])=>[a.toLowerCase(),b]):[]);
  const [backup,setBackup]=useState(null);
  const {positive,negative}=data.fields;
  const tags=positive.split(",").map(t=>t.trim()).filter(Boolean);
  const keys=tags.map(normalTag), warnings=[];
  const excluded=new Set(negative.split(",").map(normalTag));
  const overlap=keys.filter(k=>excluded.has(k));
  if(overlap.length)warnings.push("Также исключено: "+overlap.join(", "));
  const group=(keys.includes("1girl")&&keys.includes("1boy"))||keys.some(k=>groupCounts.has(k)||/^(two adult women|two adult men|two people|couple|group|multiple girls|multiple boys|[2-9](girls|boys))$/.test(k));
  const poses=["standing","sitting","kneeling","squatting","lying","on all fours"];
  const selected=poses.filter(k=>keys.includes(k));
  if(group&&keys.some(k=>["holding hands","hug","hugging","embrace","dancing together"].includes(k)))warnings.push("Контакт в группе. Уточните, кто с кем взаимодействует, и разделите персонажей по областям.");
  if(keys.includes("hands behind back")&&keys.some(k=>["arms up","hands up","hands on hips","hands behind head"].includes(k))&&!group)warnings.push("Указаны разные положения рук. Оставьте одно.");
  if(selected.length>1&&!group)warnings.push("Разные позы одного персонажа: "+selected.join(", "));
  if(group&&keys.includes("solo"))warnings.push("Одновременно выбраны группа и solo.");
  if(keys.includes("full body")&&keys.some(k=>["close-up","extreme close-up","face focus"].includes(k)))warnings.push("Крупный план конфликтует с полным ростом.");
  if(data.tagTarget&&tags.length>data.tagTarget&&!/anima/i.test(data.checkpointProfile))warnings.push("Для "+data.checkpointProfile+" ориентир составителя — "+data.tagTarget+" тегов. Сейчас "+tags.length+". Это рекомендация, запрос не обрезается.");
  const enabled=[...data.loras.filter(l=>l.enabled),...data.autoMatches.map(m=>m.lora)];
  const themes=new Map();
  for(const lora of enabled){
    const rule=data.loraCatalog.find(r=>r.name===lora.name);
    if(!rule?.compatible)warnings.push((rule?"Проверьте совместимость LoRA: ":"LoRA не найдена: ")+lora.name);
    if(rule?.topic&&rule.topic!=="other"){
      const list=themes.get(rule.topic)||[];
      list.push(lora.name);themes.set(rule.topic,list);
    }
  }
  for(const [type,names] of themes)if(names.length>1&&!(group&&type==="character"))warnings.push("LoRA одной категории: "+names.join(" · "));
  if(enabled.reduce((n,x)=>n+Math.abs(x.strength_model||0),0)>2.2)warnings.push("Высокая суммарная сила LoRA. При искажениях попробуйте снизить её.");
  for(const [name,mode] of Object.entries(data.embeddingSelection||{})){
    if(mode==="off")continue;
    const info=data.embeddingInfo?.[name]||"нет файла";
    if(/несовместим|нет файла|только один/.test(info))warnings.push(name+" · "+info);
    if(mode==="positive"&&/(^|[_-])neg(ative)?([_-]|$)/i.test(name)||mode==="negative"&&/(^|[_-])pos(itive)?([_-]|$)/i.test(name))warnings.push("Проверьте знак Embedding: "+name);
  }
  const rank=t=>{
    const k=normalTag(t);
    if(/^(score |rating |source |masterpiece|best quality|high quality|amazing quality|very aesthetic|absurdres)/.test(k))return 0;
    if(pinned.includes(t)||/^(solo|adult|[1-9](girls?|boys?)|two people)/.test(k)||groupCounts.has(k))return 1;
    if(/ (hair|eyes|dress|shirt|suit)$/.test(k))return 2;
    if(poses.includes(k))return 3;
    if(/^(from |close-up|full body|wide shot|portrait)/.test(k))return 5;
    if(/lighting$|^(sunset|night|bedroom|outdoors|indoors|sky|forest)$/.test(k))return 6;
    return 4;
  };
  const structured=/[;\n]|\b(BREAK|AND)\b|[<>\[\]]|\([^)]*,/u.test(positive)||/\.(?:\s|$)/.test(positive)||group||/anima\b/i.test(data.checkpointProfile||"");
  const translated=tags.map(t=>glossary.get(t.toLowerCase())||t);
  const accented=tags.map(t=>pinned.includes(t)&&rank(t)>0&&/^[a-z][a-z _-]*$/i.test(t)&&!excluded.has(normalTag(t))?"("+t+":1.10)":t);
  const unique=tags.filter((t,i)=>tags.indexOf(t)===i);
  const next=structured?positive:unique.sort((a,b)=>rank(a)-rank(b)).join(", ");
  const apply=(value,replacements)=>{
    setBackup(prev=>prev??{positive,pinned});
    if(replacements)pinTags([...new Set(pinned.map(t=>replacements[tags.indexOf(t)]??t))]);
    field("positive",value);
  };
  if(!tags.length&&!warnings.length&&!backup&&!model)return null;
  return <details className="lora-picker"><summary>Проверка кадра · {warnings.length?"Замечания · "+warnings.length:tags.length+" тегов"}</summary>
    <div className="flow">
      {warnings.map((w,i)=><small key={i}>{w}</small>)}
      {model&&<details><summary>Словарь модели · {glossary.size}</summary>
        <label>{model}<textarea value={rules} maxLength={3000} rows={4} placeholder={"Одна замена на строку\nзакат = sunset\nblue hair = navy blue hair"} onChange={e=>setRules(e.target.value)}/></label>
        <small>Заменяются целые теги без учёта регистра. Изменения применяются по кнопке.</small>
        {!valid&&<small>Проверьте строки. Слева и справа от = нужен один простой тег.</small>}
        <button disabled={!valid||rules===(dictionaries[model]||"")} onClick={()=>studio.record({dictionaries:{...dictionaries,[model]:rules}})}>Сохранить словарь</button>
        {!structured&&valid&&translated.some((v,i)=>v!==tags[i])&&<><small>{translated.join(", ")}</small><button onClick={()=>apply(translated.join(", "),translated)}>Заменить в промпте</button></>}
      </details>}
      {!structured&&accented.some((v,i)=>v!==tags[i])&&<button onClick={()=>apply(accented.join(", "),accented)}>Усилить закреплённые · ×1,10</button>}
      {!group&&selected.length>1&&<button disabled={pinned.some(t=>selected.includes(normalTag(t)))} onClick={()=>apply(tags.filter((t,i)=>!poses.includes(keys[i])||i===keys.findLastIndex(k=>poses.includes(k))).join(", "))}>Оставить последнюю позу</button>}
      {structured?<small>Порядок сохранён для связного текста, групп и сложного синтаксиса.</small>:next!==positive?<><small>Предпросмотр · точных повторов {tags.length-unique.length}</small><small>{next}</small><button onClick={()=>apply(next)}>Применить порядок и убрать повторы</button></>:<small>Точных повторов нет.</small>}
      {backup&&<button onClick={()=>{pinTags(backup.pinned);field("positive",backup.positive);setBackup(null)}}>Вернуть исходный промпт</button>}
    </div>
  </details>
}

function PreferenceHints({data,field}){
  const tags=new Set(data.fields.positive.split(",").map(t=>t.toLowerCase().trim().replaceAll("_"," ")));
  const active=new Set([...data.loras.filter(l=>l.enabled),...data.autoMatches.map(m=>m.lora)].map(l=>l.name));
  const signals=data.feedback?.signals||[];
  const current=signals.filter(([kind,name])=>(kind==="tag"?tags:active).has(name));
  const ignore=/^(masterpiece|best quality|high quality|score |rating |source |absurdres|high score|very aesthetic|embedding:)/;
  const suggestions=signals.filter(([kind,name,w,n])=>kind==="tag"&&w/n>=.75&&!tags.has(name)&&!ignore.test(name)&&/^[a-z][a-z -]*$/.test(name)&&!data.fields.negative.toLowerCase().replaceAll("_"," ").includes(name)).slice(0,5);
  if(!current.length&&!suggestions.length)return null;
  return <details className="lora-picker"><summary>По вашим оценкам · {data.fields.checkpoint}</summary>
    <div className="flow"><small>Доля оценок 4–5 ★ для этой модели. Учитываются теги и LoRA с четырьмя и более оценками. Совпадение не доказывает причину.</small>
      {current.slice(0,8).map(([kind,name,w,n])=><small key={kind+name}>{kind==="tag"?"Тег":"LoRA"} · {name} · {w} из {n} {w/n<=.25?"· стоит проверить":""}</small>)}
      {!!suggestions.length&&<><small>Добавить тег из удачных кадров</small><div className="inline">{suggestions.map(([,name,w,n])=><button key={name} onClick={()=>field("positive",[data.fields.positive.trim(),name].filter(Boolean).join(", "))}>+ {name} · {w}/{n}</button>)}</div></>}
    </div>
  </details>
}

function ModelHint({data,field,text}){
  if(data.checkpoints.length<2||!text.trim())return null;
  const styles=[
    [/фотореал|реалистич|photoreal|realistic|фотографи/i,/realistic|photo|realvis|juggernaut|реализм|фото/i,"Фотореализм"],
    [/фурри|антропоморф|furry|anthro/i,/furry|anthro|фурри/i,"Фурри"],
    [/аниме|манга|anime|manga|cel shading/i,/illustri|noob|janku|animagine|anime|аниме|^ill[_ -]/i,"Аниме"],
    [/пейзаж|landscape|архитектур|scenery/i,/landscape|architect|scenery|пейзаж/i,"Пейзаж"],
    [/3d render|рендер|трёхмерн/i,/3d|render/i,"3D"],
  ];
  const exact=data.checkpoints.filter(n=>{const base=n.split(/[\\/]/).pop().replace(/\.[^.]+$/,"").toLowerCase();return base.length>3&&text.toLowerCase().includes(base)});
  const choice=styles.find(([trigger,model])=>trigger.test(text)&&data.checkpoints.some(n=>model.test(n)));
  const candidates=exact.length?exact:choice?data.checkpoints.filter(n=>choice[1].test(n)):[];
  if(!candidates.length||candidates.includes(data.fields.checkpoint))return null;
  return <details className="lora-picker"><summary>Подбор модели · {exact.length?"Название в запросе":choice[2]} · {candidates.length}</summary>
    <div className="flow"><small>Подсказка по имени файла. При выборе загрузятся настройки модели.</small>
    {candidates.map(name=><button key={name} disabled={data.generationBusy||data.promptBusy} onClick={()=>field("checkpoint",name)}>{name}</button>)}</div></details>
}

const basicTypes=[["Человек","human"],["Фурри","furry"],["Кэмономими","kemonomimi"],["Кэмоно","kemono"],["Антропоморф","anthro"],["Зверолюд","beastfolk"],["Эльф","elf"],["Драконид","dragon humanoid"],["Вампир","vampire"],["Ангел","angel"]];
const speciesGroups=quickGroups.filter(([name])=>/^Фурри · (псовые|кошачьи|другие виды|крылья и чешуя)$/.test(name))
  .map(([name,items])=>[name.split(" · ")[1],items.filter(([,tag])=>tag.startsWith("anthro "))]);
const speciesKeys=new Set(speciesGroups.flatMap(([,items])=>items.map(([,tag])=>tag)));
const typeKeys=new Set(basicTypes.map(([,key])=>key));
const beastTypes=new Set(["furry","anthro","kemono","beastfolk"]);
function BasicCharacter({data,field,pinTags}){
  const tags=data.fields.positive.split(",").map(t=>t.trim()).filter(Boolean);
  const keys=new Set(tags.map(normalTag));
  const types=[...keys].filter(k=>typeKeys.has(k));
  const species=[...keys].filter(k=>speciesKeys.has(k));
  const furry=types.some(k=>beastTypes.has(k))||keys.has("furry female")||keys.has("anthro male")||keys.has("anthro female");
  function replace(remove,add){
    const keep=t=>!remove.has(normalTag(t));
    const next=tags.filter(keep);
    if(add)next.push(add);
    pinTags(prev=>[...prev.filter(keep),...(add?[add]:[])]);
    field("positive",next.join(", "));
  }
  return <div className="basic-character">
    <label title="Выбранный тег закрепляется при составлении промпта. Сбросьте выбор, чтобы убрать его.">Тип персонажа
      <select aria-label="Тип персонажа" value={types.length>1?"multi":types[0]||""} onChange={e=>{
        const next=e.target.value;
        replace(new Set([...types,...(furry&&!beastTypes.has(next)&&species.length===1?species:[])]),next);
      }}>
        <option value="">Не задан</option>
        {types.length>1&&<option value="multi" disabled>Несколько типов</option>}
        {basicTypes.map(([label,tag])=><option key={tag} value={tag}>{label}</option>)}
      </select>
    </label>
    {(furry||species.length>0)&&<label>Вид
      <select aria-label="Вид фурри" value={species.length>1?"multi":species[0]||""} onChange={e=>replace(speciesKeys,e.target.value)}>
        <option value="">Любой</option>
        {species.length>1&&<option value="multi" disabled>Несколько видов</option>}
        {speciesGroups.map(([group,items])=><optgroup key={group} label={group}>{items.map(([label,tag])=><option key={tag} value={tag}>{label}</option>)}</optgroup>)}
      </select>
    </label>}
    <div className="inline">{[["Ушки","animal ears"],["Хвост","tail"]].map(([label,tag])=><button key={tag} aria-pressed={keys.has(tag)} onClick={()=>replace(new Set([tag]),keys.has(tag)?"":tag)}>{label}</button>)}</div>
  </div>
}

function Generation({ studio, goTo }) {
  const data = studio.snapshot;
  const suggestionIndex=React.useMemo(()=>{
    const groups=data.adult?[...quickGroups,...adultTags]:quickGroups;
    const tags=new Map();
    for(const [group,items] of groups)for(const [label,tag] of items){
      if(!tags.has(tag))tags.set(tag,{label,tag,ru:tidy(label),en:tidy(tag),search:searchableTag(group+(group==="Цвет волос"?" волосы":""),label,tag,data.adult&&adultTags.some(([title])=>title===group))});
    }
    return [...tags.values()];
  },[data.adult,data.explicit]);
  const { send, field } = studio;
  const history=useRef([]),future=useRef([]);
  const lastPrompt=useRef(data.fields.positive);
  useEffect(()=>{
    history.current=[];future.current=[];
    lastPrompt.current=data.fields.positive;
  },[data.adult]);
  useEffect(()=>{
    const timer=setTimeout(()=>{
      if(lastPrompt.current!==data.fields.positive){
        future.current=[];
        history.current=[lastPrompt.current,...history.current].slice(0,20);
        lastPrompt.current=data.fields.positive;
      }
    },600);
    return ()=>clearTimeout(timer);
  },[data.fields.positive]);
  function undoPrompt(){
    const previous=lastPrompt.current!==data.fields.positive?lastPrompt.current:history.current.shift();
    if(previous!==undefined){
      if(lastPrompt.current!==data.fields.positive)future.current=[];
      future.current.unshift(data.fields.positive);
      lastPrompt.current=previous;
      field("positive",previous);
    }
  }
  function redoPrompt(){
    if(!future.current.length||lastPrompt.current!==data.fields.positive)return;
    const value=future.current.shift();
    history.current.unshift(lastPrompt.current);
    lastPrompt.current=value;
    field("positive",value);
  }
  const [pinned,pinTags]=useState([]);
  const conflicts=conflictTags(data.fields.positive,data.fields.negative);
  const [zoom,setZoom]=useState(1);
  function remember(){
    const {positive,negative,description}=data.fields;
    if(positive.trim())studio.record({history:[{positive,negative,description},...(studio.book.history||[]).filter(x=>x.positive!==positive||x.negative!==negative)].slice(0,30)});
    send("generate");
  }
  useEffect(()=>pinTags([]),[data.adult]);
  useEffect(()=>{
    if(!pinned.length)return;
    const present=new Set(data.fields.positive.split(",").map(tidy));
    const missing=pinned.filter(t=>!present.has(tidy(t)));
    if(missing.length)field("positive",[...missing,data.fields.positive].filter(Boolean).join(", "));
  },[pinned,data.fields.positive]);
  const [toolbar,setToolbar]=useState(null);
  const [advanced, setAdvanced] = useState(false);
  const viewer=useRef(null);
  const [preview, setPreview] = useState("");
  useEffect(() => {
    let active = true;
    if (!data.preview && !data.live) setPreview("");
    if (data.preview || data.live) studio.bridge.current?.preview((src) => { if (active) setPreview(src); });
    return () => { active = false; };
  }, [data.preview,data.live, studio.bridge]);
  const preset = data.personalProfile?.steps ? data.personalProfile : data.generationPreset;
  const sceneText = data.fields.description + " " + data.fields.positive;
  const wideScene=/панорам|горизонтальн|широкий план|landscape|wide shot|widescreen/i.test(sceneText);
  const square=/квадратн|square format/i.test(sceneText);
  const tall=/вертикальн|portrait orientation/i.test(sceneText);
  const multiple=/групп|трое|четверо|group shot|group photo|(?:three|four|five|six) (?:people|women|men)/i.test(sceneText);
  const horizontal=/лежи[тм]|лежат|lying down|on back|on stomach|side by side|рядом друг с другом/i.test(sceneText);
  const portrait=/во весь рост|в полный рост|full body|standing|портрет|portrait/i.test(sceneText);
  const baseSize=preset.width+" × "+preset.height;
  const suggested=square?"1024 × 1024":tall?"832 × 1216":wideScene?"1344 × 768":multiple||horizontal?"1216 × 832":portrait?"832 × 1216":baseSize;
  const recommendedSize=data.resolutions.includes(suggested)&&preset.width*preset.height>=900000?suggested:baseSize;
  const size = data.fields.width + " × " + data.fields.height;
  return <>
    <header className="page-title generation-title"><div><h1>Генерация</h1><p>{data.fields.checkpoint ? data.checkpointProfile : "Выбери модель изображения"}</p></div><div className="inline">
      {data.web.enabled && <button className="quiet" onClick={() => goTo("web")}>Источники · {data.web.count}</button>}
      <button aria-pressed={!!studio.layout.zen} onClick={()=>{setAdvanced(false);studio.save({zen:!studio.layout.zen})}}>{studio.layout.zen?"Выйти из Zen":"Zen"}</button>
      {!studio.layout.zen&&<div className="inline vision-tools">
        <select aria-label="Разбор изображения" value={data.visionMode} onChange={e=>send("vision_mode",e.target.value)}>
          <option value="short">Кратко</option><option value="detailed">Подробно</option><option value="recreate">Воссоздание</option>
        </select>
        <button className="quiet" onClick={() => send("image_prompt")}>Изображение → промпт</button>
      </div>}
    </div></header>
    <div className="split generation-split adjustable" {...panelProps(studio,"generate")}>
    <section className="panel composer">
      <div className="composer-toolbar">
        <div className="segment" aria-label="Режим настроек">
          <button aria-pressed={!advanced} onClick={() => {setAdvanced(false)}}>Базовый</button>
          <button aria-pressed={advanced} onClick={() => setAdvanced(true)}>Расширенный</button>
        </div>
        {!advanced&&<div ref={setToolbar} className="tag-slot"/>}
      </div>
      <div className="composer-fields" key={advanced ? "advanced" : "basic"}>
      {advanced ? <RenderOptions studio={studio} data={data} send={send} field={field} /> : <div className="editor flow basic-fields">
        <div className="grid-model">
          <Select label="Графическая модель · ComfyUI" value={data.fields.checkpoint} options={data.checkpoints} blank={data.checkpoints.length ? undefined : "Нет модели"} onChange={(v) => field("checkpoint", v)} />
          <Select label="Размер" value={data.resolutions.includes(size) ? size : "Пользовательский"} options={[...data.resolutions, "Пользовательский"]} onChange={(v) => v === "Пользовательский" ? setAdvanced(true) : field("resolution", v)} />
        </div>
        {preset.width && size!==recommendedSize && data.resolutions.includes(recommendedSize) &&
          <button className="quiet" title="Изменить только размер изображения" onClick={()=>field("resolution",recommendedSize)}>Размер для сцены · {recommendedSize}</button>}
        {data.hardware?.vramTotal>0 && (data.fields.width*data.fields.height*data.fields.batch_size*data.fields.hires**2>1350000&&data.hardware.vramTotal<10000 || data.hardware.vramTotal-data.hardware.vram<800)&&<small>Возможна нехватка VRAM. Выбери «Экономия» или один кадр без второго прохода.</small>}
        {data.architecture&&<small title="Грубая оценка для загрузки всех весов на GPU с запасом на рабочие буферы. Выгрузка в RAM, VAE и дополнительные сети меняют расход.">По заголовку · {data.architecture} · ориентир VRAM ≈ {(data.weightGiB+1+1.5*data.fields.width*data.fields.height*data.fields.batch_size*data.fields.hires**2/1048576).toFixed(1)} ГиБ</small>}
        <BasicCharacter data={data} field={field} pinTags={pinTags}/>
        <ModelHint data={data} field={field} text={sceneText}/>
        <SceneBuilder key={"scene-"+String(data.adult)+data.explicit} studio={studio} pinTags={pinTags}/>
        <Lighting data={data} field={field}/>
        <ResourcePanel studio={studio}/>
        <CreativeTools studio={studio} pinTags={pinTags}/>
        <LoraPicker studio={studio} data={data} send={send} bridge={studio.bridge} />
        {(data.autoMatches.length>0 || data.loras.some(l=>l.enabled)) && data.loraScale>0 &&
          <div className="inline">
            <button disabled={!data.fields.checkpoint||!data.fields.positive.trim()||data.generationBusy} title="Сохранить выбор LoRA и пропустить их на один запуск" onClick={()=>send("generate_clean")}>Один кадр без LoRA</button>
            {data.autoMatches.length+data.loras.filter(l=>l.enabled).length>=3&&<small>При однотонном кадре проверьте сочетание LoRA.</small>}
          </div>}
        {(data.autoMatches.length>0 || data.loras.some(l=>l.enabled)) && <label className="master-lora">Общая сила LoRA · {Math.round(data.loraScale*100)}%
          <input type="range" min="0" max="2" step="0.05" value={data.loraScale} onChange={e=>field("loraScale",Number(e.target.value))}/>
        </label>}
        {data.embeddings.length>0 && <details className="lora-picker"><summary>Эмбеддинги · {data.embeddings.filter(n=>["positive","negative"].includes(data.embeddingSelection[n])).length}</summary>
          <div className="flow"><small>Выбор для текущей модели на время сеанса. Проверьте совместимость. Токены добавятся при запуске генерации.</small>
          {data.embeddings.map(name=><Select key={name} label={name+" · "+data.embeddingInfo[name]} options={[["Выключен","off"],["Позитивный","positive"],["Негативный","negative"]]} value={data.embeddingSelection[name]||"off"} onChange={v=>field("embedding",[name,v])}/>)}</div>
        </details>}
        {/illustrious|noob|janku/i.test(data.fields.checkpoint) && data.embeddingPos && <Toggle label="ZSA IL · позитивный эмбеддинг" checked={data.zsa} onChange={v=>field("zsa",v)}/>}
        <div className="style-options" role="group" aria-label="Основная стилистика">
          {[["","Без стиля"],["photorealistic","Реализм"],["3D render","3D"],["anime illustration","Аниме"],["colored manga","Цветная манга"],["monochrome","Манга ЧБ"]].map(([value,label])=>
            <label key={label} title={value||"Использовать только стиль из описания"}><input type="radio" name="visualStyle" checked={data.style===value} onChange={()=>send("field",["presetStyle",value])}/>{label}</label>)}
        </div>
        <TextBox clear={<button className="quiet" disabled={!data.fields.description} onClick={()=>field("description","")}>Очистить описание</button>} label="Описание сцены" placeholder="Например, портрет в свете неона" rows={3} value={data.fields.description} onChange={(v) => field("description", v)} />
        {data.namedCards?.length>0&&<small>Внешность из карточек при составлении · {data.namedCards.join(", ")} · {data.autoLora?"автоподбор LoRA включён":"автоподбор LoRA выключен"}</small>}
        <RussianScene key={"director-"+data.adult+":"+data.fields.checkpoint} pinned={pinned} data={data} field={field} pinTags={pinTags}/>
        <div className="inline compose-actions">
          <select aria-label="Режим промпта" disabled={data.promptBusy} title="В художественном режиме модель может уточнить свет, палитру и композицию" value={data.creative?"art":"strict"} onChange={e=>field("creative",e.target.value==="art")}>
            <option value="strict">Точно</option><option value="art">Творчески</option>
          </select>
          <button disabled={data.promptBusy} onClick={() => send("compose")}>{data.promptBusy ? "Составляю…" : "Составить промпт"}</button>
          {data.adult && <button className="quiet" onClick={() => send("discuss")}>Обсудить</button>}
        </div>
        <PromptInput warnings={conflicts} clear={<><button className="quiet" onClick={undoPrompt}>↶ Отменить</button><button className="quiet" disabled={!future.current.length||lastPrompt.current!==data.fields.positive} onClick={redoPrompt}>↷ Вернуть</button><button className="quiet" disabled={!data.fields.positive} onClick={()=>{pinTags([]);field("positive","")}}>Очистить позитивный</button></>} onAccept={tag=>{pinTags(prev=>prev.filter(t=>compatibleCount(t,tag)));send("recent_tag",tag)}} index={suggestionIndex} label="Позитивный промпт" placeholder="Теги качества добавляются автоматически для выбранной модели" value={data.fields.positive} onChange={(v) => field("positive", v)} />
        {!!conflicts.length&&<div className="inline">Проверьте сочетание {conflicts.map(tag=><mark key={tag}>{tag}</mark>)}</div>}
        {data.negativeAuto&&<div className="negative-auto"><strong>Негативный промпт · авто</strong><div>{data.negativeAuto}</div></div>}
        <PromptInput clear={<button className="quiet" disabled={!data.fields.negative} onClick={()=>field("negative","")}>Очистить негативный</button>} index={suggestionIndex} label={data.negativeAuto?"Дополнительные исключения":"Негативный промпт"} placeholder="Что ещё исключить из кадра" value={data.fields.negative} onChange={(v) => field("negative", v)} rows={2} />
        <PreferenceHints data={data} field={field}/>
        {data.feedback?.count>0&&<details className="lora-picker"><summary>Ваши оценки модели · {data.feedback.count}</summary><div className="flow">
          {data.feedback.best?<small>Рекомендация · 4–5 ★ у {data.feedback.best[1]} из {data.feedback.attempts} оценённых кадров · {data.feedback.best[0][0]} шагов · CFG {data.feedback.best[0][1]} · {data.feedback.best[0].slice(2).join(" / ")}</small>:<small>Подсказка появится после пяти оценок модели и трёх удачных кадров с одинаковыми настройками.</small>}
          {data.feedback.best&&<button onClick={()=>["steps","cfg","sampler","scheduler"].forEach((key,i)=>{const v=data.feedback.best[0][i];if(v)field(key,v)})}>Применить шаги, CFG и сэмплер</button>}
          {data.feedback.sizes?.map(([size,n])=><button key={size} disabled={!data.resolutions.includes(size)} onClick={()=>field("resolution",size)}>{size} · {n} удачных кадров</button>)}
          {data.feedback.bundles?.map(([combo,n],i)=><small key={i}>LoRA · {n} удачных кадров · {combo.map(([name,v])=>name+" × "+v).join(" + ")}</small>)}
          {data.feedback.reasons.map(([name,count])=><small key={name}>{name} · {count}</small>)}
        </div></details>}
        {data.fields.region_grid&&<div className="inline"><strong>Активна карта областей</strong><button onClick={()=>field("region_grid","")}>Снять разметку</button></div>}
        <ResultsGuide studio={studio}/>
        <FrameCheck studio={studio} pinTags={pinTags} key={"check-"+data.adult+data.fields.checkpoint} data={data} field={field} pinned={pinned}/>
        <details className="lora-picker"><summary>Закрепить и упорядочить теги · {pinned.length}</summary>
          <small>Нажмите для закрепления, перетащите для сортировки. Shift + колесо меняет вес.</small>
          <div className="ordered-tags">{data.fields.positive.split(",").map((part,i)=>{
            const text=part.trim();
            if(!text)return null;
            const on=pinned.includes(text);
            return <button key={i} draggable aria-pressed={on} onWheel={e=>{
                if(!e.shiftKey)return;
                const match=text.match(/^\((.+):([\d.]+)\)$/);
                const weight=Math.max(.1,Math.min(2,Number(match?.[2]||1)+(e.deltaY<0 ? 0.1:-.1))).toFixed(1);
                const bare=match?.[1]||text;
                const changed=weight==="1.0"?bare:"("+bare+":"+weight+")";
                if(on)pinTags(pinned.map(t=>t===text?changed:t));
                field("positive",data.fields.positive.split(",").map((x,j)=>i===j?changed:x.trim()).join(", "));
              }}
              onDragStart={e=>e.dataTransfer.setData("application/x-studio-index",String(i))}
              onDragOver={e=>e.preventDefault()} onDrop={e=>{
                e.preventDefault();
                const raw=e.dataTransfer.getData("application/x-studio-index");
                if(!raw)return;
                const list=data.fields.positive.split(",").map(t=>t.trim());
                list.splice(i,0,...list.splice(Number(raw),1));
                field("positive",list.join(", "));
              }}
              onClick={()=>pinTags(on?pinned.filter(t=>t!==text):[...pinned,text])}>{on?"✓ ":""}{text}</button>
          })}</div>
        </details>
        <UserPacks key={String(data.adult)} data={data} send={send} field={field}/>
        <PromptTools pinTags={pinTags} toolbar={toolbar} key={String(data.adult)+data.explicit} studio={studio} data={data} field={field}/>
      </div>}
      <PromptInspection inspection={data.inspection} send={send} />
      </div>
      <footer className="compose-footer">
        <button className="primary" disabled={!data.fields.checkpoint} data-submit="true" onClick={remember}>Сгенерировать</button>
        <button className="quiet" hidden={!data.generationBusy&&!data.queue.length&&!data.promptBusy} title="Остановить текущую задачу и очистить очередь" onClick={() => send("cancel")}>Отмена</button>
        {data.pending > 0 && <span className="muted">В очереди {data.pending}</span>}
        {data.queuePaused && data.pending > 0 && <button onClick={() => send("resume_queue")}>Продолжить</button>}
      </footer>
    </section>
    <Divider studio={studio} kind="generate"/><section className="panel preview">
      <div className="preview-heading">
        <div className="inline"><SwitchPanels studio={studio} kind="generate"/><h2>Предпросмотр</h2></div>
        {data.details && <span>{data.details}</span>}
        <button className="expand-preview" disabled={!preview} onClick={()=>{
          const dialog=viewer.current;
          if (!dialog || dialog.open) return;
          dialog.querySelector("img").src=preview;
          dialog.showModal();
        }}>Развернуть</button>
      </div>
      <div className="canvas">
        {preview ? <><img src={preview} alt="Результат генерации" />
          <dialog className="image-viewer" ref={viewer} onClose={()=>setZoom(1)} onWheel={e=>{
            const img=viewer.current.querySelector("img");
            img.style.transformOrigin=(e.clientX/innerWidth*100)+"% "+(e.clientY/innerHeight*100)+"%";
            setZoom(z=>Math.max(1,Math.min(6,z+(e.deltaY<0 ? 0.25:-.25))));
          }} onClick={()=>viewer.current.close()}>
            <img ref={node=>{if(node)node.style.transform="scale("+zoom+")"}} alt="Увеличенный результат" /><button>Закрыть · Esc</button>
          </dialog></> : <div className="blank mist-empty"><Cloud/><p>{data.generationBusy ? "Генерация кадра…" : "Здесь появится изображение"}</p>{!data.checkpoints.length && !data.generationBusy && <><p className="muted">Подключите ComfyUI и основную модель</p><button className="primary" onClick={()=>send("setup_page")}>Настроить генерацию</button></>}</div>}
      </div>
      {data.qualityWarning&&!data.live&&<small className="frame-alert" role="status">{data.qualityWarning}</small>}
      {data.generationBusy && <progress max={data.progress[1] || 1} {...(data.progress[1] ? {value: Math.max(0, data.progress[0])} : {})} />}
      {data.timing && <p className="muted">{data.timing}</p>}
      <div className="inline preview-actions">


        {data.preview&&!data.live&&/^[a-f0-9]{32}\.png$/i.test(data.preview)&&<FrameRating studio={studio} id={data.preview.slice(0,-4)}/>}
        {data.preview&&<>
        <button disabled={!data.preview} onClick={() => send("regenerate")}>Повторить</button>
        {data.canReuseSeed && <button title="Один кадр с текущим промптом, настройками и seed результата" onClick={() => send("same_seed_variant")}>Тот же seed</button>}
        <button disabled={!data.canRefine} title="Повторная обработка img2img" onClick={() => send("refine")}>Улучшить детали</button>
        <button disabled={data.generationBusy || !!data.live}
          title={data.editor.upscale ? "Увеличить разрешение через " + data.editor.upscale : "Выберите модель увеличения в редакторе"}
          onClick={()=>data.editor.upscale?send("upscale_result"):goTo("editor")}>{data.editor.upscale?"Увеличить разрешение":"Настроить увеличение"}</button>
        <button title="Для публикации выберите PNG без промпта и метаданных" disabled={!data.preview} onClick={() => send("copy_image")}>Сохранить</button>
        <button disabled={!data.preview} onClick={() => send("open_image")}>Открыть</button>
        {data.canCheckFrame && <button disabled={data.inspection?.auditBusy || data.generationBusy} onClick={() => send("check_frame")}>{data.inspection?.auditBusy ? "Сверяю…" : "Проверить кадр"}</button>}
        </>}
        <button hidden={!data.fields.positive.trim()} title="Четыре последовательных пакета с разными seed. Сравнить можно в галерее" disabled={!data.fields.positive.trim() || data.promptBusy} onClick={() => send("variants")}>4 варианта</button>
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
  useEffect(()=>setEditing(null),[slot,studio.snapshot.adult]);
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
          {entry.cast.speaker&&<><Toggle label="Раздельная память группы" checked={!!entry.cast.individual} onChange={v=>chat(slot,"individual",v)}/>
          {entry.cast.individual&&<small>Только обмены с выбранным персонажем из последних 256 сообщений и его заметки. Мир, контекст и сцена общие. Сводка и поиск по общей истории отключены для этого ответа.</small>}</>}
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
        <details className="lora-picker"><summary>Состояние сцены и хронология</summary>
          <textarea key={slot} rows={5} defaultValue={entry.scene} maxLength={4000} placeholder="Где и когда · одежда · отношения · цель" onBlur={e=>chat(slot,"scene",e.target.value)}/>
          {entry.recap&&<p>{entry.recap}</p>}
          {entry.history.slice(-20).map((turn,i)=>turn.role==="assistant"&&<p key={i}>№ {entry.count-Math.min(entry.history.length,20)+i+1} · {turn.content.slice(0,110)}</p>)}
        </details>
        <SharedScenes studio={studio} entry={entry}/>
        <Select label="Текст диалога" value={studio.book.readingSize||16} options={[14,16,18,20,22].map(n=>[n+" px",n])} onChange={v=>studio.record({readingSize:Number(v)})}/>
        <Relations summary={entry.recap}/>
        {entry.recap?.split("\n").filter(s=>/^(Предметы|Обещания) — /.test(s)).map(s=><p className="muted" key={s}>{s}</p>)}
        <StoryControls key={slot} entry={entry} slot={slot} chat={chat}/>
        <Select label="Длина ответа" value={Number(entry.replyLength)?"custom":entry.replyLength} options={[["Короткий · 1–2 абзаца","short"],["Обычный · 3–5","normal"],["Подробный · 4–7","detailed"],["Литературный · 8–12","story"],["Свой лимит токенов","custom"]]} onChange={v=>chat(slot,"length",v==="custom"?"2048":v)}/>
        {Number(entry.replyLength)>0&&<label>До 6144 токенов<input key={slot+":"+entry.replyLength} type="number" min="128" max="6144" defaultValue={entry.replyLength} onBlur={e=>chat(slot,"length",String(Math.max(128,Math.min(6144,Math.round(Number(e.target.value)||2048)))))}/></label>}
        <details className="lora-picker"><summary>Долговременная память · {entry.count} сообщений</summary>
          <div className="flow">
            <Toggle label="Автопамять и поиск по всей истории" checked={entry.autoMemory} onChange={(v) => chat(slot,"autoMemory",v)} />
            <small>При накоплении 12 реплик и контексте от 3072 токенов. Обработка идёт локально, ответ может занять больше времени.</small>
            {entry.contextStats?.window&&<small>Последний запрос · примерно {entry.contextStats.used} из {entry.contextStats.window} токенов · реплик в истории {entry.contextStats.messages} · ответ до {entry.contextStats.limit} токенов</small>}
            <textarea key={slot+":"+entry.recap} disabled={entry.busy} defaultValue={entry.recap} maxLength={5000} rows={6} placeholder="Резюме событий и отношений. Изменения сохраняются при выходе из поля." onBlur={e=>{if(e.target.value!==entry.recap)chat(slot,"edit_recap",e.target.value)}}/>
            <small>Резюме обновляется автоматически. Постоянные факты закрепляйте в лорбуке.</small>
            {entry.autoMemory&&entry.memoryHits?.length>0&&<details><summary>Найдено в истории · {entry.memoryHits.length}</summary>{entry.memoryHits.map((text,i)=><p key={i}>{text}</p>)}</details>}
            <button disabled={entry.busy || !entry.recap} onClick={() => chat(slot,"forget")}>Сбросить для пересчёта</button>
          </div>
        </details>
        <button onClick={() => chat(slot, "save")}>Сохранить контекст</button>
      </section>
      <Divider studio={studio} kind="chat"/><section className="panel chat-room">
        <div className="preview-heading"><h2>{entry.title || "Чат " + slot}</h2><span>{entry.status}</span></div>
        <input type="search" placeholder="Поиск в загруженных репликах" value={search} onChange={(e) => setSearch(e.target.value)} />
        {entry.count > entry.history.length && <button onClick={() => { previousHeight.current = box.current.scrollHeight; chat(slot, "older"); }}>Загрузить предыдущие · {entry.count - entry.history.length}</button>}
        <div ref={box} style={{"--reading-size":(studio.book.readingSize||16)+"px"}} className="history" aria-live="polite">
          {entry.history.map((turn, i) => {
            const index = entry.count - entry.history.length + i;
            if (!turn.content.toLowerCase().includes(search.toLowerCase())) return null;
            return <article key={index} className={"bubble " + turn.role}>
              <span>{turn.role === "user" ? "Вы" : "Персонаж"}</span>
              {editing?.index === index ? <>
                <textarea rows={4} value={editing.text} onChange={(e) => setEditing({index,text:e.target.value})} />
                <button disabled={!editing.text.trim()} onClick={() => {chat(slot,"edit_turn",[index,editing.text]);setEditing(null)}}>Сохранить</button>
                <button onClick={() => setEditing(null)}>Отмена</button>
              </> : <p>{turn.content}</p>}
              {turn.role==="assistant"&&index===entry.count-1&&entry.variants?.length>0&&editing?.index!==index&&
                <details className="lora-picker" key={turn.content}><summary>Предыдущие ответы · {entry.variants.length}</summary>
                  <small>Выбрать можно до следующей реплики или ручной правки. В историю попадёт только выбранный ответ.</small>
                  {entry.variants.map((v,j)=><div className="flow" key={j}><p>{v}</p><button disabled={entry.busy} onClick={()=>chat(slot,"variant",[index,v])}>Выбрать вариант {j+1}</button></div>)}
                </details>}
              <div className="inline">
                <button disabled={entry.busy||entry.memory.length+turn.content.length+1>4000} onClick={()=>chat(slot,"memory",[entry.memory,turn.content].filter(Boolean).join("\n"))}>В память</button>
                {turn.role==="assistant"&&index===entry.count-1&&<button disabled={entry.busy} onClick={()=>chat(slot,"continue")}>Продолжить</button>}
                <button disabled={entry.busy} onClick={() => setEditing({index,text:turn.content})}>Изменить</button>
                <button disabled={entry.busy} onClick={() => chat(slot,"draw_turn",[index,""])}>Иллюстрировать до этой реплики</button>
                {turn.role==="assistant" && index===entry.count-1 && index>0 && <button disabled={entry.busy} onClick={() => chat(slot,"regenerate",[index,""])}>Другой ответ</button>}
              </div>
            </article>;
          })}
          {!entry.history.length && !entry.busy && <div className="blank"><p>Начните диалог</p></div>}
          {entry.partial && <article className="bubble"><span>Персонаж</span><p>{entry.partial}</p></article>}
        </div>
        <details className="lora-picker"><summary>Лорбук · ход сцены</summary>
          <div className="flow"><small>Постоянные факты вводи по одному на строку. События запускаются ключами из последних четырёх реплик и нового сообщения.</small>
          <textarea key={slot+entry.memory} defaultValue={entry.memory} maxLength={4000} rows={4} placeholder="маяк, берег = > Смотритель возвращает потерянный ключ" onBlur={e=>chat(slot,"memory",e.target.value)}/>
          {entry.recap&&<small>{entry.recap}</small>}</div>
        </details>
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
  const [filter,search]=useState(""),[favorites,onlyStars]=useState(false);
  const matches=(name,key)=>tidy(name).includes(tidy(filter))&&(!favorites||studio.stars.includes(key+name));
  const images=data.checkpoints.filter(n=>matches(n,"model:")),texts=data.textModels.filter(n=>matches(n,"text:"));
  return <>
    <header className="page-title"><div><h1>Модели</h1><p>Графические и текстовые веса хранятся локально</p></div><button onClick={() => send("discover")}>Обновить список</button></header>
    <div className="drop-tip">Перетащите файл в окно Studio для импорта весов, карточки персонажа или изображения.</div>
    <div className="inline"><input className="stretch" type="search" value={filter} placeholder="Поиск по названию модели" onChange={e=>search(e.target.value)}/><Toggle label="Избранное" checked={favorites} onChange={onlyStars}/><small>{images.length} графических · {texts.length} текстовых</small></div>
    <div className="model-grid">
      <section className="panel flow model-panel"><h2>Графические</h2><p className="muted">Checkpoints · ComfyUI</p>
        <small>Без своей обложки показывается кадр с оценкой 4–5 ★ из этой галереи.</small>
        <div className="model-cards">{studio.ranked(images,"model:").map(name=>{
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
      <section className="panel flow model-panel"><h2>Текстовые</h2><p className="muted">Промпты и диалоги · GGUF / Ollama</p>
        {texts.length ? studio.ranked(texts,"text:").map((name) => <div key={name} className="row-star"><Star studio={studio} id={"text:"+name}/><button className="model-row" aria-pressed={name === data.effectivePromptModel} onClick={() => field("promptModel", name)}>{name}</button></div>) : <p className="muted">Текстовая модель не найдена</p>}
        {data.visionModel && <p className="muted">Анализ изображений · {data.visionModel}</p>}
      </section>
    </div>
    <section className="panel flow model-catalog">
      <div className="preview-heading"><h2>llama.cpp · GGUF</h2><button onClick={()=>send("gguf_folder")}>Папка GGUF</button></div>
      <small>Положите одиночный GGUF в папку, обновите список и выберите модель для промптов или чата. Регистрация в Ollama не требуется.</small>
      {data.directModels.map(name=><strong key={name}>{name}</strong>)}
    </section>
    {!data.offline && <ModelDownloads studio={studio}/>}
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
  const [cleaning, setCleaning] = useState(false);
  const [marked, setMarked] = useState(() => new Set());

  const toggleMarked = (id) => setMarked(previous => {
    const next = new Set(previous);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    return next;
  });
  const [grid,setGrid] = useState(true);
  const [first,pin]=useState("");
  const [cut,setCut]=useState(50);
  const [modelFilter,filterModel]=useState("");
  const [stars,filterStars]=useState(0);
  const visible=data.gallery.filter(row=>(!modelFilter||row.checkpoint===modelFilter)&&
    (data.feedback?.scores?.[row.id]?.[0]||studio.book.ratings?.[row.id]||0)>=stars);
  const markedRows = visible.filter(row => marked.has(row.id));
  const timed = visible.filter(r => r.hasImage && typeof r.seconds === "number");
  const current = data.gallery.find((row) => row.id === selected);
  const viewer=useRef(null);
  const [large,enlarge]=useState(false),[magnification,magnify]=useState(1);
  const actions = [
    ["open", "Открыть"], ["favorite", current?.favorite ? "Убрать из избранного" : "В избранное"],
    ["json", "Экспорт JSON"], ["repeat", "Восстановить параметры"], ["editor","В редактор"], ["delete", "Удалить"],
  ];
  return <>
    <header className="page-title"><h1>Галерея</h1><div className="inline">
      <button onClick={() => send("gallery_refresh")}>Обновить</button>
      <button aria-pressed={cleaning} onClick={() => {setCleaning(!cleaning);setMarked(new Set());}}>{cleaning ? "Выйти из выбора" : "Очистка"}</button>
    </div></header>
    <section className="panel flow">
      <form className="inline" onSubmit={(event) => { event.preventDefault(); send("gallery_refresh"); }}>
        <input aria-label="Поиск по метаданным" className="stretch" value={data.galleryQuery} placeholder="Поиск по метаданным" onChange={(e) => field("galleryQuery", e.target.value)} />
        <button type="submit">Найти</button>
        <Toggle label="Избранное" checked={data.galleryFavorites} onChange={(v) => field("galleryFavorites", v)} />
      </form>
      <div className="inline">
        <Select label="Модель" value={modelFilter} options={[[ "Все модели",""],...[...new Set([...data.gallery.map(r=>r.checkpoint),modelFilter].filter(Boolean))].sort().map(m=>[m,m])]} onChange={v=>{filterModel(v);setMarked(new Set());setSelected("")}}/>
        <Select label="Оценка" value={stars} options={[["Любая",0],["От 3 ★",3],["От 4 ★",4],["5 ★",5]]} onChange={v=>{filterStars(Number(v));setMarked(new Set());setSelected("")}}/>
      </div>
      <Select label="Порядок" options={[["Сначала новые", 0], ["Сначала старые", 1]]} value={data.gallerySort} onChange={(v) => field("gallerySort", Number(v))} />
      <div className="inline"><Toggle label="Сетка" checked={grid} onChange={setGrid} />
        {timed.length > 0 && <span className="muted">{timed.length} с замером · в среднем на пакет {(timed.reduce((sum,row) => sum + row.seconds,0)/timed.length).toFixed(1)} с</span>}</div>
      {data.restoreWarning&&<p role="alert">{data.restoreWarning}</p>}
      {current?.qualityWarning&&<small className="frame-alert">{current.qualityWarning}</small>}
      {current?.hasImage&&<FrameRating studio={studio} id={current.id}/>}
      {cleaning && <div className="gallery-cleanup inline">
        <strong aria-live="polite">Выбрано: {markedRows.length}</strong>
        <button disabled={!visible.some(row=>!row.favorite)} onClick={()=>setMarked(new Set(visible.filter(row=>!row.favorite).map(row=>row.id)))}>Выбрать все видимые без ★</button>
        <button disabled={!markedRows.length} onClick={()=>setMarked(new Set())}>Снять выбор</button>
        <button className="gallery-remove" disabled={!markedRows.length} onClick={()=>send("gallery_remove", markedRows.map(row=>row.id))}>Удалить выбранное…</button>
      </div>}
      {visible.length ? <div className={"gallery-list" + (grid ? " tiles" : "")}>
        {visible.map((row) => <button key={row.id} className="model-row gallery-row" draggable={!cleaning} onDragStart={e=>e.dataTransfer.setData("application/x-studio-frame",row.id)} aria-pressed={cleaning ? marked.has(row.id) : selected === row.id}
          onClick={() => cleaning ? toggleMarked(row.id) : setSelected(row.id)} onDoubleClick={cleaning ? undefined : () => send("gallery_action", ["open", row.id])}>
          {grid && row.hasImage && <Thumbnail id={row.id} bridge={studio.bridge} />}
          {grid && <small>Seed {row.seed} {row.seconds && " · " + row.seconds + " с"}</small>}
          <strong>{cleaning && (marked.has(row.id) ? "☑ " : "☐ ")}{(data.feedback?.scores?.[row.id]?.[0]||studio.book.ratings?.[row.id]) ? (data.feedback?.scores?.[row.id]?.[0]||studio.book.ratings?.[row.id])+"★ " : ""}{row.favorite ? "★ " : ""}{row.checkpoint}</strong><span>{row.date} · {row.state}</span>
        </button>)}
      </div> : <p className="muted">Нет изображений по выбранным условиям</p>}
      {!cleaning && <div className="inline">
        <button disabled={!current?.hasImage&&!first} onClick={()=>pin(first?"":selected)}>{first?"Снять сравнение":"Закрепить для сравнения"}</button>
        {first&&<small>Выберите второй кадр</small>}
        {first&&current?.hasImage&&selected!==first&&data.gallery.some(r=>r.id===first)&&<div className="comparison">
          <div className="wipe"><Thumbnail bridge={studio.bridge} id={first}/>
            <div ref={node=>{if(node)node.style.clipPath="inset(0 0 0 "+cut+"%)"}}><Thumbnail bridge={studio.bridge} id={selected}/></div>
          </div>
          <input type="range" aria-label="Граница сравнения" value={cut} onChange={e=>setCut(Number(e.target.value))}/>
          <div className="compare-pair">{[first,selected].map(id=>{const r=data.gallery.find(x=>x.id===id);return <article key={id}><small>{r.checkpoint} · Seed {r.seed} · {r.seconds} с</small></article>})}</div></div>}
        <button disabled={!current?.hasImage} onClick={()=>{magnify(1);enlarge(true);viewer.current.showModal()}}>Развернуть</button>
        <dialog ref={viewer} className="full-frame" onClose={()=>enlarge(false)}>
          <button onClick={()=>viewer.current.close()}>Закрыть · {Math.round(100*magnification)}%</button>
          <div onWheel={e=>magnify(z=>Math.max(.5,Math.min(5,z+(e.deltaY<0 ? 0.2:-.2))))} style={{width:magnification*100+"%"}}>
          {large&&current&&<Thumbnail bridge={studio.bridge} id={"full:"+current.id}/>}</div>
        </dialog>
        {actions.map(([key, label]) => <button key={key} disabled={!current} onClick={() => {
          send("gallery_action", [key, current.id]);

        }}>{label}</button>)}
      </div>}
    </section>
  </>;
}

function Editor({ studio, goTo }) {
  const [strength,setStrength]=useState("auto");
  const [cropDetail,setCropDetail]=useState(false);
  const [control,setControl] = useState("");
  const [power,setPower]=useState(0.8),[end,setEnd]=useState(0.85);
  const [part,setPart]=useState("outfit"),[changes,setChanges]=useState({}),[replace,setReplace]=useState("auto");
  const { snapshot: data, send, field } = studio;
  const item = data.editor;
  const poseFile=item.controls.find(name=>/open.?pose/i.test(name)&&/xl/i.test(name));
  const selectedControl=control||poseFile||"";
  const mismatch=/open.?pose.*xl/i.test(selectedControl)&&/\banima\b|sd 1\./i.test(data.checkpointProfile+" "+data.architecture);
  const prompt=changes[part]||"";
  return <>
    <header className="page-title"><h1>Редактор</h1></header>
    <div className="model-grid">
      <section className="panel flow">
        <h2>Исходник и маска</h2>
        <Pose studio={studio}/>
        <Toggle label="Увеличить только выделенную деталь" checked={cropDetail} onChange={setCropDetail}/>
        {cropDetail&&<small>Выделите одно лицо или кисть. Небольшая область обрабатывается отдельно на 512 или 768 пикселях и возвращается в исходный кадр. Для большой маски используется обычная коррекция.</small>}
        <Select label="Сила локальной коррекции" value={strength} onChange={setStrength} options={[["Авто · по области","auto"],["Мягкая · 0,25","soft"],["Средняя · 0,40","medium"],["Сильная · 0,55","strong"]]}/>
        <div className="inline">{[["face","Лица"],["hands","Кисти"],["both","Лица и кисти"],["manual","По маске"]].map(([mode,label])=><button key={mode} disabled={!item.source||data.generationBusy||(mode==="manual"&&!item.mask)} onClick={()=>send("detail",[mode,strength,cropDetail])}>Исправить · {label}</button>)}</div>
        <small>Один проход до 18 шагов с текущим промптом. Авто использует 0,30 для лиц, 0,48 для кистей и 0,40 для остальных областей. Если детектор пропустил деталь, нарисуйте маску и выберите «По маске». Сильная коррекция может изменить черты лица.</small>
        <button disabled={!item.source||!data.ipReady} onClick={()=>{send("ipadapter");goTo("generation")}}>IP-Adapter · портрет SDXL</button>
        <small>{data.ipReady?"Выберите крупный портрет по центру. Сила 0,65. Повышает расход VRAM.":"Включается в настройках IP-Adapter после перезапуска ComfyUI."}</small>
        <button onClick={() => send("pick_source")}>Выбрать исходник</button>
        <p className="muted">{item.source || "Изображение не выбрано"}</p>
        <button disabled={!item.source} onClick={() => send("draw_mask")}>Нарисовать маску кистью</button>
        <button onClick={() => send("pick_mask")}>Выбрать PNG-маску</button>
        <p className="muted">{item.mask || "Белое на маске обозначает область правки"}</p>
        <details className="lora-picker parts"><summary>Изменить часть изображения</summary><div className="flow">
          <Select label="Область" value={part} options={[["Одежда","outfit"],["Лицо","face"],["Волосы","hair"],["Кисти","hands"],["Фон","background"],["Предмет","object"]]} onChange={setPart}/>
          <small>Закрасьте белым только то, что хотите заменить. Для фона оставьте силуэт чёрным. Выбор части задаёт подсказку и силу, маску нарисуйте вручную.</small>
          <textarea rows={3} maxLength={1200} aria-label="Локальное описание" value={prompt} placeholder={{outfit:"dark blue velvet jacket, silver buttons",face:"gentle smile, green eyes",hair:"short curly red hair",hands:"relaxed open hand",background:"pine forest at dawn, distant mountains",object:"brass lantern, warm glow"}[part]} onChange={e=>setChanges({...changes,[part]:e.target.value})}/>
          <Select label="Степень изменения" options={[["По области","auto"],["Небольшая · 0,25","soft"],["Средняя · 0,40","medium"],["Сильная · 0,55","strong"],["Замена · 0,80","replace"]]} value={replace} onChange={setReplace}/>
          <small>Используется текущий checkpoint, негативный промпт и LoRA. Описание кадра не изменится.</small>
          <button disabled={!item.source||!item.mask||!prompt.trim()||!data.fields.checkpoint||data.generationBusy} onClick={()=>send("detail",["manual",replace,cropDetail,part,prompt])}>Применить к маске</button>
        </div></details>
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
        <details className="lora-picker"><summary>ControlNet · управление позой</summary><div className="flow">
          <small>Сохраните скелет из редактора поз как исходник или загрузите готовую карту. Для скелета нужна модель OpenPose под ваш checkpoint. Фотографии автоматически в скелет не переводятся.</small>
          {item.controls.length ? <Select label="ControlNet" options={item.controls} value={selectedControl} blank="Выберите модель" onChange={setControl} /> : <p>Положите веса в папку controlnet каталога моделей ComfyUI и обновите список движков.</p>}
          {mismatch&&<small role="alert">Для OpenPose XL выберите checkpoint семейства SDXL.</small>}
          <div className="inline">{[["Свободно",0.55,0.65],["Баланс",0.8,0.85],["Точно",1,1]].map(([label,p,t])=><button key={label} aria-pressed={p===power&&t===end} onClick={()=>{setPower(p);setEnd(t)}}>{label}</button>)}</div>
          <label>Сила позы · {power.toFixed(2)}<input type="range" min="0.05" max="1.5" step="0.05" value={power} onChange={e=>setPower(Number(e.target.value))}/></label>
          <label>Следовать карте до {Math.round(end*100)}% шагов<input type="range" min="0.1" max="1" step="0.05" value={end} onChange={e=>setEnd(Number(e.target.value))}/></label>
          <small>Один кадр, без второго прохода. Заполните позитивный промпт в генераторе.</small>
          <button disabled={data.generationBusy||mismatch||!data.fields.positive.trim()||!item.source||!item.controls.includes(selectedControl)} onClick={()=>send("controlnet",[selectedControl,power,end])}>По карте ControlNet</button>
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
      <h2>Добавьте свои модели</h2>
      <p>Откройте нужную папку, скопируйте в неё файл и дождитесь завершения копирования. Можно выбрать только один тип модели.</p>
      <div className="onboard-grid">
        <article><strong>01 · Изображения</strong><p>Полный checkpoint SDXL или SD 1.5 в формате .safetensors. Для LoRA есть отдельная папка.</p>
          <button onClick={()=>send("checkpoint_folder")}>Папка графических моделей ↗</button>
          <small>models/checkpoints · {data.comfyReady ? "Доступно: "+data.checkpoints.length : data.imageEngine ? "ComfyUI установлен" : "Подключите ComfyUI ниже"}</small></article>
        <article><strong>02 · Чат и промпты</strong><p>Одиночный файл .gguf модели Chat или Instruct. Регистрация в Ollama не требуется.</p>
          <button onClick={()=>send("gguf_folder")}>Папка текстовых моделей ↗</button>
          <small>models/gguf · {data.ggufEngine ? "Найдено: "+data.textModels.filter(n=>n.startsWith("llama.cpp")).length : "Нужен комплект с llama.cpp"}</small></article>
        <article><strong>03 · Проверка</strong><p>После копирования нажмите кнопку ниже или перезапустите студию. Первый запуск ComfyUI может занять время.</p>
          <button className="primary" disabled={disabled || data.startingEngines} onClick={()=>send("start")}>{data.startingEngines?"Подключаю…":"Подключить модели"}</button>
          {setup.first && <button disabled={disabled} onClick={()=>send("settings_save")}>Завершить настройку</button>}</article>
      </div>
      {data.checkpoints.length>0&&<Select label="Модель изображения" value={data.fields.checkpoint} options={data.checkpoints} onChange={(v)=>field("checkpoint",v)}/>}
      {data.textModels.length>0&&<Select label="Модель промпта" value={data.promptModel} options={data.textModels} blank="Из настроек Studio" onChange={(v)=>field("promptModel",v)}/>}
    </section>
    <div className="panel flow setup-summary">
      <div className="preview-heading">
        <h2>Дополнительно · импорт и движки</h2>
        <div className="inline">
          <button onClick={() => send("start")} disabled={disabled}>Запустить движки</button>
          <button onClick={() => send("discover")} disabled={disabled}>Обновить список</button>
        </div>
      </div>
      <p className="muted">Выберите файлы или папку одного типа. Копирование начнётся сразу в указанный ниже каталог. Оригиналы останутся на месте, совпадения по имени будут пропущены. Используйте сборки из доверенных источников.</p>
      {setup.first && !busy && <small className="muted">К настройке можно вернуться в любой момент. Скачивание моделей не требуется для запуска интерфейса.</small>}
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

function DiskSpace({data, send}) {
  const [selected, setSelected] = useState([]);
  const report = data.diskUsage;
  const gib = bytes => (bytes / 1024 ** 3).toLocaleString("ru", {maximumFractionDigits: 2}) + " ГиБ";
  const marked = report?.candidates.filter(row => selected.includes(row.name)) ?? [];
  return <details className="panel flow">
    <summary>Управление дисковым пространством</summary>
    <div className="flow">
      <button disabled={data.diskBusy} onClick={() => send("disk_scan")}>{data.diskBusy ? "Проверяю…" : "Проверить размер папок"}</button>
      {report && <>
        <strong>Свободно на диске приложения · {gib(report.free)}</strong>
        {report.external&&<div className="model-profile">
          <strong>Внешняя библиотека · {report.external.path}</strong>
          {report.external.error?<span>{report.external.error}</span>:<>
          <small>Свободно на диске моделей · {gib(report.external.free)}</small>
          <div className="inline"><button onClick={()=>send("checkpoint_folder")}>Checkpoint · {gib(report.external.checkpoints)}</button><button onClick={()=>send("lora_folder")}>LoRA · {gib(report.external.loras)}</button></div>
          </>}
        </div>}
        <dl>{report.groups.map(row => <div className="inline" key={row.name}><dt>{row.name}</dt><dd>{gib(row.bytes)}</dd></div>)}</dl>
        <p>Для очистки доступны старые установщики, резервные копии приложения и тестовые установки. Выбранные файлы попадут в корзину Windows.</p>
        <div className="gallery-list">{report.candidates.map(row => <Toggle key={row.name}
          label={row.name + " · " + gib(row.bytes)} checked={selected.includes(row.name)}
          onChange={checked => setSelected(previous => checked ? [...previous, row.name] : previous.filter(name => name !== row.name))}/>)}</div>
        <button disabled={data.diskBusy || !marked.length} onClick={() => {send("disk_clean", marked.map(row => row.name));setSelected([]);}}>В корзину · {marked.length}</button>
      </>}
    </div>
  </details>;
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
      <div className="flow"><Select label="Цвет акцента" value={studio.layout.accent||"iris"} options={[["Ирис","iris"],["Море","sea"],["Роза","rose"],["Сапфир","blue"],["Шалфей","sage"],["Лаванда","lavender"]]} onChange={accent=>studio.save({accent})}/>
      <Toggle label="Без анимации" checked={!!studio.layout.still} onChange={still=>studio.save({still})}/>
      <p>Ctrl + B — боковое меню · Alt + 1…8 — разделы · Alt + ← / → — история · Ctrl + Enter — отправить или сгенерировать · Ctrl + Shift + F — только чат.</p>
      <button onClick={()=>send("layout",{})}>Сбросить расположение и оформление</button></div>
    </details>
    <div className="segment setup-tabs" aria-label="Раздел настроек">
      <button aria-pressed={!showSetup} onClick={() => setSetup(false)}>Основные</button>
      <button aria-pressed={showSetup} onClick={() => setSetup(true)}>Стартовая интеграция</button>
    </div>
    <details className="panel flow"><summary>Навигация, масштаб и ресурсы</summary>
      <div className="flow"><label>Масштаб · {studio.layout.scale||100}% <input type="range" min="75" max="140" step="5" value={studio.layout.scale||100} onChange={e=>studio.save({scale:Number(e.target.value)})}/></label>
      <label><input type="checkbox" checked={!!studio.layout.home} onChange={e=>studio.save({home:e.target.checked})}/>Открывать обзор при запуске</label>
      <strong>Показывать в меню</strong><div className="inline">{Object.entries(pages).filter(([k])=>k!=="settings").map(([k,v])=><label key={k}><input type="checkbox" checked={!studio.layout.hidden?.includes(k)} onChange={e=>{const old=studio.layout.hidden||[];studio.save({hidden:e.target.checked?old.filter(x=>x!==k):[...old,k]})}}/>{v}</label>)}</div>
      <label><input type="checkbox" checked={!!studio.layout.recover} onChange={e=>studio.save({recover:e.target.checked})}/>Восстанавливать движки Studio после сбоя · до двух попыток за 10 минут</label>
      <label><input type="checkbox" checked={!!studio.layout.autoFree} onChange={e=>studio.save({autoFree:e.target.checked})}/>Выгрузить модели ComfyUI после очереди (следующий запуск медленнее)</label>
      <Resources stats={data.hardware}/><button onClick={()=>send("measure")}>Измерить нагрузку сейчас</button>
      <label><input type="checkbox" checked={data.monitorGpu} onChange={e=>send("monitor_gpu",e.target.checked)}/>Обновлять каждые 5 секунд</label></div>
    </details>
    <DiskSpace data={data} send={send}/>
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
      <Toggle label="Разрешить поиск в Википедии на этот сеанс" checked={web.enabled} onChange={(v) => {if(!v)setQuery("");send("web_toggle", v)}} />
      <small className="muted">Поиск не включает загрузку моделей и обновления. При отключении справки выбранные источники очищаются.</small>
      {web.enabled && <>
        <Toggle label="Автоматически искать персонажа при составлении промпта" checked={web.auto} onChange={(v)=>send("web_auto",v)} />
        <p className="muted">{web.auto ? "Если статьи не выбраны, в английскую Википедию отправляются имя и название произведения из локального справочника." : "В Википедию отправляется только введённый ниже запрос по кнопке «Найти»."} Текст сцены и переписка остаются на компьютере. Отмеченные статьи доступны при составлении промпта и в чате.</p>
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

const appearanceGroups=quickGroups.filter(([g])=>/^(Цвет волос|Причёски|Глаза|Фэнтези|Фурри|Одежда|Внешность|Аксессуары)/.test(g));
function Appearance({value="",change}){
  const [group,pick]=useState(appearanceGroups[0][0]);
  const parts=value.split(",").map(s=>s.trim()).filter(Boolean);
  const items=appearanceGroups.find(([g])=>g===group)[1];
  return <details className="lora-picker"><summary>Конструктор внешности · {parts.length}</summary><div className="flow">
    <Select label="Детали" value={group} options={appearanceGroups.map(([g])=>g)} onChange={pick}/>
    <div className="inline">{items.map(([label,tag])=>{
      const active=parts.some(t=>normalTag(t)===tag);
      const next=(active?parts.filter(t=>normalTag(t)!==tag):[...parts,tag]).join(", ");
      return <button key={tag} title={tag} aria-pressed={active} disabled={!active&&next.length>500} onClick={()=>change(next)}>{active?"✓ ":""}{label}</button>
    })}</div><small>{value.length}/500 · Выбор меняет поле внешности. Сохраните карточку после правок.</small>
  </div></details>
}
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
    <header className="page-title"><div><h1>Шаблоны</h1><p>{data.adult ? "Рабочее пространство 18+" : "Рабочее пространство SFW"}</p></div></header>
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
        {original&&<Avatar key={original+data.adult} name={original} studio={studio}/>}
        <label className="text-field"><span>Имя</span><input value={card.name} maxLength={80} onChange={(e) => setCardField("name", e.target.value)} /></label>
        <TextBox label="Роль и характер" value={card.persona} onChange={(v) => setCardField("persona", v)} />
        <Appearance value={card.visual} change={v=>setCardField("visual",v)}/>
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

function QueueRows({data,send}){
  return <>
      {data.queuePaused&&data.pending>0&&<small>Очередь на паузе. После сбоя проверьте галерею и очередь ComfyUI перед повтором.</small>}
      {!data.queuePaused&&data.pending>0&&<button onClick={()=>send("pause_queue")}>Пауза после текущего задания</button>}
      {data.queue.map((task,index) => <div className="queue-row" key={task.id}>
        <span>{task.mode} · {task.checkpoint}</span>
        <button aria-label="Выше" disabled={!index} onClick={()=>send("move_job",[task.id,-1])}>↑</button>
        <button aria-label="Ниже" disabled={index===data.queue.length-1} onClick={()=>send("move_job",[task.id,1])}>↓</button>
        <button onClick={() => send("remove_pending", task.id)}>Убрать</button>
      </div>)}
      {data.canRetry && <button onClick={() => send("retry")}>Повторить задание</button>}
      {data.queuePaused && data.pending > 0 && <button onClick={() => send("resume_queue")}>Продолжить очередь</button>}
  </>;
}

function QueueStatus({data,send}){
  const dialog=useRef(null);
  const paused=data.queuePaused && data.pending>0;
  return <>
    <button className="queue-counter" aria-haspopup="dialog" title="Открыть очередь. Счётчик показывает ожидающие задания" onClick={()=>dialog.current.showModal()}>
      {data.generationBusy&&"В работе · "}Очередь · {data.pending}{paused&&" · Пауза"}
    </button>
    <dialog className="notices" ref={dialog} aria-label="Очередь генерации">
      <div className="preview-heading"><h2>Очередь · {data.pending}</h2><button onClick={()=>dialog.current.close()}>Закрыть</button></div>
      {data.generationBusy&&<p>Выполняется одно задание {data.timing}</p>}
      {!data.pending&&<p>Ожидающих заданий нет</p>}
      <QueueRows data={data} send={send}/>
    </dialog>
  </>;
}

function App() {
  const studio=useStudio();
  const transfer=useRef(null);
  studio.transfer=transfer;
  studio.openScene=scene=>{
    transfer.current={...scene,adult:studio.snapshot.adult};
    goTo("generation");
  };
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
  const palette=useRef(null), previous=useRef(null);
  const [query,search]=useState(""), [toast,notify]=useState(false);
  useEffect(()=>{
    if(!data)return;
    const before=previous.current;
    previous.current={latest,adult:data.adult};
    notify(Boolean(before&&before.adult===data.adult&&latest&&latest!==before.latest));
    const timer=setTimeout(()=>notify(false),4000);
    return ()=>clearTimeout(timer);
  },[latest,data?.adult]);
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
      if(e.ctrlKey && !e.shiftKey && e.code==="KeyK"){search("");palette.current.showModal()} else if(e.ctrlKey && e.code==="KeyK" && document.querySelector(".tag-launch")){e.preventDefault();document.querySelector(".tag-launch").click()}
      else if(e.ctrlKey && e.code==="KeyB")studio.save({compact:!compact});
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
  if(!data)return <div className="loading">Открываю Sad0Loje SoftDev…</div>;
  const theme=data.theme==="light"?"Тёмная тема":"Светлая тема";
  return <div className={"workspace"+(compact?" compact":"")+(view==="generation"&&studio.layout.zen?" zen":"")}>
    {toast&&<button className="done-toast" role="status" onClick={()=>{notify(false);goTo("gallery")}}>Кадр готов · В галерею →</button>}
    <dialog ref={palette} className="notices">
      <div className="inline"><input autoFocus className="stretch" placeholder="Раздел, модель, персонаж или промпт" value={query} onChange={e=>search(e.target.value)}/><button onClick={()=>palette.current.close()}>Закрыть</button></div>
      <div className="flow">{[...Object.entries(pages).map(([k,v])=>[v,()=>goTo(k)]),
        ...data.characters.map(c=>["Персонаж · "+c.name,()=>goTo("project")]),
        ...data.checkpoints.map(n=>["Выбрать · "+n,()=>{studio.field("checkpoint",n);goTo("generation")}]),
        ...(studio.book.history||[]).map(h=>["Промпт · "+h.positive,()=>{Object.entries(h).forEach(([k,v])=>studio.field(k,v));goTo("generation")}])]
        .filter(([name])=>name.toLowerCase().includes(query.trim().toLowerCase())).slice(0,40).map(([name,fn],i)=><button key={i} onClick={()=>{palette.current.close();fn()}}>{name.slice(0,130)}</button>)}</div>
    </dialog>
    <aside className="sidebar">
      <button title="Поиск · Ctrl+K" onClick={()=>{search("");palette.current.showModal()}}>⌕ <span>Поиск · Ctrl+K</span></button>
      <div className="brand"><div className="mark"><Cloud/></div><div>Sad0Loje<br/><strong>SoftDev</strong></div></div>
      <button title="Боковое меню · Ctrl+B" aria-label="Боковое меню" aria-expanded={!compact} onClick={()=>studio.save({compact:!compact})}><Icon name="menu"/><span>Свернуть</span></button>
      <nav aria-label="Разделы">
        {Object.entries(pages).map(([key,label],i)=>!studio.layout.hidden?.includes(key)&&<button key={key}
        onDragOver={e=>{if(["editor","generation"].includes(key)&&e.dataTransfer.types.includes("application/x-studio-frame"))e.preventDefault()}}
        onDrop={e=>{const id=e.dataTransfer.getData("application/x-studio-frame");if(id&&["editor","generation"].includes(key)){e.preventDefault();studio.send("gallery_action",[key==="editor"?"editor":"repeat",id])}}}
        aria-label={label} title={label+" · Alt+"+(i+1)} aria-current={key===view?"page":undefined} onClick={()=>goTo(key)}>{key==="home"?"⌂":<Icon name={key}/>}<span>{label}</span></button>)}
      </nav>
      <div className="sidebar-bottom">
        <button title="Уведомления" aria-label="Уведомления" className={latest && latest!==read?"unread":""} onClick={()=>{setRead(latest);notices.current.showModal()}}><Icon name="bell"/><span>Уведомления</span></button>
        <button title={theme} aria-label={theme} onClick={()=>studio.send("theme")}><Icon name="theme"/><span>{theme}</span></button>
        <button title="Запустить движки" aria-label="Запустить движки" onClick={()=>studio.send("start")}><Icon name="start"/><span>Запустить движки</span></button>
        <div className="version-row">
          <span className="version">{data.version}</span>
          <button className="workspace-dot" aria-label="Переключить режим 18+" aria-pressed={data.adult} onClick={()=>studio.send("mode")}/>
        </div>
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
        {view==="home"&&<section className="panel flow">
          <h2>Продолжить работу</h2><div className="inline"><button className="primary" onClick={()=>goTo("generation")}>Новый кадр</button><button onClick={()=>goTo("project")}>Шаблоны · {data.characters.length} персонажей</button></div>
          <SharedScenes studio={studio}/>
          <ResourcePanel studio={studio}/>
          {!!data.archives.length&&<strong>Недавние архивы проектов</strong>}
          {data.archives.map((name,i)=><button key={i} onClick={()=>studio.send("archive_folder",i)}>{name} · Открыть папку</button>)}
          {data.series.slice(-3).map((scene,i)=><button key={i} onClick={()=>goTo("project")}>{scene.slice(0,120)}</button>)}
          <h2>Кадры из текущей выборки галереи</h2><small>Нажмите, чтобы восстановить настройки без запуска генерации</small>
          {data.restoreWarning&&<p role="alert">{data.restoreWarning}</p>}
          <div className="style-library">{data.gallery.filter(r=>r.hasImage).slice(0,9).map(r=><button key={r.id} onClick={()=>studio.send("gallery_action",["repeat",r.id])}><Thumbnail bridge={studio.bridge} id={r.id}/>{r.date}</button>)}</div>
        </section>}
        {view === "generation" && <Generation key={String(data.adult)+":"+data.promptTransfer} studio={studio} goTo={goTo} />}
        {view === "roleplay" && <Roleplay key={data.adult} studio={studio} goTo={goTo} />}
        {view === "models" && <Models studio={studio} />}
        {view === "gallery" && <Gallery key={data.adult} studio={studio} goTo={goTo} />}
        {view === "editor" && <Editor studio={studio} goTo={goTo} />}
        {view === "settings" && <Settings key={data.setupRevision} studio={studio} />}
        {view === "web" && <References studio={studio} />}
        {view === "project" && <Projects key={data.adult} studio={studio} />}
      </div>
      </div>
      <footer className="status" aria-live="polite"><div className="route-controls"><button title="Назад · Alt + ←" onClick={()=>travel(-1)}>←</button><button title="Вперёд · Alt + →" onClick={()=>travel(1)}>→</button><QueueStatus data={data} send={studio.send}/><span className="status-message" title={generationStatus[data.status] ?? data.status}>{generationStatus[data.status] ?? data.status}</span></div><Resources stats={data.hardware} short/><button className="quiet" onClick={() => studio.send("discover")}>Проверить движки</button></footer>
    </main>
  </div>;
}

createRoot(document.getElementById("root")).render(<App />);

function UserPacks({data,send,field}){
 const [name,set]=useState("");
 const packs=JSON.parse(data.packs);
 const text=data.fields.positive.trim();
 const save=()=>{send("packs",[[name.trim(),text],...packs.filter(([n])=>n!==name.trim())]);set("")};
 return <details className="lora-picker"><summary>Мои наборы · {packs.length}</summary><div className="flow">
 <input maxLength={64} placeholder="Название сцены или набора" value={name} onChange={e=>set(e.target.value)}/>
 <button disabled={!text||!name.trim()} onClick={save}>{packs.some(([n])=>n===name.trim())?"Обновить набор":"Сохранить позитивный промпт"}</button>
 {packs.map(([n,t])=><div key={n} className="inline"><button title={t} onClick={()=>field("positive",[...new Set((text+","+t).split(",").map(x=>x.trim()).filter(Boolean))].join(", "))}>+ {n}</button><button onClick={()=>field("positive",t)}>Заменить</button><button title="Удалить набор" onClick={()=>send("packs",packs.filter(([k])=>k!==n))}>×</button></div>)}
 </div></details>
}
function Avatar({name,studio}){
 const [url,set]=useState("");
 useEffect(()=>{studio.bridge.current.avatar(name,set)},[name]);
 function save(src){studio.send("avatar",[name,src]);set(src)}
 async function choose(file){
 if(!file)return;
 const img=await createImageBitmap(file),s=Math.min(img.width,img.height);
 const c=document.createElement("canvas");c.width=c.height=160;
 c.getContext("2d").drawImage(img,(img.width-s)/2,(img.height-s)/2,s,s,0,0,160,160);
 img.close();save(c.toDataURL("image/jpeg",.83))
 }
 return <div className="inline">{url&&<img alt={name} width="72" height="72" src={url}/>}<label>Аватар<input type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>choose(e.target.files[0])}/></label>{url&&<button onClick={()=>save("")}>Убрать</button>}</div>
}
function Pose({studio}){
 const initial=[[50,13],[50,22],[37,23],[30,37],[34,49],[63,23],[70,37],[66,49],[42,50],[40,70],[39,92],[58,50],[60,70],[61,92],[47,12],[53,12],[44,14],[56,14]];
 const [points,update]=useState(initial),canvas=useRef(),drag=useRef(-1);
 const {width,height}=studio.snapshot.fields;
 const w=Math.round(768*width/Math.max(width,height)),h=Math.round(768*height/Math.max(width,height));
 const [open,show]=useState(false);
 useEffect(()=>{
 if(!open)return;
 const ctx=canvas.current.getContext("2d"),r=Math.max(2,Math.min(w,h)/105);
 ctx.fillStyle="black";ctx.fillRect(0,0,w,h);
 const pos=points.map(([x,y])=>[x*w/100,y*h/100]);
 ctx.lineWidth=r*1.6;ctx.lineCap="round";
 [[1,2],[1,5],[2,3],[3,4],[5,6],[6,7],[1,8],[8,9],[9,10],[1,11],[11,12],[12,13],[1,0],[0,14],[14,16],[0,15],[15,17]].forEach(([a,b],i)=>{
 ctx.strokeStyle="hsl("+i*20+",100%,32%)";ctx.beginPath();ctx.moveTo(...pos[a]);ctx.lineTo(...pos[b]);ctx.stroke()});
 pos.forEach(([x,y],i)=>{ctx.fillStyle="hsl("+i*20+",100%,50%)";ctx.beginPath();ctx.arc(x,y,r,0,7);ctx.fill()})
 },[points,w,h,open]);
 function move(e){
 const b=e.currentTarget.getBoundingClientRect(),clamp=x=>Math.min(100,Math.max(0,x));
 const x=clamp((e.clientX-b.left)*100/b.width),y=clamp((e.clientY-b.top)*100/b.height);
 if(e.type==="pointerdown"){e.currentTarget.setPointerCapture(e.pointerId);const d=points.map(([a,b])=>Math.hypot((a-x)*w,(b-y)*h));drag.current=d.indexOf(Math.min(...d))}
 if(drag.current>=0)update(points.map((p,i)=>i===drag.current?[x,y]:p))
 }
 return <details className="lora-picker" onToggle={e=>show(e.currentTarget.open)}><summary>Редактор поз · OpenPose</summary>
 <small>Перетаскивайте суставы. Для генерации нужна совместимая модель OpenPose.</small>
 <div className="inline">{[["Стоя",initial],["Руки вверх",initial.map((p,i)=>({3:[30,14],4:[34,2],6:[70,14],7:[66,2]})[i]||p)],["Сидя",initial.map((p,i)=>({9:[28,55],10:[29,79],12:[72,55],13:[71,79],4:[30,52],7:[70,52]})[i]||p)],["Шаг",initial.map((p,i)=>({3:[31,37],4:[24,47],6:[65,37],7:[58,48],9:[34,70],10:[26,91],12:[67,68],13:[61,85]})[i]||p)]].map(([label,pose])=><button key={label} onClick={()=>update(pose)}>{label}</button>)}
 <button onClick={()=>update(points.map(([x,y])=>[100-x,y]))}>Отразить</button></div>
 <canvas className="pose-editor" ref={canvas} width={w} height={h} onPointerDown={move} onPointerMove={move} onLostPointerCapture={()=>drag.current=-1}/>
 <button onClick={()=>update(initial)}>Сбросить</button><button onClick={()=>studio.send("pose",canvas.current.toDataURL().split(",")[1])}>Сохранить PNG и выбрать исходником</button></details>
}
