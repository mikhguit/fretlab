# Third-party notices

LAD использует следующие сторонние компоненты. Их лицензии сохраняются.

## Модели

- **BTC** — Bi-directional Transformer for Chord Recognition (Park et al., ISMIR 2019).
  Оригинал: https://github.com/jayg996/BTC-ISMIR19 (MIT).
  Веса/упаковка: https://huggingface.co/puar-playground/btc-chord (MIT),
  revision `d436f2f664f5107cd987774279b8ce171846e376`.
- **Basic Pitch** — Spotify AB, Apache License 2.0.
  https://github.com/spotify/basic-pitch
- **Demucs** — Meta / Alexandre Défossez, MIT.
  https://github.com/adefossez/demucs
- **BeatThis** — Institute of Computational Perception, JKU Linz, MIT.
  https://github.com/CPJKU/beat_this (checkpoint `final0`).
- **ADTOF-pytorch** — порт ADTOF (Zehren et al.). Оригинальные веса ADTOF —
  CC BY-NC-SA 4.0; пакет не входит в базовую поставку LAD и ставится отдельно.
  https://github.com/MZehren/ADTOF · https://github.com/xavriley/ADTOF-pytorch
- **PyGuitarPro** — Perlence, LGPL-3.0; используется для экспорта GP5.
  https://github.com/Perlence/PyGuitarPro
- **MuScriptor.cpp / MuScriptor GGUF** — код MIT; веса MuScriptor small
  распространяются под **CC BY-NC 4.0** (research/non-commercial).
  `vendor/muscriptor/` — бинарник, `models/muscriptor/` — веса; лицензии рядом.
  https://github.com/DamRsn/muscriptor.cpp · https://huggingface.co/DamRsn/muscriptor-gguf
- **faster-whisper** — SYSTRAN, MIT; модель Whisper (OpenAI) — MIT.
  https://github.com/SYSTRAN/faster-whisper
- **librosa** — ISC.
- **PyTorch** — BSD-style.
- **ONNX Runtime** — MIT.

## Табы и ноты

- **alphaTab** — MPL-2.0, Copyright © Daniel Kuschny and contributors.
  https://github.com/CoderLine/alphaTab
- **Bravura** — SIL Open Font License 1.1, Steinberg Media Technologies.
  Файл лицензии: `web/static/vendor/font/Bravura-OFL.txt`.
- **SONiVOX SoundFont** — Apache License 2.0 (AOSP).
  Файл лицензии: `web/static/vendor/soundfont/LICENSE`.

## Шрифты интерфейса

- **Manrope** — SIL Open Font License 1.1.
- **Playfair Display** — SIL Open Font License 1.1.
  Локальные WOFF2-файлы находятся в `web/static/fonts/`.

## Данные и сайты

LAD не включает чужие табулатуры. Ссылки на Ultimate Guitar, Songsterr, Chordify,
Hooktheory, AmDm, Muzland, Tunebat и Musicnotes ведут на сторонние ресурсы;
их условия использования и авторские права остаются у владельцев.
