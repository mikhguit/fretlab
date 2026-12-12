# LAD — локальный разбор песен для гитаристов

[English](README.md) · [Русский](README.ru.md)

**LAD** принимает аудиофайл и собирает из него то, что нужно гитаристу: тональность,
аккорды по тактам, ступени, MIDI-транскрипцию и многодорожечную табулатуру в духе
Guitar Pro — ритм-гитара, соло, бас и барабаны. Всё считается локально на Mac;
аудио никуда не отправляется.

![Главная LAD](docs/img/home.png)

## Что уже работает

- **Аккорды и гармония** — BTC (170 аккордов, Harte-нотация), определение тональности,
  римские ступени (`i`, `VI`, `V7`), подсказка капо, аккорды по тактам.
- **Разделение на инструменты** — Demucs `htdemucs` (4 стема) и `htdemucs_6s`
  (гитара, пиано, бас, барабаны, вокал, остальное).
- **Транскрипция** — Basic Pitch (ONNX) для гитары/баса/мелодии; pyin как DSP-резерв.
- **Доли и такты** — BeatThis (ISMIR 2024, MIT): устойчивые доли и сильные доли;
  librosa остаётся fallback.
- **Барабаны** — ADTOF (опционально, research/non-commercial): бочка, снейр, том,
  хэт, крэш; onset-эвристика — fallback.
- **MuScriptor (NeuralNote v2 engine)** — опциональный multi-instrument режим
  (`notes=muscriptor`, `drums=muscriptor`): гитара, бас, барабаны и вокал из микса.
  Строится отдельная полифоническая дорожка **Guitar (transcription)** + соло/бас.
  Модели **small/medium**, CC BY-NC 4.0 (research/non-commercial), не включены
  в дефолтный пайплайн. Рядом с результатом можно скачать сырой `muscriptor.mid`.
  Локально: `vendor/muscriptor/muscriptor_bench` + `models/muscriptor/*.gguf`.

  ![MuScriptor: пять партий](docs/img/muscriptor_tabs.png)
- **Табы** — раскладка нот по струнам (Viterbi), аккордовые формы, штрих ритм-гитары,
  барабанная партия, диаграммы аккордов.
- **Просмотр и экспорт** — alphaTab: табы + ноты + плеер + импорт Guitar Pro;
  скачивание MIDI, MusicXML (Guitar Pro / MuseScore), alphaTex, карты аккордов и стемов.
- **MIDI-плеер по партиям** — режим «Оригинал / MIDI»: в MIDI-режиме каждая
  дорожка (ритм, соло, бас, барабаны) играется синтезатором отдельно, M/S работают.
- **Стемы сразу** — Demucs раскладывает трек на drums/bass/other/vocals (+guitar/piano
  в 6s); каждый стем можно послушать и отключить в микшере.
- **Единый микшер** — MIDI-партии и стемы Demucs в одной панели: M/S для синтезатора,
  чекбоксы стемов, «MIDI (все партии)», пресеты минусовок и скачивание WAV.
  Например, все MIDI + только вокал — одним набором галочек.
- **Режим «Лента»** — горизонтальная партитура с плавной прокруткой; курсор
  с подсветкой аккорда следует вправо. «Страницы» переключаются в тулбаре.
- **Оригинал синхронизирован с табами** — плеер играет ваш микс, курсор alphaTab
  следует по аккордам (включая смены внутри такта), лента аккордов подсвечивает
  текущее событие и прокручивается вместе с ним; отдельный WAV можно скачать.
- **Текст песни** — faster-whisper (small) на vocals-стеме: строки с таймкодами,
  LRC/SRT, подсветка текущей строки и клик по строке для перемотки.
  Модель выбирается в UI: base / small / medium / large-v3-turbo.
- **Текст + аккорды** — автоматическая chord sheet в духе Ultimate Guitar:
  аккорды над словами, экспорт TXT и ChordPro (.cho).
- **Правка текста** — кнопка «Исправить»: сохранить исправленные строки и
  пересобрать аккорды/экспорт без повторного анализа.
- **Поиск известных песен** — поле «название или исполнитель» в карточке источников:
  deep links на UG, Songsterr, Chordify, AmDm и др. без скрапинга.
- **Известные песни** — ссылки на Ultimate Guitar, Songsterr, Chordify, Hooktheory,
  AmDm, Muzland, Tunebat, Musicnotes. Сервис не копирует чужие табы, а ведёт в каталоги.
- **Свой Guitar Pro файл** — кнопка «Открыть свой Guitar Pro файл» в панели табов.

![Разбор трека](docs/img/result.png)

Ниже — та же партитура крупнее: четыре дорожки, диаграммы аккордов, табы и ноты.

![Табы и партии](docs/img/tab.png)

