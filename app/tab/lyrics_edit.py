"""Сохранение пользовательских правок текста и пересборка chord sheet."""
from __future__ import annotations

import json
from pathlib import Path

from ..schemas import AnalysisResult, LyricLine
from .chord_sheet import build_sheet, write_chordpro, write_sheet_txt
from .lyrics_export import write_lrc, write_srt


def update_lyrics(job_dir: str | Path, lyrics: list[LyricLine]) -> AnalysisResult:
    job_dir = Path(job_dir)
    path = job_dir / "analysis.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    result = AnalysisResult(**data)
    cleaned: list[LyricLine] = []
    for line in sorted(lyrics, key=lambda l: l.start):
        text = (line.text or "").strip()
        if not text:
            continue
        start = max(0.0, min(float(line.start), result.duration))
        end = max(start + 0.05, min(float(line.end), result.duration))
        cleaned.append(LyricLine(start=round(start, 2), end=round(end, 2), text=text[:1000]))
    result.lyrics = cleaned
    result.sheet = build_sheet(result)
    path.write_text(json.dumps(result.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    write_lrc(result, job_dir / "lyrics.lrc")
    write_srt(result, job_dir / "lyrics.srt")
    write_sheet_txt(result, job_dir / "chords_with_lyrics.txt")
    write_chordpro(result, job_dir / "chords_with_lyrics.cho")
    return result
