"""Экспорт: alphaTex для alphaTab, MIDI и текстовая карта аккордов."""
from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from pathlib import Path

from ..schemas import BarInfo, DrumEvent, NoteEvent, TrackInfo
from ..theory import note_name
from .fretboard import TUNINGS, tuning_names

DUR = {1: ".16", 2: ".8", 4: ".4", 8: ".2", 16: ".1"}
DRUM_MIDI = {
    "KickHit": 36, "Kickhit2": 35, "SnareHit": 38, "Snaresidestick": 37,
    "HiHatclosed": 42, "HiHatopen": 46, "PedalHiHathit": 44,
    "Crashhighhit": 49, "Crashmediumhit": 57, "Ridemiddle": 51, "Ridebell": 53,
    "LowFloorTomhit": 41, "LowTomhit": 45, "MidTomhit": 47, "HighTomhit": 48,
    "HighFloorTomhit": 50, "Claphit": 39,
}


_CYR = str.maketrans({
    "А": "A", "Б": "B", "В": "V", "Г": "G", "Д": "D", "Е": "E", "Ё": "E",
    "Ж": "Zh", "З": "Z", "И": "I", "Й": "Y", "К": "K", "Л": "L", "М": "M",
    "Н": "N", "О": "O", "П": "P", "Р": "R", "С": "S", "Т": "T", "У": "U",
    "Ф": "F", "Х": "Kh", "Ц": "Ts", "Ч": "Ch", "Ш": "Sh", "Щ": "Shch",
    "Ъ": "", "Ы": "Y", "Ь": "", "Э": "E", "Ю": "Yu", "Я": "Ya",
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
})


def _midi_text(text: str) -> str:
    """MIDI-метаданные исторически latin-1: кириллицу транслитерируем."""
    text = (text or "").translate(_CYR)
    try:
        text.encode("latin-1")
        return text
    except UnicodeEncodeError:
        return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii") or "LAD"


def _flats(result) -> bool:
    tonic = getattr(getattr(result, "key", None), "tonic", "") or ""
    return "b" in tonic


def _name_octave(midi: int) -> str:
    return f"{note_name(midi % 12)}{midi // 12 - 1}"


def _snap_duration(slots: int, available: int) -> int:
    """Округляет длительность вниз до поддерживаемой (1,2,4,8,16 долей сетки)."""
    slots = max(1, min(slots, available))
    for d in (16, 8, 4, 2, 1):
        if d <= slots:
            return d
    return 1


@dataclass
class _Hit:
    slot: int
    notes: list[NoteEvent]
    drums: list[DrumEvent]
    chord: str | None = None
    duration_slots: int = 1


def _track_grid(track: TrackInfo) -> int:
    return 8 if track.id == "rhythm" else 16


def _bar_hits(track: TrackInfo, bar: BarInfo, bar_period: float, grid: int) -> list[_Hit]:
    step = bar_period / grid
    buckets: dict[int, _Hit] = {}
    for n in track.notes:
        if n.start < bar.start - step * 0.51 or n.start >= bar.end:
            continue
        slot = int(round((n.start - bar.start) / step))
        slot = max(0, min(grid - 1, slot))
        h = buckets.get(slot)
        if h is None:
            h = _Hit(slot=slot, notes=[], drums=[])
            buckets[slot] = h
        h.notes.append(n)
        h.duration_slots = max(h.duration_slots, int(round(n.duration / step)))
    for d in track.drums:
        if d.start < bar.start - step * 0.51 or d.start >= bar.end:
            continue
        slot = int(round((d.start - bar.start) / step))
        slot = max(0, min(grid - 1, slot))
        h = buckets.get(slot)
        if h is None:
            h = _Hit(slot=slot, notes=[], drums=[])
            buckets[slot] = h
        h.drums.append(d)
    return [buckets[k] for k in sorted(buckets)]


def _alpha_notes(hit: _Hit, track: TrackInfo) -> str:
    tokens: list[str] = []
    if track.drums:
        # артикуляции уникальны в пределах удара
        seen = set()
        for d in hit.drums:
            if d.articulation not in seen:
                tokens.append(d.articulation)
                seen.add(d.articulation)
    else:
        for n in hit.notes:
            if n.string is not None and n.fret is not None:
                # string в NoteEvent: 1 = высокая
                tokens.append(f"{n.fret}.{n.string}")
            else:
                tokens.append(_name_octave(n.pitch))
    if not tokens:
        return "r"
    if len(tokens) == 1:
        return tokens[0]
    return "(" + " ".join(tokens) + ")"


