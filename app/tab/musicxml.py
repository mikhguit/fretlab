"""MusicXML 4.0: универсальный экспорт для Guitar Pro / MuseScore / DAW.

MusicXML импортируют Guitar Pro 6+, MuseScore, Sibelius, Dorico, Logic.
Табы кодируются через <technical><string>/<fret>, барабаны — через
<unpitched> + percussion clef. Это не заменяет .gp5, но даёт
GP-совместимый файл без проприетарных библиотек.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from ..schemas import BarInfo, DrumEvent, NoteEvent, TrackInfo
from ..theory import MAJOR_SCALE, MINOR_SCALE, pc_of

DIVISIONS = 4  # 16-я = 1, четверть = 4
DUR_TYPE = {1: "16th", 2: "eighth", 4: "quarter", 8: "half", 16: "whole"}

MAJOR_FIFTHS = {0: 0, 7: 1, 2: 2, 9: 3, 4: 4, 11: 5, 6: 6, 5: -1, 10: -2, 3: -3, 8: -4, 1: -5}

DRUMS = {
    "KickHit": ("F", 4, None, "Bass Drum"),
    "Kickhit2": ("F", 4, None, "Bass Drum"),
    "SnareHit": ("C", 5, None, "Snare Drum"),
    "Snaresidestick": ("C", 5, "x", "Side Stick"),
    "HiHatclosed": ("G", 5, "x", "Closed Hi-Hat"),
    "HiHatopen": ("G", 5, "x", "Open Hi-Hat"),
    "PedalHiHathit": ("D", 5, "x", "Pedal Hi-Hat"),
    "Crashhighhit": ("A", 5, "x", "Crash Cymbal"),
    "Crashmediumhit": ("A", 5, "x", "Crash Cymbal"),
    "Ridemiddle": ("F", 5, "x", "Ride Cymbal"),
    "Ridebell": ("F", 5, "x", "Ride Bell"),
    "LowFloorTomhit": ("A", 4, None, "Low Floor Tom"),
    "LowTomhit": ("D", 5, None, "Low Tom"),
    "MidTomhit": ("E", 5, None, "Mid Tom"),
    "HighTomhit": ("F", 5, None, "High Tom"),
    "HighFloorTomhit": ("B", 4, None, "High Floor Tom"),
    "Claphit": ("C", 5, None, "Hand Clap"),
}


def _sub(parent: ET.Element, tag: str, text: str | None = None, **attrs: str) -> ET.Element:
    el = ET.SubElement(parent, tag, {k: str(v) for k, v in attrs.items()})
    if text is not None:
        el.text = text
    return el


def _pitch(midi: int, flats: bool) -> tuple[str, int, int]:
    names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
    flat_names = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
    if flats:
        base = flat_names[midi % 12]
        if "#" in base:
            base = names[midi % 12]
        alter = -1 if "b" in base else 0
        step = base[0]
    else:
        step = names[midi % 12][0]
        alter = 1 if "#" in names[midi % 12] else 0
    return step, alter, midi // 12 - 1


def _fifths(result) -> int:
    tonic = pc_of(result.key.tonic)
    if result.key.mode == "major":
        return MAJOR_FIFTHS.get(tonic, 0)
    rel = (tonic + 3) % 12
    return MAJOR_FIFTHS.get(rel, 0)


def _expected_slots(bar: BarInfo) -> int:
    return 16


def _bucket(track: TrackInfo, bar: BarInfo, step: float) -> dict[int, list]:
    out: dict[int, list] = {}
    for n in track.notes:
        if n.start < bar.start - step * 0.51 or n.start >= bar.end:
            continue
        slot = max(0, min(15, int(round((n.start - bar.start) / step))))
        out.setdefault(slot, []).append(n)
    for d in track.drums:
        if d.start < bar.start - step * 0.51 or d.start >= bar.end:
            continue
        slot = max(0, min(15, int(round((d.start - bar.start) / step))))
        out.setdefault(slot, []).append(d)
    return out


def _snap(slots: int, available: int) -> int:
    slots = max(1, min(slots, available))
    for d in (16, 8, 4, 2, 1):
        if d <= slots:
            return d
    return 1


def _add_note(parent: ET.Element, note: NoteEvent, duration: int, flats: bool,
              drum: DrumEvent | None = None, part_id: str = "P1") -> None:
    el = _sub(parent, "note")
    if drum is not None:
        disp = DRUMS.get(drum.articulation, ("C", 5, None, "Percussion"))
        unp = _sub(el, "unpitched")
        _sub(unp, "display-step", disp[0])
        _sub(unp, "display-octave", str(disp[1]))
        if disp[2]:
            _sub(el, "notehead", disp[2])
    else:
        step, alter, octave = _pitch(note.pitch, flats)
        p = _sub(el, "pitch")
        _sub(p, "step", step)
        if alter:
            _sub(p, "alter", str(alter))
        _sub(p, "octave", str(octave))
    _sub(el, "duration", str(duration))
    if drum is not None:
        _sub(el, "instrument", id=part_id + "-I1")
    _sub(el, "voice", "1")
    _sub(el, "type", DUR_TYPE.get(duration, "16th"))
    _sub(el, "staff", "1")
    if drum is None and note.string is not None and note.fret is not None:
        nots = _sub(el, "notations")
        tech = _sub(nots, "technical")
        _sub(tech, "string", str(note.string))
        _sub(tech, "fret", str(note.fret))


def _add_rest(parent: ET.Element, duration: int) -> None:
    el = _sub(parent, "note")
    _sub(el, "rest")
    _sub(el, "duration", str(duration))
    _sub(el, "type", DUR_TYPE.get(duration, "16th"))
    _sub(el, "voice", "1")
    _sub(el, "staff", "1")


def _measure_notes(part: ET.Element, track: TrackInfo, bar: BarInfo, bar_period: float,
                   flats: bool, first: bool, tempo: float, key_fifths: int,
                   time_sig: int, key_mode: str = "major", part_id: str = "P1") -> None:
    m = _sub(part, "measure", number=str(bar.index + 1))
    if first:
        attrs = _sub(m, "attributes")
        _sub(attrs, "divisions", str(DIVISIONS))
        key = _sub(attrs, "key")
        _sub(key, "fifths", str(key_fifths))
        _sub(key, "mode", key_mode)
        ts = _sub(attrs, "time")
        _sub(ts, "beats", str(time_sig))
        _sub(ts, "beat-type", "4")
        clef = _sub(attrs, "clef")
        if track.id == "drums":
            _sub(clef, "sign", "percussion")
            _sub(clef, "line", "2")
        else:
            _sub(clef, "sign", "G" if track.id != "bass" else "F")
            _sub(clef, "line", "2" if track.id != "bass" else "4")
        if track.id in {"rhythm", "lead", "bass"}:
            details = _sub(attrs, "staff-details")
            _sub(details, "staff-lines", "6" if track.id != "bass" else "4")
            if getattr(track, "capo", 0):
                _sub(details, "capo", str(track.capo))
            tuning = track.tuning or (["E4", "B3", "G3", "D3", "A2", "E2"] if track.id != "bass"
                                      else ["G2", "D2", "A1", "E1"])
            for i, name in enumerate(reversed(tuning), start=1):
                st = _sub(details, "staff-tuning", line=str(i))
                step = name[0]
                _sub(st, "tuning-step", step)
                if "#" in name:
                    _sub(st, "tuning-alter", "1")
                if "b" in name:
                    _sub(st, "tuning-alter", "-1")
                octave = name[-1]
                _sub(st, "tuning-octave", octave)
        direction = _sub(m, "direction", placement="above")
        dtype = _sub(direction, "direction-type")
        metro = _sub(dtype, "metronome")
        _sub(metro, "beat-unit", "quarter")
        _sub(metro, "per-minute", f"{tempo:.0f}")
        _sub(direction, "sound", tempo=f"{tempo:.2f}")

    step = (bar.end - bar.start) / 16.0
    buckets = _bucket(track, bar, step)
    slot = 0
    while slot < 16:
        hit = buckets.get(slot)
        nxt = min([s for s in buckets if s > slot] or [16])
        if hit:
            dur = _snap((nxt - slot) if nxt > slot else 1, max(1, 16 - slot))
            if track.drums:
                for d in hit:
                    if isinstance(d, DrumEvent):
                        _add_note(m, NoteEvent(start=d.start, duration=0.1, pitch=d.midi or 38),
                                  dur, flats, drum=d, part_id=part_id)
            else:
                # аккорд: первый без <chord/>, остальные с <chord/>
                for i, n in enumerate(hit):
                    _add_note(m, n, dur, flats, part_id=part_id)
                    if i < len(hit) - 1:
                        # MusicXML: <chord/> идёт перед <pitch>.
                        last = m[-1]
                        last.insert(0, ET.Element("chord"))
            slot += max(1, dur)
        else:
            gap = max(1, nxt - slot)
            while gap > 0:
                d = _snap(gap, gap)
                _add_rest(m, d)
                gap -= d
                slot += d
    barline = _sub(m, "barline", location="right")
    _sub(barline, "bar-style", "light-heavy")


def write_musicxml(result, bars: list[BarInfo], path: str | Path) -> Path:
    path = Path(path)
    flats = "b" in (result.key.tonic or "")
    root = ET.Element("score-partwise", version="4.0")
    work = _sub(root, "work")
    _sub(work, "work-title", result.title or "LAD")
    ident = _sub(root, "identification")
    _sub(ident, "creator", result.artist or "", type="composer")
    enc = _sub(ident, "encoding")
    _sub(enc, "software", "LAD 0.1")
    _sub(enc, "encoding-date", result.created_at[:10])

    part_list = _sub(root, "part-list")
    tracks = [t for t in result.tracks if t.id != "vocals"]
    for i, t in enumerate(tracks, start=1):
        sp = _sub(part_list, "score-part", id=f"P{i}")
        _sub(sp, "part-name", t.name)
        _sub(sp, "part-abbreviation", t.name[:4])
        si = _sub(sp, "score-instrument", id=f"P{i}-I1")
        _sub(si, "instrument-name", "Drum Set" if t.id == "drums" else t.name)
        mi = _sub(sp, "midi-instrument", id=f"P{i}-I1")
        _sub(mi, "midi-channel", "10" if t.id == "drums" else str((t.channel % 9) + 1))
        _sub(mi, "midi-program", "1" if t.id == "drums" else str(t.midi_program + 1))
        if t.id == "drums":
            _sub(mi, "midi-unpitched", "36")

    bar_period = 60.0 / result.tempo * (result.time_signature or 4)
    for i, t in enumerate(tracks, start=1):
        part = _sub(root, "part", id=f"P{i}")
        for j, b in enumerate(bars):
            _measure_notes(part, t, b, bar_period, flats, j == 0, result.tempo,
                           _fifths(result), result.time_signature or 4,
                           key_mode=result.key.mode, part_id=f"P{i}")
    ET.indent(root, space="  ")
    tree = ET.ElementTree(root)
    tree.write(str(path), encoding="utf-8", xml_declaration=True)
    return path
