"""HTTP API и точка входа LAD."""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import re
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote_plus

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from .analysis.adtof_drums import available as adtof_available
from .analysis.beatthis import available as beatthis_available
from .analysis.muscriptor import available as muscriptor_available
from .analysis.chords import btc_available
from .analysis.pipeline import run as run_pipeline
from .analysis.stems import demucs_available
from .analysis.transcribe import basic_pitch_available
from .config import (
    DEMO_DIR, MAX_DURATION_SEC, MAX_UPLOAD_MB, STATIC_DIR, SUPPORTED_EXTENSIONS, WEB_DIR,
)
from .jobs import JobManager
from .tab.lyrics_edit import update_lyrics
from .tab.render import score_to_alphatex
from .backing import STYLES, build_backing
from .schemas import AnalysisResult, AnalyzeOptions, BackingRequest, HealthInfo, JobStatus, LyricsUpdate

logging.basicConfig(
    level=os.environ.get("LAD_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("lad")

VERSION = "0.12.0"
jobs = JobManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("LAD %s starting; web=%s", VERSION, WEB_DIR)
    yield
    jobs.shutdown()
    log.info("LAD stopped")


app = FastAPI(title="LAD — разбор песен для гитаристов", version=VERSION, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/demo", StaticFiles(directory=str(DEMO_DIR)), name="demo")


def _safe_name(name: str) -> str:
    name = Path(name or "track").name
    name = re.sub(r"[^\w.\-() ]+", "_", name, flags=re.UNICODE).strip()
    return (name or "track")[:160]


@app.get("/", response_class=HTMLResponse)
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


@app.get("/api/health", response_model=HealthInfo)
def health() -> HealthInfo:
    return HealthInfo(
        ok=True,
        version=VERSION,
        engines={
            "chords_btc": btc_available(),
            "notes_basic_pitch": basic_pitch_available(),
            "stems_demucs": demucs_available(),
            "beats_beatthis": beatthis_available(),
            "drums_adtof": adtof_available(),
            "lyrics_whisper": _module_available("faster_whisper"),
            "notes_muscriptor": muscriptor_available(),
            "guitarpro_import": True,
        },
        models={
            "beats": "BeatThis final0" if beatthis_available() else "librosa",
            "chords": "BTC 170 (puar-playground/btc-chord)" if btc_available() else "DSP-резерв",
            "notes": "Basic Pitch (ONNX)" if basic_pitch_available() else "pyin",
            "stems": "Demucs htdemucs/6s" if demucs_available() else "HPSS-резерв",
            "drums": "ADTOF (опционально)" if adtof_available() else "onset-эвристика",
            "lyrics": "faster-whisper" if _module_available("faster_whisper") else "off",
            "muscriptor": "small · CC BY-NC" if muscriptor_available() else "не установлен",
        },
        device="Apple M1 Pro / CPU",
    )


@app.post("/api/analyze", response_model=JobStatus)
async def analyze(
    file: UploadFile = File(...),
    options: str | None = Form(default=None),
    stems: str = Form(default="auto"),
    beats: str = Form(default="auto"),
    chords: str = Form(default="auto"),
    notes: str = Form(default="auto"),
    drums: str = Form(default="auto"),
    lyrics: str = Form(default="auto"),
    lyrics_language: str | None = Form(default=None),
    lyrics_model: str = Form(default="small"),
    muscriptor_model: str = Form(default="small"),
    tuning: str = Form(default="standard"),
    difficulty: str = Form(default="standard"),
    capo: int = Form(default=0),
    title: str | None = Form(default=None),
    artist: str | None = Form(default=None),
    max_seconds: float | None = Form(default=None),
) -> JobStatus:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise HTTPException(400, f"Формат {suffix or '?'} не поддерживается. "
                                 f"Можно: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")
    raw = await file.read(MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(raw) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"Файл больше {MAX_UPLOAD_MB} МБ")

    payload: dict = {}
    if options:
        try:
            payload = json.loads(options)
        except json.JSONDecodeError:
            raise HTTPException(400, "options: некорректный JSON")
    payload.update({
        "stems": stems, "beats": beats, "chords": chords, "notes": notes,
        "drums": drums, "lyrics": lyrics, "lyrics_language": lyrics_language,
        "lyrics_model": lyrics_model, "muscriptor_model": muscriptor_model,
        "tuning": tuning, "difficulty": difficulty, "capo": capo,
    })
    for key, value in (("title", title), ("artist", artist), ("max_seconds", max_seconds)):
        if value not in (None, ""):
            payload[key] = value
    try:
        opts = AnalyzeOptions(**payload)
    except ValidationError as exc:
        raise HTTPException(400, exc.errors())

    job = jobs.create(_safe_name(file.filename or "track" + suffix), opts.model_dump())
    dst = job.dir / f"input{suffix}"
    dst.write_bytes(raw)
    log.info("job %s: %s (%.1f MB), options=%s", job.id, dst.name, len(raw) / 1e6, opts.model_dump())
    jobs.submit(job, run_pipeline)
    return job.to_status()


@app.post("/api/demo", response_model=JobStatus)
def demo() -> JobStatus:
    src = DEMO_DIR / "brighter_days.wav"
    if not src.exists():
        raise HTTPException(404, "Демо-трек не найден")
    opts = AnalyzeOptions(
        stems="auto", chords="auto", notes="auto", tuning="standard",
        difficulty="standard", title="Brighter Days", artist="LAD Demo",
        max_seconds=45,
    )
    job = jobs.create("brighter_days.wav", opts.model_dump())
    shutil.copy(src, job.dir / "input.wav")
    jobs.submit(job, run_pipeline)
    return job.to_status()


@app.get("/api/jobs/{job_id}", response_model=JobStatus)
def job_status(job_id: str) -> JobStatus:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Задача не найдена")
    return job.to_status()


def _files_for(job_id: str) -> dict[str, str]:
    return {
        "alphatex": f"/api/jobs/{job_id}/file/alphatex",
        "midi": f"/api/jobs/{job_id}/file/midi",
        "chords": f"/api/jobs/{job_id}/file/chords",
        "musicxml": f"/api/jobs/{job_id}/file/musicxml",
        "lrc": f"/api/jobs/{job_id}/file/lrc",
        "srt": f"/api/jobs/{job_id}/file/srt",
        "sheet": f"/api/jobs/{job_id}/file/sheet",
        "chordpro": f"/api/jobs/{job_id}/file/chordpro",
        "muscriptor_mid": f"/api/jobs/{job_id}/file/muscriptor_mid",
        "muscriptor_json": f"/api/jobs/{job_id}/file/muscriptor_json",
        "gp5": f"/api/jobs/{job_id}/file/gp5",
        "audio": f"/api/jobs/{job_id}/file/audio",
        "stems": f"/api/jobs/{job_id}/file/stems",
    }


@app.get("/api/jobs/{job_id}/result")
def job_result(job_id: str) -> dict:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Задача не найдена")
    if job.status == "error":
        raise HTTPException(409, job.error or "Анализ завершился ошибкой")
    p = job.dir / "analysis.json"
    if not p.exists():
        raise HTTPException(409, "Результат ещё не готов")
    data = json.loads(p.read_text(encoding="utf-8"))
    data["files"] = _files_for(job_id)
    data["options"] = job.options
    stems_dir = job.dir / "stems"
    data["stems"] = {
        p.stem: f"/api/jobs/{job_id}/stem/{p.stem}"
        for p in sorted(stems_dir.glob("*.wav"))
    } if stems_dir.exists() else {}
    return data


@app.put("/api/jobs/{job_id}/lyrics")
def job_lyrics_update(job_id: str, payload: LyricsUpdate) -> dict:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Задача не найдена")
    if job.status != "done":
        raise HTTPException(409, "Анализ ещё не завершён")
    if not (job.dir / "analysis.json").exists():
        raise HTTPException(409, "Результат ещё не готов")
    try:
        result = update_lyrics(job.dir, payload.lyrics)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Не удалось сохранить текст: {exc}") from exc
    data = result.model_dump()
    data["files"] = _files_for(job_id)
    data["options"] = job.options
    stems_dir = job.dir / "stems"
    data["stems"] = {
        p.stem: f"/api/jobs/{job_id}/stem/{p.stem}"
        for p in sorted(stems_dir.glob("*.wav"))
    } if stems_dir.exists() else {}
    return data

@app.get("/api/backing/styles")
def backing_styles() -> dict:
    return {"styles": [{"id": k, "label": v[0], "label_ru": v[1]} for k, v in STYLES.items()]}


@app.post("/api/jobs/{job_id}/backing")
def job_backing(job_id: str, payload: BackingRequest) -> dict:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Задача не найдена")
    if job.status != "done":
        raise HTTPException(409, "Анализ ещё не завершён")
    p = job.dir / "analysis.json"
    if not p.exists():
        raise HTTPException(409, "Результат ещё не готов")
    result = AnalysisResult(**json.loads(p.read_text(encoding="utf-8")))
    try:
        return build_backing(result, payload.style, payload.bars, payload.tempo, payload.use_song_chords)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Не удалось собрать минусовку: {exc}") from exc


@app.get("/api/jobs/{job_id}/file/track/{track_id}/alphatex", response_class=PlainTextResponse)
def job_track_alphatex(job_id: str, track_id: str) -> str:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Задача не найдена")
    p = job.dir / "analysis.json"
    if not p.exists():
        raise HTTPException(409, "Результат ещё не готов")
    result = AnalysisResult(**json.loads(p.read_text(encoding="utf-8")))
    track = next((t for t in result.tracks if t.id == track_id), None)
    if track is None:
        raise HTTPException(404, "Партия не найдена")
    single = result.model_copy(update={"tracks": [track]})
    return score_to_alphatex(single, result.bars)


@app.get("/api/jobs/{job_id}/stem/{name}")
def job_stem(job_id: str, name: str) -> FileResponse:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Задача не найдена")
    if name not in {"drums", "bass", "other", "vocals", "guitar", "piano"}:
        raise HTTPException(404, "Неизвестный стем")
    p = job.dir / "stems" / f"{name}.wav"
    if not p.exists():
        raise HTTPException(404, "Стем не создан")
    return FileResponse(p, media_type="audio/wav", filename=f"{name}.wav")


@app.get("/api/jobs/{job_id}/file/{kind}")
def job_file(job_id: str, kind: str) -> FileResponse:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Задача не найдена")
    names = {
        "alphatex": ("score.alphatex", "audio/tex", "score.alphatex"),
        "midi": ("score.mid", "audio/midi", "score.mid"),
        "chords": ("chords.txt", "text/plain; charset=utf-8", "chords.txt"),
        "musicxml": ("score.musicxml", "application/vnd.recordare.musicxml+xml", "score.musicxml"),
        "lrc": ("lyrics.lrc", "text/plain; charset=utf-8", "lyrics.lrc"),
        "srt": ("lyrics.srt", "text/plain; charset=utf-8", "lyrics.srt"),
        "sheet": ("chords_with_lyrics.txt", "text/plain; charset=utf-8", "chords_with_lyrics.txt"),
        "chordpro": ("chords_with_lyrics.cho", "text/plain; charset=utf-8", "chords_with_lyrics.cho"),
        "muscriptor_mid": ("muscriptor.mid", "audio/midi", "muscriptor.mid"),
        "muscriptor_json": ("muscriptor.json", "application/json", "muscriptor.json"),
        "gp5": ("score.gp5", "application/octet-stream", "score.gp5"),
        "audio": ("mix_44k.wav", "audio/wav", "mix.wav"),
    }
    if kind == "stems":
        return _stems_zip(job)
    if kind not in names:
        raise HTTPException(404, "Неизвестный файл")
    filename, media, download = names[kind]
    p = job.dir / filename
    if kind == "gp5" and not p.exists():
        try:
            from .tab.gp5 import write_gp5

            result = AnalysisResult(**json.loads((job.dir / "analysis.json").read_text(encoding="utf-8")))
            write_gp5(result, result.bars, p)
        except Exception as exc:  # noqa: BLE001
            log.exception("GP5 export failed")
            raise HTTPException(500, f"Не удалось собрать GP5: {exc}") from exc
    if not p.exists():
        raise HTTPException(404, "Файл ещё не создан")
    return FileResponse(p, media_type=media, filename=download)


def _stems_zip(job) -> FileResponse:
    import zipfile

    zpath = job.dir / "stems.zip"
    if not zpath.exists():
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted((job.dir / "stems").glob("*.wav")):
                zf.write(p, arcname=p.name)
    if not zpath.exists() or zpath.stat().st_size < 100:
        raise HTTPException(404, "Стемы не создавались")
    return FileResponse(zpath, media_type="application/zip", filename="stems.zip")


@app.get("/api/sources")
def sources(q: str = "") -> dict:
    """Ссылки на проверенные каталоги, без скрапинга и копирования табов."""
    query = quote_plus(q.strip()) if q.strip() else ""
    links = [
        {"name": "Ultimate Guitar", "url": f"https://www.ultimate-guitar.com/search.php?search_type=title&value={query}",
         "note": "Крупнейшая база user-generated табов и аккордов; официальные табы — в UG Pro."},
        {"name": "Songsterr", "url": f"https://www.songsterr.com/?pattern={query}",
         "note": "Интерактивные синхронизированные табы, ближайший аналог Guitar Pro в браузере."},
        {"name": "Chordify", "url": f"https://chordify.net/search/{query}",
         "note": "Автоматические аккорды по аудио; удобно для быстрой сверки."},
        {"name": "Hooktheory", "url": f"https://www.hooktheory.com/theorytab/results?q={query}",
         "note": "Функциональная гармония и разбор прогрессий (TheoryTab)."},
        {"name": "AmDm", "url": f"https://amdm.ru/search/?q={query}",
         "note": "Русскоязычные аккорды и тексты."},
        {"name": "Muzland", "url": f"https://muzland.ru/search.php?q={query}",
         "note": "Аккорды с удобной схемой аппликатур."},
        {"name": "Tunebat", "url": f"https://tunebat.com/Search?q={query}",
         "note": "Тональность и BPM для сверки."},
        {"name": "Musicnotes", "url": f"https://www.musicnotes.com/search/go?w={query}",
         "note": "Легальные официальные ноты и guitar tab."},
    ]
    return {
        "links": links,
        "legal": "Табы и ноты — производные произведения. LAD не скачивает и не хранит чужие "
                 "табы: сервис анализирует ваш аудиофайл и даёт ссылки на каталоги. "
                 "Для публикации каверов и использования официальных табов нужна лицензия.",
    }


@app.get("/api/jobs")
def list_jobs() -> list[dict]:
    # Лёгкий список для отладки; в проде закрывается авторизацией.
    out = []
    for p in sorted((Path(os.environ.get("LAD_DATA_DIR", "data")) / "jobs").glob("*/job.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            out.append({k: d.get(k) for k in ("id", "status", "progress", "message", "filename", "created_at")})
        except Exception:
            continue
    return out[-50:]


# Совместимость: uvicorn app.main:app
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="127.0.0.1", port=int(os.environ.get("PORT", "8000")), reload=False)
