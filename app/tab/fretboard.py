"""Гриф: строи, аппликатура аккордов и распределение нот по струнам.

Алгоритм распределения — Viterbi для монодии и ограниченный перебор для
аккордов. Цель — играбельная аппликатура, а не минимальный номер лада.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

from ..theory import Chord, note_name, quality_intervals

# low -> high, MIDI
TUNINGS: dict[str, list[int]] = {
    "standard": [40, 45, 50, 55, 59, 64],
    "drop_d": [38, 45, 50, 55, 59, 64],
    "half_down": [39, 44, 49, 54, 58, 63],
    "open_g": [43, 47, 50, 55, 59, 62],
    "dadgad": [38, 45, 50, 55, 57, 62],
    "bass_standard": [28, 33, 38, 43],
}

TUNING_LABELS = {
    "standard": "Standard E",
    "drop_d": "Drop D",
    "half_down": "Half-step down",
    "open_g": "Open G",
    "dadgad": "DADGAD",
    "bass_standard": "Bass EADG",
}

# alphaTab ждёт струны от высокой к низкой.
def tuning_names(tuning: str) -> list[str]:
    names = []
    for pitch in reversed(TUNINGS[tuning]):
        pc = pitch % 12
        octave = pitch // 12 - 1
        names.append(f"{note_name(pc)}{octave}")
    return names


@dataclass(frozen=True)
class Fingering:
    string: int   # 0 = самая низкая струна, 5 = высокая (для гитары)
    fret: int

    @property
    def alpha_string(self) -> int:
        return 6 - self.string


@dataclass
class Position:
    string: int
    fret: int


def candidates(pitch: int, tuning: str = "standard", max_fret: int = 19) -> list[Fingering]:
    out = []
    for s, open_pitch in enumerate(TUNINGS[tuning]):
        fret = pitch - open_pitch
        if 0 <= fret <= max_fret:
            out.append(Fingering(s, fret))
    # Сначала низкие лады и средние струны — чуть более естественно.
    out.sort(key=lambda f: (f.fret > 12, f.fret, abs(f.string - (3 if tuning != "bass_standard" else 1))))
    return out


def _single_cost(f: Fingering, tuning: str) -> float:
    cost = 0.0
    if f.fret == 0:
        cost -= 0.35
    if f.fret > 12:
        cost += (f.fret - 12) * 0.35
    if f.fret > 7:
        cost += (f.fret - 7) * 0.06
    if tuning == "bass_standard":
        # На басу низкие ноты логичнее на нижних струнах.
        cost += f.string * 0.05
    return cost


def assign_mono(pitches: list[int], tuning: str = "standard", max_fret: int = 19,
                prev_fret: int | None = None) -> list[Fingering | None]:
    """Viterbi по последовательности нот (соло, бас)."""
    if not pitches:
        return []
    states: list[list[Fingering]] = [candidates(p, tuning, max_fret) for p in pitches]
    if any(not s for s in states):
        # Если нота вне диапазона — пропускаем её.
        pass
    dp: list[list[float]] = []
    back: list[list[int]] = []
    first = states[0] or [Fingering(0, 0)]
    dp.append([_single_cost(f, tuning) + (0.25 * abs(f.fret - (prev_fret or 5))) for f in first])
    back.append([-1] * len(first))
    for i in range(1, len(states)):
        cur = states[i] or [Fingering(0, 0)]
        prev = states[i - 1] or [Fingering(0, 0)]
        row, br = [], []
        for f in cur:
            best_cost, best_j = 1e18, 0
            for j, pf in enumerate(prev):
                move = abs(f.fret - pf.fret) * 0.9
                if f.string != pf.string:
                    move += 0.35
                if abs(f.fret - pf.fret) > 5:
                    move += 1.5
                c = dp[i - 1][j] + move
                if c < best_cost:
                    best_cost, best_j = c, j
            row.append(best_cost + _single_cost(f, tuning))
            br.append(best_j)
        dp.append(row)
        back.append(br)
    j = min(range(len(dp[-1])), key=lambda k: dp[-1][k])
    path: list[Fingering] = []
    for i in range(len(states) - 1, -1, -1):
        f = states[i][j] if states[i] else None
        path.append(f)
        j = back[i][j] if i > 0 else -1
        if j < 0 and i > 0:
            j = 0
    path.reverse()
    return path


def _chord_candidates(pitches: list[int], tuning: str, max_fret: int) -> list[list[Fingering]]:
    per_note = [candidates(p, tuning, max_fret) for p in sorted(set(pitches))]
    # Отсекаем струны, которые не могут быть использованы для нижних/верхних нот.
    return per_note


def assign_chord(pitches: list[int], tuning: str = "standard", max_fret: int = 19,
                 prev_position: float | None = None, max_span: int = 4) -> list[Fingering] | None:
    """Подбирает одну позицию для аккорда (все ноты одновременно)."""
    pitches = sorted(set(pitches))
    if not pitches:
        return None
    per_note = _chord_candidates(pitches, tuning, max_fret)
    if any(not c for c in per_note):
        return None
    # Ограничиваем перебор: оставляем не более 5 вариантов на ноту.
    per_note = [c[:5] for c in per_note]
    best: tuple[float, list[Fingering]] | None = None
    for combo in itertools.product(*per_note):
        strings = [f.string for f in combo]
        if len(set(strings)) != len(strings):
            continue
        if strings != sorted(strings) and len(combo) > 1:
            continue
        frets = [f.fret for f in combo if f.fret > 0]
        if not frets:
            frets = [0]
        span = max(frets) - min(frets)
        if span > max_span:
            continue
        pos = sum(frets) / len(frets)
        cost = span * 2.0 + sum(_single_cost(f, tuning) for f in combo)
        if prev_position is not None:
            cost += abs(pos - prev_position) * 0.7
        if best is None or cost < best[0]:
            best = (cost, list(combo))
    return best[1] if best else None


# ---------------------------------------------------------------------------
# Генерация аккордовых аппликатур
# ---------------------------------------------------------------------------
def _shape_score(frets: list[int], root_pc: int, intervals: list[int]) -> float:
    played = [f for f in frets if f >= 0]
    if len(played) < 3:
        return -1e9
    sounding = [TUNINGS["standard"][i] + f for i, f in enumerate(frets) if f >= 0]
    pcs = {p % 12 for p in sounding}
    if root_pc not in pcs:
        return -1e9
    if not pcs.issubset({(root_pc + i) % 12 for i in intervals}):
        return -1e9
    # Обязательные тоны: трезвучие, а для септаккордов ещё и септима.
    essential = set(intervals[:3])
    q = len(intervals)
    if q >= 4:
        essential.add(intervals[3])
    if not {(root_pc + i) % 12 for i in essential}.issubset(pcs):
        return -1e9
    if min(sounding) % 12 != root_pc:
        return -1e9
    open_frets = sum(1 for f in played if f == 0)
    fretted = [f for f in played if f > 0]
    span = (max(fretted) - min(fretted)) if fretted else 0
    if span > 4:
        return -1e9
    score = 10.0 + open_frets * 1.5 + len(played) * 0.5 - span * 0.9
    low = min(fretted) if fretted else 0
    if low == 0:
        score += 1.2
    elif low <= 5:
        score += 1.0
    elif low > 9:
        score -= 3.0
    # Баррэ-форма: много одинаковых ладов — удобно.
    if len(played) >= 5 and span <= 3:
        score += 0.6
    return score


# Проверенные открытые/баррэ-аппликатуры (low -> high). Для типовых
# гитарных аккордов они музыкальнее, чем результат автоперебора.
COMMON_SHAPES: dict[tuple[int, str], list[int]] = {
    (0, "maj"): [-1, 3, 2, 0, 1, 0], (2, "maj"): [-1, -1, 0, 2, 3, 2],
    (4, "maj"): [0, 2, 2, 1, 0, 0], (5, "maj"): [1, 3, 3, 2, 1, 1],
    (7, "maj"): [3, 2, 0, 0, 0, 3], (9, "maj"): [-1, 0, 2, 2, 2, 0],
    (10, "maj"): [-1, 1, 3, 3, 3, 1], (11, "maj"): [-1, 2, 4, 4, 4, 2],
    (1, "maj"): [-1, 4, 6, 6, 6, 4], (3, "maj"): [-1, 6, 8, 8, 8, 6],
    (6, "maj"): [2, 4, 4, 3, 2, 2], (8, "maj"): [4, 6, 6, 5, 4, 4],
    (9, "min"): [-1, 0, 2, 2, 1, 0], (4, "min"): [0, 2, 2, 0, 0, 0],
    (2, "min"): [-1, -1, 0, 2, 3, 1], (11, "min"): [-1, 2, 4, 4, 3, 2],
    (7, "min"): [3, 5, 5, 3, 3, 3], (5, "min"): [1, 3, 3, 1, 1, 1],
    (0, "min"): [-1, 3, 5, 5, 4, 3], (10, "min"): [-1, 1, 3, 3, 2, 1],
    (1, "min"): [-1, 4, 6, 6, 5, 4], (3, "min"): [-1, 6, 8, 8, 7, 6],
    (6, "min"): [2, 4, 4, 2, 2, 2], (8, "min"): [4, 6, 6, 4, 4, 4],
    (0, "7"): [-1, 3, 2, 3, 1, 0], (2, "7"): [-1, -1, 0, 2, 1, 2],
    (4, "7"): [0, 2, 0, 1, 0, 0], (7, "7"): [3, 2, 0, 0, 0, 1],
    (9, "7"): [-1, 0, 2, 0, 2, 0], (11, "7"): [-1, 2, 1, 2, 0, 2],
    (5, "7"): [1, 3, 1, 2, 1, 1], (10, "7"): [-1, 1, 3, 1, 3, 1],
    (0, "maj7"): [-1, 3, 2, 0, 0, 0], (2, "maj7"): [-1, -1, 0, 2, 2, 2],
    (4, "maj7"): [0, 2, 1, 1, 0, 0], (7, "maj7"): [3, 2, 0, 0, 0, 2],
    (9, "maj7"): [-1, 0, 2, 1, 2, 0], (11, "maj7"): [-1, 2, 4, 3, 4, 2],
    (0, "min7"): [-1, 3, 5, 3, 4, 3], (2, "min7"): [-1, -1, 0, 2, 1, 1],
    (4, "min7"): [0, 2, 0, 0, 0, 0], (7, "min7"): [3, 5, 3, 3, 3, 3],
    (9, "min7"): [-1, 0, 2, 0, 1, 0], (11, "min7"): [-1, 2, 4, 2, 3, 2],
    (5, "min7"): [1, 3, 1, 1, 1, 1], (10, "min7"): [-1, 1, 3, 1, 2, 1],
    (2, "sus4"): [-1, -1, 0, 2, 3, 3], (4, "sus4"): [0, 2, 2, 2, 0, 0],
    (7, "sus4"): [3, 5, 5, 5, 3, 3], (9, "sus4"): [-1, 0, 2, 2, 3, 0],
    (0, "sus4"): [-1, 3, 3, 0, 1, 1], (5, "sus4"): [1, 3, 3, 3, 1, 1],
}

_VOICING_CACHE: dict[tuple[int, str], list[dict]] = {}


def chord_voicings(root_pc: int, quality: str, limit: int = 8) -> list[dict]:
    """Возвращает играбельные аппликатуры для аккорда в стандартном строе.

    Перебор 6 струн × (лад/приглушено), только ноты аккорда. Кэшируется.
    """
    key = (root_pc, quality)
    if key in _VOICING_CACHE:
        return _VOICING_CACHE[key]
    intervals = quality_intervals(quality)
    pcs = {(root_pc + i) % 12 for i in intervals}
    options: list[list[int]] = []
    for string, open_pitch in enumerate(TUNINGS["standard"]):
        opts = [-1]
        for fret in range(0, 13):
            if (open_pitch + fret) % 12 in pcs:
                opts.append(fret)
        options.append(opts)

    found: list[tuple[float, list[int]]] = []
    for frets in itertools.product(*options):
        played = [f for f in frets if f >= 0]
        if not (3 <= len(played) <= 6):
            continue
        score = _shape_score(list(frets), root_pc, intervals)
        if score < -1e8:
            continue
        # Отсекаем совсем неудобные растяжки.
        fretted = [f for f in played if f > 0]
        if fretted and max(fretted) - min(fretted) > 4:
            continue
        found.append((score, list(frets)))
    curated = COMMON_SHAPES.get((root_pc, quality))
    if curated:
        found.append((999.0, list(curated)))
    found.sort(key=lambda x: -x[0])
    # Дедуплицируем по позиции/набору струн.
    out, seen = [], set()
    for score, frets in found:
        sig = tuple(frets)
        if sig in seen:
            continue
        seen.add(sig)
        out.append({
            "frets_low_to_high": frets,
            "score": round(score, 2),
            "first_fret": min([f for f in frets if f > 0] or [0]),
            "name": f"{note_name(root_pc)}{''}",
        })
        if len(out) >= limit:
            break
    _VOICING_CACHE[key] = out
    return out


def voicing_notes(voicing: list[int], capo: int = 0) -> list[tuple[int, int, int]]:
    """(string_index_low, fret_from_nut, midi_pitch) для аппликатуры."""
    out = []
    for s, fret in enumerate(voicing):
        if fret < 0:
            continue
        out.append((s, fret + capo, TUNINGS["standard"][s] + fret + capo))
    return out


def fret_label(fret: int, capo: int = 0) -> str:
    """В табах номер лада считается от порожка, капо добавляет сдвиг."""
    return str(fret + capo) if fret >= 0 else "x"
