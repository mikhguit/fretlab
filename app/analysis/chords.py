"""Распознавание аккордов: BTC (нейросеть) и DSP-резерв.

BTC — Bi-directional Transformer for Chord Recognition (ISMIR 2019),
170 аккордов, MIT. HuggingFace-упаковка `puar-playground/btc-chord`
работает на CPU Apple Silicon быстрее реального времени.
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

import numpy as np

from ..config import BTC_MODEL_ID
from ..theory import Chord, chord_label, note_name, parse_harte

log = logging.getLogger("lad.chords")

BTC_REVISION = "d436f2f664f5107cd987774279b8ce171846e376"


@dataclass
class ChordSegment:
    start: float
    end: float
    harte: str
    chord: Chord | None
    confidence: float = 0.0


class ChordEngine:
    name = "dsp"

    def recognize(self, y: np.ndarray, sr: int) -> tuple[list[ChordSegment], list[float]]:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# BTC
# ---------------------------------------------------------------------------
_btc_lock = threading.Lock()
_btc_model = None
_btc_error: str | None = None


def btc_available() -> bool:
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        return True
    except Exception:
        return False


def load_btc():
    global _btc_model, _btc_error
    with _btc_lock:
        if _btc_model is not None:
            return _btc_model
        if _btc_error:
            raise RuntimeError(_btc_error)
        try:
            from transformers import AutoModel

            log.info("loading BTC chord model %s@%s", BTC_MODEL_ID, BTC_REVISION[:8])
            _btc_model = AutoModel.from_pretrained(
                BTC_MODEL_ID,
                trust_remote_code=True,
                revision=BTC_REVISION,
            )
            log.info("BTC loaded")
            return _btc_model
        except Exception as exc:  # noqa: BLE001
            _btc_error = f"{type(exc).__name__}: {exc}"
            log.exception("BTC load failed")
            raise


class BTCEngine(ChordEngine):
    name = "btc"

    def recognize(self, y: np.ndarray, sr: int) -> tuple[list[ChordSegment], list[float]]:
        import librosa

        model = load_btc()
        # Модель внутри ждёт 22050 Гц; если пришло другое — ресемплим.
        if sr != 22_050:
            y = librosa.resample(y, orig_sr=sr, target_sr=22_050)
            sr = 22_050
        raw = model.predict(np.asarray(y, dtype=np.float32))
        segs: list[ChordSegment] = []
        for item in raw:
            try:
                start = float(item["start"])
                end = float(item["end"])
                harte = str(item["chord"])
            except Exception:
                continue
            if end <= start:
                continue
            ch = parse_harte(harte)
            segs.append(ChordSegment(start=start, end=end, harte="N" if ch is None else harte,
                                     chord=ch, confidence=0.92))
        segs = _merge_segments(segs, max_gap=0.35)
        chroma = _global_chroma(y, sr)
        return segs, chroma


# ---------------------------------------------------------------------------
# DSP fallback
# ---------------------------------------------------------------------------
def _global_chroma(y: np.ndarray, sr: int) -> list[float]:
    import librosa

    if len(y) < sr * 0.2:
        return [0.0] * 12
    c = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=1024, bins_per_octave=36)
    v = c.mean(axis=1)
    v = v / (v.sum() + 1e-9)
    return [float(x) for x in v]


def _templates() -> tuple[list[str], np.ndarray]:
    """24 мажор/минорных шаблона + N.C."""
    names = ["N"]
    rows = [np.zeros(12, dtype=np.float32)]
    for root in range(12):
        for quality, intervals, weights in (
            ("maj", [0, 4, 7], [1.0, 0.9, 0.75]),
            ("min", [0, 3, 7], [1.0, 0.9, 0.75]),
        ):
            v = np.zeros(12, dtype=np.float32)
            for i, w in zip(intervals, weights):
                v[(root + i) % 12] = w
            v /= np.linalg.norm(v)
            rows.append(v)
            names.append(f"{note_name(root)}:{quality}")
    return names, np.stack(rows)


class DSPChordEngine(ChordEngine):
    name = "dsp"

    def recognize(self, y: np.ndarray, sr: int) -> tuple[list[ChordSegment], list[float]]:
        import librosa

        hop = 512
        c = librosa.feature.chroma_cqt(
            y=y, sr=sr, hop_length=hop, bins_per_octave=36, n_chroma=12, fmin=librosa.note_to_hz("C1")
        )
        # Локальная нормализация и сглаживание.
        c = c / (np.linalg.norm(c, axis=0, keepdims=True) + 1e-9)
        c = np.apply_along_axis(lambda v: np.convolve(v, np.ones(5) / 5, mode="same"), 1, c)

        names, templates = _templates()
        # cosine similarity, + небольшой бонус за энергичную рутовую ноту
        scores = templates @ c  # [K, T]
        scores[0, :] = 0.42  # N.C. не должен побеждать без причины

        # Viterbi: штраф за смену аккорда, чтобы не дребезжало.
        k, t = scores.shape
        trans = np.full((k, k), -0.55, dtype=np.float32)
        np.fill_diagonal(trans, 0.0)
        trans[0, :] = -0.25
        trans[:, 0] = -0.25
        dp = np.empty((k, t), dtype=np.float32)
        back = np.zeros((k, t), dtype=np.int16)
        dp[:, 0] = scores[:, 0]
        for i in range(1, t):
            cand = dp[:, i - 1][:, None] + trans
            back[:, i] = np.argmax(cand, axis=0)
            dp[:, i] = scores[:, i] + cand[back[:, i], np.arange(k)]
        path = np.empty(t, dtype=np.int16)
        path[-1] = int(np.argmax(dp[:, -1]))
        for i in range(t - 1, 0, -1):
            path[i - 1] = back[path[i], i]

        times = librosa.frames_to_time(np.arange(t), sr=sr, hop_length=hop)
        segs: list[ChordSegment] = []
        start_i = 0
        for i in range(1, t + 1):
            if i == t or path[i] != path[start_i]:
                start = float(times[start_i])
                end = float(times[i]) if i < t else float(len(y) / sr)
                name = names[int(path[start_i])]
                ch = None if name == "N" else parse_harte(name)
                conf = float(np.clip(scores[int(path[start_i]), start_i], 0, 1))
                if end - start >= 0.12:
                    segs.append(ChordSegment(start=start, end=end, harte=name, chord=ch, confidence=conf))
                start_i = i
        segs = _merge_segments(segs)
        # Слишком короткие островки (< 0.3 c) приклеиваем к соседям.
        segs = _absorb_short(segs, min_dur=0.30)
        return segs, _global_chroma(y, sr)


def _merge_segments(segs: list[ChordSegment], max_gap: float = 0.0) -> list[ChordSegment]:
    if not segs:
        return []
    segs = sorted(segs, key=lambda s: s.start)
    out = [segs[0]]
    for s in segs[1:]:
        prev = out[-1]
        if s.harte == prev.harte and s.start - prev.end <= max_gap:
            prev.end = max(prev.end, s.end)
        else:
            out.append(s)
    return out


def _absorb_short(segs: list[ChordSegment], min_dur: float = 0.3) -> list[ChordSegment]:
    if len(segs) < 3:
        return segs
    out: list[ChordSegment] = []
    for s in segs:
        if s.end - s.start < min_dur and out and s.chord is not None:
            out[-1].end = s.end
        else:
            out.append(s)
    # склеить одинаковые после поглощения
    return _merge_segments(out)


def recognize_chords(y: np.ndarray, sr: int, prefer: str = "auto") -> tuple[list[ChordSegment], list[float], str, list[str]]:
    """Возвращает сегменты, хромаграмму, имя движка и предупреждения."""
    warnings: list[str] = []
    if prefer in {"auto", "btc"} and btc_available():
        try:
            segs, chroma = BTCEngine().recognize(y, sr)
            if segs:
                return segs, chroma, "btc", warnings
            warnings.append("BTC не вернул аккорды, включён DSP-резерв")
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"BTC недоступен ({type(exc).__name__}); включён DSP-резерв")
    elif prefer == "btc":
        warnings.append("BTC запрошен, но torch/transformers не установлены; DSP-резерв")
    segs, chroma = DSPChordEngine().recognize(y, sr)
    return segs, chroma, "dsp", warnings
