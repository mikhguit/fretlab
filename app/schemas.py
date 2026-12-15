"""Pydantic-модели API и результата анализа."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TuningName = Literal["standard", "drop_d", "half_down", "open_g", "dadgad", "bass_standard"]


class AnalyzeOptions(BaseModel):
    """Настройки разбора. Всё, что можно не считать нейросетью, отключаемо."""

    stems: Literal["auto", "htdemucs", "htdemucs_6s", "none"] = "auto"
    beats: Literal["auto", "beatthis", "librosa"] = "auto"
    chords: Literal["auto", "btc", "dsp"] = "auto"
    notes: Literal["auto", "basic_pitch", "dsp", "muscriptor"] = "auto"
    drums: Literal["auto", "adtof", "dsp", "muscriptor"] = "auto"
    lyrics: Literal["auto", "whisper", "off"] = "auto"
    lyrics_language: str | None = Field(default=None, max_length=8)
    lyrics_model: Literal["base", "small", "medium", "large-v3-turbo"] = "small"
    muscriptor_model: Literal["small", "medium"] = "small"
    tuning: TuningName = "standard"
    difficulty: Literal["easy", "standard"] = "standard"
    capo: int = Field(default=0, ge=0, le=9)
    max_seconds: float | None = Field(default=None, gt=0, le=600)
    title: str | None = Field(default=None, max_length=200)
    artist: str | None = Field(default=None, max_length=200)


class ChordEvent(BaseModel):
    start: float
    end: float
    label: str
    root: str
    quality: str
    bass: str | None = None
    degree: str | None = None
    confidence: float = 0.0


class BarInfo(BaseModel):
    index: int
    start: float
    end: float
    chord: str = "N.C."
    degree: str | None = None
    section: str | None = None


class SectionInfo(BaseModel):
    label: str
    start: float
    end: float
    bars: int


class NoteEvent(BaseModel):
    start: float
    duration: float
    pitch: int
    velocity: int = 80
    string: int | None = None  # 1 = самая тонкая струна (high E)
    fret: int | None = None
    source: str | None = None


class DrumEvent(BaseModel):
    start: float
    duration: float = 0.08
    articulation: str
    velocity: int = 90
    midi: int | None = None


class TrackInfo(BaseModel):
    id: str
    name: str
    name_ru: str
    instrument: str
    midi_program: int
    channel: int
    tuning: list[str] = []
    capo: int = 0
    notes: list[NoteEvent] = []
    drums: list[DrumEvent] = []
    role: str = ""


class KeyInfo(BaseModel):
    tonic: str
    mode: Literal["major", "minor"]
    label: str
    confidence: float = 0.0
    relative: str | None = None


class LyricLine(BaseModel):
    start: float
    end: float
    text: str


class SheetLine(BaseModel):
    start: float
    end: float
    text: str
    chord_line: str = ""
    section: str | None = None


class EngineInfo(BaseModel):
    beats: str = "librosa"
    chords: str
    notes: str
    stems: str
    drums: str
    lyrics: str = "none"
    devices: str = "CPU"


class AnalysisResult(BaseModel):
    id: str
    title: str
    artist: str | None = None
    duration: float
    tempo: float
    time_signature: int = 4
    key: KeyInfo
    capo: int = 0
    capo_suggestion: int = 0
    engines: EngineInfo
    chords: list[ChordEvent]
    bars: list[BarInfo]
    sections: list[SectionInfo]
    tracks: list[TrackInfo]
    lyrics: list[LyricLine] = []
    lyrics_language: str | None = None
    sheet: list[SheetLine] = []
    warnings: list[str] = []
    created_at: str


class LyricsUpdate(BaseModel):
    lyrics: list[LyricLine]


class BackingRequest(BaseModel):
    style: str = "rock"
    bars: int = Field(default=8, ge=2, le=64)
    tempo: float | None = Field(default=None, ge=40, le=220)
    use_song_chords: bool = True


class JobStatus(BaseModel):
    id: str
    status: Literal["queued", "running", "done", "error"]
    stage: str = "queued"
    progress: int = 0
    message: str = ""
    filename: str | None = None
    duration: float | None = None
    error: str | None = None
    result_ready: bool = False
    created_at: str


class HealthInfo(BaseModel):
    ok: bool
    version: str
    engines: dict[str, bool]
    models: dict[str, str]
    device: str
