"""ADTOF — нейросетевые барабаны (research/non-commercial).

Используется PyTorch-порт `xavriley/ADTOF-pytorch`: 5 классов
(бочка, снейр, том, закрытый хэт, крэш). Оригинальные веса ADTOF
распространяются под CC BY-NC-SA 4.0, поэтому пакет и веса не входят
в базовую установку LAD: пользователь ставит их отдельно и принимает
условия некоммерческого использования.

Модель проверена локально: 40 секунд аудио -> 1,2 с на CPU M1 Pro.
"""
from __future__ import annotations

import logging
import os
import tempfile
import threading
from pathlib import Path

import numpy as np

from ..config import MODELS_DIR
from ..schemas import DrumEvent

log = logging.getLogger("lad.adtof")

_lock = threading.Lock()
_checked = False
_available = False

# MIDI-ноты ADTOF -> артикуляции alphaTab.
MAP = {
    35: ("KickHit", 36),
    38: ("SnareHit", 38),
    42: ("HiHatclosed", 42),
    47: ("LowTomhit", 45),
    49: ("Crashhighhit", 49),
    41: ("LowFloorTomhit", 41),
    45: ("LowTomhit", 45),
    48: ("HighTomhit", 48),
}


def available() -> bool:
    global _checked, _available
    if _checked:
        return _available
    _checked = True
    try:
        os.environ.setdefault("TORCH_HOME", str(MODELS_DIR / "torch"))
        import adtof_pytorch  # noqa: F401
        from adtof_pytorch import get_default_weights_path

        wp = get_default_weights_path()
        _available = bool(wp and Path(wp).exists())
        if not _available:
            log.warning("ADTOF package installed but weights are missing")
    except Exception:
        _available = False
    return _available


def transcribe(y: np.ndarray, sr: int) -> list[DrumEvent]:
    import soundfile as sf
    from adtof_pytorch import transcribe_to_midi

    fd, name = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    wav = Path(name)
    fd2, name2 = tempfile.mkstemp(suffix=".mid")
    os.close(fd2)
    mid = Path(name2)
    try:
        sf.write(str(wav), np.asarray(y, dtype=np.float32), sr, subtype="PCM_16")
        transcribe_to_midi(str(wav), str(mid), device="cpu")
        import pretty_midi

        pm = pretty_midi.PrettyMIDI(str(mid))
    finally:
        wav.unlink(missing_ok=True)
        mid.unlink(missing_ok=True)

    raw: list[DrumEvent] = []
    for inst in pm.instruments:
        for n in inst.notes:
            hit = MAP.get(int(n.pitch))
            if not hit:
                continue
            raw.append(DrumEvent(
                start=round(float(n.start), 3),
                duration=0.08,
                articulation=hit[0],
                velocity=int(np.clip(n.velocity, 35, 127)),
                midi=hit[1],
            ))
    raw.sort(key=lambda d: d.start)
    # Одинаковые удары ближе 30 мс — это дребезг пик-пикера.
    out: list[DrumEvent] = []
    for d in raw:
        if out and d.articulation == out[-1].articulation and d.start - out[-1].start < 0.03:
            continue
        out.append(d)
    log.info("ADTOF hits: %s", len(out))
    return out


def choose_drums(y: np.ndarray, sr: int, tempo: float, preference: str,
                 max_seconds: float | None = None) -> tuple[list[DrumEvent], str, list[str]]:
    from .drums import transcribe_drums

    warnings: list[str] = []
    if preference in {"auto", "adtof"}:
        if available():
            try:
                events = transcribe(y, sr)
                if events:
                    warnings.append("Барабаны: ADTOF (CC BY-NC-SA 4.0, research/non-commercial)")
                    return events, "adtof", warnings
                warnings.append("ADTOF не нашёл ударов — onset-эвристика")
            except Exception as exc:  # noqa: BLE001
                log.exception("ADTOF failed")
                warnings.append(f"ADTOF не сработал ({type(exc).__name__}) — onset-эвристика")
        elif preference == "adtof":
            warnings.append("ADTOF запрошен, но не установлен — onset-эвристика")
    return transcribe_drums(y, sr, tempo, max_seconds=max_seconds), "onset-heuristic", warnings
