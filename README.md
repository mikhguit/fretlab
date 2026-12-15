# LAD — local song analysis for guitarists

[English](README.md) · [Русский](README.ru.md)

**LAD** takes an audio file and builds what a guitarist actually needs: the key,
bar-by-bar chords, Roman numerals, MIDI transcription, and a multi-track tablature
in the spirit of Guitar Pro — rhythm guitar, lead, bass, and drums. Everything runs
locally on your Mac; audio never leaves the machine.

![LAD home](docs/img/home.png)

## What works

- **Chords and harmony** — BTC (170 chord classes, Harte notation), key detection,
  Roman numerals (`i`, `VI`, `V7`), capo suggestions, chords per bar.
- **Stem separation** — Demucs `htdemucs` (4 stems) and `htdemucs_6s`
  (guitar, piano, bass, drums, vocals, other).
- **Transcription** — Basic Pitch (ONNX) for guitar/bass/melody; pyin as a DSP fallback.
- **Beats and bars** — BeatThis (ISMIR 2024, MIT): stable beats and downbeats;
  librosa stays as fallback.
- **Drums** — ADTOF (optional, research/non-commercial), with an onset heuristic fallback.
- **MuScriptor (NeuralNote v2 engine)** — optional multi-instrument mode
  (`notes=muscriptor`, `drums=muscriptor`): guitar, bass, drums, and voice from the mix.
  LAD builds a separate polyphonic **Guitar (transcription)** track plus lead/bass.
  Models **small/medium**, CC BY-NC 4.0 (research/non-commercial), not in the default
  pipeline. Raw `muscriptor.mid` can be downloaded with the result.
  Local files: `vendor/muscriptor/muscriptor_bench` + `models/muscriptor/*.gguf`.

  ![MuScriptor: five parts](docs/img/muscriptor_tabs.png)

- **Tabs** — string/fret assignment via Viterbi, curated chord shapes, rhythm-guitar
  strumming, drum track, chord diagrams.
- **Viewer and export** — alphaTab: tabs + notation + player + Guitar Pro import;
  download MIDI, MusicXML (Guitar Pro / MuseScore), alphaTex, chord charts, and stems.
- **Per-part MIDI player** — “Original / MIDI” switch: in MIDI mode each track
  (rhythm, lead, guitar, bass, drums) plays through the synth; M/S works.
- **Stems right away** — Demucs splits the mix into drums/bass/other/vocals
  (+guitar/piano in 6-stem mode); each stem can be auditioned and muted in the mixer.
- **Unified mixer** — MIDI parts and Demucs stems in one panel: per-part MIDI
  checkboxes, M/S for the synth, stem checkboxes, per-part MIDI audio buffers,
  minus-track presets, and WAV download. For example: only rhythm MIDI + vocal stem.
- **Capo and tuning** — the selected capo and tuning now affect all guitar tracks:
  shapes, frets, sounding pitches, MusicXML and GP5 export.
- **GP5 export** — Guitar Pro 5 files (PyGuitarPro) with tracks, measures, tabs,
  drums, tuning and capo offset; also available for existing results on demand.
- **Practice backing tracks** — generate blues, rock, metal, pop, funk, jazz,
  ballad, or reggae from the song chords; set tempo and bars, loop, 4-beat count-in,
  click/metronome, play in the browser, and download a 44.1 kHz stereo WAV. An
  external search link opens YouTube for real backing tracks; LAD itself generates
  copyright-safe practice audio.
- **Ribbon mode** — horizontal score with smooth auto-scroll; the chord-highlighted
  cursor follows to the right. “Pages” mode is still available in the toolbar.
- **Original audio synced to tabs** — the player uses your mix; the alphaTab cursor
  follows the chords (including mid-bar changes), the chord ribbon highlights the
  current event and scrolls with it; a separate WAV can be downloaded.
- **Lyrics** — faster-whisper (small) on the vocals stem: timed lines, LRC/SRT,
  current-line highlight, click-to-seek. Model can be selected in the UI:
  base / small / medium / large-v3-turbo.
- **Lyrics + chords** — automatic chord sheet in the Ultimate Guitar spirit:
  chords above words, TXT and ChordPro (.cho) export.
- **Lyrics editing** — “Edit” button: save corrected lines and rebuild chords/exports
  without re-running the analysis.
- **Song lookup** — “title or artist” field with deep links to Ultimate Guitar,
  Songsterr, Chordify, AmDm, and other catalogs; no scraping.
- **Your own Guitar Pro file** — “Open a Guitar Pro file” in the tab panel.

![Analysis result](docs/img/result.png)

The same score, larger: four tracks, chord diagrams, tabs, and notation.

![Tabs and parts](docs/img/tab.png)