Во время воспроизведения курсор идёт по аккордам партитуры, а текущее событие
подсвечивается в ленте:

![Playhead](docs/img/playhead.png)

Микшер стемов: отключайте партии, делайте минусовки и подмешивайте MIDI:

![Микшер стемов](docs/img/mixer.png)

Пресеты качества — «Черновик», «Быстро», «Баланс», «Максимум»; модели спрятаны
в «Дополнительно»:

![Пресеты](docs/img/presets.png)

## Быстрый старт

Интерфейс переключается между **RU** и **EN** в шапке.

Нужны macOS (проверено на M1 Pro, 16 ГБ), Python 3.12 и [uv](https://docs.astral.sh/uv/).

```bash
cd fretlab
./install.sh          # создаст .venv и поставит зависимости
./run.sh              # http://127.0.0.1:8000
```

Если `uv` нет:

```bash
brew install uv
# или python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
```

Первый запуск скачивает веса (около 700 МБ): BTC-аккорды, Demucs, BeatThis,
ONNX-модель Basic Pitch и Whisper small. Дальше всё работает офлайн.
Для быстрого старта можно выбрать `base`, для максимума — `large-v3-turbo`:

```bash
LAD_WHISPER_MODEL=base ./run.sh
# или в интерфейсе: «Модель текста» → large-v3-turbo
``` Кэши лежат в `models/`, аудио и результаты — в `data/jobs/`.

### Опционально: ADTOF

ADTOF даёт заметно более музыкальные барабаны, но его веса распространяются
под **CC BY-NC-SA 4.0** (research/non-commercial), поэтому они не входят
в базовую установку. Если нужен ADTOF:

```bash
source .venv/bin/activate
uv pip install -r requirements-adtof.txt
./run.sh
```

После этого `drums=auto` включает ADTOF, а в результате появляется
предупреждение о лицензии. Для коммерческого продукта нужен другой движок
или отдельная договорённость.

### Демо

На главной нажмите **«Посмотреть на демо»** — это синтезированный трек
`web/demo/brighter_days.wav` (40 секунд, Am–F–C–G), на котором видно все четыре партии.

## Как это устроено

```
audio ──► decode (ffmpeg/librosa)
      ├─► beats + key + BTC chords ──────────────► гармония по тактам
      ├─► Demucs stems ──► Basic Pitch / pyin ───► ноты гитары, баса, мелодии
      │                 └► onset-анализ ─────────► барабаны
      └─► fret assignment + chord voicings ──────► alphaTex + MIDI + JSON
```

Ключевые решения:

- **BTC** (`puar-playground/btc-chord`, revision `d436f2f`, MIT) — 170 классов,
  CPU быстрее реального времени; на 12-секундном тесте 0,67 с.
- **Basic Pitch** (Spotify, Apache-2.0, ONNX 0.2 МБ) — полифоническая транскрипция;
  на 6-секундном тесте 0,59 с.
- **Demucs 4.1** (MIT) — `htdemucs`/`htdemucs_6s`; 15 секунд аудио разделяются за ~6,5 с
  на CPU M1 Pro.
- **alphaTab 1.9** (MPL-2.0) — рендер табов/нот, барабаны, плеер, импорт GP3–GP7.
- **Fret assignment** — Viterbi по струнам/ладам с штрафами за растяжку и скачки руки;
  аккордовые аппликатуры — курируемые открытые/баррэ-формы + автопоиск.
- **Ритм-гитара** — аккордовые формы выбираются с учётом предыдущей позиции;
  рисунок боя подстраивается под onset-огибающую гитарного стема.
- **Бас** — гибрид: реальные низкие ноты + аккордовый каркас по корням/квинтам/октавам
  там, где транскрипция растеряла ноты.
- **Cyrillic-safe экспорт** — MIDI-метаданные транслитерируются (MIDI исторически
  latin-1), MusicXML/alphaTex пишутся в UTF-8.

### Замеры на этом Mac

| Шаг | Аудио | Время |
|---|---|---|
| BTC, 170 аккордов | 12 с | 0,67 с |
| BeatThis final0 | 40 с | 0,67 с |
| ADTOF (опционально) | 40 с | 1,22 с |
| Whisper base (текст) | 59 с | 11,3 с |
| Whisper small (кэш) | 59 с | 12,5 с |
| Basic Pitch | 6 с | 0,59 с |
| Demucs `htdemucs` | 15 с | 6,5 с (с загрузкой модели) |
| Полный разбор демо, 4 стема | 40 с | ~19 с |
| Полный разбор демо, 6 стемов | 40 с | ~42 с |
| Полный разбор CC0-джаза, 4 стема | 60 с | ~25 с |

## API

| Метод | Назначение |
|---|---|
| `POST /api/analyze` | multipart: `file`, `stems`, `beats`, `chords`, `notes`, `drums`, `lyrics`, `lyrics_language`, `lyrics_model`, `tuning`, `difficulty`, `capo`, `max_seconds`, `title`, `artist` |
| `POST /api/demo` | разобрать встроенное демо |
| `GET /api/jobs/{id}` | статус, прогресс, стадия |
| `GET /api/jobs/{id}/result` | полный JSON + ссылки на файлы |
| `PUT /api/jobs/{id}/lyrics` | сохранить исправленный текст и пересобрать sheet/LRC/SRT |
| `GET /api/jobs/{id}/file/{alphatex|midi|musicxml|chords|audio|stems|lrc|srt|sheet|chordpro}` | скачивание |
| `GET /api/jobs/{id}/stem/{drums|bass|other|vocals|guitar|piano}` | отдельный стем |
| `GET /api/health` | какие движки реально доступны |
| `GET /api/sources?q=...` | ссылки на каталоги табов/аккордов |

Пример:

```bash
curl -F "file=@song.mp3" -F "stems=htdemucs_6s" -F "max_seconds=90" \
  http://127.0.0.1:8000/api/analyze
```

## Структура

```
app/
  main.py               FastAPI, API, статика
  jobs.py               фоновые задачи и job.json
  theory.py             Harte-аккорды, тональность, ступени, капо
  analysis/
    pipeline.py         оркестрация
    beats.py            BeatThis/librosa, темп, доли, такты
    beatthis.py         нейросетевые доли (MIT)
    chords.py           BTC + DSP-резерв
    stems.py            Demucs + HPSS-резерв
    adtof_drums.py      ADTOF (опционально) + onset-резерв
    transcribe.py       Basic Pitch + pyin
    drums.py            onset-эвристика
    structure.py        повторяющиеся фразы A/B/C
  tab/
    fretboard.py        строи, аппликатуры, Viterbi
    render.py           alphaTex, MIDI, chord chart
web/
  index.html, static/   интерфейс, alphaTab, шрифты
  demo/                 демо-трек
docs/
  RESEARCH.md           обзор инструментов, моделей, данных и лицензий
tests/                  19 быстрых тестов
```

## Ограничения

- Табы из аудио — **приближение**, а не официальная транскрипция. Сложные соло,
  бэнды, теппинг и акустические нюансы теряются.
- Разделение Demucs не идеально: гитара может «протекать» в other/вокал.
- Барабаны — ADTOF, если установлен, иначе onset-эвристика; паттерн может быть беднее оригинала.
- Темп считается постоянным, размер — 4/4 (3/4 поддержан частично).
- Бесплатные модели и датасеты имеют разные лицензии; перед коммерческим
  использованием проверьте `docs/RESEARCH.md`.
- **Текст** распознаётся по вокалу и может ошибаться: музыка, бэк-вокал и эффекты
  ухудшают ASR; `base` быстрый, `small` точнее.
- **Микшер** работает в браузере: стемы Demucs и MIDI-синтез не проходят через сервер,
  поэтому скачивание минусовки требует открытой вкладки.
- **MuScriptor** — сильнее Basic Pitch (multi-instrument, 2026), но модель под
  CC BY-NC 4.0 (research/non-commercial). В LAD вынесен в отдельный опциональный
  режим; по умолчанию используется Apache-2.0 Basic Pitch.
- **GP5-экспорта нет**: отдаём MIDI, MusicXML (импортируется Guitar Pro 6+/MuseScore),
  alphaTex; импорт готовых GP-файлов — есть.
- ADTOF — отдельная опциональная зависимость с некоммерческой лицензией.
- Сервис не скачивает табы с Ultimate Guitar/Songsterr и не обходит их защиту.

## Тесты

```bash
source .venv/bin/activate
pytest
```

## Документация

- [RESEARCH.md](docs/RESEARCH.md) — все инструменты, нейромодели, датасеты, сайты,
  лицензии и что именно проверено на этом Mac.
- [NEXT_STEPS.md](docs/NEXT_STEPS.md) — приоритеты, критерии готовности и риски
  следующей стадии.
- [CHANGELOG.md](CHANGELOG.md) — что изменилось в 0.10.0.
- [alphaTab](https://www.alphatab.net/) · [Basic Pitch](https://github.com/spotify/basic-pitch) ·
  [Demucs](https://github.com/adefossez/demucs) · [BTC](https://github.com/jayg996/BTC-ISMIR19)

## Лицензия кода

Код LAD — MIT (см. `LICENSE`). Сторонние модели, шрифты и soundfont сохраняют свои
лицензии; alphaTab — MPL-2.0, Bravura — OFL, soundfont — Apache-2.0.
