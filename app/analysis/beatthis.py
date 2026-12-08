"""BeatThis! — нейросетевой beat/downbeat tracker (ISMIR 2024, MIT).

Модель `final0` даёт доли и сильные доли; на M1 Pro 40 секунд аудио
обрабатываются меньше секунды. Checkpoint скачивается в models/torch
при первом запуске и дальше работает офлайн.
"""
from __future__ import annotations

import logging
import os
import tempfile
import threading
from pathlib import Path

import numpy as np

from ..config import MODELS_DIR
from .beats import BeatGrid

log = logging.getLogger("lad.beatthis")

_lock = threading.Lock()
_file2beats = None
_error: str | None = None


def available() -> bool:
    try:
        import beat_this  # noqa: F401
        return True
    except Exception:
        return False


def _load():
    global _file2beats, _error
    with _lock:
        if _file2beats is not None:
            return _file2beats
        if _error:
            raise RuntimeError(_error)
        try:
            os.environ.setdefault("TORCH_HOME", str(MODELS_DIR / "torch"))
            from beat_this.inference import File2Beats

            log.info("loading BeatThis final0")
            _file2beats = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)
            log.info("BeatThis loaded")
            return _file2beats
        except Exception as exc:  # noqa: BLE001
            _error = f"{type(exc).__name__}: {exc}"
            log.exception("BeatThis load failed")
            raise


def analyze(y: np.ndarray, sr: int) -> BeatGrid:
    import soundfile as sf

    duration = len(y) / sr
    if duration < 1.0:
        raise ValueError("too short for BeatThis")
    f2b = _load()
    fd, name = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    path = Path(name)
    try:
        sf.write(str(path), np.asarray(y, dtype=np.float32), sr, subtype="PCM_16")
        beats, downbeats = f2b(str(path))
    finally:
        path.unlink(missing_ok=True)

    beats = np.asarray(beats, dtype=float)
    downbeats = np.asarray(downbeats, dtype=float)
    if len(beats) < 2:
        raise ValueError("BeatThis returned too few beats")

    periods = np.diff(beats)
    periods = periods[periods > 0.05]
    if periods.size == 0:
        raise ValueError("BeatThis returned degenerate beats")
    tempo = 60.0 / float(np.median(periods))
    # BeatThis иногда «дробит» доли вдвое на свинге/джазе. Для табов
    # удобнее музыкальный темп 60–180, поэтому при 200 BPM берём каждую
    # вторую долю и каждый второй сильный удар.
    if tempo > 180:
        tempo /= 2.0
        beats = beats[::2]
        downbeats = downbeats[::2]
    elif tempo < 60:
        tempo *= 2.0

    if len(downbeats) < 2:
        downbeats = beats[::4]

    # Размер такта: отношение медианного интервала сильных долей к доле.
    ts = 4
    if len(downbeats) >= 2:
        db = np.diff(downbeats)
        db = db[db > 0.2]
        if db.size:
            ratio = float(np.median(db) / (60.0 / tempo))
            if 2.5 <= ratio <= 3.5:
                ts = 3
            elif 3.5 <= ratio <= 4.5:
                ts = 4

    starts = [float(d) for d in downbeats if 0 <= d < duration]
    if not starts or starts[0] > 0.5:
        starts = [0.0] + starts
    starts = sorted(set(round(s, 3) for s in starts))
    bars: list[tuple[float, float]] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else duration
        if end - start >= 0.3:
            bars.append((start, end))
    if not bars:
        period = 60.0 / tempo * ts
        bars = [(t, min(duration, t + period)) for t in np.arange(0, duration, period)]

    return BeatGrid(tempo=round(tempo, 2), beats=beats, downbeats=np.asarray(starts),
                    bars=bars, time_signature=ts, confidence=0.9)
