"""Транскрипция нот: Basic Pitch (нейросеть) и pyin (DSP-резерв)."""
from __future__ import annotations

import logging
import tempfile
import threading
from pathlib import Path

import numpy as np

from ..schemas import NoteEvent

log = logging.getLogger("lad.transcribe")

_bp_lock = threading.Lock()
_bp_model = None
_bp_error: str | None = None


def basic_pitch_available() -> bool:
    try:
        import basic_pitch  # noqa: F401
        return True
    except Exception:
        return False


def _model_path() -> Path | None:
    try:
        import basic_pitch
        base = Path(basic_pitch.__file__).parent / "saved_models" / "icassp_2022"
        for name in ("nmp.onnx", "nmp.mlmodel", "nmp.tflite"):
            p = base / name
            if p.exists():
                return p
    except Exception:
        pass
    return None


def load_basic_pitch():
    global _bp_model, _bp_error
    with _bp_lock:
        if _bp_model is not None:
            return _bp_model
        if _bp_error:
            raise RuntimeError(_bp_error)
        try:
            from basic_pitch.inference import Model

            path = _model_path()
            if path is None:
                raise FileNotFoundError("model file not found")
            log.info("loading Basic Pitch model %s", path.name)
            _bp_model = Model(path)
            log.info("Basic Pitch loaded")
            return _bp_model
        except Exception as exc:  # noqa: BLE001
            _bp_error = f"{type(exc).__name__}: {exc}"
            log.exception("Basic Pitch load failed")
            raise


def _merge_notes(notes: list[NoteEvent], max_gap: float = 0.06) -> list[NoteEvent]:
    if not notes:
        return []
    notes = sorted(notes, key=lambda n: (n.pitch, n.start))
    out = [notes[0]]
    for n in notes[1:]:
        p = out[-1]
        if n.pitch == p.pitch and n.start - (p.start + p.duration) <= max_gap:
            p.duration = max(p.duration, n.start + n.duration - p.start)
        else:
            out.append(n)
    out.sort(key=lambda n: n.start)
    return out


def basic_pitch_notes(y: np.ndarray, sr: int, fmin: float = 40.0, fmax: float = 2000.0,
                      min_amp: float = 0.22, min_len: float = 0.08) -> list[NoteEvent]:
    import librosa
    import soundfile as sf
    from basic_pitch.inference import predict

    model = load_basic_pitch()
    if sr != 22_050:
        y = librosa.resample(y, orig_sr=sr, target_sr=22_050)
        sr = 22_050
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        tmp = Path(f.name)
    try:
        sf.write(str(tmp), np.asarray(y, dtype=np.float32), sr)
        _, _, note_events = predict(
            str(tmp), model,
            minimum_frequency=fmin,
            maximum_frequency=fmax,
            minimum_note_length=min_len * 1000.0,
            onset_threshold=0.45,
            frame_threshold=0.28,
        )
    finally:
        tmp.unlink(missing_ok=True)

    out: list[NoteEvent] = []
    for ev in note_events:
        try:
            start, end, pitch, amp = float(ev[0]), float(ev[1]), int(ev[2]), float(ev[3])
        except Exception:
            continue
        dur = max(0.05, end - start)
        if amp < min_amp or dur < min_len:
            continue
        out.append(NoteEvent(start=round(start, 3), duration=round(dur, 3),
                             pitch=pitch, velocity=int(np.clip(35 + amp * 80, 30, 120)),
                             source="basic_pitch"))
    return _suppress_harmonics(_merge_notes(out))


def _suppress_harmonics(notes: list[NoteEvent]) -> list[NoteEvent]:
    """Убирает обертоны Basic Pitch: короткие ноты над более сильной нижней."""
    if len(notes) < 2:
        return notes
    out: list[NoteEvent] = []
    for n in notes:
        harmonic = False
        for m in notes:
            if m is n or m.pitch >= n.pitch:
                continue
            interval = n.pitch - m.pitch
            if interval not in {12, 19, 24, 28, 31, 34, 36, 38}:
                continue
            if abs(n.start - m.start) < 0.09 and n.start < m.start + m.duration - 0.03:
                if n.velocity <= m.velocity - 6 or n.duration < 0.16:
                    harmonic = True
                    break
        if not harmonic:
            out.append(n)
    return out


