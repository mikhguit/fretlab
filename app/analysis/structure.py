"""Грубая сегментация формы: повторяющиеся 4/8-тактовые фразы.

Задача — не назвать «припев», а дать гитаристу навигацию A/B/C и
подсветить повторяющиеся гармонические блоки. Названия секций
пользователь может переименовать в интерфейсе.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from ..schemas import BarInfo, SectionInfo


def _signature(bars: list[BarInfo], a: int, b: int) -> tuple[str, ...]:
    return tuple((bars[i].chord or "N.C.") for i in range(a, b))


def detect_sections(bars: list[BarInfo]) -> list[SectionInfo]:
    if not bars:
        return []
    n = len(bars)
    block = 8 if n >= 16 else (4 if n >= 8 else max(2, n))
    blocks = [(i, min(i + block, n)) for i in range(0, n, block)]
    sigs = [_signature(bars, a, b) for a, b in blocks]
    # Группируем одинаковые последовательности аккордов.
    groups: dict[tuple[str, ...], list[int]] = defaultdict(list)
    for i, s in enumerate(sigs):
        groups[s].append(i)
    # Упорядочиваем группы по первому появлению, даём буквы.
    order = sorted(groups, key=lambda s: min(groups[s]))
    letter = {s: chr(ord("A") + i) for i, s in enumerate(order)}
    # Если блоков слишком много уникальных — буквы закончатся; используем A1...
    labels = [letter[s] for s in sigs]

    out: list[SectionInfo] = []
    for (a, b), lab in zip(blocks, labels):
        start, end = bars[a].start, bars[b - 1].end
        if out and out[-1].label == lab and abs(out[-1].end - start) < 1e-3:
            out[-1].end = end
            out[-1].bars += b - a
        else:
            out.append(SectionInfo(label=lab, start=start, end=end, bars=b - a))
    return out


def section_for_bar(bars: list[BarInfo], sections: list[SectionInfo]) -> None:
    for b in bars:
        for s in sections:
            if s.start <= b.start < s.end:
                b.section = s.label
                break
