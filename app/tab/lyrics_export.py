"""Экспорт распознанного текста в LRC и SRT."""
from __future__ import annotations

from pathlib import Path


def _lrc_time(sec: float) -> str:
    m, s = divmod(max(0.0, sec), 60.0)
    return f"[{int(m):02d}:{s:05.2f}]"


def _srt_time(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_lrc(result, path: str | Path) -> Path:
    path = Path(path)
    lines = [f"[ti:{result.title or 'LAD'}]", "[by:LAD]"]
    if result.artist:
        lines.append(f"[ar:{result.artist}]")
    for line in result.lyrics:
        lines.append(f"{_lrc_time(line.start)}{line.text}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_srt(result, path: str | Path) -> Path:
    path = Path(path)
    blocks = []
    for i, line in enumerate(result.lyrics, start=1):
        blocks.append(f"{i}\n{_srt_time(line.start)} --> {_srt_time(line.end)}\n{line.text}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path
