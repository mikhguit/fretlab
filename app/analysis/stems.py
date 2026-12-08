"""Разделение на стемы: Demucs (нейросеть) и DSP-резерв."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from ..audio import load_stereo, save_wav
from ..config import DEMUCS_4S, DEMUCS_6S, STEM_SR

log = logging.getLogger("lad.stems")


def demucs_available() -> bool:
    try:
        import torch  # noqa: F401
        import demucs  # noqa: F401
        return True
    except Exception:
        return False


def separate_demucs(wav_path: str | Path, out_dir: str | Path, model_name: str = DEMUCS_4S,
                    progress=None) -> dict[str, Path]:
    import soundfile as sf
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if progress:
        progress(10, "Загружаем Demucs")
    model = get_model(model_name)
    model.eval()
    sr = model.samplerate
    audio = load_stereo(wav_path, sr=sr)
    if audio.shape[1] < 2:
        audio = np.repeat(audio, 2, axis=1)
    wav = torch.from_numpy(audio.T).float()
    ref = wav.mean(0)
    wav = (wav - ref.mean()) / (ref.std() + 1e-8)
    if progress:
        progress(25, "Разделяем инструменты (CPU, это долго)")
    with torch.no_grad():
        sources = apply_model(
            model, wav[None], device="cpu", shifts=0, split=True,
            overlap=0.15, progress=False,
        )[0]
    sources = sources * ref.std() + ref.mean()
    names = list(model.sources)
    paths: dict[str, Path] = {}
    for name, source in zip(names, sources):
        p = out / f"{name}.wav"
        save_wav(p, source.clamp(-1, 1).numpy().T, sr)
        paths[name] = p
    if progress:
        progress(100, "Стемы готовы")
    log.info("demucs stems: %s", {k: v.name for k, v in paths.items()})
    return paths


def pseudo_stems(wav_path: str | Path, out_dir: str | Path) -> dict[str, Path]:
    """HPSS + фильтры, если Demucs не установлен. Честно помечается в UI."""
    import librosa
    from scipy.signal import butter, sosfilt

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    y, sr = librosa.load(str(wav_path), sr=STEM_SR, mono=True)
    harmonic, percussive = librosa.effects.hpss(y, margin=3.0)
    sos = butter(4, 280, btype="low", fs=sr, output="sos")
    bass = sosfilt(sos, harmonic).astype(np.float32)
    other = (harmonic - bass).astype(np.float32)
    # Вокал грубо: середина спектра, без низа и самых верхов.
    sos_hp = butter(2, 300, btype="high", fs=sr, output="sos")
    sos_lp = butter(2, 6500, btype="low", fs=sr, output="sos")
    vocals = sosfilt(sos_lp, sosfilt(sos_hp, harmonic)).astype(np.float32)
    paths = {}
    for name, data in (("drums", percussive), ("bass", bass), ("other", other), ("vocals", vocals)):
        p = out / f"{name}.wav"
        save_wav(p, np.clip(data, -1, 1), sr)
        paths[name] = p
    # guitar в DSP-режиме не выделяем: other — это гармоника без баса.
    paths["guitar"] = paths["other"]
    return paths


def choose_stems(wav_path: str | Path, out_dir: str | Path, preference: str = "auto",
                 progress=None) -> tuple[dict[str, Path], str, list[str]]:
    warnings: list[str] = []
    if preference == "none":
        return {}, "none", ["Разделение на стемы отключено"]
    if demucs_available():
        model = DEMUCS_6S if preference == "htdemucs_6s" else DEMUCS_4S
        try:
            paths = separate_demucs(wav_path, out_dir, model, progress)
            return paths, model, warnings
        except Exception as exc:  # noqa: BLE001
            log.exception("demucs failed")
            warnings.append(f"Demucs не сработал ({type(exc).__name__}); DSP-стемы")
    else:
        warnings.append("Demucs не установлен — используются DSP-стемы (качество ниже)")
    paths = pseudo_stems(wav_path, out_dir)
    return paths, "dsp-hpss", warnings
