"""Ритмическая сетка: темп, доли, сильные доли, такты."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class BeatGrid:
    tempo: float
    beats: np.ndarray          # времена долей, сек
    downbeats: np.ndarray      # времена начал тактов, сек
    bars: list[tuple[float, float]]
    time_signature: int = 4
    confidence: float = 0.6

    @property
    def beat_period(self) -> float:
        return 60.0 / max(self.tempo, 1e-6)

    @property
    def bar_period(self) -> float:
        return self.beat_period * self.time_signature


def _phase_score(onset_env: np.ndarray, frame_times: np.ndarray, beats: np.ndarray, phase: int, ts: int, chroma_change: np.ndarray | None) -> float:
    idx = []
    for t in beats[phase::ts]:
        i = int(np.searchsorted(frame_times, t))
        if 0 <= i < len(onset_env):
            idx.append(i)
    if not idx:
        return 0.0
    score = float(np.mean(onset_env[idx]))
    if chroma_change is not None and len(chroma_change) > 1:
        changes = []
        for i in idx:
            j = min(i, len(chroma_change) - 1)
            changes.append(float(chroma_change[j]))
        score += 0.8 * float(np.mean(changes))
    return score


def analyze_beats(y: np.ndarray, sr: int, time_signature: int = 4) -> BeatGrid:
    """librosa beat tracking + выбор фазы сильной доли.

    Для поп-музыки 4/4 работает стабильно; 3/4 поддерживается, но
    определение размера — эвристика, поэтому в UI размер можно поправить.
    """
    import librosa

    duration = len(y) / sr
    hop = 512
    y_perc = librosa.effects.percussive(y, margin=2.0)
    onset_env = librosa.onset.onset_strength(y=y_perc, sr=sr, hop_length=hop)
    frame_times = librosa.frames_to_time(np.arange(len(onset_env)), sr=sr, hop_length=hop)

    tempo = 0.0
    beats = np.array([], dtype=float)
    try:
        tempo_arr, beat_frames = librosa.beat.beat_track(
            onset_envelope=onset_env, sr=sr, hop_length=hop, trim=False
        )
        tempo = float(np.atleast_1d(tempo_arr)[0])
        beats = librosa.frames_to_time(beat_frames, sr=sr, hop_length=hop)
    except Exception:
        pass

    if len(beats) < 4 or not np.isfinite(tempo) or tempo < 30:
        # Резервная сетка по автокорреляции.
        tempo = _estimate_tempo(onset_env, sr, hop)
        period = 60.0 / tempo
        beats = np.arange(0.0, duration, period)

    # Если темп «половинный» относительно типичного пульса, удваиваем.
    if 0 < tempo < 70:
        tempo *= 2
        # Пересчитываем сетку с новым периодом от первой доли.
        beats = np.arange(beats[0] if len(beats) else 0.0, duration, 60.0 / tempo)

    # Хроматические изменения помогают найти начало такта.
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop)
    chroma = chroma / (np.linalg.norm(chroma, axis=0, keepdims=True) + 1e-9)
    chroma_change = np.zeros(chroma.shape[1])
    if chroma.shape[1] > 1:
        chroma_change[1:] = np.linalg.norm(np.diff(chroma, axis=1), axis=0)

    ts = int(time_signature)
    scores = [
        _phase_score(onset_env, frame_times, beats, p, ts, chroma_change)
        for p in range(ts)
    ]
    phase = int(np.argmax(scores)) if scores else 0
    downbeats = beats[phase::ts] if len(beats) > phase else np.array([0.0])
    if len(downbeats) == 0 or downbeats[0] > 1.0:
        downbeats = np.concatenate([[0.0], downbeats])

    bars: list[tuple[float, float]] = []
    for i, start in enumerate(downbeats):
        end = downbeats[i + 1] if i + 1 < len(downbeats) else min(duration, start + 60.0 / tempo * ts)
        if end - start < 0.3:
            continue
        bars.append((float(start), float(end)))
    if not bars:
        period = 60.0 / tempo * ts
        bars = [(t, min(duration, t + period)) for t in np.arange(0, duration, period)]

    # Уверенность: насколько сильная доля выделяется над остальными.
    s = np.array(scores) if scores else np.array([0.0])
    conf = float(np.clip(0.55 + 0.35 * (s.max() - s.mean()) / (s.max() + 1e-6), 0.4, 0.95))
    return BeatGrid(tempo=round(tempo, 2), beats=np.asarray(beats), downbeats=np.asarray(downbeats),
                    bars=bars, time_signature=ts, confidence=conf)


def _estimate_tempo(onset_env: np.ndarray, sr: int, hop: int) -> float:
    import librosa

    if len(onset_env) < 8:
        return 100.0
    ac = librosa.autocorrelate(onset_env - onset_env.mean(), max_size=len(onset_env))
    min_lag = max(1, int(60.0 / 200.0 * sr / hop))
    max_lag = min(len(ac) - 1, int(60.0 / 50.0 * sr / hop))
    if max_lag <= min_lag:
        return 100.0
    lag = int(np.argmax(ac[min_lag:max_lag]) + min_lag)
    tempo = 60.0 * sr / hop / max(lag, 1)
    while tempo < 70:
        tempo *= 2
    while tempo > 180:
        tempo /= 2
    return float(tempo)


def quantize_time(t: float, tempo: float, subdivision: int = 4) -> float:
    step = 60.0 / tempo / subdivision
    return round(t / step) * step


def grid_step(tempo: float, subdivision: int = 4) -> float:
    return 60.0 / tempo / subdivision


def bar_index(t: float, bars: list[tuple[float, float]]) -> int:
    for i, (a, b) in enumerate(bars):
        if a <= t < b:
            return i
    return max(0, len(bars) - 1)


def choose_beats(y: np.ndarray, sr: int, preference: str = "auto",
                 time_signature: int = 4) -> tuple[BeatGrid, str, list[str]]:
    """BeatThis, если установлен, иначе librosa."""
    warnings: list[str] = []
    if preference in {"auto", "beatthis"}:
        try:
            from . import beatthis

            if beatthis.available():
                return beatthis.analyze(y, sr), "beatthis", warnings
            if preference == "beatthis":
                warnings.append("BeatThis запрошен, но не установлен; librosa")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"BeatThis не сработал ({type(exc).__name__}); librosa")
    return analyze_beats(y, sr, time_signature=time_signature), "librosa", warnings
