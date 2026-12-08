"""Музыкальная теория: Harte-аккорды, тональности, ступени, капо.

Harte-нотация — стандарт разметки аккордов (ISMIR 2005), её отдаёт BTC:
`C:maj`, `A:min7`, `F#:hdim7`, `N`. Здесь мы приводим её к человеческому
виду и считаем функциональную гармонию без внешних тяжёлых зависимостей.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SHARPS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLATS = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
PC = {n: i for i, n in enumerate(SHARPS)}
PC.update({n: i for i, n in enumerate(FLATS)})
PC.update({"B#": 0, "Cb": 11, "E#": 5, "Fb": 4})

MAJOR_SCALE = [0, 2, 4, 5, 7, 9, 11]
MINOR_SCALE = [0, 2, 3, 5, 7, 8, 10]

# quality -> (суффикс для отображения, интервалы от корня)
QUALITIES: dict[str, tuple[str, list[int]]] = {
    "maj": ("", [0, 4, 7]),
    "min": ("m", [0, 3, 7]),
    "7": ("7", [0, 4, 7, 10]),
    "maj7": ("maj7", [0, 4, 7, 11]),
    "min7": ("m7", [0, 3, 7, 10]),
    "minmaj7": ("mMaj7", [0, 3, 7, 11]),
    "dim": ("dim", [0, 3, 6]),
    "dim7": ("dim7", [0, 3, 6, 9]),
    "hdim7": ("m7b5", [0, 3, 6, 10]),
    "aug": ("aug", [0, 4, 8]),
    "sus2": ("sus2", [0, 2, 7]),
    "sus4": ("sus4", [0, 5, 7]),
    "6": ("6", [0, 4, 7, 9]),
    "min6": ("m6", [0, 3, 7, 9]),
    "9": ("9", [0, 4, 7, 10, 14]),
    "maj9": ("maj9", [0, 4, 7, 11, 14]),
    "min9": ("m9", [0, 3, 7, 10, 14]),
    "add9": ("add9", [0, 4, 7, 14]),
    "7sus4": ("7sus4", [0, 5, 7, 10]),
    "5": ("5", [0, 7, 12]),
    "11": ("11", [0, 4, 7, 10, 14, 17]),
    "min11": ("m11", [0, 3, 7, 10, 14, 17]),
    "maj13": ("maj13", [0, 4, 7, 11, 14, 21]),
    "13": ("13", [0, 4, 7, 10, 14, 21]),
    "min13": ("m13", [0, 3, 7, 10, 14, 21]),
}

# Синонимы, которые встречаются в Harte-разметке и в пользовательских файлах.
QUALITY_ALIASES = {
    "maj": "maj", "major": "maj", "M": "maj",
    "min": "min", "minor": "min", "m": "min",
    "hdim": "hdim7", "half-dim": "hdim7", "m7b5": "hdim7",
    "dim": "dim", "o": "dim", "aug": "aug", "+": "aug",
    "dom7": "7", "maj7": "maj7", "min7": "min7",
    "sus": "sus4", "sus4": "sus4", "sus2": "sus2",
}


def pc_of(name: str) -> int:
    name = name.strip()
    if not name:
        raise ValueError("empty pitch")
    base = name[0].upper() + name[1:]
    if base not in PC:
        raise ValueError(f"unknown pitch {name!r}")
    return PC[base]


def note_name(pc: int, flats: bool = False) -> str:
    pc %= 12
    return (FLATS if flats else SHARPS)[pc]


def quality_intervals(quality: str) -> list[int]:
    q = quality.strip().lower()
    q = QUALITY_ALIASES.get(q, q)
    if q in QUALITIES:
        return QUALITIES[q][1]
    # Harte иногда пишет `maj7(*5)` / `min7(b9)` — берём базовое трезвучие.
    base = re.split(r"[(:/]", q, maxsplit=1)[0]
    base = QUALITY_ALIASES.get(base, base)
    if base in QUALITIES:
        return QUALITIES[base][1]
    if base.startswith("min"):
        return QUALITIES["min"][1]
    if base.startswith("maj"):
        return QUALITIES["maj"][1]
    return QUALITIES["maj"][1]


def quality_suffix(quality: str) -> str:
    q = quality.strip().lower()
    q = QUALITY_ALIASES.get(q, q)
    if q in QUALITIES:
        return QUALITIES[q][0]
    if q.startswith("min"):
        return "m"
    return ""


@dataclass(frozen=True)
class Chord:
    root: int
    quality: str
    bass: int | None = None

    @property
    def pcs(self) -> set[int]:
        return {(self.root + i) % 12 for i in quality_intervals(self.quality)}


def parse_harte(text: str, key_tonic: int | None = None) -> Chord | None:
    """Разбирает `C:maj7/E`, `A:min`, `N`, а также простые `Am7`, `F#`. """
    text = (text or "").strip()
    if not text or text.upper() in {"N", "N.C.", "NC", "NO_CHORD"}:
        return None

    # Harte: ROOT:QUALITY(/BASS)
    if ":" in text:
        root_s, rest = text.split(":", 1)
        bass_s = None
        if "/" in rest:
            rest, bass_s = rest.split("/", 1)
        root = pc_of(root_s)
        q = rest.strip().lower() or "maj"
        # `C:maj/3` — бас задан ступенью, а не нотой.
        bass = None
        if bass_s:
            bass_s = bass_s.strip()
            if bass_s in {"1", "2", "3", "4", "5", "6", "7", "b2", "b3", "b5", "b6", "b7"}:
                degree = int(bass_s.lstrip("b")) - 1
                bass = (root + (MAJOR_SCALE if "b" not in bass_s else MINOR_SCALE)[degree % 7]) % 12
            else:
                try:
                    bass = pc_of(bass_s)
                except ValueError:
                    bass = None
        return Chord(root=root, quality=q, bass=bass)

    # Простая запись: Am7, C, F#m, Gsus4
    m = re.match(r"^([A-Ga-g][#b]?)(.*)$", text)
    if not m:
        return None
    root = pc_of(m.group(1))
    raw = m.group(2).strip().lstrip(":").strip()
    if not raw:
        q = "maj"
    else:
        low = raw.lower()
        alias = {
            "m": "min", "min": "min", "minor": "min", "maj": "maj", "major": "maj",
            "7": "7", "m7": "min7", "min7": "min7", "maj7": "maj7",
            "dim": "dim", "dim7": "dim7", "m7b5": "hdim7", "hdim7": "hdim7",
            "aug": "aug", "+": "aug", "6": "6", "m6": "min6",
            "9": "9", "m9": "min9", "maj9": "maj9", "add9": "add9",
            "sus2": "sus2", "sus4": "sus4", "sus": "sus4", "5": "5",
            "7sus4": "7sus4", "11": "11", "m11": "min11", "13": "13",
            "m13": "min13", "maj13": "maj13",
        }
        q = alias.get(low, low)
    return Chord(root=root, quality=q)


def chord_label(chord: Chord | None, flats: bool = False) -> str:
    if chord is None:
        return "N.C."
    name = note_name(chord.root, flats) + quality_suffix(chord.quality)
    if chord.bass is not None and chord.bass != chord.root:
        name += "/" + note_name(chord.bass, flats)
    return name


def transpose_chord(chord: Chord, semitones: int) -> Chord:
    return Chord(
        root=(chord.root + semitones) % 12,
        quality=chord.quality,
        bass=(chord.bass + semitones) % 12 if chord.bass is not None else None,
    )


def prefer_flats(tonic_pc: int, mode: str) -> bool:
    # Бемольные тональности: F, Bb, Eb, Ab, Db, Gb и их миноры.
    flat_major = {5, 10, 3, 8, 1, 6}
    if mode == "major":
        return tonic_pc in flat_major
    relative_major = (tonic_pc + 3) % 12
    return relative_major in flat_major


def key_scale(tonic: int, mode: str) -> list[int]:
    base = MAJOR_SCALE if mode == "major" else MINOR_SCALE
    return [(tonic + i) % 12 for i in base]


def diatonic_degree(root_pc: int, tonic: int, mode: str) -> tuple[int | None, int]:
    """Возвращает (ступень 1..7, знак -1/0/+1) для корня аккорда."""
    scale = key_scale(tonic, mode)
    for i, pc in enumerate(scale):
        if pc == root_pc:
            return i + 1, 0
    # Хроматическая ступень: ищем ближайшую
    for i, pc in enumerate(scale):
        diff = (root_pc - pc + 6) % 12 - 6
        if abs(diff) == 1:
            return i + 1, diff
    return None, 0


def roman_numeral(chord: Chord, tonic: int, mode: str) -> str:
    degree, accidental = diatonic_degree(chord.root, tonic, mode)
    if degree is None:
        return "?"
    q = chord.quality.lower()
    is_minor = q.startswith("min") or q in {"dim", "hdim7", "dim7"}
    if is_minor:
        numeral = ["i", "ii", "iii", "iv", "v", "vi", "vii"][degree - 1]
    else:
        numeral = ["I", "II", "III", "IV", "V", "VI", "VII"][degree - 1]
    prefix = "" if accidental == 0 else ("b" if accidental < 0 else "#")
    suffix = ""
    if q in {"dim", "dim7"}:
        suffix = "°"
    elif q == "hdim7":
        suffix = "ø7"
    elif q == "aug":
        suffix = "+"
    elif q in {"7", "maj7", "min7", "minmaj7"}:
        suffix = "7"
    elif q in {"9", "maj9", "min9", "add9"}:
        suffix = "9"
    elif q in {"6", "min6"}:
        suffix = "6"
    elif q.startswith("sus"):
        suffix = q
    return prefix + numeral + suffix


def estimate_key_from_chords(chords: list[tuple[float, Chord | None]], chroma: list[float] | None = None) -> tuple[int, str, float]:
    """Оценка тональности по длительностям аккордов (+ хромаграмме, если есть).

    Возвращает (tonic_pc, mode, confidence 0..1).
    """
    weight = [0.0] * 12
    for dur, ch in chords:
        if ch is None:
            continue
        w = max(0.0, dur)
        weight[ch.root] += w * 1.6
        for pc in ch.pcs:
            weight[pc] += w
    if chroma and len(chroma) == 12:
        s = sum(chroma) or 1.0
        for i in range(12):
            weight[i] += 2.0 * chroma[i] / s

    best = (0, "major", -1e9)
    for tonic in range(12):
        for mode, profile in (("major", MAJOR_SCALE), ("minor", MINOR_SCALE)):
            scale = {(tonic + i) % 12 for i in profile}
            score = sum(w for pc, w in enumerate(weight) if pc in scale)
            # Тоника и доминанта — сильные якоря.
            score += 0.9 * weight[tonic]
            score += 0.45 * weight[(tonic + 7) % 12]
            if mode == "minor":
                score += 0.25 * weight[(tonic + 3) % 12]
            # Штраф за хроматику, чтобы не выбирать «всё подряд».
            score -= 0.12 * sum(w for pc, w in enumerate(weight) if pc not in scale)
            if score > best[2]:
                best = (tonic, mode, score)
    total = sum(weight) or 1.0
    conf = max(0.0, min(1.0, 0.5 + 0.5 * best[2] / max(total, 1e-9)))
    return best[0], best[1], round(conf, 3)


def relative_key(tonic: int, mode: str, flats: bool = False) -> str:
    if mode == "major":
        return f"{note_name((tonic + 9) % 12, flats)} minor"
    return f"{note_name((tonic + 3) % 12, flats)} major"


def key_label(tonic: int, mode: str, flats: bool = False) -> str:
    return f"{note_name(tonic, flats)} {mode}"


def capo_suggestions(tonic: int, mode: str, max_capo: int = 7) -> list[dict]:
    """Подбирает капо так, чтобы аккорды игрались в простых открытых формах."""
    easy_major = {0, 7, 2, 9, 4, 5}   # C G D A E F
    easy_minor = {9, 4, 2, 11, 7}     # Am Em Dm Bm Gm
    out = []
    for capo in range(0, max_capo + 1):
        shape_tonic = (tonic - capo) % 12
        shape_mode = mode
        if mode == "major":
            score = 3 if shape_tonic in easy_major else 0
            if shape_tonic in {0, 7, 2, 9}:
                score += 2
        else:
            score = 3 if shape_tonic in easy_minor else 0
            if shape_tonic in {9, 4}:
                score += 2
        # Минорные песни часто играют в относительном мажоре.
        rel_major = (shape_tonic + 3) % 12
        if mode == "minor" and rel_major in easy_major:
            score += 1
        out.append({
            "capo": capo,
            "shape_key": f"{note_name(shape_tonic)} {shape_mode}",
            "score": score,
        })
    out.sort(key=lambda x: (-x["score"], x["capo"]))
    return out