def _chord_label_at(chords, t: float) -> str | None:
    for c in chords or []:
        if c.start <= t < c.end:
            return c.label
    return None


def _bar_to_alphatex(track: TrackInfo, bar: BarInfo, bar_period: float, grid: int,
                     chord_state: dict, chords, flats: bool) -> str:
    hits = _bar_hits(track, bar, bar_period, grid)
    by_slot = {h.slot: h for h in hits}
    unit = 16 // grid
    parts: list[str] = []
    slot = 0
    while slot < grid:
        h = by_slot.get(slot)
        nxt = next((s for s in sorted(by_slot) if s > slot), grid)
        if h is not None and (h.notes or h.drums):
            available = max(1, (nxt - slot) * unit)
            dur = _snap_duration(max(1, h.duration_slots) * unit, available)
            content = _alpha_notes(h, track)
            prop = ""
            if track.id == "rhythm":
                t = bar.start + slot * (bar_period / grid)
                label = _chord_label_at(chords, t) or bar.chord
                if label and label != "N.C." and label != chord_state.get("label"):
                    prop = '{ch "' + label.replace('"', "") + '"}'
                    chord_state["label"] = label
                elif label == "N.C.":
                    chord_state["label"] = None
            parts.append(f"{content}{DUR[dur]}{prop}")
            slot += max(1, dur // unit)
        else:
            gap = max(1, (nxt - slot) * unit)
            while gap > 0:
                d = _snap_duration(gap, gap)
                parts.append(f"r{DUR[d]}")
                gap -= d
                slot += max(1, d // unit)
    return " ".join(parts)


def score_to_alphatex(result, bars: list[BarInfo]) -> str:
    """Собирает полноценный alphaTex: несколько дорожек, табы, аккорды."""
    ts = result.time_signature or 4
    bar_period = 60.0 / result.tempo * ts
    lines: list[str] = []
    title = (result.title or "Без названия").replace('"', "'")
    artist = (result.artist or "").replace('"', "'")
    lines.append(f'\\title "{title}"')
    if artist:
        lines.append(f'\\artist "{artist}"')
    lines.append(f"\\tempo {result.tempo:.2f}")
    lines.append(f"\\ts {ts} 4")

    for track in result.tracks:
        if track.id == "vocals":
            continue
        short = {"rhythm": "R.Gtr", "lead": "L.Gtr", "guitar": "Gtr (tr)",
                 "bass": "Bass", "drums": "Drums"}.get(track.id, track.id)
        name = track.name.replace('"', "'")
        instrument = "percussion" if track.id == "drums" else str(track.midi_program)
        lines.append(f'\\track ("{name}" "{short}") {{ instrument {instrument} }}')
        if track.id == "drums":
            lines.append("\\articulation defaults")
            lines.append("\\clef neutral")
            lines.append("\\staff {score}")
        else:
            tuning = track.tuning or tuning_names("standard")
            lines.append("\\tuning (" + " ".join(tuning) + ")")
            lines.append("\\staff {tabs}")
            if track.id == "rhythm":
                # Диаграммы аккордов, включая смены внутри такта.
                seen = set()
                chord_labels = [c.label for c in (result.chords or []) if c.label and c.label != "N.C."]
                chord_labels += [b.chord for b in bars if b.chord and b.chord != "N.C."]
                for label in chord_labels:
                    if label not in seen:
                        seen.add(label)
                        v = _chord_shape_for_label(label)
                        if v:
                            frets = " ".join("x" if f < 0 else str(f) for f in reversed(v))
                            extra = ""
                            first = min([f for f in v if f > 0] or [0])
                            if first > 2 and 0 not in v:
                                extra = f" {{ firstfret {first} }}"
                            lines.append(f'\\chord ("{label}" {frets}){extra}')
        lines.append(":16")

        chord_state = {"label": None}
        for i, bar in enumerate(bars):
            content = _bar_to_alphatex(track, bar, bar_period, _track_grid(track),
                                       chord_state, result.chords, _flats(result))
            lines.append(content + (" |" if i < len(bars) - 1 else ""))
        lines.append("")
    return "\n".join(lines)


def _chord_shape_for_label(label: str) -> list[int] | None:
    from ..theory import parse_harte
    from .fretboard import chord_voicings

    ch = parse_harte(label)
    if ch is None:
        return None
    vs = chord_voicings(ch.root, ch.quality, limit=1)
    return vs[0]["frets_low_to_high"] if vs else None


def write_midi(result, bars: list[BarInfo], path: str | Path) -> Path:
    import mido

    path = Path(path)
    mid = mido.MidiFile(type=1, ticks_per_beat=480)
    tpb = 480
    tempo = mido.bpm2tempo(result.tempo)
    meta = mido.MidiTrack()
    meta.append(mido.MetaMessage("track_name", name=_midi_text(result.title or "LAD"), time=0))
    meta.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))
    meta.append(mido.MetaMessage("time_signature", numerator=result.time_signature,
                                 denominator=4, time=0))
    # Аккордовые маркеры по тактам.
    last_tick = 0
    for b in bars:
        tick = max(last_tick, int(round(b.start * result.tempo / 60.0 * tpb)))
        if b.chord and b.chord != "N.C.":
            meta.append(mido.MetaMessage("marker", text=_midi_text(b.chord), time=tick - last_tick))
            last_tick = tick
    meta.append(mido.MetaMessage("end_of_track", time=0))
    mid.tracks.append(meta)

    for tr in result.tracks:
        mt = mido.MidiTrack()
        mt.append(mido.MetaMessage("track_name", name=_midi_text(tr.name), time=0))
        mt.append(mido.Message("program_change", channel=tr.channel % 16,
                               program=max(0, min(127, tr.midi_program)), time=0))
        events: list[tuple[float, int, int, int]] = []
        if tr.drums:
            for d in tr.drums:
                midi_note = d.midi or DRUM_MIDI.get(d.articulation, 38)
                events.append((d.start, 1, midi_note, d.velocity))
                events.append((d.start + max(0.05, d.duration), 0, midi_note, 0))
        else:
            for n in tr.notes:
                events.append((n.start, 1, n.pitch, n.velocity))
                events.append((n.start + max(0.05, n.duration), 0, n.pitch, 0))
        events.sort(key=lambda e: (e[0], e[1]))
        now = 0
        for t, on, pitch, vel in events:
            tick = int(round(t * result.tempo / 60.0 * tpb))
            delta = max(0, tick - now)
            now = tick
            mt.append(mido.Message("note_on" if on else "note_off", note=max(0, min(127, pitch)),
                                   velocity=vel, channel=tr.channel % 16, time=delta))
        mt.append(mido.MetaMessage("end_of_track", time=0))
        mid.tracks.append(mt)
    mid.save(str(path))
    return path


