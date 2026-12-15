"""Пайплайн: аудио -> гармония -> партии -> табулатура."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..audio import decode_to_wav, duration_of, load_mono
from ..config import ANALYSIS_SR
from ..schemas import (
    AnalysisResult, BarInfo, ChordEvent, DrumEvent, EngineInfo, KeyInfo,
    NoteEvent, TrackInfo,
)
from ..tab.fretboard import (
    TUNINGS, assign_chord, assign_mono, chord_voicings, tuning_names, voicing_notes,
)
from ..tab.chord_sheet import build_sheet
from ..tab.render import render_all
from ..theory import (
    Chord, capo_suggestions, chord_label, estimate_key_from_chords,
    key_label, note_name, parse_harte, prefer_flats, quality_intervals,
    relative_key, roman_numeral,
)
from .beats import BeatGrid, choose_beats, grid_step
from .chords import ChordSegment, recognize_chords
from .lyrics import transcribe as transcribe_lyrics
from .adtof_drums import choose_drums
from .stems import choose_stems
from .structure import detect_sections, section_for_bar
from .transcribe import stem_activity, transcribe_part

log = logging.getLogger("lad.pipeline")


def _progress(job, pct: int, stage: str, msg: str) -> None:
    job.update(status="running", progress=pct, stage=stage, message=msg)


def run(job) -> None:
    opts = job.options
    d = job.dir
    # Успешный/новый запуск не должен тащить ошибку предыдущей попытки.
    job.update(error="")
    input_path = next((p for p in d.iterdir() if p.name.startswith("input.")), None)
    if input_path is None:
        raise FileNotFoundError("input file not found")

    _progress(job, 3, "decode", "Декодируем аудио")
    wav44 = d / "mix_44k.wav"
    max_sec = opts.get("max_seconds")
    decode_to_wav(input_path, wav44, sr=44_100, stereo=True, max_seconds=max_sec)
    duration = duration_of(wav44)
    job.update(duration=duration)
    if duration <= 0.5:
        raise ValueError("Не удалось прочитать аудио (слишком короткое или битый файл)")

    _progress(job, 8, "beats", "Считаем темп и такты")
    y = load_mono(wav44, sr=ANALYSIS_SR)
    grid, beat_engine, beat_warns = choose_beats(y, ANALYSIS_SR, opts.get("beats", "auto"))
    warnings: list[str] = list(beat_warns)

    _progress(job, 14, "chords", "Распознаём аккорды")
    segs, chroma, chord_engine, warns = recognize_chords(y, ANALYSIS_SR, opts.get("chords", "auto"))
    warnings.extend(warns)
    tonic, mode, key_conf = estimate_key_from_chords([(s.end - s.start, s.chord) for s in segs], chroma)
    flats = prefer_flats(tonic, mode)
    key = KeyInfo(tonic=note_name(tonic, flats), mode=mode,
                  label=key_label(tonic, mode, flats), confidence=key_conf,
                  relative=relative_key(tonic, mode, flats))
    capo_hint = 0
    try:
        capo_hint = capo_suggestions(tonic, mode)[0]["capo"]
    except Exception:
        pass
    capo = int(opts.get("capo") or 0)
    tuning = opts.get("tuning", "standard") or "standard"

    bars = _bars_with_chords(grid, segs, tonic, mode, flats)
    sections = detect_sections(bars)
    section_for_bar(bars, sections)

    _progress(job, 22, "stems", "Разделяем трек на инструменты")
    stems, stem_engine, stem_warns = choose_stems(
        wav44, d / "stems", opts.get("stems", "auto"),
        progress=lambda p, m: _progress(job, 22 + int(p * 0.28), "stems", m),
    )
    warnings.extend(stem_warns)

    muscriptor_guitar: list[NoteEvent] = []
    muscriptor_bass: list[NoteEvent] = []
    muscriptor_drums: list[DrumEvent] = []
    muscriptor_notes = []
    use_muscriptor = opts.get("notes") == "muscriptor" or opts.get("drums") == "muscriptor"
    if use_muscriptor:
        _progress(job, 48, "transcribe", "MuScriptor: multi-instrument транскрипция")
        try:
            from .muscriptor import split_notes, transcribe as muscriptor_transcribe

            ms_notes = muscriptor_transcribe(y, ANALYSIS_SR,
                                             size=opts.get("muscriptor_model", "small"))
            muscriptor_notes = ms_notes
            muscriptor_guitar, muscriptor_bass, muscriptor_drums = split_notes(ms_notes)
            warnings.append(f"MuScriptor {opts.get('muscriptor_model', 'small')}: "
                            "CC BY-NC 4.0 (research/non-commercial)")
        except Exception as exc:  # noqa: BLE001
            log.exception("muscriptor failed")
            warnings.append(f"MuScriptor не сработал ({type(exc).__name__}); обычный пайплайн")

    _progress(job, 52, "transcribe", "Транскрибируем гитару и бас")
    note_engine = "dsp"
    guitar_notes: list[NoteEvent] = []
    bass_notes: list[NoteEvent] = []
    melody_notes: list[NoteEvent] = []
    activity: list[float] = []

    def _load(name: str, fallback: np.ndarray | None = None) -> np.ndarray:
        p = stems.get(name)
        if p and Path(p).exists():
            return load_mono(p, sr=ANALYSIS_SR)
        return fallback if fallback is not None else y

    guitar_src = _load("guitar", _load("other", y))
    bass_src = _load("bass", y)
    drums_src = _load("drums", y)
    melody_src = _load("vocals", y)

    try:
        if opts.get("notes") == "muscriptor" and muscriptor_guitar:
            guitar_notes = muscriptor_guitar
            bass_notes = muscriptor_bass
            note_engine = "muscriptor"
        else:
            guitar_notes, eng, w = transcribe_part(guitar_src, ANALYSIS_SR, "guitar", opts.get("notes", "auto"))
            note_engine = eng
            warnings.extend(w for w in w if w not in warnings)
            if opts.get("notes") == "muscriptor" and muscriptor_bass:
                bass_notes = muscriptor_bass
                note_engine = "muscriptor"
            else:
                bass_notes, eng2, w2 = transcribe_part(bass_src, ANALYSIS_SR, "bass", opts.get("notes", "auto"))
                if eng2 == "basic_pitch":
                    note_engine = "basic_pitch"
                warnings.extend(w for w in w2 if w not in warnings)
        melody_notes, _, w3 = transcribe_part(melody_src, ANALYSIS_SR, "melody", opts.get("notes", "auto"))
        warnings.extend(w for w in w3 if w not in warnings)
    except Exception as exc:  # noqa: BLE001
        log.exception("transcription failed")
        warnings.append(f"Транскрипция не удалась ({type(exc).__name__}); строим партии из гармонии")

    # Активность гитары для штриха.
    try:
        step = grid_step(grid.tempo, 4)
        times = [i * step for i in range(int(duration / step) + 1)]
        activity = stem_activity(guitar_src, ANALYSIS_SR, times)
    except Exception:
        activity = []

    _progress(job, 68, "drums", "Разбираем барабаны")
    drum_engine = "onset-heuristic"
    try:
        drum_src_44 = load_mono(stems["drums"], sr=44_100) if stems.get("drums") else load_mono(wav44, sr=44_100)
    except Exception:
        drum_src_44 = y
    try:
        if opts.get("drums") == "muscriptor" and muscriptor_drums:
            drum_events, drum_engine = muscriptor_drums, "muscriptor"
        else:
            drum_events, drum_engine, drum_warns = choose_drums(
                drum_src_44, 44_100, grid.tempo, opts.get("drums", "auto"), max_seconds=duration
            )
            warnings.extend(drum_warns)
    except Exception:
        log.exception("drum transcription failed")
        drum_events = []
    if not drum_events:
        drum_events = _drum_pattern(bars, grid.tempo)
        drum_engine = "pattern"
        warnings.append("Барабаны построены по ритмическому шаблону (onset-анализ не дал ударов)")

    lyrics = []
    lyrics_language = None
    lyrics_engine = "off"
    if opts.get("lyrics", "auto") != "off":
        _progress(job, 72, "lyrics", "Распознаём текст песни")
        try:
            if not stems.get("vocals"):
                warnings.append("Текст распознаётся по полному миксу: vocals-стем не выделен")
            lyrics, lyrics_language, lyrics_engine, lyr_warns = transcribe_lyrics(
                melody_src, ANALYSIS_SR, opts.get("lyrics_language"), max_seconds=duration,
                model_size_override=opts.get("lyrics_model"),
            )
            warnings.extend(w for w in lyr_warns if w not in warnings)
        except Exception as exc:  # noqa: BLE001
            log.exception("lyrics failed")
            lyrics_engine = "none"
            warnings.append(f"Текст не распознан ({type(exc).__name__})")

    _progress(job, 76, "tabs", "Строим табулатуры")
    tracks: list[TrackInfo] = []
    rhythm = _build_rhythm(bars, grid, activity, opts.get("difficulty", "standard"),
                           capo, segs, tuning=tuning)
    if rhythm.notes:
        tracks.append(rhythm)
    lead = _build_lead(guitar_notes, bars, grid, tuning, duration,
                       min_pitch=60 if note_engine == "muscriptor" else 67, capo=capo)
    if lead and lead.notes:
        tracks.append(lead)
    if note_engine == "muscriptor" and muscriptor_guitar:
        guitar_track = _build_guitar(muscriptor_guitar, grid, duration, tuning=tuning, capo=capo)
        if guitar_track and guitar_track.notes:
            tracks.append(guitar_track)
    bass = _build_bass(bass_notes, bars, grid, duration, warnings, stem_engine,
                       force=note_engine == "muscriptor")
    if bass and bass.notes:
        tracks.append(bass)
    elif melody_notes:
        # Если бас не распознан, не оставляем пустую дорожку.
        pass
    # Убираем дубли на стыках тактов (округление долей).
    for _tr in (rhythm, lead, bass):
        if _tr is None:
            continue
        _tr.notes = _dedupe_notes(_tr.notes)
    for _tr in tracks:
        if _tr.id == "guitar":
            _tr.notes = _dedupe_notes(_tr.notes)
    drums = TrackInfo(
        id="drums", name="Drums", name_ru="Барабаны", instrument="percussion",
        midi_program=0, channel=9, role="drums",
        drums=_quantize_drums(drum_events, grid, duration),
    )
    if drums.drums:
        tracks.append(drums)

    if not tracks:
        raise ValueError("Не удалось построить ни одной партии")

    result = AnalysisResult(
        id=job.id,
        title=(opts.get("title") or Path(job.filename).stem or "Без названия").strip(),
        artist=opts.get("artist"),
        duration=round(duration, 2),
        tempo=grid.tempo,
        time_signature=grid.time_signature,
        key=key,
        capo=capo,
        capo_suggestion=capo_hint,
        engines=EngineInfo(beats=beat_engine, chords=chord_engine, notes=note_engine,
                           stems=stem_engine, drums=drum_engine, lyrics=lyrics_engine,
                           devices="CPU"),
        chords=[ChordEvent(
            start=round(s.start, 3), end=round(s.end, 3),
            label=chord_label(s.chord, flats), root=note_name(s.chord.root, flats) if s.chord else "",
            quality=s.chord.quality if s.chord else "N",
            bass=note_name(s.chord.bass, flats) if s.chord and s.chord.bass is not None else None,
            degree=roman_numeral(s.chord, tonic, mode) if s.chord else None,
            confidence=round(s.confidence, 2),
        ) for s in segs],
        bars=bars,
        sections=sections,
        tracks=tracks,
        lyrics=lyrics,
        lyrics_language=lyrics_language,
        warnings=warnings,
        created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )

    if muscriptor_notes:
        from dataclasses import asdict
        from .muscriptor import write_midi as write_muscriptor_midi

        write_muscriptor_midi(muscriptor_notes, d / "muscriptor.mid")
        (d / "muscriptor.json").write_text(
            json.dumps([asdict(n) for n in muscriptor_notes], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    result.sheet = build_sheet(result)

    _progress(job, 88, "render", "Рендерим табы и MIDI")
    files = render_all(result, bars, d)
    (d / "analysis.json").write_text(
        json.dumps(result.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    job.update(status="done", progress=100, stage="done", message="Готово", result_ready=True)
    log.info("job %s done: %s tracks, %s bars, files=%s", job.id, len(tracks), len(bars), list(files))


# ---------------------------------------------------------------------------
def _bars_with_chords(grid: BeatGrid, segs: list[ChordSegment], tonic: int,
                      mode: str, flats: bool) -> list[BarInfo]:
    bars: list[BarInfo] = []
    for i, (start, end) in enumerate(grid.bars):
        best: Chord | None = None
        best_overlap = 0.0
        for s in segs:
            ov = max(0.0, min(end, s.end) - max(start, s.start))
            if ov > best_overlap:
                best_overlap, best = ov, s.chord
        label = chord_label(best, flats) if best else "N.C."
        degree = roman_numeral(best, tonic, mode) if best else None
        bars.append(BarInfo(index=i, start=round(start, 3), end=round(end, 3),
                            chord=label, degree=degree))
    return bars


def _quantize_time(t: float, tempo: float, subdivision: int = 4) -> float:
    step = 60.0 / tempo / subdivision
    return round(t / step) * step


def _chord_at(segments: list[ChordSegment], t: float) -> Chord | None:
    for s in segments:
        if s.start <= t < s.end and s.chord is not None:
            return s.chord
    return None


def _choose_voicing(ch: Chord, prev_center: float, difficulty: str) -> tuple[list[int], float] | None:
    voicings = chord_voicings(ch.root, ch.quality, limit=10)
    if not voicings:
        return None
    scored = []
    for v in voicings:
        frets = [f for f in v["frets_low_to_high"] if f >= 0]
        center = sum(frets) / max(1, len(frets))
        score = v.get("score", 0) * 0.08 - abs(center - prev_center) * 0.7
        score -= v["first_fret"] * (0.25 if difficulty == "easy" else 0.08)
        if difficulty == "easy" and v["first_fret"] > 5:
            score -= 3
        scored.append((score, v))
    scored.sort(key=lambda x: -x[0])
    v = scored[0][1]
    frets = v["frets_low_to_high"]
    center = sum(f for f in frets if f >= 0) / max(1, len([f for f in frets if f >= 0]))
    return frets, center


def _build_rhythm(bars: list[BarInfo], grid: BeatGrid, activity: list[float], difficulty: str,
                  capo: int, segments: list[ChordSegment] | None = None,
                  tuning: str = "standard") -> TrackInfo:
    track = TrackInfo(
        id="rhythm", name="Rhythm Guitar", name_ru="Ритм-гитара",
        instrument="acoustic_guitar", midi_program=25, channel=0,
        tuning=tuning_names(tuning), capo=capo, role="rhythm",
    )
    prev_center = 3.0
    step = grid_step(grid.tempo, 2)  # 8-е
    pattern = [0, 2, 3, 4, 6] if difficulty == "standard" else [0, 2, 4, 6]
    for b in bars:
        bar_slots = 8
        slots = set(pattern)
        if activity:
            hits = set()
            for slot in range(bar_slots):
                t = b.start + slot * step
                idx = int(round(t / step))
                if idx < len(activity) and activity[idx] > 0.16:
                    hits.add(slot)
            if len(hits) >= 2:
                slots = hits | {0}
        current_key = None
        frets: list[int] = []
        for slot in sorted(slots):
            start = b.start + slot * step
            if start >= b.end:
                continue
            # Аккорд берём из BTC-сегмента, а не только из такта:
            # внутри такта может быть два-три аккорда.
            ch = _chord_at(segments or [], start) or parse_harte(b.chord)
            if ch is None:
                continue
            key = (ch.root, ch.quality)
            changed = key != current_key
            if changed:
                if tuning == "standard":
                    shape = Chord(root=(ch.root - capo) % 12, quality=ch.quality)
                    chosen = _choose_voicing(shape, prev_center, difficulty)
                    frets = chosen[0] if chosen else None
                    if chosen:
                        prev_center = chosen[1]
                else:
                    shape = Chord(root=(ch.root - capo) % 12, quality=ch.quality)
                    intervals = quality_intervals(shape.quality)[:4]
                    base = 48 + shape.root
                    pitches = [base + i for i in intervals]
                    fing = assign_chord(pitches, tuning=tuning, max_fret=19)
                    frets = [f.fret for f in fing] if fing else None
                current_key = key
                if not frets:
                    continue
            if tuning == "standard":
                chord_notes = [(s, fret, pitch + capo) for s, fret, pitch in voicing_notes(frets, capo=0)]
            else:
                # уже получили аппликатуру в выбранном строе; pitch считаем от струн
                shape = Chord(root=(ch.root - capo) % 12, quality=ch.quality)
                intervals = quality_intervals(shape.quality)[:4]
                base = 48 + shape.root
                pitches = [base + i for i in intervals]
                fing = assign_chord(pitches, tuning=tuning, max_fret=19) or []
                chord_notes = [(f.string, f.fret, p + capo) for f, p in zip(fing, pitches)]
            for s, fret, pitch in chord_notes:
                track.notes.append(NoteEvent(
                    start=round(start, 3), duration=round(step * 0.85, 3), pitch=pitch,
                    velocity=82 if slot == 0 or changed else 66,
                    string=6 - s, fret=fret, source="harmony",
                ))
    return track


def _top_voice(notes: list[NoteEvent]) -> list[NoteEvent]:
    if not notes:
        return []
    notes = sorted(notes, key=lambda n: (n.start, -n.pitch))
    out: list[NoteEvent] = []
    i = 0
    while i < len(notes):
        group = [notes[i]]
        j = i + 1
        while j < len(notes) and notes[j].start - notes[i].start < 0.045:
            group.append(notes[j])
            j += 1
        top = max(group, key=lambda n: n.pitch)
        out.append(top)
        i = j
    # Делаем линию монофонической: обрезаем по следующей ноте.
    for k in range(len(out) - 1):
        out[k].duration = min(out[k].duration, max(0.05, out[k + 1].start - out[k].start))
    return out


def _build_lead(notes: list[NoteEvent], bars: list[BarInfo], grid: BeatGrid,
                tuning: str, duration: float, min_pitch: int = 67, capo: int = 0) -> TrackInfo | None:
    line = _top_voice([n for n in notes if min_pitch <= n.pitch <= 96])
    if not line:
        return None
    # Квантование по 1/16 и отсечение слишком плотных мест.
    q = []
    seen = set()
    for n in line:
        start = max(0.0, _quantize_time(n.start, grid.tempo, 4))
        dur = max(0.08, n.duration)
        key = (round(start, 2), n.pitch)
        if key in seen or start > duration:
            continue
        seen.add(key)
        q.append(NoteEvent(start=round(start, 3), duration=round(min(dur, 2.0), 3),
                           pitch=n.pitch, velocity=n.velocity, source=n.source))
    q.sort(key=lambda n: n.start)
    q = q[:400]
    fingers = assign_mono([n.pitch - capo for n in q], tuning=tuning)
    out = []
    for n, f in zip(q, fingers):
        if f is None:
            continue
        n.string = 6 - f.string
        n.fret = f.fret
        out.append(n)
    return TrackInfo(
        id="lead", name="Lead Guitar", name_ru="Соло-гитара",
        instrument="electric_guitar", midi_program=30, channel=1,
        tuning=tuning_names(tuning), capo=capo, role="lead", notes=out,
    )


def _build_bass(notes: list[NoteEvent], bars: list[BarInfo], grid: BeatGrid,
                duration: float, warnings: list[str] | None = None,
                stem_engine: str = "", force: bool = False) -> TrackInfo | None:
    low_notes = [n for n in notes if 28 <= n.pitch <= 55]
    pseudo = stem_engine not in {"htdemucs", "htdemucs_6s", "muscriptor"}
    if pseudo or not notes or (not force and len(low_notes) < max(8, len(bars) * 4)):
        if warnings is not None:
            warnings.append("Бас: гибрид транскрипции и гармонии (мало уверенных нот)")
        return _bass_hybrid(low_notes, bars, grid, duration)
    notes = low_notes
    # На басу берём самую низкую ноту в каждом onset-кластере.
    notes = sorted(notes, key=lambda n: (n.start, n.pitch))
    low: list[NoteEvent] = []
    i = 0
    while i < len(notes):
        group = [notes[i]]
        j = i + 1
        while j < len(notes) and notes[j].start - notes[i].start < 0.05:
            group.append(notes[j])
            j += 1
        low.append(min(group, key=lambda n: n.pitch))
        i = j
    q = []
    seen = set()
    for n in low:
        if not (26 <= n.pitch <= 67):
            continue
        start = max(0.0, _quantize_time(n.start, grid.tempo, 4))
        key = (round(start, 2), n.pitch)
        if key in seen or start > duration:
            continue
        seen.add(key)
        q.append(NoteEvent(start=round(start, 3), duration=round(max(0.08, min(n.duration, 2.0)), 3),
                           pitch=n.pitch, velocity=n.velocity, source=n.source))
    if len(q) < 2:
        return None
    q.sort(key=lambda n: n.start)
    fingers = assign_mono([n.pitch for n in q], tuning="bass_standard", max_fret=17)
    out = []
    for n, f in zip(q, fingers):
        if f is None:
            continue
        n.string = 4 - f.string
        n.fret = f.fret
        out.append(n)
    return TrackInfo(
        id="bass", name="Bass", name_ru="Бас", instrument="electric_bass",
        midi_program=33, channel=2, tuning=tuning_names("bass_standard"),
        role="bass", notes=out,
    )


def _build_guitar(notes: list[NoteEvent], grid: BeatGrid, duration: float,
                  tuning: str = "standard", capo: int = 0) -> TrackInfo | None:
    """Полифоническая гитарная дорожка из MuScriptor: аккорды/двойные ноты."""
    notes = sorted(notes, key=lambda n: (n.start, n.pitch))
    out: list[NoteEvent] = []
    i = 0
    while i < len(notes):
        group = [notes[i]]
        j = i + 1
        while j < len(notes) and notes[j].start - notes[i].start < 0.06:
            group.append(notes[j])
            j += 1
        pitches = sorted({n.pitch for n in group if 40 <= n.pitch <= 88})
        fingers = assign_chord([p - capo for p in pitches], tuning=tuning, max_fret=19) if pitches else None
        if fingers:
            start = max(0.0, _quantize_time(notes[i].start, grid.tempo, 4))
            dur = max(0.08, min(2.0, max(n.duration for n in group)))
            if start <= duration:
                for f, pitch in zip(fingers, pitches):
                    out.append(NoteEvent(start=round(start, 3), duration=round(dur, 3),
                                         pitch=pitch, velocity=88, string=6 - f.string,
                                         fret=f.fret, source="muscriptor"))
        i = j
    if len(out) < 6:
        return None
    out = _dedupe_notes(out)[:1200]
    return TrackInfo(
        id="guitar", name="Guitar (transcription)", name_ru="Гитара (транскрипция)",
        instrument="electric_guitar", midi_program=29, channel=3,
        tuning=tuning_names(tuning), capo=capo, role="guitar", notes=out,
    )


def _dedupe_notes(notes: list[NoteEvent]) -> list[NoteEvent]:
    if not notes:
        return notes
    notes = sorted(notes, key=lambda n: (n.start, n.pitch, n.string or 0))
    out: list[NoteEvent] = []
    for n in notes:
        dup = False
        for m in out[-12:]:
            if n.pitch == m.pitch and (n.string or 0) == (m.string or 0) and abs(n.start - m.start) < 0.07:
                dup = True
                break
        if not dup:
            out.append(n)
    return out


def _bass_hybrid(notes: list[NoteEvent], bars: list[BarInfo], grid: BeatGrid,
                 duration: float) -> TrackInfo | None:
    """Аккордовый каркас + реальные низкие ноты там, где они есть.

    Это устойчивее, чем полная подмена баса: даже если Basic Pitch
    растерял половину нот, линия остаётся играбельной и не врёт по корням.
    """
    track = TrackInfo(
        id="bass", name="Bass", name_ru="Бас", instrument="electric_bass",
        midi_program=33, channel=2, tuning=tuning_names("bass_standard"), role="bass",
    )
    step = grid_step(grid.tempo, 2)
    low = [n for n in notes if 28 <= n.pitch <= 55]
    for b in bars:
        ch = parse_harte(b.chord)
        if ch is None:
            continue
        candidates = [p for p in range(28, 48) if p % 12 == ch.root]
        if not candidates:
            continue
        root = min(candidates, key=lambda p: abs(p - 38))
        pattern = [(0, root), (2, root), (4, root + 7), (6, root + 12)]
        bar_low = [n for n in low if b.start - 0.02 <= n.start < b.end]
        for slot, pitch in pattern:
            t = b.start + slot * step
            if t >= b.end or t > duration:
                continue
            near = [n for n in bar_low if abs(n.start - t) <= step * 0.45]
            if near:
                pitch = min(n.pitch for n in near)
            track.notes.append(NoteEvent(
                start=round(t, 3), duration=round(step * 0.85, 3),
                pitch=pitch, velocity=78 if slot == 0 else 66, source="hybrid",
            ))
    if not track.notes:
        return _bass_from_chords(bars, grid, duration)
    fingers = assign_mono([n.pitch for n in track.notes], tuning="bass_standard", max_fret=17)
    for n, f in zip(track.notes, fingers):
        if f is not None:
            n.string = 4 - f.string
            n.fret = f.fret
    return track


def _bass_from_chords(bars: list[BarInfo], grid: BeatGrid, duration: float) -> TrackInfo | None:
    track = TrackInfo(
        id="bass", name="Bass", name_ru="Бас", instrument="electric_bass",
        midi_program=33, channel=2, tuning=tuning_names("bass_standard"), role="bass",
    )
    step = grid_step(grid.tempo, 2)
    for b in bars:
        ch = parse_harte(b.chord)
        if ch is None:
            continue
        root_pc = ch.root
        # Ближайшая к E2-A2 рутовая нота.
        candidates = [p for p in range(28, 48) if p % 12 == root_pc]
        if not candidates:
            continue
        root = min(candidates, key=lambda p: abs(p - 36))
        fifth = root + 7
        octave = root + 12
        pattern = [(0, root), (2, root), (4, fifth), (6, octave)]
        for slot, pitch in pattern:
            start = b.start + slot * step
            if start >= b.end or start > duration:
                continue
            track.notes.append(NoteEvent(
                start=round(start, 3), duration=round(step * 0.85, 3),
                pitch=pitch, velocity=78 if slot == 0 else 66, source="harmony",
            ))
    if not track.notes:
        return None
    fingers = assign_mono([n.pitch for n in track.notes], tuning="bass_standard", max_fret=17)
    for n, f in zip(track.notes, fingers):
        if f is not None:
            n.string = 4 - f.string
            n.fret = f.fret
    return track


def _quantize_drums(drums: list[DrumEvent], grid: BeatGrid, duration: float) -> list[DrumEvent]:
    step = grid_step(grid.tempo, 4)
    out = []
    seen = set()
    for d in sorted(drums, key=lambda x: x.start):
        if d.start < 0 or d.start > duration:
            continue
        start = round(round(d.start / step) * step, 3)
        key = (round(start, 2), d.articulation)
        if key in seen:
            continue
        seen.add(key)
        d.start = start
        d.duration = 0.08
        out.append(d)
    return out[:2500]


def _drum_pattern(bars: list[BarInfo], tempo: float) -> list[DrumEvent]:
    step = 60.0 / tempo / 4
    out = []
    for b in bars:
        bar_len = b.end - b.start
        for slot in range(16):
            t = b.start + slot * step
            if t >= b.end:
                break
            arts = []
            if slot in (0, 6, 8, 11):
                arts.append(("KickHit", 36))
            if slot in (4, 12):
                arts.append(("SnareHit", 38))
            if slot % 2 == 0:
                arts.append(("HiHatclosed", 42))
            for a, midi in arts:
                out.append(DrumEvent(start=round(t, 3), articulation=a, midi=midi,
                                     velocity=88 if slot % 4 == 0 else 65))
    return out
