"""Генератор локальных минусовок по стилям из аккордов разбора.

Никакого аудио из интернета: строим короткую аранжировку (барабаны, бас,
ритм-гитара) в выбранном стиле и отдаём alphaTex. Браузер синтезирует её
через alphaTab и даёт послушать/скачать WAV.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

from .schemas import (
    AnalysisResult, BarInfo, ChordEvent, DrumEvent, EngineInfo, KeyInfo,
    NoteEvent, TrackInfo,
)
from .tab.fretboard import assign_chord, assign_mono, chord_voicings, tuning_names, voicing_notes
from .tab.render import score_to_alphatex
from .theory import Chord, chord_label, note_name, parse_harte, pc_of

STYLES = {
    "blues": ("Blues", "Блюз"),
    "rock": ("Rock", "Рок"),
    "metal": ("Metal", "Металл"),
    "pop": ("Pop", "Поп"),
    "funk": ("Funk", "Фанк"),
    "jazz": ("Jazz", "Джаз"),
    "ballad": ("Ballad", "Баллада"),
    "reggae": ("Reggae", "Регги"),
}

_MAJOR = {"I": 0, "ii": 2, "iii": 4, "IV": 5, "V": 7, "vi": 9, "vii": 11}
_MINOR = {"i": 0, "ii": 2, "III": 3, "iv": 5, "v": 7, "VI": 8, "VII": 10}


def _q(root: int, quality: str) -> Chord:
    return Chord(root=root % 12, quality=quality)


def _generic_progression(tonic: int, mode: str, style: str, count: int) -> list[Chord]:
    major = mode == "major"
    if style == "blues":
        # 12-bar blues, dominant sevenths.
        degrees = [0, 5, 0, 0, 5, 5, 0, 0, 7, 5, 0, 7]
        return [_q(tonic + d, "7") for d in degrees[: count]] + [_q(tonic + degrees[i % 12], "7") for i in range(count - 12)] if count > 12 else [_q(tonic + d, "7") for d in degrees[:count]]
    if style == "jazz":
        degrees = [(2, "min7"), (7, "7"), (0, "maj7"), (9, "min7"), (2, "min7"), (7, "7"), (0, "maj7"), (0, "maj7")]
        return [_q(tonic + d, q) for d, q in (degrees * (count // len(degrees) + 1))[:count]]
    if style == "metal":
        degrees = [0, 8, 3, 10] if not major else [0, 5, 8, 10]
        return [_q(tonic + d, "5") for d in (degrees * (count // 4 + 1))[:count]]
    if style == "funk":
        degrees = [0, 0, 5, 5, 0, 0, 7, 10] if not major else [0, 5, 0, 5, 0, 7, 0, 5]
        return [_q(tonic + d, "7") for d in (degrees * (count // 8 + 1))[:count]]
    if style == "ballad":
        degrees = [0, 9, 5, 7] if major else [0, 8, 3, 7]
        return [_q(tonic + d, "maj" if major else "min") for d in (degrees * (count // 4 + 1))[:count]]
    if style == "reggae":
        degrees = [0, 7, 9, 5]
        return [_q(tonic + d, "maj") for d in (degrees * (count // 4 + 1))[:count]]
    # rock / pop
    degrees = [0, 7, 9, 5]
    return [_q(tonic + d, "maj" if major else "min") for d in (degrees * (count // 4 + 1))[:count]]


def _progression(result: AnalysisResult, style: str, count: int, use_song: bool) -> list[Chord]:
    tonic = pc_of(result.key.tonic)
    fallback = _generic_progression(tonic, result.key.mode, style, count)
    if not use_song or not result.bars:
        return fallback
    by_bar = {b.index: b.chord for b in result.bars}
    out: list[Chord] = []
    for i in range(count):
        ch = parse_harte(by_bar.get(i % max(1, len(result.bars)), ""))
        out.append(ch or fallback[i])
    return out


def _bass_midi(ch: Chord, octave: int = 2) -> list[int]:
    root = ch.root + 12 * (octave + 1)
    while root < 28:
        root += 12
    while root > 50:
        root -= 12
    root -= 12
    while root < 28:
        root += 12
    third = root + (3 if "min" in ch.quality or ch.quality in {"min7", "min6", "min9", "hdim7"} else 4)
    fifth = root + 7
    return [root, third, fifth, root + 12]


def _add_bass(track: TrackInfo, ch: Chord, start: float, bar: float, style: str) -> None:
    pitches = _bass_midi(ch)
    pattern: list[tuple[int, int, int]] = []
    if style in {"rock", "metal"}:
        for slot in range(0, 16, 2):
            pattern.append((slot, pitches[0], 2))
    elif style == "blues":
        pattern = [(0, pitches[0], 3), (3, pitches[2], 3), (6, pitches[1], 3),
                   (8, pitches[0], 3), (11, pitches[3], 3), (14, pitches[2], 2)]
    elif style == "jazz":
        pattern = [(0, pitches[0], 4), (4, pitches[2], 4), (8, pitches[1], 4), (12, pitches[3], 4)]
    elif style == "funk":
        pattern = [(0, pitches[0], 2), (3, pitches[0], 1), (6, pitches[0], 2),
                   (8, pitches[2], 2), (10, pitches[0], 1), (14, pitches[1], 2)]
    elif style == "reggae":
        pattern = [(0, pitches[0], 4), (8, pitches[2], 4)]
    elif style == "ballad":
        pattern = [(0, pitches[0], 8), (8, pitches[2], 8)]
    else:
        pattern = [(0, pitches[0], 4), (8, pitches[2], 4)]
    fingers = assign_mono([p for _, p, _ in pattern], tuning="bass_standard", max_fret=17)
    for (slot, pitch, dur), f in zip(pattern, fingers):
        if f is None:
            continue
        track.notes.append(NoteEvent(start=round(start + slot * bar / 16, 3),
                                     duration=round(dur * bar / 16, 3), pitch=pitch,
                                     velocity=90, string=4 - f.string, fret=f.fret, source="backing"))


def _guitar_pitches(ch: Chord, style: str) -> list[int]:
    if style in {"rock", "metal"}:
        root = 48 + ch.root
        return [root, root + 7, root + 12]
    voicings = chord_voicings(ch.root, ch.quality, limit=3)
    for v in voicings:
        frets = v.get("frets_low_to_high", [])
        notes = voicing_notes(frets)
        if len(notes) >= 3:
            return [p for _, _, p in notes]
    root = 52 + ch.root
    return [root, root + 4 if "min" not in ch.quality else root + 3, root + 7]


def _guitar_voicing(ch: Chord, style: str) -> list[tuple[int, int, int]]:
    pitches = _guitar_pitches(ch, style)
    fingers = assign_chord(pitches, tuning="standard", max_fret=19)
    if not fingers:
        return []
    return [(6 - f.string, f.fret, p) for f, p in zip(fingers, pitches)]


def _add_guitar(track: TrackInfo, ch: Chord, start: float, bar: float, style: str) -> None:
    notes = _guitar_voicing(ch, style)
    if not notes:
        return
    slots = {
        "rock": [(i, 2) for i in range(0, 16, 2)],
        "metal": [(i, 1) for i in range(0, 16, 1)],
        "pop": [(0, 4), (4, 4), (8, 4), (12, 4)],
        "blues": [(0, 3), (3, 3), (6, 2), (8, 3), (11, 3), (14, 2)],
        "funk": [(0, 1), (2, 1), (3, 1), (6, 1), (7, 1), (10, 1), (14, 1)],
        "jazz": [(0, 4), (4, 4), (8, 4), (12, 4)],
        "ballad": [(0, 4), (4, 4), (8, 4), (12, 4)],
        "reggae": [(2, 2), (6, 2), (10, 2), (14, 2)],
    }.get(style, [(0, 4), (8, 4)])
    if style == "ballad":
        # arpeggio instead of block chords
        for i, (s, fret, p) in enumerate((notes * 2)[:8]):
            track.notes.append(NoteEvent(start=round(start + (i * 2) * bar / 16, 3),
                                         duration=round(2 * bar / 16, 3), pitch=p,
                                         velocity=74, string=s, fret=fret, source="backing"))
        return
    for slot, dur in slots:
        for s, fret, pitch in notes:
            track.notes.append(NoteEvent(start=round(start + slot * bar / 16, 3),
                                         duration=round(dur * bar / 16, 3), pitch=pitch,
                                         velocity=92 if style in {"rock", "metal"} else 78,
                                         string=s, fret=fret, source="backing"))


def _add_drums(track: TrackInfo, start: float, bar: float, style: str) -> None:
    def hit(slot: int, art: str, vel: int = 95) -> None:
        track.drums.append(DrumEvent(start=round(start + slot * bar / 16, 3),
                                     duration=0.08, articulation=art, velocity=vel))

    if style == "metal":
        for s in range(0, 16, 2): hit(s, "KickHit", 110)
        for s in (4, 12): hit(s, "SnareHit", 112)
        for s in range(0, 16, 2): hit(s, "HiHatclosed", 82)
        hit(0, "Crashhighhit", 105)
    elif style == "funk":
        for s, art in [(0, "KickHit"), (3, "KickHit"), (6, "KickHit"), (8, "KickHit"), (10, "KickHit"), (14, "KickHit")]: hit(s, art, 108)
        for s in (4, 12): hit(s, "SnareHit", 110)
        for s in range(0, 16): hit(s, "HiHatclosed", 70 if s % 2 else 82)
    elif style == "blues":
        for s in (0, 6, 8, 14): hit(s, "KickHit")
        for s in (4, 12): hit(s, "SnareHit")
        for s in range(0, 16, 2): hit(s, "HiHatclosed", 70)
    elif style == "jazz":
        for s in range(0, 16, 2): hit(s, "Ridemiddle", 72)
        for s in (0, 8): hit(s, "KickHit", 70)
        for s in (4, 12): hit(s, "SnareHit", 60)
    elif style == "reggae":
        for s in (8,): hit(s, "KickHit", 100); hit(s, "SnareHit", 95)
        for s in (2, 6, 10, 14): hit(s, "HiHatclosed", 80)
    elif style == "ballad":
        for s in (0, 8): hit(s, "KickHit", 78)
        for s in (4, 12): hit(s, "SnareHit", 76)
        for s in (2, 6, 10, 14): hit(s, "HiHatclosed", 58)
    else:  # rock / pop
        for s in (0, 6, 8): hit(s, "KickHit", 105)
        for s in (4, 12): hit(s, "SnareHit", 105)
        for s in range(0, 16, 2): hit(s, "HiHatclosed", 80)
        if style == "rock": hit(0, "Crashhighhit", 100)


def build_backing(result: AnalysisResult, style: str, bars_count: int = 8,
                  tempo: float | None = None, use_song_chords: bool = True) -> dict:
    style = style if style in STYLES else "rock"
    bars_count = max(2, min(64, int(bars_count)))
    tempo = max(40.0, min(220.0, float(tempo or result.tempo or 100.0)))
    bar = 60.0 / tempo * 4
    chords = _progression(result, style, bars_count, use_song_chords)
    bars: list[BarInfo] = []
    chord_events: list[ChordEvent] = []
    for i, ch in enumerate(chords):
        start = i * bar
        label = chord_label(ch)
        bars.append(BarInfo(index=i, start=start, end=start + bar, chord=label))
        chord_events.append(ChordEvent(start=start, end=start + bar, label=label,
                                       root=note_name(ch.root), quality=ch.quality,
                                       degree=None, confidence=1.0))
    rhythm = TrackInfo(id="rhythm", name="Backing Guitar", name_ru="Гитара (минус)",
                       instrument="electric_guitar", midi_program=30, channel=0,
                       tuning=tuning_names("standard"), role="rhythm")
    bass = TrackInfo(id="bass", name="Backing Bass", name_ru="Бас (минус)",
                     instrument="electric_bass", midi_program=33, channel=1,
                     tuning=tuning_names("bass_standard"), role="bass")
    drums = TrackInfo(id="drums", name="Backing Drums", name_ru="Барабаны (минус)",
                      instrument="percussion", midi_program=0, channel=9, role="drums")
    for i, ch in enumerate(chords):
        start = i * bar
        _add_guitar(rhythm, ch, start, bar, style)
        _add_bass(bass, ch, start, bar, style)
        _add_drums(drums, start, bar, style)
    out = AnalysisResult(
        id="backing", title=f"{STYLES[style][0]} backing · {result.key.tonic}",
        artist="LAD", duration=round(bars_count * bar, 2), tempo=tempo,
        time_signature=4, key=result.key, capo_suggestion=0,
        engines=EngineInfo(beats="backing", chords="backing", notes="backing",
                           stems="backing", drums="backing", lyrics="none", devices="CPU"),
        chords=chord_events, bars=bars, sections=[], tracks=[rhythm, bass, drums],
        lyrics=[], sheet=[], warnings=[],
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    tex = score_to_alphatex(out, bars)
    return {"alphatex": tex, "style": style, "style_label": STYLES[style][0],
            "tempo": tempo, "bars": bars_count, "duration": out.duration,
            "title": out.title}
