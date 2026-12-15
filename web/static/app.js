/* LAD front-end: загрузка, прогресс, alphaTab, гармония. */
(() => {
  "use strict";

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const I18N = window.LAD_I18N_EN || {};
  const i18nText = new WeakMap();
  const i18nAttr = new WeakMap();
  let uiLang = "ru";

  const normText = (s) => (s || "").replace(/\s+/g, " ").trim();

  function translateTextNode(node) {
    const raw = node.nodeValue || "";
    const key = normText(raw);
    if (!key) return;
    if (uiLang === "en") {
      const translated = I18N[key];
      if (translated && translated !== key) {
        i18nText.set(node, raw);
        const lead = raw.match(/^\s*/)[0];
        const trail = raw.match(/\s*$/)[0];
        node.nodeValue = lead + translated + trail;
      }
    } else if (i18nText.has(node)) {
      node.nodeValue = i18nText.get(node);
    }
  }

  function translateAttributes(el) {
    if (!(el instanceof Element)) return;
    if (!i18nAttr.has(el)) i18nAttr.set(el, {});
    const saved = i18nAttr.get(el);
    ["placeholder", "title", "aria-label"].forEach((attr) => {
      if (!el.hasAttribute(attr)) return;
      const raw = el.getAttribute(attr);
      if (uiLang === "en") {
        const translated = I18N[normText(raw)];
        if (translated) {
          if (!(attr in saved)) saved[attr] = raw;
          el.setAttribute(attr, translated);
        }
      } else if (attr in saved) {
        el.setAttribute(attr, saved[attr]);
      }
    });
  }

  function translateTree(root) {
    if (!root) return;
    translateAttributes(root);
    if (root.nodeType === Node.TEXT_NODE) {
      translateTextNode(root);
      return;
    }
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    let node = walker.nextNode();
    while (node) {
      if (node.nodeType === Node.TEXT_NODE) translateTextNode(node);
      else translateAttributes(node);
      node = walker.nextNode();
    }
  }

  function applyLanguage(lang) {
    uiLang = lang === "en" ? "en" : "ru";
    document.documentElement.lang = uiLang;
    try { localStorage.setItem("lad_lang", uiLang); } catch (_) {}
    const select = document.getElementById("langSelect");
    if (select) select.value = uiLang;
    const titleRu = "LAD — разбор песен для гитаристов";
    const titleEn = "LAD — song analysis for guitarists";
    document.title = uiLang === "en" ? titleEn : titleRu;
    const meta = document.querySelector('meta[name="description"]');
    if (typeof updateBackingSearch === "function") updateBackingSearch();
    if (meta) {
      const ruMeta = "Локальный анализ песен: аккорды и гармония, MIDI-транскрипция, табулатуры для гитары, баса и барабанов.";
      const enMeta = "Local song analysis: chords and harmony, MIDI transcription, tabs for guitar, bass, and drums.";
      meta.setAttribute("content", uiLang === "en" ? enMeta : ruMeta);
    }
    translateTree(document.body);
    if (state.result) {
      renderEngines(state.result);
      renderLyrics(state.result);
      renderCapoHint(state.result);
      updateBackingSearch();
    }
  }

  function tr(ru, en) { return uiLang === "en" ? en : ru; }

  function initI18n() {
    let saved = "ru";
    try { saved = localStorage.getItem("lad_lang") || "ru"; } catch (_) {}
    const select = document.getElementById("langSelect");
    if (select) select.value = saved;
    applyLanguage(saved);
    const observer = new MutationObserver((mutations) => {
      if (uiLang !== "en") return;
      mutations.forEach((m) => {
        if (m.type === "characterData") translateTextNode(m.target);
        m.addedNodes.forEach((n) => translateTree(n));
      });
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  const PRESETS = {
    draft: {
      label: "Черновик",
      note: "Черновик: без Demucs и без текста, DSP-ноты. Очень быстро, но грубо.",
      fields: { optStems: "none", optBeats: "librosa", optChords: "dsp", optNotes: "dsp",
                optDrums: "dsp", optLyrics: "off", optLyricsModel: "base", optMuscriptorModel: "small" },
    },
    fast: {
      label: "Быстро",
      note: "Быстро: Basic Pitch, 4 стема, Whisper base. Ориентир — 1–2 минуты на трек.",
      fields: { optStems: "htdemucs", optBeats: "auto", optChords: "btc", optNotes: "basic_pitch",
                optDrums: "dsp", optLyrics: "whisper", optLyricsModel: "base", optMuscriptorModel: "small" },
    },
    balance: {
      label: "Баланс",
      note: "Баланс: Basic Pitch + Whisper small, 4 стема. Хороший компромисс.",
      fields: { optStems: "htdemucs", optBeats: "auto", optChords: "auto", optNotes: "basic_pitch",
                optDrums: "auto", optLyrics: "auto", optLyricsModel: "small", optMuscriptorModel: "small" },
    },
    max: {
      label: "Максимум",
      note: "Максимум: MuScriptor medium + барабаны MuScriptor + 6 стемов + Whisper large-v3-turbo. Долго; large-модель скачается при первом запуске.",
      fields: { optStems: "htdemucs_6s", optBeats: "auto", optChords: "btc", optNotes: "muscriptor",
                optDrums: "muscriptor", optLyrics: "auto", optLyricsModel: "large-v3-turbo",
                optMuscriptorModel: "medium" },
    },
  };

  function applyPreset(name) {
    const preset = PRESETS[name];
    if (!preset) return;
    Object.entries(preset.fields).forEach(([id, value]) => {
      const el = document.getElementById(id);
      if (el) el.value = value;
    });
    document.querySelectorAll("#presetBar .preset").forEach((b) => {
      b.classList.toggle("active", b.dataset.preset === name);
    });
    const note = document.getElementById("presetNote");
    const summary = document.getElementById("advancedSummary");
    if (note) note.textContent = preset.note;
    if (summary) summary.textContent = preset.label;
  }

  function markCustomPreset() {
    document.querySelectorAll("#presetBar .preset").forEach((b) => b.classList.remove("active"));
    const summary = document.getElementById("advancedSummary");
    const note = document.getElementById("presetNote");
    if (summary) summary.textContent = "вручную";
    if (note) note.textContent = "Ручные настройки. Для простоты выберите пресет выше.";
  }

  function bindPresets() {
    document.querySelectorAll("#presetBar .preset").forEach((b) => {
      b.addEventListener("click", () => applyPreset(b.dataset.preset));
    });
    document.querySelectorAll("#advancedOptions select").forEach((el) => {
      el.addEventListener("change", markCustomPreset);
    });
    applyPreset("balance");
  }

  const state = {
    file: null,
    jobId: null,
    result: null,
    api: null,
    tracks: [],
    visible: new Set(),
    muted: new Set(),
    solo: new Set(),
    poll: null,
    layout: "horizontal",
    zoom: 1,
    duration: 0,
    scoreLoaded: false,
    lyricsEditing: false,
    playbackMode: "original",
    currentTex: null,
    pendingSolo: null,
    mix: {
      ctx: null, buffers: {}, midi: null, gains: {}, midiGain: null,
      sources: [], playing: false, startCtx: 0, offset: 0, timer: 0, loading: false,
      rate: 44100,
    },
    backing: {
      ctx: null, buffer: null, source: null, playing: false,
      startCtx: 0, offset: 0, timer: 0, dirty: true, loading: false, tempo: 120,
    },
    midiMix: new Set(),
    midiBuffers: {},
  };

  const STAGES = ["decode", "beats", "chords", "stems", "transcribe", "drums", "lyrics", "tabs", "done"];
  const STAGE_RU = {
    queued: "В очереди", start: "Подготовка", decode: "Декодирование",
    beats: "Темп и такты", chords: "Распознавание аккордов", stems: "Разделение инструментов",
    transcribe: "Транскрипция нот", drums: "Барабаны", lyrics: "Распознавание текста",
    tabs: "Сборка табулатур", render: "Рендер", done: "Готово",
  };
  const STAGE_EN = {
    queued: "Queued", start: "Preparing", decode: "Decoding", beats: "Tempo and bars",
    chords: "Chord recognition", stems: "Stem separation", transcribe: "Note transcription",
    drums: "Drums", lyrics: "Lyric recognition", tabs: "Building tabs", render: "Rendering", done: "Done",
  };
  const stageLabel = (stage) => (uiLang === "en" ? STAGE_EN : STAGE_RU)[stage] || stage || "";

  const fmt = {
    time(sec) {
      sec = Math.max(0, Math.round(Number(sec) || 0));
      return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}`;
    },
    dur(sec) {
      const s = Math.round(Number(sec) || 0);
      return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    },
    key(label) {
      if (!label) return "—";
      return uiLang === "en" ? label : label.replace(/\bmajor\b/i, "мажор").replace(/\bminor\b/i, "минор");
    },
    engine(v) {
      return ({
        btc: "BTC · нейросеть", dsp: "DSP-резерв", basic_pitch: "Basic Pitch · ONNX",
        beatthis: "BeatThis · нейросеть", librosa: "librosa · DSP", adtof: "ADTOF · нейросеть",
        muscriptor: "MuScriptor · research",
        off: "выкл.", none: "не распознан",
        pyin: "pyin · DSP", htdemucs: "Demucs 4 стема", htdemucs_6s: "Demucs 6 стемов",
        "dsp-hpss": "HPSS-резерв", none: "без разделения", "onset-heuristic": "onset-эвристика",
        harmony: "по гармонии",
      })[v] || v || "—";
    },
  };

  function engineLabel(v) {
    if (typeof v === "string" && v.startsWith("faster-whisper")) return "Whisper · локально";
    return fmt.engine(v);
  }

  function escapeHtml(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  function toast(msg, err = false) {
    const el = $("#toast");
    el.textContent = msg;
    el.classList.toggle("err", err);
    el.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => { el.hidden = true; }, 4200);
  }

  // ------------------------------------------------------------------ health
  fetch("/api/health").then((r) => r.json()).then((h) => {
    const pill = $("#healthPill");
    const ok = h.engines?.chords_btc && h.engines?.notes_basic_pitch;
    pill.title = `BTC: ${h.engines.chords_btc ? "да" : "нет"} · Basic Pitch: ${h.engines.notes_basic_pitch ? "да" : "нет"} · Demucs: ${h.engines.stems_demucs ? "да" : "нет"} · BeatThis: ${h.engines.beats_beatthis ? "да" : "нет"} · ADTOF: ${h.engines.drums_adtof ? "да" : "нет"}`;
    if (!ok) pill.innerHTML = "<i></i> DSP-режим";
  }).catch(() => {});

  // ------------------------------------------------------------------ upload
  const fileInput = $("#fileInput");
  const dropZone = $("#dropZone");

  function acceptFile(file) {
    if (!file) return;
    if (file.size > 80 * 1024 * 1024) {
      toast("Файл больше 80 МБ — уменьшите его или возьмите фрагмент.", true);
      return;
    }
    state.file = file;
    $("#fileName").textContent = file.name;
    $("#fileChip").hidden = false;
    $("#analyzeBtn").disabled = false;
    $("#uploadHint").textContent = `${(file.size / 1048576).toFixed(1)} ${tr("МБ", "MB")} · ${tr("готов к разбору", "ready to analyze")}`;
    dropZone.classList.remove("drag");
  }

  dropZone.addEventListener("click", (e) => {
    if (e.target.closest("#clearFile")) return;
    fileInput.click();
  });
  dropZone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); fileInput.click(); }
  });
  fileInput.addEventListener("change", () => acceptFile(fileInput.files[0]));
  ["dragenter", "dragover"].forEach((ev) => dropZone.addEventListener(ev, (e) => {
    e.preventDefault(); dropZone.classList.add("drag");
  }));
  ["dragleave", "drop"].forEach((ev) => dropZone.addEventListener(ev, (e) => {
    e.preventDefault(); dropZone.classList.remove("drag");
  }));
  dropZone.addEventListener("drop", (e) => acceptFile(e.dataTransfer.files[0]));
  $("#clearFile").addEventListener("click", (e) => {
    e.stopPropagation();
    state.file = null; fileInput.value = "";
    $("#fileChip").hidden = true;
    $("#analyzeBtn").disabled = true;
    $("#uploadHint").textContent = "Сначала выберите файл";
  });

  $("#analyzeBtn").addEventListener("click", () => {
    if (!state.file) return;
    const fd = new FormData();
    fd.append("file", state.file);
    for (const [id, key] of [
      ["#optStems", "stems"], ["#optBeats", "beats"], ["#optChords", "chords"],
      ["#optNotes", "notes"], ["#optDrums", "drums"], ["#optLyrics", "lyrics"],
      ["#optLyricsLang", "lyrics_language"], ["#optLyricsModel", "lyrics_model"],
      ["#optTuning", "tuning"],
      ["#optDifficulty", "difficulty"], ["#optCapo", "capo"],
    ]) fd.append(key, $(id).value);
    fd.append("title", state.file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
    startAnalysis(fd, "Разбираем ваш трек");
  });

  $("#demoBtn").addEventListener("click", () => {
    startAnalysis(null, "Разбираем демо-трек", "/api/demo");
  });

  async function startAnalysis(fd, title, url = "/api/analyze") {
    resetForAnalysis(title);
    try {
      const res = await fetch(url, { method: "POST", body: fd });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data));
      state.jobId = data.id;
      history.replaceState(null, "", `#job=${data.id}`);
      pollJob();
    } catch (err) {
      showError(err.message || "Не удалось запустить анализ");
    }
  }

  $("#newTrackBtn").addEventListener("click", () => {
    if (state.poll) clearInterval(state.poll);
    state.poll = null;
    if (state.api) { try { state.api.destroy(); } catch (_) {} state.api = null; }
    state.jobId = null; state.result = null; state.file = null;
    history.replaceState(null, "", location.pathname);
    document.body.classList.remove("focus-mode");
    $("#resultView").hidden = true;
    $("#progressPanel").hidden = true;
    $("#errorPanel").hidden = true;
    $("#uploadView").hidden = false;
    $("#fileChip").hidden = true;
    $("#analyzeBtn").disabled = true;
    $("#uploadHint").textContent = "Сначала выберите файл";
    fileInput.value = "";
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  $("#errorRetry").addEventListener("click", () => {
    $("#errorPanel").hidden = true;
    $("#uploadView").hidden = false;
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  function resetForAnalysis(title) {
    document.body.classList.add("focus-mode");
    $("#progressPanel").hidden = false;
    $("#resultView").hidden = true;
    $("#errorPanel").hidden = true;
    $("#uploadView").hidden = true;
    $("#progressTitle").textContent = title;
    $("#progressPct").textContent = "0";
    $("#progressBar").style.width = "0%";
    $("#progressMsg").textContent = "Подготовка";
    $$("#stageList li").forEach((li) => li.className = "");
    if (state.poll) clearInterval(state.poll);
    state.poll = null;
    if (state.api) { try { state.api.destroy(); } catch (_) {} state.api = null; }
    state.result = null; state.tracks = []; state.scoreLoaded = false;
    stopMixer(true);
    stopBacking(true);
    $("#backingCard").hidden = true;
    state.playbackMode = "original"; state.currentTex = null; state.pendingSolo = null;
    const pm = $("#playbackMode"); if (pm) pm.value = "original";
    $("#alphaTab").innerHTML = "";
    $("#tabLoading").hidden = false;
    $("#resultKicker").textContent = "разбор готов";
    $("#songTitle").textContent = "—";
    $("#songArtist").textContent = "";
    window.scrollTo({ top: $("#progressPanel").offsetTop - 90, behavior: "smooth" });
  }

  function humanError(msg) {
    if (!msg) return "Неизвестная ошибка анализа";
    if (/UnicodeEncodeError|latin-1/i.test(msg)) {
      return "Ошибка кодировки в названии трека. В LAD 0.2.0 это уже исправлено: " +
        "обновите страницу (Cmd+Shift+R) и повторите разбор — MIDI теперь транслитерируется.";
    }
    if (/MemoryError|out of memory|Killed/i.test(msg)) {
      return "Не хватило памяти. Попробуйте фрагмент до 90 секунд или режим «Без разделения».";
    }
    if (/Demucs|CUDA|MPS/i.test(msg)) {
      return "Не удалось разделить инструменты. Попробуйте ещё раз или выберите DSP-режим.";
    }
    return msg;
  }

  function showError(msg) {
    if (state.poll) clearInterval(state.poll);
    state.poll = null;
    document.body.classList.remove("focus-mode");
    $("#progressPanel").hidden = true;
    $("#uploadView").hidden = false;
    $("#errorPanel").hidden = false;
    $("#errorText").textContent = humanError(msg);
    $("#analyzeBtn").disabled = !state.file;
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function pollJob() {
    if (state.poll) clearInterval(state.poll);
    const tick = async () => {
      if (!state.jobId) return;
      try {
        const res = await fetch(`/api/jobs/${state.jobId}`);
        const job = await res.json();
        if (!res.ok) throw new Error(job.detail || "Задача не найдена");
        updateProgress(job);
        if (job.status === "done" && job.result_ready) {
          clearInterval(state.poll); state.poll = null;
          await loadResult();
        } else if (job.status === "error") {
          clearInterval(state.poll); state.poll = null;
          showError(job.error || "Анализ завершился ошибкой");
        }
      } catch (err) {
        clearInterval(state.poll); state.poll = null;
        showError(err.message);
      }
    };
    tick();
    state.poll = setInterval(tick, 1100);
  }

  function updateProgress(job) {
    const pct = Math.max(0, Math.min(100, Number(job.progress) || 0));
    $("#progressPct").textContent = pct;
    $("#progressBar").style.width = `${pct}%`;
    $("#progressMsg").textContent = job.message || stageLabel(job.stage) || tr("Работаем", "Working");
    if (job.stage && stageLabel(job.stage)) $("#progressTitle").textContent = `${stageLabel(job.stage)}…`;
    const idx = STAGES.indexOf(job.stage === "render" ? "tabs" : job.stage);
    $$("#stageList li").forEach((li) => {
      const i = STAGES.indexOf(li.dataset.stage);
      li.classList.toggle("done", job.status === "done" || (idx >= 0 && i < idx));
      li.classList.toggle("active", job.status !== "done" && i === idx);
    });
    if (job.duration) state.duration = job.duration;
  }

  // ------------------------------------------------------------------ result
  async function loadResult() {
    try {
      document.body.classList.add("focus-mode");
      $("#uploadView").hidden = true;
      const res = await fetch(`/api/jobs/${state.jobId}/result`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Результат недоступен");
      state.result = data;
      renderResult(data);
      $("#progressPanel").hidden = true;
      $("#resultView").hidden = false;
      window.scrollTo({ top: $("#resultView").offsetTop - 70, behavior: "smooth" });

      const texRes = await fetch(data.files.alphatex);
      const tex = await texRes.text();
      if (!texRes.ok) throw new Error("alphaTex не сгенерировался");
      initAlphaTab(tex);
    } catch (err) {
      showError(err.message);
    }
  }

  function renderCapoHint(r) {
    if (!r) return;
    if (r.capo > 0) {
      $("#capoHint").innerHTML = tr(`Капо <b>${r.capo}</b> — табы с капо`, `Capo <b>${r.capo}</b> — tabs with capo`);
    } else if (r.capo_suggestion > 0) {
      $("#capoHint").innerHTML = tr(`Подсказка: капо <b>${r.capo_suggestion}</b> — удобнее открытые формы`,
        `Tip: capo <b>${r.capo_suggestion}</b> — easier open shapes`);
    } else {
      $("#capoHint").textContent = tr("Капо не требуется", "No capo needed");
    }
  }

  function renderResult(r) {
    state.lyricsEditing = false;
    $("#resultKicker").textContent = `${tr("разбор", "analysis")} · ${r.bars.length} ${tr("тактов", "bars")} · ${fmt.dur(r.duration)}`;
    $("#songTitle").textContent = r.title || "Без названия";
    $("#songArtist").textContent = r.artist ? r.artist : "локальный файл";
    $("#badgeKey").textContent = fmt.key(r.key.label);
    $("#badgeTempo").textContent = `${Math.round(r.tempo)} BPM`;
    $("#badgeDuration").textContent = fmt.dur(r.duration);
    $("#badgeMeter").textContent = `${r.time_signature}/4`;
    renderCapoHint(r);
    $("#keyHint").innerHTML = `Тональность <b>${escapeHtml(fmt.key(r.key.label))}</b> · ${Math.round((r.key.confidence || 0) * 100)}% уверенности`;

    renderChordRibbon(r);
    renderHarmonyList(r);
    renderLyrics(r);
    renderStems(r);
    renderBacking(r);
    renderEngines(r);
    renderSources(r);
    $("#downloadMidi").href = r.files.midi;
    $("#downloadTex").href = r.files.alphatex;
    $("#downloadMusicXml").href = r.files.musicxml;
    if ($("#downloadGp5")) $("#downloadGp5").href = r.files.gp5 || "#";
    $("#downloadChords").href = r.files.chords;
    $("#downloadStems").href = r.files.stems;
    $("#downloadAudio").href = r.files.audio;
    const player = $("#originalAudio");
    if (player) { player.src = r.files.audio; player.hidden = !r.files.audio; }
    state.duration = r.duration;
  }

  function renderChordRibbon(r) {
    const ribbon = $("#chordRibbon");
    ribbon.innerHTML = "";
    delete ribbon.dataset.active;
    const bars = r.bars || [];
    const sections = r.sections || [];
    const events = (r.chords && r.chords.length)
      ? r.chords
      : bars.map((b) => ({ start: b.start, end: b.end, label: b.chord, degree: b.degree }));
    events.forEach((c, i) => {
      const el = document.createElement("button");
      el.type = "button";
      el.className = "chord-cell" + (!c.label || c.label === "N.C." ? " nc" : "");
      const section = sections.find((s) => c.start >= s.start && c.start < s.end);
      const bar = bars.find((b) => c.start >= b.start && c.start < b.end);
      el.dataset.section = section ? section.label : "";
      el.dataset.time = c.start;
      el.dataset.start = c.start;
      el.dataset.end = c.end;
      el.dataset.index = String(i);
      el.title = `${fmt.time(c.start)} · ${c.label || "N.C."}${c.degree ? " · " + c.degree : ""}`;
      el.innerHTML = `<div class="bar-no">${bar ? String(bar.index + 1).padStart(2, "0") : fmt.time(c.start)}</div>
        <div class="ch">${escapeHtml(c.label || "—")}</div>
        <div class="deg">${escapeHtml(c.degree || "")}</div>`;
      el.addEventListener("click", () => seekTo(parseFloat(c.start)));
      ribbon.appendChild(el);
    });
    const labels = [...new Set(sections.map((s) => s.label))];
    $("#sectionLegend").innerHTML = labels.map((s) => `<span>${escapeHtml(s)}</span>`).join("");
  }

  function renderHarmonyList(r) {
    const agg = new Map();
    for (const c of r.chords) {
      const key = c.label || "N.C.";
      if (!agg.has(key)) agg.set(key, { ...c, dur: 0 });
      agg.get(key).dur += Math.max(0, c.end - c.start);
    }
    const items = [...agg.values()].sort((a, b) => b.dur - a.dur);
    $("#chordList").innerHTML = items.map((c) => `
      <div class="chord-item"><span class="c">${escapeHtml(c.label || "N.C.")}</span>
      <span class="d">${escapeHtml(c.degree || "")} ${c.bass ? "· бас " + escapeHtml(c.bass) : ""}</span>
      <span class="t">${fmt.dur(c.dur)}</span></div>`).join("") || "<p class='small'>Аккорды не найдены</p>";
  }

  function renderEngines(r) {
    const rows = [
      ["Доли/такты", fmt.engine(r.engines.beats || "librosa")],
      ["Аккорды", fmt.engine(r.engines.chords)],
      ["Ноты", fmt.engine(r.engines.notes)],
      ["Инструменты", fmt.engine(r.engines.stems)],
      ["Барабаны", fmt.engine(r.engines.drums)],
      ["Текст", engineLabel(r.engines.lyrics || "none")],
      ["Устройство", r.engines.devices || "CPU"],
    ];
    $("#engineList").innerHTML = rows.map(([k, v]) => `<div class="engine-row"><span>${k}</span><b>${escapeHtml(v)}</b></div>`).join("");
    $("#warnings").innerHTML = (r.warnings || []).map((w) => `<div class="warn">${escapeHtml(w)}</div>`).join("");
    const mb = $("#muscriptorBox");
    if (mb) {
      const hasMs = r.engines.notes === "muscriptor" || r.engines.drums === "muscriptor";
      mb.hidden = !hasMs;
      if (hasMs) $("#downloadMuscriptor").href = r.files.muscriptor_mid || "#";
    }
  }

  async function loadSources(q) {
    $("#sourceQuery").textContent = q || "по названию трека";
    try {
      const res = await fetch(`/api/sources?q=${encodeURIComponent(q)}`);
      const data = await res.json();
      $("#sourceLinks").innerHTML = data.links.map((l) => `
        <a class="source-link" href="${escapeHtml(l.url)}" target="_blank" rel="noopener">
          <strong>${escapeHtml(l.name)}<span>↗</span></strong><p>${escapeHtml(l.note)}</p></a>`).join("");
      $("#legalNote").textContent = data.legal;
    } catch (_) {
      $("#sourceLinks").innerHTML = "<p class='small'>Каталоги временно недоступны.</p>";
    }
  }

  function renderSources(r) {
    const q = [r.title, r.artist].filter(Boolean).join(" ");
    $("#sourceSearchInput").value = q;
    return loadSources(q);
  }

  $("#editLyrics").addEventListener("click", () => setLyricsEditMode(true));
  $("#cancelLyrics").addEventListener("click", () => setLyricsEditMode(false));
  $("#saveLyrics").addEventListener("click", saveLyricsEdits);

  $("#langSelect").addEventListener("change", (e) => applyLanguage(e.target.value));
  initI18n();
  bindPresets();

  $("#sourceSearchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    loadSources($("#sourceSearchInput").value.trim());
  });

  // ------------------------------------------------------------------ alphaTab
  const TRACK_RU = [
    [/rhythm|ритм/i, "Ритм"], [/lead|соло/i, "Соло"], [/bass|бас/i, "Бас"],
    [/guitar|гитар/i, "Гитара"],
    [/drum|барабан/i, "Барабаны"], [/vocal|вокал/i, "Вокал"], [/piano|пиано/i, "Пиано"],
  ];
  function trackRu(name) {
    const hit = TRACK_RU.find(([re]) => re.test(name || ""));
    return hit ? hit[1] : (name || "Партия");
  }

  function chordAtTime(t) {
    const chords = state.result?.chords || [];
    for (const c of chords) {
      if (t >= c.start && t < c.end) return c;
    }
    return null;
  }

  function installChordCursor(api) {
    const delegate = new alphaTab.NonAnimatingCursorHandler();
    api.customCursorHandler = {
      onAttach(cursors) { delegate.onAttach(cursors); },
      onDetach(cursors) { delegate.onDetach(cursors); },
      placeBeatCursor(beatCursor, beatBounds, startBeatX) {
        delegate.placeBeatCursor(beatCursor, beatBounds, startBeatX);
      },
      transitionBeatCursor(beatCursor, beatBounds, startBeatX, nextBeatX, duration, cursorMode) {
        delegate.transitionBeatCursor(beatCursor, beatBounds, startBeatX, nextBeatX, duration, cursorMode);
      },
      placeBarCursor(barCursor, beatBounds) {
        const master = beatBounds?.barBounds?.masterBarBounds;
        if (!master || !state.result?.bars?.length) {
          delegate.placeBarCursor(barCursor, beatBounds);
          return;
        }
        const bar = state.result.bars[master.index];
        if (!bar) {
          delegate.placeBarCursor(barCursor, beatBounds);
          return;
        }
        const bounds = master.visualBounds;
        const t = Math.max(0, (api.timePosition || 0) / 1000);
        const chord = chordAtTime(t);
        let start = bar.start, end = bar.end;
        if (chord && chord.label !== "N.C.") {
          start = Math.max(bar.start, chord.start);
          end = Math.min(bar.end, chord.end);
        }
        const span = Math.max(0.02, bar.end - bar.start);
        const x = bounds.x + Math.max(0, (start - bar.start) / span) * bounds.w;
        const w = Math.max(3, Math.max(0, (end - start) / span) * bounds.w);
        barCursor.setBounds(x, bounds.y, Math.min(w, bounds.x + bounds.w - x), bounds.h);
      },
    };
  }

  function initAlphaTab(tex) {
    if (!window.alphaTab) {
      toast("alphaTab не загрузился — проверьте /static/vendor/alphaTab.min.js", true);
      return;
    }
    if (state.api) { try { state.api.destroy(); } catch (_) {} }
    $("#alphaTab").innerHTML = "";
    $("#tabLoading").hidden = false;
    state.tracks = [];
    state.scoreLoaded = false;
    state.visible = new Set();
    state.muted = new Set();
    state.solo = new Set();

    state.currentTex = tex;
    const useOriginal = state.playbackMode === "original" && Boolean(state.result?.files?.audio);
    document.body.dataset.media = useOriginal ? "external" : "midi";
    const api = new alphaTab.AlphaTabApi($("#alphaTab"), {
      core: { fontDirectory: "/static/vendor/font/" },
      player: {
        enablePlayer: true,
        soundFont: "/static/vendor/soundfont/sonivox.sf2",
        playerMode: useOriginal ? alphaTab.PlayerMode.EnabledExternalMedia : alphaTab.PlayerMode.EnabledSynthesizer,
        enableCursor: true,
        enableAnimatedBeatCursor: true,
        enableElementHighlighting: true,
        scrollMode: state.layout === "horizontal" ? alphaTab.ScrollMode.Smooth : alphaTab.ScrollMode.OffScreen,
        scrollElement: document.querySelector(".tab-shell"),
        scrollSpeed: 240,
      },
      display: { layoutMode: state.layout, scale: state.zoom, staveProfile: "default" },
      tex: true,
    });
    state.api = api;
    window.ladApi = api;
    installChordCursor(api);

    api.scoreLoaded.on((score) => {
      state.scoreLoaded = true;
      state.tracks = score.tracks;
      score.tracks.forEach((tr, idx) => {
        const capo = state.result?.tracks?.[idx]?.capo || 0;
        if (capo) tr.staves.forEach((st) => { st.capo = capo; });
      });
      state.visible = new Set(score.tracks.map((_, i) => i));
      buildTrackChips();
      buildMixer();
      setTimeout(() => {
        try { api.renderTracks(score.tracks); } catch (e) { console.error(e); }
        if (state.pendingSolo !== null) {
          const idx = state.pendingSolo;
          state.pendingSolo = null;
          setTimeout(() => playTrackNow(idx), 250);
        }
      }, 0);
    });
    api.renderFinished.on(() => {
      $("#tabLoading").hidden = true;
      updateTime(state.api?.timePosition || 0);
    });
    api.playerStateChanged.on((e) => {
      const playing = e.state === 1;
      if (playing) pauseMixer();
      $(".ic-play").hidden = playing;
      $(".ic-pause").hidden = !playing;
    });
    api.playerPositionChanged.on((e) => {
      updateTime(e.currentTime);
      syncChordCursor(e.currentTime);
      syncLyrics(e.currentTime);
    });
    api.error.on((e) => {
      console.error("alphaTab", e);
      toast(`alphaTab: ${e?.message || "ошибка рендера"}`, true);
    });

    api.tex(tex);
    updateTime(0);
    if (useOriginal) setupExternalMedia(api);
    else { document.body.dataset.media = "midi"; setMixerDisabled(false); }
  }

  function setupExternalMedia(api) {
    const media = $("#originalAudio");
    const audioUrl = state.result?.files?.audio;
    if (!media || !audioUrl) { document.body.dataset.media = "synth"; return; }
    const output = api.player && api.player.output;
    if (!output || typeof output.updatePosition !== "function") {
      setTimeout(() => setupExternalMedia(api), 250);
      return;
    }
    media.src = audioUrl;
    media.load();
    let timer = 0;
    const position = () => {
      try {
        output.updatePosition((media.currentTime / (media.playbackRate || 1)) * 1000);
      } catch (e) { console.error(e); }
    };
    output.handler = {
      get backingTrackDuration() {
        return Number.isFinite(media.duration) ? media.duration * 1000 : 0;
      },
      get playbackRate() { return media.playbackRate || 1; },
      set playbackRate(v) { media.playbackRate = v; },
      get masterVolume() { return media.volume; },
      set masterVolume(v) { media.volume = v; },
      seekTo(ms) { media.currentTime = (ms * (media.playbackRate || 1)) / 1000; },
      play() { media.play().catch(() => toast("Браузер заблокировал воспроизведение — нажмите ещё раз", true)); },
      pause() { media.pause(); },
    };
    let syncing = false;
    media.onplay = () => {
      pauseMixer();
      window.clearInterval(timer);
      if (!syncing) {
        syncing = true;
        try { api.play(); } catch (_) {}
        syncing = false;
      }
      timer = window.setInterval(position, 50);
    };
    media.onpause = () => {
      window.clearInterval(timer);
      if (!syncing) {
        syncing = true;
        try { api.pause(); } catch (_) {}
        syncing = false;
      }
    };
    media.onseeked = position;
    media.ontimeupdate = position;
    media.onvolumechange = () => { try { api.masterVolume = media.volume; } catch (_) {} };
    media.onratechange = () => { try { api.playbackSpeed = media.playbackRate; } catch (_) {} };
    document.body.dataset.media = "external";
    setMixerDisabled(true);
  }

  function updateTime(ms) {
    const cur = Math.max(0, (Number(ms) || 0) / 1000);
    $("#timeLabel").textContent = `${fmt.time(cur)} / ${fmt.time(state.duration)}`;
  }

  function buildTrackChips() {
    const box = $("#trackChips");
    box.innerHTML = "";
    state.tracks.forEach((t, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "chip on";
      b.textContent = trackRu(t.name);
      b.dataset.index = i;
      b.addEventListener("click", () => {
        if (state.visible.has(i)) state.visible.delete(i);
        else state.visible.add(i);
        if (state.visible.size === 0) state.visible.add(i);
        b.classList.toggle("on", state.visible.has(i));
        renderVisibleTracks();
      });
      box.appendChild(b);
    });
  }

  function renderVisibleTracks() {
    if (!state.api || !state.tracks.length) return;
    const sel = state.tracks.filter((_, i) => state.visible.has(i));
    $("#tabLoading").hidden = false;
    setTimeout(() => {
      try { state.api.renderTracks(sel.length ? sel : state.tracks); } catch (e) { console.error(e); }
    }, 0);
  }

  function setMixerDisabled(disabled) {
    document.querySelectorAll("#trackMixer .mix-btn").forEach((b) => {
      b.disabled = disabled;
      b.title = disabled ? "M/S доступны в режиме синтезатора" : (b.dataset.k === "s" ? "Solo" : "Mute");
    });
    $("#trackMixer").classList.toggle("disabled", disabled);
  }

  function buildMixer() {
    const box = $("#trackMixer");
    box.innerHTML = "";
    state.tracks.forEach((t, i) => {
      const row = document.createElement("div");
      row.className = "mix-row";
      row.innerHTML = `<label class="midi-mix"><input type="checkbox" data-k="x"> ${tr("в микс", "mix")}</label>
        <span class="mix-name" title="${escapeHtml(t.name)}">${escapeHtml(trackRu(t.name))}</span>
        <button class="mix-btn play-track" data-k="p" title="Слушать партию (MIDI)">▶</button>
        <button class="mix-btn" data-k="m" title="Mute">M</button>
        <button class="mix-btn solo" data-k="s" title="Solo">S</button>`;
      const x = row.querySelector('[data-k="x"]');
      x.checked = state.midiMix.has(i);
      x.addEventListener("change", () => {
        if (x.checked) state.midiMix.add(i); else state.midiMix.delete(i);
        syncMidiMaster();
      });
      const m = row.querySelector('[data-k="m"]');
      const s = row.querySelector('[data-k="s"]');
      m.addEventListener("click", () => {
        if (state.muted.has(i)) state.muted.delete(i); else state.muted.add(i);
        m.classList.toggle("on", state.muted.has(i));
        state.api.changeTrackMute([t], state.muted.has(i));
      });
      s.addEventListener("click", () => {
        if (state.solo.has(i)) state.solo.delete(i); else state.solo.add(i);
        s.classList.toggle("on", state.solo.has(i));
        state.api.changeTrackSolo([t], state.solo.has(i));
      });
      row.querySelector('[data-k="p"]').addEventListener("click", () => playTrack(i));
      box.appendChild(row);
    });
    setMixerDisabled(document.body.dataset.media === "external");
  }

  function setLyricsEditMode(on) {
    state.lyricsEditing = on;
    $("#editLyrics").hidden = on;
    $("#saveLyrics").hidden = !on;
    $("#cancelLyrics").hidden = !on;
    if (on) renderLyricsEditor();
    else if (state.result) renderLyrics(state.result);
  }

  function renderLyricsEditor() {
    const r = state.result;
    const list = $("#lyricsList");
    if (!r) return;
    const rows = (r.sheet && r.sheet.length)
      ? r.sheet
      : (r.lyrics || []).map((l) => ({ ...l, chord_line: "" }));
    list.innerHTML = "";
    rows.forEach((line, i) => {
      const row = document.createElement("div");
      row.className = "sheet-line editing";
      row.innerHTML = `<span class="sheet-chords">${escapeHtml(line.chord_line || "")}</span>`;
      const ta = document.createElement("textarea");
      ta.className = "lyrics-input";
      ta.value = line.text;
      ta.rows = Math.max(1, Math.ceil(line.text.length / 60));
      row.appendChild(ta);
      list.appendChild(row);
    });
    const first = list.querySelector("textarea");
    if (first) first.focus();
  }

  async function saveLyricsEdits() {
    if (!state.result) return;
    const inputs = [...$("#lyricsList").querySelectorAll("textarea")];
    const lyrics = (state.result.lyrics || []).map((line, i) => ({
      start: line.start, end: line.end,
      text: inputs[i] ? inputs[i].value : line.text,
    }));
    $("#saveLyrics").disabled = true;
    try {
      const res = await fetch(`/api/jobs/${state.jobId}/lyrics`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lyrics }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Не удалось сохранить");
      state.result.lyrics = data.lyrics;
      state.result.sheet = data.sheet;
      state.result.files = data.files;
      setLyricsEditMode(false);
      toast("Текст сохранён, аккорды пересобраны");
    } catch (err) {
      toast(err.message, true);
    } finally {
      $("#saveLyrics").disabled = false;
    }
  }

  const STEM_RU = {
    drums: "Барабаны", bass: "Бас", other: "Другое", vocals: "Вокал",
    guitar: "Гитара", piano: "Пиано",
  };
  const STEM_RU_EN = {
    drums: "Drums", bass: "Bass", other: "Other", vocals: "Vocals",
    guitar: "Guitar", piano: "Piano",
  };

  function stopBacking(reset = false) {
    if (state.backing.source) {
      try { state.backing.source.stop(); } catch (_) {}
      state.backing.source = null;
    }
    window.clearInterval(state.backing.timer);
    state.backing.timer = 0;
    if (!reset && state.backing.ctx && state.backing.playing) {
      state.backing.offset += state.backing.ctx.currentTime - state.backing.startCtx;
    }
    state.backing.playing = false;
    const btn = $("#backingPlay");
    if (btn) { btn.textContent = "▶"; btn.classList.remove("on"); }
    if (reset) {
      state.backing.offset = 0;
      const t = $("#backingTime");
      if (t) t.textContent = "0:00 / 0:00";
    }
  }

  function backingChanged() {
    stopBacking(true);
    state.backing.buffer = null;
    state.backing.dirty = true;
    const status = $("#backingStatus");
    if (status) status.textContent = tr("Настройки изменились — нажмите ▶, чтобы собрать заново.", "Settings changed — press ▶ to rebuild.");
  }

  function updateBackingSearch() {
    const link = $("#backingSearch");
    if (!link || !state.result) return;
    const styleId = $("#backingStyle")?.value || "rock";
    const style = { blues: "blues", rock: "rock", metal: "metal", pop: "pop",
      funk: "funk", jazz: "jazz", ballad: "ballad", reggae: "reggae" }[styleId] || styleId;
    const key = state.result.key?.tonic || "";
    const q = `${style} backing track in ${key} guitar`.replace(/\s+/g, " ").trim();
    link.href = `https://www.youtube.com/results?search_query=${encodeURIComponent(q)}`;
  }

  function renderBacking(r) {
    const card = $("#backingCard");
    if (!card) return;
    if (!r) { card.hidden = true; return; }
    card.hidden = false;
    $("#backingTempo").value = String(Math.round(r.tempo || 100));
    stopBacking(true);
    state.backing.buffer = null;
    state.backing.dirty = true;
    $("#backingStatus").textContent = tr("Минусовка собирается из аккордов трека и стиля.", "The backing track is built from the song chords and style.");
    updateBackingSearch();
  }

  function backingAudioBuffer(samples, ctx) {
    const frames = Math.floor(samples.length / 2);
    const buf = ctx.createBuffer(2, frames, ctx.sampleRate || 44100);
    const left = buf.getChannelData(0), right = buf.getChannelData(1);
    let p = 0;
    for (let i = 0; i + 1 < samples.length; i += 2) {
      left[p] = samples[i];
      right[p] = samples[i + 1];
      p++;
    }
    return buf;
  }

  async function synthAlphaTex(tex, audioCtx = null) {
    const host = document.createElement("div");
    host.style.cssText = "position:fixed;left:-10000px;top:0;width:900px;height:80px;opacity:0;pointer-events:none";
    document.body.appendChild(host);
    const api = new alphaTab.AlphaTabApi(host, {
      core: { fontDirectory: "/static/vendor/font/" },
      player: {
        enablePlayer: true,
        soundFont: "/static/vendor/soundfont/sonivox.sf2",
        playerMode: alphaTab.PlayerMode.EnabledSynthesizer,
        enableCursor: false,
      },
      display: { scale: 0.5, layoutMode: "page" },
      tex: true,
    });
    try {
      let sfReady = false;
      let sfResolve;
      const sfPromise = new Promise((resolve) => { sfResolve = resolve; });
      api.soundFontLoaded.on(() => { sfReady = true; sfResolve(); });
      await new Promise((resolve, reject) => {
        let settled = false;
        const timer = setTimeout(() => {
          if (!settled) { settled = true; reject(new Error("alphaTab не загрузил минусовку")); }
        }, 20000);
        const done = () => { if (!settled) { settled = true; clearTimeout(timer); resolve(); } };
        const fail = (e) => {
          if (!settled) { settled = true; clearTimeout(timer); reject(new Error(e?.message || "alphaTab error")); }
        };
        api.scoreLoaded.on(done);
        if (api.error && api.error.on) api.error.on(fail);
        api.tex(tex);
      });
      if (!sfReady) {
        await Promise.race([
          sfPromise,
          new Promise((_, reject) => setTimeout(() => reject(new Error("soundfont не загрузился")), 15000)),
        ]);
      }
      let ctx = audioCtx || state.backing.ctx;
      if (!ctx) {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        try { ctx = new Ctx({ sampleRate: 44100 }); }
        catch (_) { ctx = new Ctx(); }
        state.backing.ctx = ctx;
      }
      const rate = ctx.sampleRate || 44100;
      const options = new alphaTab.synth.AudioExportOptions();
      options.sampleRate = rate;
      options.masterVolume = 0.9;
      const exporter = await api.exportAudio(options);
      const chunks = [];
      let total = 0;
      try {
        while (true) {
          const chunk = await exporter.render(2000);
          if (!chunk) break;
          chunks.push(chunk.samples);
          total += chunk.samples.length;
        }
      } finally {
        exporter.destroy();
      }
      const samples = new Float32Array(total);
      let at = 0;
      for (const c of chunks) { samples.set(c, at); at += c.length; }
      return backingAudioBuffer(samples, ctx);
    } finally {
      try { api.destroy(); } catch (_) {}
      host.remove();
    }
  }

  async function generateBacking() {
    if (!state.jobId) throw new Error("Откройте результат анализа");
    if (state.backing.loading) return;
    state.backing.loading = true;
    $("#backingStatus").textContent = "Собираем и синтезируем минусовку…";
    $("#backingPlay").disabled = true;
    $("#backingDownload").disabled = true;
    try {
      const body = {
        style: $("#backingStyle").value,
        bars: Number($("#backingBars").value),
        tempo: Number($("#backingTempo").value) || null,
        use_song_chords: $("#backingUseSong").checked,
      };
      const res = await fetch(`/api/jobs/${state.jobId}/backing`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Не удалось собрать минусовку");
      state.backing.buffer = await synthAlphaTex(data.alphatex);
      state.backing.tempo = data.tempo || 120;
      state.backing.dirty = false;
      state.backing.offset = 0;
      $("#backingTime").textContent = `0:00 / ${fmt.time(state.backing.buffer.duration)}`;
      $("#backingStatus").textContent = `${data.title} · ${data.bars} ${tr("тактов", "bars")} · ${Math.round(data.tempo)} BPM`;
    } finally {
      state.backing.loading = false;
      $("#backingPlay").disabled = false;
      $("#backingDownload").disabled = false;
    }
  }

  function playClick(ctx, at, accent = false) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.value = accent ? 1500 : 1000;
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(accent ? 0.28 : 0.18, at + 0.006);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + 0.075);
    osc.connect(gain).connect(ctx.destination);
    osc.start(at);
    osc.stop(at + 0.09);
  }

  function scheduleBackingClicks(ctx, startAt, offset, duration, tempo) {
    const beat = 60 / Math.max(40, Number(tempo) || 120);
    const first = Math.ceil(offset / beat - 1e-6) * beat;
    for (let t = first; t < duration; t += beat) {
      const n = Math.round(t / beat);
      playClick(ctx, startAt + (t - offset), n % 4 === 0);
    }
  }

  function startBackingSource(ctx, startAt, offset) {
    const source = ctx.createBufferSource();
    source.buffer = state.backing.buffer;
    source.connect(ctx.destination);
    source.start(startAt, offset);
    state.backing.source = source;
    state.backing.startCtx = startAt;
    const dur = state.backing.buffer.duration;
    if ($("#backingClick").checked) {
      scheduleBackingClicks(ctx, startAt, offset, dur, state.backing.tempo);
    }
    source.onended = () => {
      if (!state.backing.playing) return;
      if ($("#backingLoop").checked) {
        state.backing.offset = 0;
        startBackingSource(ctx, ctx.currentTime + 0.08, 0);
      } else {
        stopBacking(true);
      }
    };
  }

  async function toggleBacking() {
    if (state.backing.playing) { stopBacking(); return; }
    try {
      if (!state.backing.buffer || state.backing.dirty) await generateBacking();
      const ctx = state.backing.ctx;
      if (ctx.state === "suspended") await ctx.resume();
      if (state.api) { try { state.api.pause(); } catch (_) {} }
      const media = $("#originalAudio"); if (media) media.pause();
      pauseMixer();
      const beat = 60 / Math.max(40, Number(state.backing.tempo) || 120);
      let startAt = ctx.currentTime + 0.06;
      const offset = state.backing.offset || 0;
      if (offset === 0 && $("#backingCountIn").checked) {
        for (let i = 0; i < 4; i++) playClick(ctx, startAt + i * beat, i === 0);
        startAt += 4 * beat;
      }
      state.backing.playing = true;
      startBackingSource(ctx, startAt, offset);
      $("#backingPlay").textContent = "❚❚";
      $("#backingPlay").classList.add("on");
      state.backing.timer = window.setInterval(() => {
        const t = (state.backing.offset || 0) + (ctx.currentTime - state.backing.startCtx);
        const dur = state.backing.buffer.duration;
        const shown = t < 0 ? 0 : (state.backing.playing && t > dur ? t % dur : t);
        $("#backingTime").textContent = `${fmt.time(shown)} / ${fmt.time(dur)}`;
        if (t >= dur && !$("#backingLoop").checked) stopBacking(true);
      }, 100);
    } catch (err) {
      $("#backingStatus").textContent = err.message || String(err);
      toast(tr("Минусовка не собралась: ", "Backing track failed: ") + (err.message || err), true);
    }
  }
  async function downloadBacking() {
    try {
      if (!state.backing.buffer || state.backing.dirty) await generateBacking();
      const buf = state.backing.buffer;
      const left = buf.getChannelData(0);
      const right = buf.numberOfChannels > 1 ? buf.getChannelData(1) : left;
      const style = $("#backingStyle").value;
      const key = (state.result?.key?.tonic || "backing").replace(/[^A-Za-z0-9#b-]/g, "");
      const url = URL.createObjectURL(encodeWav(left, right, buf.sampleRate));
      const a = document.createElement("a");
      a.href = url; a.download = `lad_backing_${style}_${key}.wav`;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      $("#backingStatus").textContent = tr("Минусовка готова: ", "Backing track ready: ") + a.download;
    } catch (err) {
      $("#backingStatus").textContent = err.message || String(err);
      toast(tr("Не удалось скачать минусовку: ", "Could not download the backing track: ") + (err.message || err), true);
    }
  }

  function renderStems(r) {
    const card = $("#stemsCard");
    const box = $("#mixStems");
    if (!card || !box) return;
    const stems = r.stems || {};
    const names = Object.keys(stems);
    stopMixer(true);
    state.mix = {
      ctx: null, buffers: {}, midi: null, gains: {}, midiGain: null,
      sources: [], playing: false, startCtx: 0, offset: 0, timer: 0, loading: false,
      rate: 44100,
    };
    state.midiMix = new Set();
    state.midiBuffers = {};
    if (!names.length) { card.hidden = true; box.innerHTML = ""; return; }
    card.hidden = false;
    box.innerHTML = names.map((name) => `
      <div class="mix-stem" data-stem="${escapeHtml(name)}">
        <label><input type="checkbox" data-mute checked> ${escapeHtml(STEM_RU[name] || name)}</label>
        <input type="range" data-gain min="0" max="150" value="100" title="Громкость">
      </div>`).join("");
    box.querySelectorAll("input").forEach((el) => {
      el.addEventListener("input", applyMixerGains);
      el.addEventListener("change", applyMixerGains);
    });
    $("#mixMidi").checked = false;
    $("#mixMidi").indeterminate = false;
    $("#mixMidiGain").value = "70";
    $("#mixStatus").textContent = uiLang === "en"
      ? `Demucs: ${names.length} stem(s). Choose parts and press ▶.`
      : `Demucs: ${names.length} стем(ов). Включите нужные и нажмите ▶.`;
    updateMixerTime(0, 0);
  }

  function _stemGain(name) {
    const row = document.querySelector(`.mix-stem[data-stem="${CSS.escape(name)}"]`);
    if (!row) return 0;
    const on = row.querySelector("[data-mute]").checked;
    const vol = Number(row.querySelector("[data-gain]").value) / 100;
    return on ? vol : 0;
  }

  function applyMixerGains() {
    if (state.mix.playing) {
      Object.entries(state.mix.gains).forEach(([name, node]) => {
        node.gain.value = _stemGain(name);
      });
      if (state.mix.midiGains) {
        const g = Number($("#mixMidiGain").value) / 100;
        state.mix.midiGains.forEach((node) => { node.gain.value = g; });
      }
    }
  }

  async function ensureMixBuffers() {
    if (state.mix.loading) return;
    state.mix.loading = true;
    try {
      if (!state.mix.ctx) {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        try { state.mix.ctx = new Ctx({ sampleRate: 44100 }); }
        catch (_) { state.mix.ctx = new Ctx(); }
      }
      const ctx = state.mix.ctx;
      state.mix.rate = ctx.sampleRate || 44100;
      const stems = state.result?.stems || {};
      for (const [name, url] of Object.entries(stems)) {
        if (state.mix.buffers[name]) continue;
        $("#mixStatus").textContent = tr(`Загружаем стем «${STEM_RU[name] || name}»…`, `Loading stem “${STEM_RU_EN[name] || name}”…`);
        const data = await (await fetch(url)).arrayBuffer();
        state.mix.buffers[name] = await ctx.decodeAudioData(data);
      }
      $("#mixStatus").textContent = tr("Стемы готовы.", "Stems are ready.");
    } finally {
      state.mix.loading = false;
    }
  }

  function syncMidiMaster() {
    const master = $("#mixMidi");
    const n = state.tracks.length;
    const all = n > 0 && state.midiMix.size === n;
    if (master) {
      master.checked = all;
      master.indeterminate = state.midiMix.size > 0 && !all;
    }
    document.querySelectorAll("#trackMixer .mix-row").forEach((row, i) => {
      const cb = row.querySelector('[data-k="x"]');
      if (cb) cb.checked = state.midiMix.has(i);
    });
  }

  function setMidiMixAll(on) {
    state.midiMix = new Set(on ? state.tracks.map((_, i) => i) : []);
    syncMidiMaster();
  }

  async function ensureMidiTrackBuffers() {
    const ids = [...state.midiMix];
    if (!ids.length) return;
    const ctx = state.mix.ctx || (() => {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      try { return new Ctx({ sampleRate: 44100 }); } catch (_) { return new Ctx(); }
    })();
    state.mix.ctx = ctx;
    state.mix.rate = ctx.sampleRate || 44100;
    for (const idx of ids) {
      if (state.midiBuffers[idx]) continue;
      const meta = state.result?.tracks?.[idx];
      if (!meta) continue;
      $("#mixStatus").textContent = tr(`Рендерим MIDI: ${meta.name}…`, `Rendering MIDI: ${meta.name}…`);
      const url = `/api/jobs/${state.jobId}/file/track/${encodeURIComponent(meta.id)}/alphatex`;
      const res = await fetch(url);
      if (!res.ok) throw new Error(`track alphaTex ${res.status}`);
      const tex = await res.text();
      state.midiBuffers[idx] = await synthAlphaTex(tex, ctx);
    }
    $("#mixStatus").textContent = tr("MIDI-партии готовы.", "MIDI parts are ready.");
  }

  function updateMixerTime(elapsed, total) {
    const el = $("#mixTime");
    if (el) el.textContent = `${fmt.time(elapsed)} / ${fmt.time(total || 0)}`;
  }

  async function toggleMixPlay() {
    if (state.mix.playing) { pauseMixer(); return; }
    try {
      await ensureMixBuffers();
      if (state.midiMix.size) await ensureMidiTrackBuffers();
      const ctx = state.mix.ctx;
      if (ctx.state === "suspended") await ctx.resume();
      const start = ctx.currentTime + 0.06;
      const offset = state.mix.offset || 0;
      const sources = [];
      const gains = {};
      Object.entries(state.mix.buffers).forEach(([name, buf]) => {
        if (offset >= buf.duration) return;
        const src = ctx.createBufferSource();
        src.buffer = buf;
        const g = ctx.createGain();
        g.gain.value = _stemGain(name);
        src.connect(g).connect(ctx.destination);
        src.start(start, offset);
        sources.push(src);
        gains[name] = g;
      });
      const midiGains = [];
      const midiGainValue = Number($("#mixMidiGain").value) / 100;
      state.midiMix.forEach((idx) => {
        const buf = state.midiBuffers[idx];
        if (!buf || offset >= buf.duration) return;
        const src = ctx.createBufferSource();
        src.buffer = buf;
        const g = ctx.createGain();
        g.gain.value = midiGainValue;
        src.connect(g).connect(ctx.destination);
        src.start(start, offset);
        sources.push(src);
        midiGains.push(g);
      });
      state.mix.sources = sources;
      state.mix.gains = gains;
      state.mix.midiGains = midiGains;
      state.mix.startCtx = start;
      state.mix.playing = true;
      if (state.api) { try { state.api.pause(); } catch (_) {} }
      const media = $("#originalAudio"); if (media) media.pause();
      const btn = $("#mixPlay"); btn.textContent = "❚❚"; btn.classList.add("on");
      let maxDur = Math.max(...Object.values(state.mix.buffers).map((b) => b.duration),
                            ...Object.values(state.midiBuffers).map((b) => b.duration), 0);
      if (state.result?.duration) maxDur = Math.min(maxDur, state.result.duration);
      state.mix.timer = window.setInterval(() => {
        const t = (state.mix.offset || 0) + (ctx.currentTime - state.mix.startCtx);
        updateMixerTime(t, maxDur);
        if (t >= maxDur) pauseMixer(true);
      }, 100);
    } catch (err) {
      $("#mixStatus").textContent = err.message || String(err);
      toast(tr("Не удалось запустить микс: ", "Could not start the mix: ") + (err.message || err), true);
    }
  }

  function pauseMixer(atEnd = false) {
    const ctx = state.mix.ctx;
    if (ctx && state.mix.playing) {
      state.mix.offset = atEnd ? 0 : (state.mix.offset || 0) + (ctx.currentTime - state.mix.startCtx);
    }
    state.mix.sources.forEach((s) => { try { s.stop(); } catch (_) {} });
    state.mix.sources = [];
    state.mix.playing = false;
    window.clearInterval(state.mix.timer);
    state.mix.timer = 0;
    const btn = $("#mixPlay");
    if (btn) { btn.textContent = "▶"; btn.classList.remove("on"); }
  }

  function stopMixer(reset = false) {
    pauseMixer(true);
    if (reset) {
      state.mix.offset = 0;
      updateMixerTime(0, 0);
    }
  }

  function encodeWav(left, right, sampleRate = 44100) {
    const frames = Math.min(left.length, right.length);
    const buffer = new ArrayBuffer(44 + frames * 4);
    const v = new DataView(buffer);
    const ws = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    ws(0, "RIFF"); v.setUint32(4, 36 + frames * 4, true); ws(8, "WAVE");
    ws(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true);
    v.setUint16(22, 2, true); v.setUint32(24, sampleRate, true);
    v.setUint32(28, sampleRate * 4, true); v.setUint16(32, 4, true); v.setUint16(34, 16, true);
    ws(36, "data"); v.setUint32(40, frames * 4, true);
    let o = 44;
    for (let i = 0; i < frames; i++) {
      const l = Math.max(-1, Math.min(1, left[i]));
      const r = Math.max(-1, Math.min(1, right[i]));
      v.setInt16(o, l < 0 ? l * 0x8000 : l * 0x7fff, true); o += 2;
      v.setInt16(o, r < 0 ? r * 0x8000 : r * 0x7fff, true); o += 2;
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  async function downloadMix() {
    try {
      await ensureMixBuffers();
      if (state.midiMix.size) await ensureMidiTrackBuffers();
      const bufs = state.mix.buffers;
      let frames = 0;
      Object.values(bufs).forEach((b) => { frames = Math.max(frames, b.length); });
      Object.values(state.midiBuffers).forEach((b) => { frames = Math.max(frames, b.length); });
      const rate = state.mix.rate || state.mix.ctx?.sampleRate || 44100;
      if (state.result?.duration) frames = Math.min(frames, Math.round(state.result.duration * rate));
      if (!frames) throw new Error("Нет стемов для микса");
      const left = new Float32Array(frames), right = new Float32Array(frames);
      Object.entries(bufs).forEach(([name, buf]) => {
        const g = _stemGain(name);
        if (!g) return;
        const l = buf.getChannelData(0), r = buf.numberOfChannels > 1 ? buf.getChannelData(1) : l;
        for (let i = 0; i < buf.length; i++) { left[i] += l[i] * g; right[i] += r[i] * g; }
      });
      const midiGainValue = Number($("#mixMidiGain").value) / 100;
      state.midiMix.forEach((idx) => {
        const buf = state.midiBuffers[idx];
        if (!buf || !midiGainValue) return;
        const l = buf.getChannelData(0);
        const r = buf.numberOfChannels > 1 ? buf.getChannelData(1) : l;
        for (let i = 0; i < buf.length && i < frames; i++) {
          left[i] += l[i] * midiGainValue;
          right[i] += r[i] * midiGainValue;
        }
      });
      let peak = 0;
      for (let i = 0; i < frames; i++) peak = Math.max(peak, Math.abs(left[i]), Math.abs(right[i]));
      if (peak > 0.95) {
        const s = 0.95 / peak;
        for (let i = 0; i < frames; i++) { left[i] *= s; right[i] *= s; }
      }
      const name = state.midiMix.size ? "lad_mix_with_midi.wav" : "lad_minus.wav";
      const url = URL.createObjectURL(encodeWav(left, right, state.mix.rate || state.mix.ctx?.sampleRate || 44100));
      const a = document.createElement("a");
      a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      $("#mixStatus").textContent = tr("Микс готов: ", "Mix ready: ") + name;
    } catch (err) {
      $("#mixStatus").textContent = err.message || String(err);
      toast(tr("Не удалось собрать микс: ", "Could not build the mix: ") + (err.message || err), true);
    }
  }

  function applyStemPreset(name) {
    const rows = [...document.querySelectorAll("#mixStems .mix-stem")];
    rows.forEach((row) => {
      const stem = row.dataset.stem;
      let on = true;
      if (name === "no_vocals") on = stem !== "vocals";
      if (name === "no_bass") on = stem !== "bass";
      if (name === "no_guitar") {
        if (rows.some((r) => r.dataset.stem === "guitar")) on = stem !== "guitar";
        else on = stem !== "other";
      }
      row.querySelector("[data-mute]").checked = on;
    });
    applyMixerGains();
  }

  function playTrackNow(idx) {
    if (!state.api || !state.tracks[idx]) return;
    state.tracks.forEach((tr, j) => {
      try { state.api.changeTrackSolo([tr], j === idx); } catch (_) {}
    });
    state.solo = new Set([idx]);
    document.querySelectorAll("#trackMixer .mix-row").forEach((row, j) => {
      const b = row.querySelector(".mix-btn.solo");
      if (b) b.classList.toggle("on", j === idx);
    });
    try { state.api.play(); } catch (e) { toast("MIDI-плеер ещё загружается", true); }
  }

  function playTrack(idx) {
    if (state.playbackMode !== "midi") {
      state.playbackMode = "midi";
      $("#playbackMode").value = "midi";
      state.pendingSolo = idx;
      switchPlaybackMode("midi");
    } else {
      playTrackNow(idx);
    }
  }

  function switchPlaybackMode(mode) {
    if (!state.currentTex) return;
    if (mode === "original" && !state.result?.files?.audio) {
      toast("Для этого результата нет оригинального аудио", true);
      $("#playbackMode").value = "midi";
      return;
    }
    state.playbackMode = mode;
    pauseMixer();
    if (mode === "midi") {
      const media = $("#originalAudio");
      if (media) media.pause();
    }
    if (state.api) {
      try { state.api.stop(); } catch (_) {}
      try { state.api.destroy(); } catch (_) {}
      state.api = null;
    }
    $("#alphaTab").innerHTML = "";
    $("#tabLoading").hidden = false;
    initAlphaTab(state.currentTex);
  }

  function renderLyrics(r) {
    const card = $("#lyricsCard");
    const list = $("#lyricsList");
    if (!card || !list) return;
    const rows = (r.sheet && r.sheet.length)
      ? r.sheet
      : (r.lyrics || []).map((l) => ({ ...l, chord_line: "", section: null }));
    if (!rows.length) {
      card.hidden = true;
      list.innerHTML = "";
      delete list.dataset.active;
      return;
    }
    card.hidden = false;
    const langMap = uiLang === "en"
      ? { ru: "Russian", en: "English", uk: "Ukrainian", de: "German", fr: "French" }
      : { ru: "русский", en: "английский", uk: "украинский", de: "немецкий", fr: "французский" };
    $("#lyricsLang").textContent = r.lyrics_language ? (langMap[r.lyrics_language] || r.lyrics_language) : "";
    $("#downloadLrc").href = r.files.lrc || "#";
    $("#downloadSheet").href = r.files.sheet || "#";
    $("#downloadChordpro").href = r.files.chordpro || "#";
    list.innerHTML = "";
    delete list.dataset.active;
    rows.forEach((line, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "sheet-line";
      b.dataset.index = String(i);
      b.dataset.start = String(line.start);
      b.innerHTML = `<span class="sheet-chords">${escapeHtml(line.chord_line || "")}</span>
        <span class="sheet-text">${escapeHtml(line.text)}</span>`;
      b.addEventListener("click", () => seekTo(line.start));
      list.appendChild(b);
    });
  }

  function syncLyrics(ms) {
    if (!state.result?.lyrics?.length) return;
    const t = Math.max(0, (Number(ms) || 0) / 1000);
    const lines = (state.result.sheet && state.result.sheet.length)
      ? state.result.sheet
      : state.result.lyrics;
    let idx = lines.findIndex((l) => t >= l.start && t < l.end);
    if (idx < 0) {
      idx = 0;
      for (let i = 0; i < lines.length; i++) {
        if (lines[i].start <= t) idx = i;
        else break;
      }
    }
    const list = $("#lyricsList");
    const rows = list.querySelectorAll(".sheet-line");
    if (!rows.length || list.dataset.active === String(idx)) return;
    list.dataset.active = String(idx);
    rows.forEach((row) => row.classList.remove("playing"));
    const row = rows[idx];
    if (!row) return;
    row.classList.add("playing");
    const top = row.offsetTop - list.clientHeight / 2 + row.clientHeight / 2;
    list.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
  }

  function syncChordCursor(ms) {
    if (!state.result) return;
    const t = Math.max(0, (Number(ms) || 0) / 1000);
    const bars = state.result.bars || [];
    const sections = state.result.sections || [];
    const events = (state.result.chords && state.result.chords.length)
      ? state.result.chords
      : bars.map((b) => ({ start: b.start, end: b.end, label: b.chord, degree: b.degree }));
    if (!events.length) return;
    let idx = events.findIndex((c) => t >= c.start && t < c.end);
    if (idx < 0) idx = t < events[0].start ? 0 : events.length - 1;
    const ribbon = $("#chordRibbon");
    const cells = ribbon.querySelectorAll(".chord-cell");
    if (!cells.length) return;
    const c = events[idx];
    const badge = $("#nowChord");
    if (badge) badge.querySelector("b").textContent = c.label || "—";
    if (ribbon.dataset.active === String(idx)) return;
    ribbon.dataset.active = String(idx);
    cells.forEach((cell) => cell.classList.remove("playing"));
    const cell = cells[idx];
    if (!cell) return;
    cell.classList.add("playing");
    const left = cell.offsetLeft - ribbon.clientWidth / 2 + cell.clientWidth / 2;
    ribbon.scrollTo({ left: Math.max(0, left), behavior: "smooth" });
  }

  function seekTo(sec) {
    if (!state.api) return;
    try {
      state.api.timePosition = Math.round(sec * 1000);
      updateTime(sec * 1000);
      syncChordCursor(sec * 1000);
      syncLyrics(sec * 1000);
      $("#chordRibbon").querySelectorAll(".chord-cell").forEach((el) => {
        el.style.outline = "";
      });
      const cell = [...$("#chordRibbon").querySelectorAll(".chord-cell")].find((el) => Math.abs(parseFloat(el.dataset.time) - sec) < 0.02);
      if (cell) cell.style.outline = "1px solid var(--amber)";
    } catch (e) { console.error(e); }
  }

  $("#playBtn").addEventListener("click", () => {
    if (!state.api) return;
    stopBacking();
    pauseMixer();
    try { state.api.playPause(); } catch (e) { toast("Плеер ещё загружается", true); }
  });

  $("#mixPlay").addEventListener("click", toggleMixPlay);
  $("#backingPlay").addEventListener("click", toggleBacking);
  $("#backingDownload").addEventListener("click", downloadBacking);
  $("#backingStyle").addEventListener("change", () => { backingChanged(); updateBackingSearch(); });
  $("#backingTempo").addEventListener("input", backingChanged);
  $("#backingBars").addEventListener("change", backingChanged);
  $("#backingUseSong").addEventListener("change", backingChanged);
  ["#backingLoop", "#backingCountIn", "#backingClick"].forEach((sel) => {
    $(sel).addEventListener("change", () => {
      if (sel === "#backingLoop" && state.backing.playing && !$(sel).checked) {
        state.backing.offset = 0;
      }
    });
  });
  $("#mixDownload").addEventListener("click", downloadMix);
  $("#mixMidiGain").addEventListener("input", applyMixerGains);
  $("#mixMidi").addEventListener("change", (e) => {
    setMidiMixAll(e.target.checked);
    applyMixerGains();
  });
  document.querySelectorAll("#mixPresets [data-preset], .mix-presets [data-preset]").forEach((b) => {
    b.addEventListener("click", () => applyStemPreset(b.dataset.preset));
  });

  document.addEventListener("keydown", (e) => {
    if (!state.api || $("#resultView").hidden) return;
    if (e.target.closest("input,select,textarea,button")) return;
    if (e.code === "Space") {
      e.preventDefault();
      state.api.playPause();
    } else if (e.code === "ArrowLeft" || e.code === "ArrowRight") {
      e.preventDefault();
      const delta = e.code === "ArrowLeft" ? -5000 : 5000;
      const next = Math.max(0, Math.min((state.duration || 0) * 1000, state.api.timePosition + delta));
      state.api.timePosition = next;
      updateTime(next);
      syncChordCursor(next);
    }
  });

  $("#playbackMode").addEventListener("change", (e) => switchPlaybackMode(e.target.value));

  $("#layoutSelect").addEventListener("change", (e) => {
    state.layout = e.target.value;
    if (!state.api) return;
    state.api.settings.display.layoutMode = state.layout;
    state.api.settings.player.scrollMode = state.layout === "horizontal"
      ? alphaTab.ScrollMode.Smooth : alphaTab.ScrollMode.OffScreen;
    state.api.updateSettings();
    state.api.render();
  });

  $("#zoomRange").addEventListener("input", (e) => {
    state.zoom = Number(e.target.value) / 100;
    if (!state.api) return;
    state.api.settings.display.scale = state.zoom;
    state.api.updateSettings();
    state.api.render();
  });

  $("#gpFileInput").addEventListener("change", async (e) => {
    const f = e.target.files[0];
    if (!f || !state.api) return;
    try {
      const buf = await f.arrayBuffer();
      state.api.load(buf);
      $("#resultKicker").textContent = "Guitar Pro файл";
      $("#songTitle").textContent = f.name.replace(/\.[^.]+$/, "");
      $("#songArtist").textContent = "локальный файл · рендер alphaTab";
      toast("Guitar Pro файл открыт в просмотрщике");
    } catch (err) {
      toast(`Не удалось открыть файл: ${err.message}`, true);
    }
    e.target.value = "";
  });

  // ------------------------------------------------------------------ restore
  const hashJob = new URLSearchParams(location.hash.slice(1)).get("job");
  if (hashJob) {
    state.jobId = hashJob;
    document.body.classList.add("focus-mode");
    $("#uploadView").hidden = true;
    $("#progressPanel").hidden = false;
    $("#progressTitle").textContent = "Восстанавливаем разбор";
    fetch(`/api/jobs/${hashJob}`).then((r) => r.json()).then((job) => {
      if (job.status === "done") loadResult();
      else if (job.status === "error") showError(job.error || "Задача завершилась ошибкой");
      else pollJob();
    }).catch(() => {});
  }
})();
