"""Генерирует демо-трек для проверки сервиса без чужих прав."""
from __future__ import annotations
import numpy as np, soundfile as sf
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SR = 44100
BPM = 100.0
BEAT = 60.0 / BPM
BAR = 4 * BEAT
BARS = 16
rng = np.random.default_rng(7)

def pluck(freq: float, dur: float, amp: float = 0.2) -> np.ndarray:
    n = max(8, int(dur * SR))
    # аддитивный «щипок» с быстрым спадом и небольшим биением
    t = np.arange(n) / SR
    env = np.exp(-t * 6.0) * (1 - np.exp(-t * 300))
    out = np.zeros(n)
    for k, w in [(1, 1.0), (2, 0.45), (3, 0.22), (4, 0.12), (5, 0.07)]:
        det = 1.0 + 0.0007 * (k - 1)
        out += w * np.sin(2 * np.pi * freq * k * det * t + rng.uniform(0, 6.28))
    return (amp * env * out / 1.8).astype(np.float32)

def add(buf, sig, start):
    i = int(start * SR)
    j = min(len(buf), i + len(sig))
    if i < len(buf):
        buf[i:j] += sig[: j - i]

def chord_notes(shape, root_midi):
    # shape low->high, -1 mute
    tuning = [40, 45, 50, 55, 59, 64]
    return [(tuning[i] + f) for i, f in enumerate(shape) if f >= 0]

def main():
    total = BARS * BAR + 2
    gtr = np.zeros(int(total * SR), np.float32)
    bass = np.zeros_like(gtr)
    lead = np.zeros_like(gtr)
    drums = np.zeros_like(gtr)
    prog = [
        ("Am", [-1, 0, 2, 2, 1, 0], 45),
        ("F",  [-1, 3, 3, 2, 1, 1], 41),
        ("C",  [-1, 3, 2, 0, 1, 0], 48),
        ("G",  [3, 2, 0, 0, 0, 3], 43),
    ]
    lead_line = [(69, 1), (72, 1), (76, 1), (74, 1), (72, 1), (69, 2), (67, 1),
                 (69, 1), (72, 1), (74, 1), (72, 1), (69, 2), (64, 1)]
    li = 0
    for bar in range(BARS):
        name, shape, broot = prog[(bar // 4) % 4]
        chord = chord_notes(shape, broot)
        # ритм: восьмые, рисунок D-DU-UDU
        for slot in [0, 2, 3, 4, 6]:
            t = bar * BAR + slot * BEAT / 2
            for k, midi in enumerate(chord):
                f = 440 * 2 ** ((midi - 69) / 12)
                s = pluck(f, 2.4, 0.10)
                add(gtr, np.roll(s, int(k * 0.008 * SR)), t)
        # бас: четверти, корень + октава
        for beat in range(4):
            t = bar * BAR + beat * BEAT
            midi = broot if beat != 3 else broot + 12
            f = 440 * 2 ** ((midi - 69) / 12)
            n = int(BEAT * 0.9 * SR)
            tt = np.arange(n) / SR
            env = np.exp(-tt * 4.5) * (1 - np.exp(-tt * 200))
            sig = (0.22 * env * (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt))).astype(np.float32)
            add(bass, sig, t)
        # соло: по одной ноте на такт
        if bar >= 8:
            midi, dur = lead_line[li % len(lead_line)]
            li += 1
            f = 440 * 2 ** ((midi - 69) / 12)
            t0 = bar * BAR + 0.0
            n = int(dur * BEAT * 0.95 * SR)
            tt = np.arange(n) / SR
            env = np.minimum(1, tt * 30) * np.exp(-tt * 1.4)
            vib = 1 + 0.004 * np.sin(2 * np.pi * 5.5 * tt)
            sig = (0.13 * env * np.sin(2 * np.pi * f * vib * tt)).astype(np.float32)
            add(lead, sig, t0)
        # барабаны
        for slot in range(16):
            t = bar * BAR + slot * BEAT / 4
            if slot in (0, 6, 8, 11):
                n = int(0.18 * SR); tt = np.arange(n) / SR
                f = 95 * np.exp(-tt * 25) + 45
                kick = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 18)
                add(drums, (0.5 * kick).astype(np.float32), t)
            if slot in (4, 12):
                n = int(0.15 * SR); tt = np.arange(n) / SR
                sn = rng.normal(0, 1, n) * np.exp(-tt * 22)
                sn += 0.4 * np.sin(2 * np.pi * 190 * tt) * np.exp(-tt * 30)
                add(drums, (0.28 * sn).astype(np.float32), t)
            if slot % 2 == 0:
                n = int(0.05 * SR); tt = np.arange(n) / SR
                hh = rng.normal(0, 1, n) * np.exp(-tt * 90)
                # хайпэсс-имитация: разностный фильтр
                hh = np.diff(hh, prepend=0)
                add(drums, (0.09 * hh).astype(np.float32), t)
    # стерео: гитара чуть влево, соло вправо
    left = gtr + 0.9 * bass + 0.55 * lead + 0.85 * drums
    right = 0.85 * gtr + 0.9 * bass + 0.75 * lead + 0.85 * drums
    mix = np.stack([left, right], axis=1)
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.9
    # лёгкий фейд
    fade = int(0.15 * SR)
    mix[:fade] *= np.linspace(0, 1, fade)[:, None]
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    out = Path(__file__).resolve().parent.parent / "web" / "demo" / "brighter_days.wav"
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, mix.astype(np.float32), SR, subtype="PCM_16")
    print(out, round(len(mix)/SR, 2), "s", out.stat().st_size / 1e6, "MB")

if __name__ == "__main__":
    main()
