# LAD: инструменты, нейромодели и источники данных

**Дата:** 7 декабря 2026  
**Железо:** MacBook Pro 18,1, Apple M1 Pro (10 ядер), 16 ГБ RAM, macOS 26.7.3  
**Среда:** Python 3.12.16 (uv), 21 ГБ свободно на диске  
**Задача:** аудио → аккорды/гармония → MIDI/табы для гитары, баса и барабанов,
с визуализацией в духе Guitar Pro и локальным запуском.

---

## 0. Краткий вывод

Готовой открытой модели «аудио → многодорожечная гитарная табулатура» в 2026 году
нет. Причина не в отсутствии нейросетей, а в том, что табулатура — это не только
высоты нот, но и **выбор струны/лада**, а он неоднозначен: одну и ту же ноту можно
сыграть в 5–7 местах грифа. Модели транскрипции дают MIDI, а не аппликатуру.

Рабочая схема — конвейер из четырёх независимых слоёв:

| Слой | Рекомендация | Лицензия | Почему |
|---|---|---|---|
| Доли/такты | **BeatThis** (final0) | MIT | 0,67 с на 40 с; сильные доли заметно устойчивее librosa |
| Аккорды | **BTC** (Bi-directional Transformer, 170 классов) | MIT | Лучшее соотношение качества/скорости на CPU; 0,67 с на 12 с аудио |
| Стемы | **Demucs 4** (`htdemucs`, `htdemucs_6s`) | MIT | 4/6 источников, включая гитару и пиано; ~6,5 с на 15 с аудио |
| Ноты | **Basic Pitch** (ONNX) | Apache-2.0 | 0,2 МБ модель, полифония, быстрый CPU-инференс |
| Текст | **faster-whisper small** | MIT | 12,5 с на 59 с (кэш); LRC/SRT + chord sheet |
| Табы | **alphaTab 1.9** | MPL-2.0 | Табы + ноты + барабаны + плеер + импорт Guitar Pro в браузере |
| Экспорт | MIDI (mido), alphaTex, JSON | — | Универсально; alphaTex открывается в alphaTab, MIDI — в любой DAW |

Что **не** стоит делать в MVP:

- тащить **YourMT3+** (GPL-3.0) и **MT3** (JAX/T5X) ради multi-instrument —
  они сильнее, но тяжёлые и усложняют лицензирование/установку;
- пытаться получить табы напрямую из аудио одной моделью — надёжных открытых
  моделей для микса нет;
- скрапить Ultimate Guitar/Songsterr — это нарушает ToS и авторские права;
- обещать «точную транскрипцию»: это приближение, которое нужно проверять на слух.

Для известных песен правильная стратегия — **не база табов внутри сервиса**, а:
1) анализ **своего** аудиофайла; 2) импорт **своего** Guitar Pro файла;
3) ссылки на легальные каталоги (UG, Songsterr, Musicnotes) без копирования контента.

---

## 1. Как проверялось

Всё, что помечено «проверено», реально запускалось на этом Mac в виртуальном
окружении проекта:

- BTC `puar-playground/btc-chord`, revision `d436f2f664f5107cd987774279b8ce171846e376`
  (transformers remote code, PyTorch 2.15 CPU);
- Basic Pitch 0.4.0, модель `nmp.onnx` (ONNX Runtime 1.32);
- Demucs 4.1.0, `htdemucs` и `htdemucs_6s` (PyTorch CPU);
- alphaTab 1.9.0 (Chrome headless + Playwright);
- полный пайплайн на синтетическом демо (40 с) и CC0-записи King Oliver
  «Dippermouth Blues» (1923, 60-секундный фрагмент, archive.org, CC0).

Замеры:

| Операция | Вход | Время | Пик RAM |
|---|---|---|---|
| BTC `predict` | 12 с, синтетические аккорды | 0,67 с | — |
| Basic Pitch `predict` | 6 с, синтетическая гитара | 0,59 с | — |
| BeatThis `final0` | 40 с | 0,67 с | — |
| faster-whisper small | 59 с вокала | 12,5 с (кэш) | — |
| ADTOF-pytorch | 40 с | 1,22 с | — |
| Demucs `htdemucs` | 15 с, стерео | 6,5 с | 1,82 ГБ |
| Полный разбор демо, 4 стема | 40 с | ~19 с | — |
| Полный разбор демо, 6 стемов | 40 с | ~42 с | — |
| Полный разбор CC0-джаза, 4 стема | 60 с | ~25 с | — |