def pyin_notes(y: np.ndarray, sr: int, fmin: float = 40.0, fmax: float = 1200.0,
               source: str = "pyin", min_dur: float = 0.07) -> list[NoteEvent]:
    """Монодическая транскрипция — надёжный резерв для баса и мелодии."""
    import librosa

    hop = 256
    f0, voiced, prob = librosa.pyin(
        y, fmin=fmin, fmax=fmax, sr=sr, frame_length=2048, hop_length=hop,
        fill_na=np.nan, max_transition_rate=35,
    )
    times = librosa.frames_to_time(np.arange(len(f0)), sr=sr, hop_length=hop)
    out: list[NoteEvent] = []
    cur_pitch = None
    cur_start = None
    cur_probs: list[float] = []
    for t, f, v, p in zip(times, f0, voiced, prob):
        ok = bool(v) and np.isfinite(f) and p > 0.25
        midi = int(round(librosa.hz_to_midi(f))) if ok else None
        if midi != cur_pitch:
            if cur_pitch is not None and cur_start is not None:
                dur = t - cur_start
                if dur >= min_dur:
                    out.append(NoteEvent(
                        start=round(float(cur_start), 3), duration=round(float(dur), 3),
                        pitch=int(cur_pitch), velocity=int(np.clip(45 + 50 * np.mean(cur_probs), 35, 115)),
                        source=source,
                    ))
            cur_pitch = midi
            cur_start = t if midi is not None else None
            cur_probs = [p] if midi is not None else []
        elif cur_pitch is not None:
            cur_probs.append(p)
    if cur_pitch is not None and cur_start is not None:
        dur = len(y) / sr - cur_start
        if dur >= min_dur:
            out.append(NoteEvent(start=round(float(cur_start), 3), duration=round(float(dur), 3),
                                 pitch=int(cur_pitch), velocity=80, source=source))
    return _merge_notes(out, max_gap=0.02)


def _highpass(y: np.ndarray, sr: int, cutoff: float) -> np.ndarray:
    from scipy.signal import butter, sosfilt

    sos = butter(3, cutoff, btype="high", fs=sr, output="sos")
    return sosfilt(sos, y).astype(np.float32)


def transcribe_part(y: np.ndarray, sr: int, kind: str, preference: str = "auto") -> tuple[list[NoteEvent], str, list[str]]:
    """kind: guitar | bass | melody."""
    warnings: list[str] = []
    ranges = {
        "guitar": (82.0, 1400.0),
        "bass": (35.0, 400.0),
        "melody": (120.0, 1600.0),
        "other": (60.0, 2000.0),
    }
    fmin, fmax = ranges.get(kind, (60.0, 1800.0))
    if preference in {"auto", "basic_pitch"} and basic_pitch_available():
        try:
            notes = basic_pitch_notes(y, sr, fmin=fmin, fmax=fmax)
            if notes:
                return notes, "basic_pitch", warnings
            warnings.append("Basic Pitch не нашёл нот, включён pyin")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"Basic Pitch недоступен ({type(exc).__name__}); pyin")
    elif preference == "basic_pitch":
        warnings.append("Basic Pitch запрошен, но не установлен; pyin")

    if kind == "bass":
        notes = pyin_notes(y, sr, fmin=35, fmax=400, source="pyin-bass")
    else:
        notes = pyin_notes(_highpass(y, sr, 140), sr, fmin=max(120, fmin), fmax=fmax, source="pyin")
    return notes, "pyin", warnings


def stem_activity(y: np.ndarray, sr: int, times: list[float]) -> list[float]:
    """Энергия onset-огибающей в заданные моменты — для штриха ритм-гитары."""
    import librosa

    if len(y) == 0:
        return [0.0] * len(times)
    hop = 512
    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=hop)
    if not len(env):
        return [0.0] * len(times)
    env = env / (np.max(env) + 1e-9)
    frame_times = librosa.frames_to_time(np.arange(len(env)), sr=sr, hop_length=hop)
    out = []
    for t in times:
        i = int(np.searchsorted(frame_times, t))
        i = min(max(i, 0), len(env) - 1)
        out.append(float(env[i]))
    return out
