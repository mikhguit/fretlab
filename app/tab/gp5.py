"""GP5 (Guitar Pro 5) export through PyGuitarPro."""
from __future__ import annotations

from pathlib import Path

from ..schemas import BarInfo, DrumEvent, NoteEvent, TrackInfo
from ..theory import FLATS, SHARPS
from .render import _midi_text

try:  # optional at import time; the API degrades gracefully if missing
    import guitarpro as gp
except Exception:  # pragma: no cover
    gp = None

_DRUM = {
    "KickHit": 36, "Kickhit2": 35, "SnareHit": 38, "Snaresidestick": 37,
    "HiHatclosed": 42, "HiHatopen": 46, "PedalHiHathit": 44,
    "Crashhighhit": 49, "Crashmediumhit": 57, "Ridemiddle": 51, "Ridebell": 53,
    "LowFloorTomhit": 41, "LowTomhit": 45, "MidTomhit": 47, "HighTomhit": 48,
    "HighFloorTomhit": 50, "Claphit": 39,
}


def available() -> bool:
    return gp is not None


def _drum_string(midi: int, articulation: str = "") -> int:
    # Guitar Pro stores percussion hits as notes on the six "strings"; keep one
    # articulation per string so a beat can contain kick + snare + hat safely.
    if articulation in {"HiHatclosed", "HiHatopen", "PedalHiHathit", "Ridemiddle", "Ridebell"}:
        return 1
    if articulation in {"SnareHit", "Snaresidestick", "Claphit"} or midi in {37, 38, 39, 40}:
        return 2
    if articulation in {"KickHit", "Kickhit2"} or midi in {35, 36}:
        return 3
    if articulation in {"LowFloorTomhit", "LowTomhit", "MidTomhit"} or midi in {41, 43, 45, 47}:
        return 4
    if articulation in {"Crashhighhit", "Crashmediumhit", "HighTomhit", "HighFloorTomhit"} or midi in {48, 49, 50, 57}:
        return 5
    return 6


def _tuning_values(track: TrackInfo) -> list[int]:
    """High -> low MIDI values for Guitar Pro strings."""
    if track.id == "drums":
        return [64, 59, 55, 50, 45, 40]
    out: list[int] = []
    for name in reversed(track.tuning or []):
        name = name.strip()
        if not name:
            continue
        pcs = {n: i for i, n in enumerate(SHARPS)}
        pcs.update({n: i for i, n in enumerate(FLATS)})
        try:
            pc = pcs[name[:-1]]
            octave = int(name[-1])
            out.append(12 * (octave + 1) + pc)
        except Exception:
            pass
    if track.id == "bass":
        return out or [43, 38, 33, 28]
    return out or [64, 59, 55, 50, 45, 40]


def _key_sig(result):
    if gp is None:
        return None
    # GP5 KeySignature enum exposes values around C; mapping is optional.
    return gp.KeySignature.CMajor


def write_gp5(result, bars: list[BarInfo], path: str | Path) -> Path:
    if gp is None:
        raise RuntimeError("PyGuitarPro is not installed")
    path = Path(path)
    song = gp.Song()
    song.title = _midi_text(result.title or "LAD")
    song.artist = _midi_text(result.artist or "LAD")
    song.tempo = int(round(result.tempo or 120))
    song.measureHeaders = []
    song.tracks = []
    ts_num = int(result.time_signature or 4)
    quarter = gp.Duration.quarterTime
    headers = []
    for i, _bar in enumerate(bars):
        header = gp.MeasureHeader(number=i + 1, start=i * ts_num * quarter)
        header.timeSignature = gp.TimeSignature(numerator=ts_num, denominator=gp.Duration(value=4))
        header.keySignature = _key_sig(result)
        song.addMeasureHeader(header)
        headers.append(header)

    def make_track(idx: int, track: TrackInfo) -> "gp.Track":
        percussion = track.id == "drums"
        strings = [gp.GuitarString(n, v) for n, v in enumerate(_tuning_values(track), start=1)]
        channel = gp.MidiChannel(
            channel=9 if percussion else min(15, max(0, track.channel)),
            effectChannel=9 if percussion else min(15, max(1, track.channel + 1)),
            instrument=0 if percussion else max(0, min(127, track.midi_program)),
            volume=104, balance=64,
        )
        tr = gp.Track(song, number=idx + 1, name=_midi_text(track.name or f"Track {idx + 1}"),
                      isPercussionTrack=percussion, strings=strings, channel=channel,
                      offset=0 if percussion or track.id == "bass" else int(track.capo or 0))
        return tr

    for idx, track in enumerate(result.tracks):
        if track.id == "vocals":
            continue
        tr = make_track(idx, track)
        song.tracks.append(tr)
        # Rebuild measures explicitly against the headers (Track's default factory
        # consumes the headers as they were at construction time).
        tr.measures = []
        for header in headers:
            m = gp.Measure(tr, header)
            tr.measures.append(m)
            voice = m.voices[0]
            voice.beats = []
            period = (header.timeSignature.numerator * header.timeSignature.denominator.time) / (quarter * 4)
            # 16th-note slot grid; enough resolution for all LAD exports.
            slots = max(1, int(round(period * 16)))
            bar = bars[header.number - 1]
            bar_len = max(0.01, bar.end - bar.start)
            for slot in range(slots):
                t0 = bar.start + (slot / slots) * bar_len
                t1 = bar.start + ((slot + 1) / slots) * bar_len
                notes = [n for n in track.notes if t0 - 0.01 <= n.start < t1 - 0.0001]
                hits = [d for d in track.drums if t0 - 0.01 <= d.start < t1 - 0.0001]
                beat = gp.Beat(voice, duration=gp.Duration(value=16))
                if notes or hits:
                    beat.status = gp.BeatStatus.normal
                    beat.notes = []
                    for n in notes:
                        fret = int(n.fret if n.fret is not None else 0)
                        string = int(n.string or 1)
                        beat.notes.append(gp.Note(beat, value=max(0, min(24, fret)),
                                                  velocity=int(n.velocity or 90),
                                                  string=max(1, min(6, string)),
                                                  type=gp.NoteType.normal))
                    for d in hits:
                        dmidi = d.midi or _DRUM.get(d.articulation, 42)
                        beat.notes.append(gp.Note(beat, value=max(0, min(127, dmidi)),
                                                  velocity=int(d.velocity or 90),
                                                  string=_drum_string(dmidi, d.articulation),
                                                  type=gp.NoteType.normal))
                else:
                    beat.status = gp.BeatStatus.rest
                voice.beats.append(beat)
    gp.write(song, str(path), version=(5, 1, 0))
    return path
