import json
import shutil
from pathlib import Path

import numpy as np
import soundfile as sf

from app.analysis.pipeline import run
from app.jobs import JobManager


def test_fast_pipeline(tmp_path):
    sr = 22050
    t = np.arange(int(sr * 4.0)) / sr
    y = 0.15 * np.sin(2 * np.pi * 220 * t) + 0.1 * np.sin(2 * np.pi * 330 * t)
    src = tmp_path / "clip.wav"
    sf.write(src, y.astype("float32"), sr)

    jm = JobManager()
    job = jm.create("clip.wav", {
        "stems": "none", "chords": "dsp", "notes": "dsp", "tuning": "standard",
        "difficulty": "standard", "capo": 0, "title": "Smoke", "max_seconds": 4,
        "lyrics": "off",
    })
    shutil.copy(src, job.dir / "input.wav")
    run(job)
    assert job.status == "done", job.error
    r = json.loads((job.dir / "analysis.json").read_text())
    assert r["title"] == "Smoke"
    assert len(r["bars"]) >= 1
    assert (job.dir / "score.alphatex").exists()
    assert (job.dir / "score.mid").exists()
