"""Текст с аккордами: chord sheet в духе Ultimate Guitar / ChordPro.

Строки текста берутся из Whisper, аккорды — из BTC. Позиция аккорда
в строке рассчитывается по времени: начало аккорда -> доля длительности
строки -> номер символа. Это приближение, но для чтения и игры достаточно.
"""
from __future__ import annotations

from pathlib import Path

from ..schemas import SheetLine


def _active_chords(result, start: float, end: float):
    out = []
    for c in result.chords or []:
        if c.end <= start or c.start >= end:
            continue
        if not c.label or c.label == "N.C.":
            continue
        out.append(c)
    # Если аккорд начался до строки — он всё равно звучит в начале строки.
    active = None
    for c in result.chords or []:
        if c.start <= start < c.end and c.label and c.label != "N.C.":
            active = c
            break
    if active and (not out or out[0].label != active.label):
        out.insert(0, active)
    # Убираем повторы подряд.
    dedup = []
    for c in out:
        if not dedup or dedup[-1].label != c.label:
            dedup.append(c)
    return dedup


def _snap_to_word(text: str, pos: int) -> int:
    if pos <= 0:
        return 0
    if pos >= len(text):
        return max(0, len(text) - 1)
    if text[pos] == " " or text[pos - 1] == " ":
        return pos
    prev = text.rfind(" ", 0, pos)
    return prev + 1 if prev >= 0 else pos


def _place(chords, start: float, end: float, text: str) -> str:
    if not chords or not text:
        return ""
    width = max(1, len(text))
    span = max(0.01, end - start)
    positions = []
    for c in chords:
        pos = int(round((max(start, c.start) - start) / span * width))
        positions.append(_snap_to_word(text, max(0, min(width - 1, pos))))
    line = [" "] * width
    cursor = 0
    for c, pos in zip(chords, positions):
        pos = max(pos, cursor)
        label = c.label
        if pos + len(label) > len(line):
            line.extend([" "] * (pos + len(label) - len(line)))
        # Не затираем предыдущий аккорд.
        while pos < len(line) and line[pos] != " ":
            pos += 1
        for i, ch in enumerate(label):
            if pos + i < len(line):
                line[pos + i] = ch
        cursor = pos + len(label) + 1
    return "".join(line).rstrip()


def build_sheet(result) -> list[SheetLine]:
    lines: list[SheetLine] = []
    for lyric in result.lyrics or []:
        text = lyric.text.strip()
        if not text:
            continue
        chords = _active_chords(result, lyric.start, lyric.end)
        chord_line = _place(chords, lyric.start, lyric.end, text)
        section = None
        for s in result.sections or []:
            if s.start <= lyric.start < s.end:
                section = s.label
                break
        lines.append(SheetLine(start=lyric.start, end=lyric.end, text=text,
                               chord_line=chord_line, section=section))
    return lines


def _header(result) -> list[str]:
    out = [f"{result.title or 'Без названия'}" + (f" — {result.artist}" if result.artist else ""), ""]
    out.append(f"Тональность: {result.key.label} | Темп: {result.tempo:.1f} BPM | "
               f"Размер: {result.time_signature}/4")
    if result.capo_suggestion:
        out.append(f"Капо: {result.capo_suggestion}")
    out.append("")
    return out


def write_sheet_txt(result, path: str | Path) -> Path:
    path = Path(path)
    lines = _header(result)
    last_section = None
    for line in result.sheet:
        if line.section and line.section != last_section:
            lines.append(f"[{line.section}]")
            last_section = line.section
        if line.chord_line:
            lines.append(line.chord_line)
        lines.append(line.text)
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_chordpro(result, path: str | Path) -> Path:
    path = Path(path)
    lines = [f"{{title: {result.title or 'LAD'}}}"]
    if result.artist:
        lines.append(f"{{artist: {result.artist}}}")
    lines.append(f"{{key: {result.key.tonic}}}")
    lines.append(f"{{tempo: {result.tempo:.0f}}}")
    lines.append("")
    for line in result.sheet:
        text = line.text
        # ChordPro: вставляем [аккорд] по позициям из chord_line.
        if not line.chord_line:
            lines.append(text)
            continue
        inserts = []
        i = 0
        while i < len(line.chord_line):
            if line.chord_line[i] != " ":
                j = i
                while j < len(line.chord_line) and line.chord_line[j] != " ":
                    j += 1
                inserts.append((min(i, len(text)), line.chord_line[i:j]))
                i = j
            else:
                i += 1
        out = []
        last = 0
        for pos, label in inserts:
            out.append(text[last:pos])
            out.append(f"[{label}]")
            last = pos
        out.append(text[last:])
        lines.append("".join(out))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
