"""Опциональный движок MuScriptor (движок NeuralNote v2) через muscriptor.cpp.

Модель small (CC BY-NC 4.0) даёт multi-instrument ноты: гитара, бас,
барабаны, вокал. Используется по явному выбору пользователя, не по умолчанию.
Бинарник и веса лежат в vendor/muscriptor и models/muscriptor.
"""
from __future__ import annotations

import logging
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ..config import BASE_DIR, MODELS_DIR
from ..schemas import DrumEvent, NoteEvent

log = logging.getLogger("lad.muscriptor")

BIN = Path(os.environ.get("LAD_MUSCRIPTOR_BIN", BASE_DIR / "vendor" / "muscriptor" / "muscriptor_bench"))
MODEL_SMALL = Path(os.environ.get("LAD_MUSCRIPTOR_MODEL", MODELS_DIR / "muscriptor" / "muscriptor-small-f16.gguf"))
MODEL_MEDIUM = Path(os.environ.get("LAD_MUSCRIPTOR_MODEL_MEDIUM", MODELS_DIR / "muscriptor" / "muscriptor-medium-f16.gguf"))
MODEL_LICENSE = "CC BY-NC 4.0"


def model_path(size: str = "small") -> Path:
    return MODEL_MEDIUM if size == "medium" and MODEL_MEDIUM.exists() else MODEL_SMALL


@dataclass
class MNote:
    onset: float
    offset: float
    pitch: int
    program: int
    is_drum: bool
    group: str


def available(size: str = "small") -> bool:
    return BIN.exists() and os.access(BIN, os.X_OK) and model_path(size).exists()


def transcribe(y: np.ndarray, sr: int, threads: int = 8, size: str = "small") -> list[MNote]:
    model = model_path(size)
    if not available(size):
        raise RuntimeError("MuScriptor не установлен: нужны vendor/muscriptor/muscriptor_bench "
                           "и models/muscriptor/muscriptor-*.gguf")
    import librosa
    import soundfile as sf

    audio = librosa.resample(np.asarray(y, dtype=np.float32), orig_sr=sr, target_sr=16_000)
    fd, name = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    wav = Path(name)
    try:
        sf.write(str(wav), audio, 16_000, subtype="FLOAT")
        env = os.environ.copy()
        env["MSL_DUMP"] = "1"
        proc = subprocess.run(
            [str(BIN), "--weights", str(model), "--audio", str(wav),
             "--transcribe", "--device", "cpu", "--threads", str(threads)],
            capture_output=True, text=True, env=env, timeout=900,
        )
    finally:
        wav.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "MuScriptor failed")[-1000:])

    notes: list[MNote] = []
    for line in proc.stdout.splitlines():
        if not line.startswith("NOTE\t"):
            continue
        parts = line.split("\t")
        try:
            notes.append(MNote(
                onset=float(parts[1]), offset=float(parts[2]),
                pitch=int(parts[3]), program=int(parts[4]),
                is_drum=bool(int(parts[5])), group=parts[6] if len(parts) > 6 else "other",
            ))
        except (ValueError, IndexError):
            continue
    log.info("MuScriptor notes: %s", len(notes))
    return notes


def write_midi(notes: list[MNote], path: str | Path) -> Path:
    """Сырой multi-instrument MIDI MuScriptor (для сравнения/DAW)."""
    import mido

    path = Path(path)
    mid = mido.MidiFile(type=1, ticks_per_beat=480)
    tpb = 480
    tempo = 500_000  # 120 BPM
    meta = mido.MidiTrack()
    meta.append(mido.MetaMessage("track_name", name="MuScriptor", time=0))
    meta.append(mido.MetaMessage("set_tempo", tempo=tempo, time=0))
    meta.append(mido.MetaMessage("end_of_track", time=0))
    mid.tracks.append(meta)

    groups: dict[tuple[str, int, bool], list[MNote]] = {}
    for n in notes:
        groups.setdefault((n.group, n.program, n.is_drum), []).append(n)
    for (group, program, is_drum), items in groups.items():
        track = mido.MidiTrack()
        track.append(mido.MetaMessage("track_name", name=group[:60], time=0))
        channel = 9 if is_drum else 0
        if not is_drum:
            track.append(mido.Message("program_change", channel=channel,
                                      program=max(0, min(127, program)), time=0))
        events: list[tuple[float, int, int]] = []
        for n in items:
            events.append((n.onset, 1, n.pitch))
            events.append((n.offset, 0, n.pitch))
        events.sort(key=lambda e: (e[0], e[1]))
        now = 0
        for t, on, pitch in events:
            tick = int(round(t * 120 / 60 * tpb))
            delta = max(0, tick - now)
            now = tick
            track.append(mido.Message("note_on" if on else "note_off", note=max(0, min(127, pitch)),
                                      velocity=95 if on else 0, channel=channel, time=delta))
        track.append(mido.MetaMessage("end_of_track", time=0))
        mid.tracks.append(track)
    mid.save(str(path))
    return path


def split_notes(notes: list[MNote]) -> tuple[list[NoteEvent], list[NoteEvent], list[DrumEvent]]:
    """Гитара, бас и барабаны из общего ответа MuScriptor."""
    guitar: list[NoteEvent] = []
    bass: list[NoteEvent] = []
    drums: list[DrumEvent] = []
    drum_map = {
        35: ("KickHit", 36), 36: ("KickHit", 36), 38: ("SnareHit", 38),
        42: ("HiHatclosed", 42), 46: ("HiHatopen", 46), 49: ("Crashhighhit", 49),
        51: ("Ridemiddle", 51), 53: ("Ridebell", 53), 41: ("LowFloorTomhit", 41),
        43: ("LowTomhit", 45), 45: ("LowTomhit", 45), 47: ("MidTomhit", 47),
        48: ("HighTomhit", 48), 50: ("HighTomhit", 48),
    }
    for n in notes:
        g = n.group.lower()
        if n.is_drum or g == "drums":
            hit = drum_map.get(n.pitch)
            if hit:
                drums.append(DrumEvent(start=round(n.onset, 3), duration=max(0.06, round(n.offset - n.onset, 3)),
                                        articulation=hit[0], velocity=95, midi=hit[1]))
        elif "bass" in g:
            bass.append(NoteEvent(start=round(n.onset, 3), duration=max(0.06, round(n.offset - n.onset, 3)),
                                  pitch=n.pitch, velocity=88, source="muscriptor"))
        elif "guitar" in g:
            guitar.append(NoteEvent(start=round(n.onset, 3), duration=max(0.06, round(n.offset - n.onset, 3)),
                                    pitch=n.pitch, velocity=88, source="muscriptor"))
    return guitar, bass, drums
