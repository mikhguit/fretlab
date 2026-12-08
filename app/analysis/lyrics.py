"""Распознавание текста песни: faster-whisper (MIT) на vocals-стеме.

Модель Whisper многоязычная; по умолчанию small (компромисс качества и
скорости), можно выбрать base/medium/large-v3-turbo через LAD_WHISPER_MODEL
или параметр задачи. Всё считается локально: веса скачиваются в models/whisper
и дальше работают офлайн.
"""
from __future__ import annotations

import logging
import os
import threading

import numpy as np

from ..config import MODELS_DIR
from ..schemas import LyricLine

log = logging.getLogger("lad.lyrics")

_lock = threading.Lock()
_model = None
_model_size: str | None = None
_error: str | None = None
_error_size: str | None = None


def available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def model_size() -> str:
    return os.environ.get("LAD_WHISPER_MODEL", "small")


def _load(size: str | None = None):
    global _model, _model_size, _error, _error_size
    with _lock:
        size = size or model_size()
        if _model is not None and _model_size == size:
            return _model
        if _error and _error_size == size:
            raise RuntimeError(_error)
        try:
            from faster_whisper import WhisperModel

            log.info("loading faster-whisper %s", size)
            _model = WhisperModel(
                size,
                device="cpu",
                compute_type="int8",
                download_root=str(MODELS_DIR / "whisper"),
                cpu_threads=min(8, os.cpu_count() or 4),
            )
            _model_size = size
            _error = None
            _error_size = None
            log.info("faster-whisper loaded")
            return _model
        except Exception as exc:  # noqa: BLE001
            _error = f"{type(exc).__name__}: {exc}"
            _error_size = size
            log.exception("faster-whisper load failed")
            raise


def transcribe(y: np.ndarray, sr: int, language: str | None = None,
               max_seconds: float | None = None,
               model_size_override: str | None = None) -> tuple[list[LyricLine], str | None, str, list[str]]:
    warnings: list[str] = []
    duration = len(y) / sr
    if duration < 1.0:
        return [], None, "none", ["Трек слишком короткий для распознавания текста"]
    if float(np.sqrt(np.mean(np.square(y)))) < 0.002:
        return [], None, "none", ["В vocals-стеме почти нет сигнала — текст не распознан"]

    import librosa

    size = model_size_override or model_size()
    model = _load(size)
    # faster-whisper ждёт 16 кГц; передаём массив напрямую, чтобы не зависеть
    # от несовместимых версий PyAV при декодировании файла.
    audio = librosa.resample(np.asarray(y, dtype=np.float32), orig_sr=sr, target_sr=16_000)
    segments, info = model.transcribe(
        audio,
        language=(language if language and language != "auto" else None),
        beam_size=5,
        vad_filter=True,
        condition_on_previous_text=False,
        word_timestamps=False,
        no_speech_threshold=0.65,
        log_prob_threshold=-1.0,
    )
    lines: list[LyricLine] = []
    for s in segments:
        text = (s.text or "").strip()
        if len(text) < 2:
            continue
        start = max(0.0, float(s.start))
        end = min(duration, float(s.end))
        if max_seconds:
            end = min(end, max_seconds)
        if end <= start:
            continue
        lines.append(LyricLine(start=round(start, 2), end=round(end, 2), text=text))

    lang = getattr(info, "language", None)
    engine = f"faster-whisper-{size}"
    if not lines:
        warnings.append("Whisper не нашёл текста (инструментал или очень тихий вокал)")
    return lines, lang, engine, warnings
