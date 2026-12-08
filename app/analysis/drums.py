"""Транскрипция барабанов: onset-детекция + классификация по полосам.

Это не нейросеть, но на бытовом миксе даёт играбельный паттерн: бочка,
снейр, хэт, крэш. Для серьёзного качества сюда подключается ADTOF/YourMT3.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..schemas import DrumEvent


@dataclass
class DrumHit:
    time: float
    articulation: str
    velocity: int
    midi: int


def _band_energy(mag: np.ndarray, freqs: np.ndarray, lo: float, hi: float) -> float:
    m = (freqs >= lo) & (freqs < hi)
    return float(np.mean(mag[m])) if np.any(m) else 0.0


def transcribe_drums(y: np.ndarray, sr: int, tempo: float, max_seconds: float | None = None) -> list[DrumEvent]:
    import librosa

    if y.size == 0:
        return []
    hop = 256
    # Отделяем перкуссию, чтобы гармоника не давала ложных onset.
    y_perc = librosa.effects.percussive(y, margin=2.0)
    onset_env = librosa.onset.onset_strength(y=y_perc, sr=sr, hop_length=hop, aggregate=np.median)
    onsets = librosa.onset.onset_detect(
        onset_envelope=onset_env, sr=sr, hop_length=hop,
        backtrack=True, units="time", delta=0.06, wait=2,
    )
    if len(onsets) == 0:
        return []

    S = np.abs(librosa.stft(y_perc, n_fft=1024, hop_length=hop))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=1024)
    rms = librosa.feature.rms(S=S, frame_length=1024, hop_length=hop)[0]
    peak = float(np.percentile(rms, 92)) or 1.0
    step = 60.0 / max(tempo, 40.0) / 4.0

    hits: list[DrumHit] = []
    last_by_kind: dict[str, float] = {}
    for t in onsets:
        if max_seconds and t > max_seconds:
            break
        frame = int(round(t * sr / hop))
        if frame < 1 or frame >= S.shape[1]:
            continue
        # окно вокруг удара
        a, b = max(0, frame - 1), min(S.shape[1], frame + 3)
        mag = S[:, a:b].mean(axis=1)
        total = float(mag.sum()) + 1e-9
        low = _band_energy(mag, freqs, 25, 120)
        mid = _band_energy(mag, freqs, 120, 500)
        snare_body = _band_energy(mag, freqs, 500, 2500)
        high = _band_energy(mag, freqs, 4500, 12000)
        # спектральный центроид
        centroid = float(np.sum(freqs * mag) / total)

        if low > 0.9 * mid and centroid < 350:
            kind, midi = "KickHit", 36
        elif high > 0.7 * (mid + snare_body) and centroid > 4200:
            kind, midi = "HiHatclosed", 42
        elif high > 1.3 * snare_body and centroid > 6500:
            kind, midi = "Crashhighhit", 49
        else:
            kind, midi = "SnareHit", 38

        # Не ставим два одинаковых удара ближе 1/32 такта.
        if t - last_by_kind.get(kind, -1) < step * 0.45:
            continue
        last_by_kind[kind] = t
        vel = int(np.clip(45 + 90 * (rms[frame] / peak), 35, 127))
        hits.append(DrumHit(round(float(t), 3), kind, vel, midi))

    # Хэт часто тонет в миксе — добавляем 8-е, если его почти нет.
    hihats = [h for h in hits if h.articulation.startswith("HiHat")]
    if len(hihats) < max(4, len(onsets) // 6):
        bar = 60.0 / tempo * 4
        t = 0.0
        while t < (max_seconds or (len(y) / sr)):
            if all(abs(t - h.time) > step * 0.5 for h in hits):
                hits.append(DrumHit(round(t, 3), "HiHatclosed", 52, 42))
            t += bar / 8.0
    hits.sort(key=lambda h: h.time)
    return [DrumEvent(start=h.time, duration=0.08, articulation=h.articulation,
                      velocity=h.velocity, midi=h.midi) for h in hits]