Вывод: **16 ГБ достаточно** для 4-стемового режима и 3–4-минутных песен; 6-стемовый
режим на длинных треках лучше ограничивать по времени или запускать на ночь.
MPS (Metal) доступен, но BTC на MPS медленнее CPU, а Demucs стабильнее на CPU;
поэтому сервис по умолчанию использует CPU.

---

## 2. Распознавание аккордов

### 2.1 BTC — основной выбор

- **Что:** Bi-directional Transformer for Chord Recognition, Park et al., ISMIR 2019.
- **Выход:** Harte-нотация (`C:maj7`, `A:min`, `F#:hdim7`, `N`), 170 классов
  в large-vocabulary версии или 25 классов в малой.
- **Лицензия:** MIT (оригинал и HF-упаковка).
- **Локально:** PyTorch, ~12 МБ весов, CPU. На 12-секундном тесте 0,67 с;
  на полной песне — секунды.
- **Плюсы:** современное качество, крупный словарь, не требует GPU, есть готовый
  `from_pretrained` + `predict`, Harte сразу пригоден для функционального анализа.
- **Минусы:** модель обучалась на сравнительно узком наборе жанров; на джазе/модальной
  музыке ошибается; не даёт уверенности по кадрам (в HF-обёртке — только сегменты).

Ссылки: [GitHub](https://github.com/jayg996/BTC-ISMIR19),
[HuggingFace](https://huggingface.co/puar-playground/btc-chord).

### 2.2 ChordMini / ChordNet

- **Что:** открытый проект [ptnghia-j/ChordMini](https://github.com/ptnghia-j/ChordMini):
  распознавание аккордов, бит-трекинг, текст, web-UI.
- **Модель:** ChordNet «2E1D» (частотный + временной энкодеры, ~2,3 млн параметров),
  170 классов, MIT.
- **Локально:** есть ONNX-экспорт (`musetric/chordmini-onnx`, 17 МБ) для WebGPU/ONNX;
  но это **только классификатор**: хост должен сам считать log-CQT 144 бина (librosa),
  нарезать окна 108 кадров и сглаживать. Готового «audio → chords» wheel нет.
- **Когда брать:** если нужен браузерный/edge-инференс или более лёгкая модель,
  чем BTC; для серверного MVP BTC проще.

### 2.3 Классические и исследовательские варианты

| Инструмент | Лицензия | Состояние | Вердикт |
|---|---|---|---|
| [madmom](https://github.com/CPJKU/madmom) CNN chord | BSD для кода, модели CC BY-NC-SA | старый, нет wheel под Python 3.12/arm64 | не для нового сервиса; только research |
| [Chordino / NNLS-Chroma](https://github.com/c4dm/nnls-chroma) | GPL-2.0 | Vamp-плагин, Sonic Annotator | хороший классический baseline, но GPL и отдельная установка |
| [Essentia](https://essentia.upf.edu/) `ChordsDetection`, `KeyExtractor` | AGPL-3.0 | нет mac-arm64 wheel под 3.12 | мощно, но copyleft и сложная сборка |
| Autochord и шаблонные chroma-методы | разное | учебные | только как fallback (реализован в LAD) |
| MERT / music2vec эмбеддинги + классификатор | зависит от весов | research | нужно обучать головастик; не готово |
| Chordify / ChordU / Yalp | proprietary | SaaS | нет публичного API; только ссылки/ручная сверка |

**Вывод:** BTC — лучший готовый локальный вариант. DSP-fallback в LAD (chroma +
шаблоны + Viterbi) нужен не для качества, а чтобы сервис не падал без torch.

---

## 3. Разделение на источники (source separation)

| Модель | Лицензия | Источники | Локально на M1 | Комментарий |
|---|---|---|---|---|
| **Demucs v4 `htdemucs`** | MIT | drums, bass, other, vocals | 6,5 с / 15 с, 1,8 ГБ | лучший баланс качества и простоты |
| **Demucs v4 `htdemucs_6s`** | MIT | + guitar, piano | ~2× медленнее | гитара useful, пиано с артефактами |
| Open-Unmix | MIT | 4 | да | легче, качество ниже |
| Spleeter | MIT | 2/4/5 | да, TensorFlow | устарел, хуже Demucs |
| MDX-Net / UVR модели | разные | 2/4 | да | качество высокое, но зоопарк весов и лицензий |
| BS-RoFormer / Mel-Band RoFormer | код MIT, веса разные | 2/4 | тяжело | SOTA, но не для 16 ГБ в реальном времени |

Для гитарного сервиса `htdemucs_6s` ценен тем, что даёт отдельный `guitar` stem.
На синтетическом демо 6-стемовый режим дал больше bleed, чем 4-стемовый `other`,
поэтому LAD не делает 6s режимом по умолчанию: пользователь выбирает сам.

---

## 4. Транскрипция нот

### 4.1 Basic Pitch — основной выбор

- **Что:** лёгкая instrument-agnostic модель Spotify (ICASSP 2022), polyphonic
  note transcription + pitch bends.
- **Лицензия:** Apache-2.0.
- **Локально:** ONNX-модель 0,2 МБ, ONNX Runtime CPU; 0,59 с на 6 с.
- **Плюсы:** ставится без TensorFlow (через ONNX), работает на 3.12 (с `--no-deps`),
  хорошо ловит одну партию/инструмент.
- **Минусы:** любит обертоны (в LAD добавлен фильтр гармоник), плохо разделяет
  инструменты в миксе, не даёт табы.

Практический рецепт: **сначала Demucs, потом Basic Pitch на каждом стеме отдельно**.
Именно так LAD и делает; на полном миксе качество заметно хуже.

### 4.2 Multi-instrument модели

| Модель | Лицензия | Плюсы | Почему не в MVP |
|---|---|---|---|
| [MT3](https://github.com/magenta/mt3) | Apache-2.0 | multi-instrument, MIDI-like tokens | T5X/JAX, старый стек, тяжёлые чекпоинты |
| [YourMT3+](https://github.com/mimbres/YourMT3) | **GPL-3.0** | сильный multi-instrument, drums/bass/guitar | GPL-3.0 + сложная установка; хороший кандидат на отдельный research-режим |
| [Omnizart](https://pypi.org/project/omnizart/) | MIT | piano, drums, chords, bass, melody в одном | TensorFlow, старые версии Python, заброшен |
| [Transkun](https://github.com/Yujia-Yan/Transkun) | MIT | SOTA piano transcription | только фортепиано |
| Halo / Nemotron 30B (2026) | OpenMDW | LLM-постобработка Basic Pitch | 30B не влезает в 16 ГБ; только сервер/квантование |

### 4.2.1 NeuralNote v2 / MuScriptor

- **NeuralNote v2.2.1** — standalone/VST3/AU для macOS; внутри больше не Basic Pitch,
  а **MuScriptor** от Kyutai/Mirelo (103M–1,4B параметров, multi-instrument,
  MIDI + ноты/табы через MuseScore).
- Модели `small/medium/large`: 210 МБ / 620 МБ / 2,7 ГБ; на M1 Pro GPU
  ориентировочно 3,5× / 1,5× / 0,5× реального времени.
- **Лицензия:** код MuScriptor MIT, **веса CC BY-NC 4.0 + gated-доступ HF**;
  для коммерческого продукта не подходит без отдельной лицензии.
- **Что сделано в LAD:** standalone v2.2.1 скачан/распакован, движок изучен.
  Для серверной интеграции собран `muscriptor.cpp` (CPU), скачан GGUF small
  (200 МБ) и добавлен опциональный режим `notes=muscriptor` / `drums=muscriptor`.
  На «05 Бытуха» (59 с): small — **1143 ноты за 49 с** (1,19× real-time CPU),
  medium — **1246 нот за 105 с** (0,56×); группы medium:
  `clean_electric_guitar` (500), `distorted_electric_guitar` (268),
  `drums` (274), `electric_bass` (139), `voice` (65).
- **Почему не по умолчанию:** CC BY-NC 4.0 (research/non-commercial), 200 МБ
  модель и отдельный бинарник; для коммерческого продукта нужна лицензия.
- **Когда стоит включать:** для максимального multi-instrument качества
  и некоммерческого использования; в UI — «MuScriptor — research».

**Вывод:** для MVP Basic Pitch + Demucs достаточно. YourMT3+/MuScriptor —
следующий шаг, если появится GPU/сервер и готовность принять лицензии.

### 4.4 Текст песни (ASR)

- **faster-whisper 1.2.1** (MIT) — CTranslate2-порт Whisper; CPU int8.
  Модель `small` скачивается в `models/whisper`, 59 секунд вокала — **12,5 с**
  после прогрева. `base` быстрее, `medium`/`large-v3-turbo` точнее, но тяжелее;
  выбор есть в UI и через `LAD_WHISPER_MODEL`.
- **openai-whisper** (MIT) — референс, но медленнее на CPU.
- **mlx-whisper** (MIT) — Apple Silicon-ускорение; кандидат на апгрейд.
- **WhisperX / stable-ts** — word-level alignment; для караоке-режима.
- **Demucs vocals** обязателен: на полном миксе ASR путает инструменты и вокал.
- Ограничения: музыкальные миксы, реверберация, бэк-вокал, неразборчивый вокал;
  текст — не официальная лирика, а распознавание. Авторские права на текст
  принадлежат правообладателям; LAD не публикует чужие тексты.

**Текст + аккорды.** Строки Whisper сопоставляются с BTC-сегментами по времени;
аккорд ставится над словом пропорционально времени. Экспорт: LRC, SRT, TXT,
ChordPro `.cho`. Это ориентир для игры, а не выверенная транскрипция.

### 4.3 Гитарная специфика

- **TabCNN** (2018) и **FretNet** (2022) работают с **hexaphonic** гитарой
  (отдельный сигнал с каждой струны) или синтетикой; на обычном миксе неприменимы.
- **GuitarSet** (CC BY 4.0) — 360 фрагментов с hexaphonic pickup и аннотациями;
  хорош для обучения fret/string-модели, но не для инференса микса.
- **DadaGP** (26 181 Guitar Pro песня, доступ по запросу) — символический корпус
  для генерации табов, а не аудио-транскрипции.
- Публичные HF-модели `guitar_tab_gpt2_*` — эксперименты на токенах DadaGP;
  качество и лицензии нужно проверять отдельно.

Именно поэтому LAD делает **MIDI → аппликатура** алгоритмически (Viterbi + словарь
аккордовых форм), а не пытается предсказать струну нейросетью.

---

## 5. Барабаны

| Подход | Качество | Сложность | Вердикт |
|---|---|---|---|
| onset + полосы (LAD) | базовое, но играбельное | низкая | MVP |
| ADTOF-pytorch | заметно лучше | средняя (PyTorch) | **интегрирован** |
| ADTOF original | эталон | TF/madmom | не для нового стека |
| Omnizart drums | средне | TF, старый | альтернатива |
| YourMT3+ | сильное | GPL, тяжёлое | research |

LAD классифицирует onset по энергии в полосах 25–120 / 120–500 / 500–2500 / 4500–12000 Гц
и центроиду, затем квантует по 1/16. На синтетике и простом роке этого достаточно,
чтобы увидеть паттерн; на живых записях будут пропуски и лишние хэты.

---

## 6. Темп, доли, структура, тональность

- **BeatThis** (ISMIR 2024, MIT) — интегрирован как основной beat/downbeat tracker:
  `final0`, CPU, 0,67 с на 40 с, 65 долей / 17 сильных долей на демо.
- **librosa** (ISC) — `beat_track`, onset, chroma, HPSS; fallback и вспомогательные
  признаки.
- **madmom** — классика beat/downbeat, но старый стек.
- **All-In-One** — совместный анализ темпа, долей, структуры; research.
- **MSAF** — структура, GPL-совместимость проверить.
- **Тональность:** Krumhansl–Schmuckler по хромаграмме + вес аккордовых длительностей
  (реализовано в `app/theory.py`); Essentia `KeyExtractor` — альтернатива.
- **Структура:** LAD группирует такты в 4/8-тактовые фразы и маркирует повторы A/B/C;
  это не «куплет/припев», а честная навигация.

---

## 7. Табы и рендеринг

| Инструмент | Лицензия | Web | Импорт GP | Табы | Барабаны | Плеер | Вердикт |
|---|---|---|---|---|---|---|---|
| **alphaTab 1.9** | MPL-2.0 | да | GP3–GP7, MusicXML, alphaTex | да | да | да | **выбран** |
| **MusicXML** | открытый стандарт W3C | да | Guitar Pro 6+, MuseScore, Sibelius, Dorico | да | да | нет | **экспорт LAD** |
| VexFlow 5 | MIT | да | нет | рисует ноты, табы вручную | нет | нет | только для кастомного рендера |
| OpenSheetMusicDisplay | BSD-3 | да | MusicXML | нет (ноты) | ограниченно | нет | не для табов |
| MuseScore 4 | GPL-3.0 | нет | MusicXML/GP | да | да | да | отличный редактор/CLI, но не web-виджет |
| TuxGuitar | LGPL-2.1 | Java | GP | да | да | да | desktop-редактор |
| PyGuitarPro | LGPL-3.0 | Python | GP3–GP5 | чтение/запись | да | нет | для серверного GP-экспорта |
| music21 | BSD-3 | Python | MusicXML | нет | ограниченно | нет | анализ/экспорт MusicXML |
| Guitar Pro | proprietary | нет | GP | да | да | да | эталон формата, но не библиотека |

alphaTab — фактически единственный зрелый open-source вариант, который даёт
**табы + ноты + барабаны + плеер + импорт Guitar Pro** в браузере. LAD отдаёт
alphaTex (текстовый формат alphaTab), MIDI и **MusicXML 4.0** — последний
импортируют Guitar Pro 6+, MuseScore, Sibelius, Dorico и DAW. Пользователь
может скачать MIDI/MusicXML или импортировать свой GP-файл.

---

## 8. Аккорды и табы для известных песен: сайты и данные

### 8.1 Каталоги

| Сайт | Что даёт | Качество/доступ | Правовой нюанс |
|---|---|---|---|
| [Ultimate Guitar](https://www.ultimate-guitar.com/) | крупнейшая база user-generated табов, аккордов, официальные UG Pro | огромный выбор, но качество плавает | ToS запрещает массовый скрапинг; официальные табы лицензированы |
| [Songsterr](https://www.songsterr.com/) | интерактивные синхронизированные табы, близко к Guitar Pro | высокое для популярных песен | нет публичного API; подписка; не копировать |
| [Chordify](https://chordify.net/) | автоаккорды по аудио/YouTube | быстро, но упрощённо | proprietary, нет API; 403 для ботов |
| [Hooktheory](https://www.hooktheory.com/) | TheoryTab: прогрессии, ступени, теория | отлично для гармонии | лицензированный контент; проверяйте API/ToS |
| [AmDm](https://amdm.ru/) | русскоязычные аккорды и тексты | большой русский каталог | user-generated; уважайте права |
| [Muzland](https://muzland.ru/) | аккорды + схемы аппликатур | удобно для новичков | user-generated |
| [Tunebat](https://tunebat.com/) | тональность, BPM, Camelot | быстро для сверки | proprietary |
| [Musicnotes](https://www.musicnotes.com/) | официальные ноты и guitar tab | легально, платно | лицензия на исполнение/публикацию |
| 911Tabs / Chordie | агрегаторы ссылок | метапоиск | ведут на сторонние сайты |
| Yalp / ChordU | автоаккорды | быстро | proprietary |

**Практическая рекомендация для LAD:** хранить только **ссылки** и метаданные
(название, исполнитель, тональность), не тексты табов и не аудио. Для пользователя
это кнопка «Найти табы» → поиск в UG/Songsterr/AmDm; для продукта — партнёрство
или официальный API, а не скрапер.

### 8.2 Открытые датасеты

| Датасет | Объём | Лицензия | Для чего |
|---|---|---|---|
| [DadaGP](https://github.com/dada-bots/dadaGP) | 26 181 GP-песня, 739 жанров | код MIT; **данные по запросу для research** | генерация/токенизация табов |
| [Lakh MIDI](https://colinraffel.com/projects/lmd/) | 176 581 MIDI | **CC BY 4.0** | символическое обучение, pretrain |
| [Slakh2100](https://github.com/ethman/slakh) | 2100 синтезированных миксов | **CC BY 4.0** | source separation, multi-instrument |
| [GuitarSet](https://guitarset.weebly.com/) | 360 фрагментов, hexaphonic | **CC BY 4.0** | гитарная транскрипция, fret/string |
| [ChoCo](https://github.com/smashub/choco) | 20 000+ аннотаций аккордов | **CC BY 4.0**, часть NC-SA | аккорды, Harte/Roman, оценка |
| [MAESTRO](https://magenta.tensorflow.org/datasets/maestro) | ~200 ч фортепиано | **CC BY-NC-SA 4.0** | piano transcription (не guitar) |
| MUSDB18 | 150 треков, 4 стема | research license | separation benchmark |
| Isophonics / Billboard / RWC / SALAMI | аннотации | разные, часто research-only | оценка chords/structure |
| Jamendo / MTG-Jamendo | CC-музыка | CC | безопасные тесты на реальном аудио |

Для коммерческого продукта безопаснее всего: **свои/лицензированные аудио**,
Lakh/Slakh/GuitarSet/ChoCo с соблюдением attribution, и **не** использовать
DadaGP/MAESTRO/MUSDB без проверки условий.

### 8.3 Юридическая памятка

1. Табулатура — производное произведение; у автора песни и у автора таба есть права.
2. Пользовательский таб с UG/Songsterr нельзя копировать в свою базу без лицензии.
3. Автоматический скрапинг обычно запрещён ToS и может нарушать закон.
4. Анализ **своего** аудиофайла для личного обучения — обычная практика; публичный
   сервис должен иметь условия использования и механизм жалоб.
5. Для «известных песен» легальный путь — ссылки/партнёрство/официальные ноты,
   а не встроенная пиратская база.
6. Модели и датасеты имеют собственные лицензии; GPL/AGPL/NC могут «заразить»
   продукт. В LAD выбраны MIT/Apache/MPL, а GPL-модели вынесены в roadmap.

---

## 9. Что именно запущено в LAD

```
FastAPI
  └─ JobManager (1 воркер, job.json, прогресс)
      ├─ decode: ffmpeg (imageio-ffmpeg) → WAV 44.1k / mono 22.05k
      ├─ beats: librosa beat_track + фаза сильной доли
      ├─ chords: BTC 170 → Harte → бары/ступени/тональность
      ├─ stems: Demucs 4s/6s (или HPSS-fallback)
      ├─ notes: Basic Pitch ONNX на guitar/bass/melody (или pyin)
      ├─ drums: onset + band classifier
      ├─ structure: 4/8-тактовые фразы A/B/C
      ├─ tabs: Viterbi fret assignment, chord voicings, strum pattern
      └─ export: alphaTex, MIDI, MusicXML, chords.txt, JSON
```

Особенности реализации:

- **Fallback-и**: если BTC/Basic Pitch/Demucs недоступны, сервис не падает,
  а переключается на DSP и пишет предупреждение в результат.
- **Один воркер**: 16 ГБ не позволяют параллелить Demucs; очередь из jobs.
- **Кэш моделей** внутри `models/`, чтобы не зависеть от `~/.cache`.
- **alphaTab** рендерит все дорожки через `renderTracks(score.tracks)`; по умолчанию
  API грузит только первую дорожку — это важный нюанс, который пришлось обойти.
- **Барабаны**: `instrument percussion` + `\articulation defaults` + neutral clef;
  при наличии ADTOF — 5 классов, иначе onset-эвристика.
- **Плееры**: alphaTab external media для оригинала, synth/MIDI-режим для
  отдельных партий, отдельные `<audio>` для Demucs-стемов.
- **Экспорт**: MIDI type 1, 480 PPQ, каналы 0/1/2/9, маркеры аккордов;
  MusicXML 4.0 с табами (`<technical><string>/<fret>`) и percussion clef.

---

## 10. Roadmap

1. **YourMT3+** в отдельном research-окружении (GPL-3.0) — сравнить multi-instrument
   на Slakh/GuitarSet; не тащить в основной образ без решения по лицензии.
2. ~~**BeatThis** для устойчивых долей/тактов~~ — интегрирован (MIT); 3/4 теперь определяется по модели.
3. ~~**ADTOF** для барабанов~~ — интегрирован опционально (CC BY-NC-SA 4.0).
4. ~~**Текст песни**~~ — faster-whisper base + LRC/SRT + chord sheet.
5. **ChordMini ONNX** как лёгкая альтернатива BTC (браузер/edge).
6. **GP5-экспорт** через PyGuitarPro (LGPL-3.0) — сейчас есть MusicXML, MIDI и импорт GP.
7. **MusicXML** — уже реализован; следующий шаг — проверить на MuseScore/Guitar Pro.
8. **Fret/string-модель** на GuitarSet + DadaGP; сейчас — Viterbi.
9. **Пользовательские правки**: менять струну/лад, капо, строй, экспортировать.
10. **Оценка качества** на ChoCo/GuitarSet: chord accuracy, note F1, tab playability.
11. **Лицензирование**: если сервис коммерческий — заменить GPL/NC компоненты
    и получить договор с каталогами табов.

---

## 11. Ссылки

**Модели и код**

- BTC: https://github.com/jayg996/BTC-ISMIR19 · https://huggingface.co/puar-playground/btc-chord
- Basic Pitch: https://github.com/spotify/basic-pitch
- NeuralNote: https://github.com/DamRsn/NeuralNote · https://neuralnote.co/
- MuScriptor: https://github.com/muscriptor/muscriptor · https://huggingface.co/MuScriptor
- faster-whisper: https://github.com/SYSTRAN/faster-whisper
- Whisper: https://github.com/openai/whisper
- mlx-whisper: https://github.com/ml-explore/mlx-examples/tree/main/whisper
- Demucs: https://github.com/adefossez/demucs
- MT3: https://github.com/magenta/mt3
- YourMT3: https://github.com/mimbres/YourMT3
- Omnizart: https://pypi.org/project/omnizart/
- ChordMini: https://github.com/ptnghia-j/ChordMini
- ADTOF: https://github.com/MZehren/ADTOF
- ADTOF-pytorch: https://github.com/xavriley/ADTOF-pytorch
- BeatThis: https://github.com/CPJKU/beat_this
- madmom: https://github.com/CPJKU/madmom
- Essentia: https://essentia.upf.edu/
- Chordino/NNLS-Chroma: https://github.com/c4dm/nnls-chroma
- alphaTab: https://www.alphatab.net/ · https://github.com/CoderLine/alphaTab
- VexFlow: https://www.vexflow.com/
- OpenSheetMusicDisplay: https://opensheetmusicdisplay.org/
- MuseScore: https://musescore.org/
- TuxGuitar: https://tuxguitar.app/
- PyGuitarPro: https://github.com/Perlence/PyGuitarPro
- music21: https://www.music21.org/

**Данные**

- DadaGP: https://github.com/dada-bots/dadaGP
- Lakh MIDI: https://colinraffel.com/projects/lmd/
- Slakh: https://github.com/ethman/slakh
- GuitarSet: https://guitarset.weebly.com/
- ChoCo: https://github.com/smashub/choco
- MAESTRO: https://magenta.tensorflow.org/datasets/maestro
- MUSDB18: https://sigsep.github.io/datasets/musdb.html
- MTG-Jamendo: https://github.com/MTG/mtg-jamendo-dataset

**Каталоги**

- Ultimate Guitar: https://www.ultimate-guitar.com/
- Songsterr: https://www.songsterr.com/
- Chordify: https://chordify.net/
- Hooktheory: https://www.hooktheory.com/
- AmDm: https://amdm.ru/
- Muzland: https://muzland.ru/
- Tunebat: https://tunebat.com/
- Musicnotes: https://www.musicnotes.com/

---

*Документ описывает состояние на декабрь 2026. Версии моделей и лицензии могут
меняться; перед коммерческим запуском проверьте актуальные условия по ссылкам.*
