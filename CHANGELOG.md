# Changelog

## 0.12.0 — 2026-12-15

- **Capo and tuning fixed** across rhythm, lead, polyphonic guitar, alphaTab,
  MusicXML and GP5; 1-based effective capo in results.
- **Per-part MIDI mixing**: checkboxes for rhythm/lead/guitar/bass/drums, separate
  alphaTab-rendered buffers, mix preview and WAV download with selected MIDI parts.
- **Backing practice tools**: loop, 4-beat count-in, click/metronome.
- **Guitar Pro 5 export** via PyGuitarPro, including tracks, measures, drums,
  tuning and capo; generated on demand for existing results.
- **Localization**: dynamic progress/warnings/toasts and new controls translated.
- 22 tests.

## 0.11.0 — 2026-12-13

- **Practice backing tracks** by style: blues, rock, metal, pop, funk, jazz,
  ballad, reggae; generated locally from the song chords.
- Play in the browser and download **44.1 kHz stereo WAV**.
- Tempo, bar count, “song chords” toggle, and a YouTube search link for external
  backing tracks.
- 20 tests.

## 0.10.0 — 2026-12-13

- **English is the main README**; Russian moved to `README.ru.md`.
- **RU/EN interface switch** in the header; choice persists in localStorage.
- Static UI, presets, result labels, track/engine labels and mixer stems are translated.
- 19 tests.

## 0.9.0 — 2026-12-09

- **Единый микшер**: MIDI-партии и стемы Demucs в одной панели.
- **«MIDI (все партии)» + любой стем**, например все MIDI + вокал;
  пресеты минусовок и скачивание микса.
- **Режим «Лента» по умолчанию**: плавная прокрутка, курсор с подсветкой
  аккорда идёт вправо; переключение на «Страницы» осталось.
- 19 тестов.

## 0.8.0 — 2026-12-08

- **Простые пресеты качества**: «Черновик», «Быстро», «Баланс», «Максимум».
- Все модели и тонкие настройки убраны в свёрнутое «Дополнительно».
- «Максимум»: MuScriptor medium + барабаны MuScriptor + 6 стемов + Whisper large-v3-turbo.
- 19 тестов.

## 0.7.0 — 2026-12-08

- **MuScriptor multi-instrument** теперь строит отдельную полифоническую
  дорожку **Guitar (transcription)** (665 нот на «05 Бытуха»), а не только соло.
- Соло из MuScriptor стало плотнее (84 ноты вместо 22); бас больше не уходит
  в гибрид при наличии нот MuScriptor (135 нот).
- **MuScriptor small/medium** — выбор модели; medium 590 МБ для максимума.
- Сырой `muscriptor.mid` + JSON.
- 19 тестов.

## 0.6.0 — 2026-12-08

- **MuScriptor (NeuralNote v2 engine)** — опциональный multi-instrument режим:
  `notes=muscriptor`, `drums=muscriptor`; гитара/бас/барабаны/вокал из микса.
  Тест на «05 Бытуха»: 1143 ноты за 49,3 с CPU, 665 guitar / 294 drums / 135 bass / 49 voice.
- **Сырой MuScriptor MIDI** — скачивание `muscriptor.mid` и JSON notes.
- Модель small 200 МБ, **CC BY-NC 4.0**, не входит в дефолтный пайплайн.
- 18 тестов.

## 0.5.0 — 2026-12-08

- **Микшер стемов в браузере**: чекбоксы и громкость по Demucs-стемам,
  пресеты «минус вокала/баса/гитары», play/pause и скачивание WAV.
- **Подмешивание MIDI**: alphaTab audio export рендерит партитуру в аудио,
  MIDI-дорожка микшируется со стемами с отдельной громкостью.
- **NeuralNote v2 / MuScriptor** — исследован standalone; движок MuScriptor
  позже интегрирован опционально в 0.6.0.
- 18 тестов.

## 0.4.0 — 2026-12-08

- **MIDI-плеер по партиям**: переключатель «Оригинал / MIDI», M/S в MIDI-режиме,
  кнопка ▶ у каждой дорожки — слушать только её.
- **Стемы Demucs сразу**: карточка с плеерами drums/bass/other/vocals
  (+guitar/piano в 6s), API `/stem/{name}`.
- **Выбор модели текста**: base / small / medium / large-v3-turbo; default small.
- 18 тестов.

## 0.3.1 — 2026-12-08

- **Редактирование текста**: кнопка «Исправить» в карточке «Текст с аккордами»,
  сохранение на сервере, автоматическая пересборка chord sheet, LRC/SRT/TXT/CHO.
- Исправлена подсветка строки в паузах между вокалом.
- 18 тестов.

## 0.3.0 — 2026-12-08

- **Распознавание текста** через faster-whisper (base, CPU int8) на vocals-стеме.
- **Текст + аккорды**: chord sheet с аккордами над словами, активная строка,
  клик для перемотки.
- Экспорт **LRC, SRT, TXT, ChordPro (.cho)**.
- Язык текста: auto/ru/en/uk; модель можно заменить на `small`.
- 17 тестов.

## 0.2.2 — 2026-12-07

- **Playhead по аккордам**: курсор на стане охватывает текущий аккорд, а не весь такт;
  при смене аккорда внутри такта он переезжает.
- Лента аккордов переведена на **события BTC** (а не такты), с бейджем «аккорд»
  и подсветкой текущего события.
- В табы добавлены `{ch}`-метки на каждую смену аккорда, включая середину такта.

## 0.2.1 — 2026-12-07

- **Playhead**: курсор alphaTab следует за оригинальным аудио, автоматически
  прокручивает партитуру; активный такт подсвечивается в ленте аккордов.
- **Дружелюбные ошибки**: `UnicodeEncodeError` больше не показывается сырым текстом.
- **Space** — play/pause, **←/→** — перемотка на 5 секунд.
- Cache-busting статики (`?v=0.2.1`), чтобы браузер не держал старый JS.
- Повторный разбор «05 Бытуха» завершён; MIDI/MusicXML доступны.

## 0.2.0 — 2026-12-07

- **BeatThis** (MIT): нейросетевые доли/сильные доли, 0,67 с на 40 с; librosa fallback.
- **ADTOF** (опционально, CC BY-NC-SA 4.0): 5 классов барабанов, 1,22 с на 40 с;
  onset-эвристика как fallback.
- **Гибридный бас**: реальные низкие ноты + аккордовый каркас.
- **Оригинальный трек синхронизирован с табами** через alphaTab external media:
  курсор следует за аудио, play/pause/seeking работают.
- **Поиск известных песен** по названию/исполнителю в карточке источников.
- **MusicXML 4.0** с табами и percussion clef.
- **Исправлен Cyrillic bug**: MIDI-метаданные транслитерируются, реальный трек
  с именем «05 Бытуха» больше не падает на latin-1.
- 16 тестов.

## 0.1.0 — 2026-12-07

- MVP: BTC 170, Demucs 4/6, Basic Pitch ONNX, onset-барабаны, alphaTab,
  аккорды/тональность/ступени, MIDI/alphaTex, импорт Guitar Pro.