def write_chord_chart(result, bars: list[BarInfo], path: str | Path) -> Path:
    path = Path(path)
    lines = [f"{result.title} — {result.artist or ''}".strip(), ""]
    lines.append(f"Тональность: {result.key.label}    Темп: {result.tempo:.1f} BPM    Размер: {result.time_signature}/4")
    lines.append("")
    cur = None
    for b in bars:
        if b.chord != cur:
            lines.append(f"[{_fmt_time(b.start)}] {b.chord} ({b.degree or ''})")
            cur = b.chord
    lines.append("")
    lines.append("Аккорды: " + "  ".join(dict.fromkeys(b.chord for b in bars if b.chord)))
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _fmt_time(t: float) -> str:
    m, s = divmod(int(round(t)), 60)
    return f"{m}:{s:02d}"


def render_all(result, bars: list[BarInfo], out_dir: str | Path) -> dict[str, Path]:
    from .musicxml import write_musicxml

    if not result.sheet and result.lyrics:
        from .chord_sheet import build_sheet

        result.sheet = build_sheet(result)

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tex = out / "score.alphatex"
    tex.write_text(score_to_alphatex(result, bars), encoding="utf-8")
    midi = write_midi(result, bars, out / "score.mid")
    chart = write_chord_chart(result, bars, out / "chords.txt")
    musicxml = write_musicxml(result, bars, out / "score.musicxml")
    from .lyrics_export import write_lrc, write_srt

    lrc = write_lrc(result, out / "lyrics.lrc")
    srt = write_srt(result, out / "lyrics.srt")
    from .chord_sheet import write_sheet_txt, write_chordpro
    from .gp5 import available as gp5_available, write_gp5

    sheet = write_sheet_txt(result, out / "chords_with_lyrics.txt")
    chordpro = write_chordpro(result, out / "chords_with_lyrics.cho")
    files = {"alphatex": tex, "midi": midi, "chords_txt": chart, "musicxml": musicxml,
             "lrc": lrc, "srt": srt, "sheet": sheet, "chordpro": chordpro}
    if gp5_available():
        try:
            files["gp5"] = write_gp5(result, bars, out / "score.gp5")
        except Exception as exc:  # noqa: BLE001
            import logging

            logging.getLogger("lad.render").exception("GP5 export failed: %s", exc)
    return files