During playback the cursor follows the chords, and the current event is highlighted
in the chord ribbon:

![Playhead](docs/img/playhead.png)

Stem mixer: mute parts, make minus tracks, and blend in MIDI:

![Stem mixer](docs/img/mixer.png)

Quality presets — “Draft”, “Fast”, “Balanced”, “Maximum”; all models are tucked
under “Advanced”:

![Presets](docs/img/presets.png)

Practice backing tracks by style, generated locally:

![Practice backing tracks](docs/img/backing.png)

## Quick start

The interface can be switched between **RU** and **EN** in the header.

Requirements: macOS (tested on M1 Pro, 16 GB), Python 3.12, and
[uv](https://docs.astral.sh/uv/).

```bash
cd fretlab
./install.sh          # creates .venv and installs dependencies
./run.sh              # http://127.0.0.1:8000
```

Without `uv`:

```bash
brew install uv
# or: python3.12 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
```

The first run downloads weights (about 700 MB): BTC chords, Demucs, BeatThis,
the Basic Pitch ONNX model, and Whisper small. After that everything works offline.
Use `base` for a faster start or `large-v3-turbo` for maximum quality:

```bash
LAD_WHISPER_MODEL=base ./run.sh
# or in the UI: Text model → large-v3-turbo
```

Caches live in `models/`; audio and results in `data/jobs/`.

### Optional: ADTOF

ADTOF produces noticeably more musical drums, but its weights are
**CC BY-NC-SA 4.0** (research/non-commercial), so they are not part of the base
install. To enable it:

```bash
source .venv/bin/activate
uv pip install -r requirements-adtof.txt
./run.sh
```

Then `drums=auto` picks ADTOF, and the result includes a license warning.
For a commercial product you need a different engine or a separate agreement.

### Optional: MuScriptor

The MuScriptor engine is optional and uses **CC BY-NC 4.0** weights. It is not
required for the default pipeline. Local files are expected at:

```
vendor/muscriptor/muscriptor_bench
models/muscriptor/muscriptor-small-f16.gguf
models/muscriptor/muscriptor-medium-f16.gguf
```

Then select `notes=muscriptor` / `drums=muscriptor` in Advanced or use the
**Maximum** preset.

### Demo

On the home screen click **“View demo”** — a synthesized track
`web/demo/brighter_days.wav` (40 seconds, Am–F–C–G) that shows all four parts.

## How it works

```
audio ──► decode (ffmpeg/librosa)
      ├─► beats + key + BTC chords ──────────────► bar-by-bar harmony
      ├─► Demucs stems ──► Basic Pitch / pyin ───► guitar, bass, melody notes
      │                 └► onset analysis ───────► drums
      └─► fret assignment + chord voicings ──────► alphaTex + MIDI + JSON
```

Key decisions:

- **BTC** (`puar-playground/btc-chord`, revision `d436f2f`, MIT) — 170 classes,
  faster than real time on CPU; 0.67 s on a 12-second clip.
- **Basic Pitch** (Spotify, Apache-2.0, 0.2 MB ONNX) — polyphonic transcription;
  0.59 s on a 6-second clip.
- **Demucs 4.1** (MIT) — `htdemucs` / `htdemucs_6s`; 15 seconds of audio in ~6.5 s
  on an M1 Pro CPU.
- **alphaTab 1.9** (MPL-2.0) — tab/notation rendering, drums, player, GP3–GP7 import.
- **Fret assignment** — Viterbi over strings/frets with stretch and hand-movement
  penalties; chord shapes are curated open/barre forms plus a search fallback.
- **Rhythm guitar** — shapes are chosen relative to the previous position; the
  strumming pattern follows the guitar-stem onset envelope.
- **Bass** — hybrid: real low notes plus a chord-tone skeleton (roots/fifths/octaves)
  where transcription lost notes.
- **Cyrillic-safe export** — MIDI metadata is transliterated (MIDI is historically
  latin-1); MusicXML/alphaTex are UTF-8.

### Benchmarks on this Mac

| Step | Audio | Time |
|---|---|---|
| BTC, 170 chords | 12 s | 0.67 s |
| BeatThis final0 | 40 s | 0.67 s |
| ADTOF (optional) | 40 s | 1.22 s |
| Whisper base (lyrics) | 59 s | 11.3 s |
| Whisper small (cached) | 59 s | 12.5 s |
| Basic Pitch | 6 s | 0.59 s |
| Demucs `htdemucs` | 15 s | 6.5 s (with model load) |
| Full demo analysis, 4 stems | 40 s | ~19 s |
| Full demo analysis, 6 stems | 40 s | ~42 s |
| Full CC0 jazz analysis, 4 stems | 60 s | ~25 s |
| MuScriptor small, CPU | 59 s | 49 s |
| MuScriptor medium, CPU | 59 s | 105 s |

## API

| Method | Purpose |
|---|---|
| `POST /api/analyze` | multipart: `file`, `stems`, `beats`, `chords`, `notes`, `drums`, `lyrics`, `lyrics_language`, `lyrics_model`, `muscriptor_model`, `tuning`, `difficulty`, `capo`, `max_seconds`, `title`, `artist` |
| `POST /api/demo` | analyze the built-in demo |
| `GET /api/jobs/{id}` | status, progress, stage |
| `GET /api/jobs/{id}/result` | full JSON + file links |
| `PUT /api/jobs/{id}/lyrics` | save corrected lyrics and rebuild sheet/LRC/SRT |
| `POST /api/jobs/{id}/backing` | generate a style backing track (alphaTex) from the result |
| `GET /api/backing/styles` | available backing styles |
| `GET /api/jobs/{id}/file/{alphatex\|midi\|musicxml\|gp5\|chords\|audio\|stems\|lrc\|srt\|sheet\|chordpro\|muscriptor_mid\|muscriptor_json}` | download |
| `GET /api/jobs/{id}/file/track/{track_id}/alphatex` | one MIDI part as alphaTex |
| `GET /api/jobs/{id}/stem/{drums\|bass\|other\|vocals\|guitar\|piano}` | one stem |
| `GET /api/health` | which engines are actually available |
| `GET /api/sources?q=...` | links to tab/chord catalogs |

Example:

```bash
curl -F "file=@song.mp3" -F "stems=htdemucs_6s" -F "max_seconds=90" \
  http://127.0.0.1:8000/api/analyze
```

## Layout

```
app/
  main.py               FastAPI, API, static files
  jobs.py               background jobs and job.json
  theory.py             Harte chords, key, degrees, capo
  analysis/
    pipeline.py         orchestration
    beats.py            BeatThis/librosa, tempo, beats, bars
    beatthis.py         neural beats (MIT)
    chords.py           BTC + DSP fallback
    stems.py            Demucs + HPSS fallback
    adtof_drums.py      ADTOF (optional) + onset fallback
    transcribe.py       Basic Pitch + pyin
    drums.py            onset heuristic
    structure.py        repeated A/B/C phrases
  tab/
    fretboard.py        tunings, shapes, Viterbi
    render.py           alphaTex, MIDI, MusicXML, chord chart
    gp5.py              Guitar Pro 5 export
web/
  index.html, static/   UI, alphaTab, fonts
  demo/                 demo track
docs/
  RESEARCH.md           tools, models, datasets, licenses
tests/                  22 fast tests
```

## Limitations

- Tabs from audio are an **approximation**, not official transcriptions. Complex
  solos, bends, tapping, and acoustic nuance are lost.
- Demucs separation is imperfect: guitar can bleed into other/vocals.
- Drums come from ADTOF if installed, otherwise an onset heuristic; patterns may
  be sparser than the original.
- Tempo is treated as constant; the time signature is 4/4 (3/4 is partly supported).
- Free models and datasets have different licenses; check `docs/RESEARCH.md` before
  commercial use.
- **Lyrics** are recognized from vocals and can be wrong: music, backing vocals, and
  effects hurt ASR; `base` is fast, `small` is more accurate.
- **The mixer** runs in the browser: Demucs stems and MIDI synthesis do not go through
  the server, so downloading a minus track requires the tab to stay open. Per-MIDI-part
  buffers are rendered by alphaTab on demand.
- **MuScriptor** is stronger than Basic Pitch (multi-instrument, 2026), but its weights
  are CC BY-NC 4.0 (research/non-commercial). LAD keeps it as an optional mode; the
  default pipeline uses Apache-2.0 Basic Pitch.
- **GP5 export**: generated with PyGuitarPro; advanced effects (bends, slides,
  articulations) and exact durations are simplified to a 16th-note grid. MusicXML
  and MIDI remain the richer formats.
- ADTOF is an optional dependency with a non-commercial license.
- LAD does not download tabs from Ultimate Guitar/Songsterr or bypass their protection.

## Tests

```bash
source .venv/bin/activate
pytest
```

## Documentation

- [RESEARCH.md](docs/RESEARCH.md) — tools, neural models, datasets, sites, licenses,
  and what was actually tested on this Mac.
- [NEXT_STEPS.md](docs/NEXT_STEPS.md) — priorities, acceptance criteria, risks.
- [CHANGELOG.md](CHANGELOG.md) — what changed in 0.11.0.
- [alphaTab](https://www.alphatab.net/) · [Basic Pitch](https://github.com/spotify/basic-pitch) ·
  [Demucs](https://github.com/adefossez/demucs) · [BTC](https://github.com/jayg996/BTC-ISMIR19)
