import numpy as np

from app.analysis.beats import choose_beats
from app.analysis.adtof_drums import choose_drums
from app.schemas import EngineInfo


def _click_track(seconds=3.0, sr=22050, bpm=120.0):
    n = int(sr * seconds)
    y = np.zeros(n, dtype=np.float32)
    period = 60.0 / bpm
    for t in np.arange(0, seconds, period):
        i = int(t * sr)
        length = min(int(0.05 * sr), n - i)
        y[i:i + length] += np.hanning(length).astype(np.float32)
    return y, sr


def test_beat_fallback_librosa():
    y, sr = _click_track()
    grid, engine, warnings = choose_beats(y, sr, preference="librosa")
    assert engine == "librosa"
    assert grid.tempo > 0
    assert len(grid.bars) >= 1
    assert isinstance(warnings, list)


def test_drum_fallback_dsp():
    y, sr = _click_track()
    events, engine, warnings = choose_drums(y, sr, tempo=120.0, preference="dsp")
    assert engine == "onset-heuristic"
    assert isinstance(events, list)
    assert isinstance(warnings, list)


def test_engine_info_defaults():
    e = EngineInfo(chords="btc", notes="basic_pitch", stems="htdemucs", drums="dsp")
    assert e.beats == "librosa"
