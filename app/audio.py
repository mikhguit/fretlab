"""Декодирование и базовая подготовка аудио.

ffmpeg берём из imageio-ffmpeg (колёсико с бинарником), чтобы не требовать
brew install ffmpeg. Если бинарника нет — откатываемся на librosa/soundfile.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np


def ffmpeg_path() -> str | None:
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return shutil.which("ffmpeg")


def ffprobe_duration(path: str | Path) -> float | None:
    exe = ffmpeg_path()
    if not exe:
        return None
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    try:
        out = subprocess.check_output(
            [
                ffprobe, "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(path),
            ],
            text=True,
            timeout=30,
        )
        return float(out.strip())
    except Exception:
        return None


def decode_to_wav(
    src: str | Path,
    dst: str | Path,
    sr: int = 44_100,
    stereo: bool = True,
    max_seconds: float | None = None,
) -> Path:
    """Надёжно декодирует любой поддерживаемый файл в WAV через ffmpeg."""
    src, dst = Path(src), Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    exe = ffmpeg_path()
    if exe:
        cmd = [exe, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src)]
        if max_seconds:
            cmd += ["-t", f"{max_seconds:.3f}"]
        cmd += [
            "-vn", "-ac", "2" if stereo else "1", "-ar", str(sr),
            "-sample_fmt", "s16", str(dst),
        ]
        try:
            subprocess.run(cmd, check=True, timeout=300)
            if dst.exists() and dst.stat().st_size > 44:
                return dst
        except Exception:
            pass

    # fallback: librosa/soundfile (mp3/flac/wav/ogg)
    import librosa

    y, _ = librosa.load(str(src), sr=sr, mono=not stereo, duration=max_seconds)
    import soundfile as sf

    if y.ndim == 1:
        sf.write(str(dst), y, sr, subtype="PCM_16")
    else:
        sf.write(str(dst), y.T, sr, subtype="PCM_16")
    return dst


def load_mono(path: str | Path, sr: int = 22_050, max_seconds: float | None = None) -> np.ndarray:
    import librosa

    y, _ = librosa.load(str(path), sr=sr, mono=True, duration=max_seconds)
    return np.asarray(y, dtype=np.float32)


def load_stereo(path: str | Path, sr: int = 44_100) -> np.ndarray:
    import soundfile as sf

    y, file_sr = sf.read(str(path), dtype="float32", always_2d=True)
    if file_sr != sr:
        import librosa

        y = librosa.resample(y.T, orig_sr=file_sr, target_sr=sr).T
    return np.ascontiguousarray(y, dtype=np.float32)


def save_wav(path: str | Path, audio: np.ndarray, sr: int) -> Path:
    import soundfile as sf

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Ожидаем samples-last (N, channels), как у soundfile.
    data = np.ascontiguousarray(audio, dtype=np.float32)
    sf.write(str(path), data, sr, subtype="PCM_16")
    return path


def duration_of(path: str | Path) -> float:
    import soundfile as sf

    try:
        return float(sf.info(str(path)).duration)
    except Exception:
        return float(ffprobe_duration(path) or 0.0)


def normalize_peak(y: np.ndarray, target: float = 0.95) -> np.ndarray:
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak < 1e-9:
        return y
    return (y / peak * target).astype(np.float32)


def temp_wav(suffix: str = ".wav") -> Path:
    fd, name = tempfile.mkstemp(suffix=suffix)
    Path(name).unlink(missing_ok=True)
    return Path(name)
