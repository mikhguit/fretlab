"""Простой персистентный менеджер фоновых задач.

Один воркер: нейросети и Demucs требуют много RAM, параллельные разборы
на 16 ГБ только мешают друг другу. Состояние пишется в job.json, поэтому
страница может пережить перезапуск сервера.
"""
from __future__ import annotations

import json
import logging
import threading
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from .config import JOBS_DIR
from .schemas import JobStatus

log = logging.getLogger("lad.jobs")


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Job:
    id: str
    filename: str
    options: dict
    dir: Path
    status: str = "queued"
    stage: str = "queued"
    progress: int = 0
    message: str = "В очереди"
    error: str | None = None
    duration: float | None = None
    created_at: str = field(default_factory=utcnow)
    result_ready: bool = False
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def update(self, *, status: str | None = None, stage: str | None = None,
               progress: int | None = None, message: str | None = None,
               duration: float | None = None, result_ready: bool | None = None,
               error: str | None = None) -> None:
        with self._lock:
            if status is not None:
                self.status = status
            if stage is not None:
                self.stage = stage
            if progress is not None:
                self.progress = max(0, min(100, int(progress)))
            if message is not None:
                self.message = message
            if duration is not None:
                self.duration = duration
            if result_ready is not None:
                self.result_ready = result_ready
            if error is not None:
                self.error = error
            self._save()

    def _save(self) -> None:
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            payload = self.to_status().model_dump()
            payload["options"] = self.options
            tmp = self.dir / "job.json.tmp"
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.dir / "job.json")
        except Exception:
            log.exception("cannot persist job %s", self.id)

    def to_status(self) -> JobStatus:
        with self._lock:
            return JobStatus(
                id=self.id,
                status=self.status,  # type: ignore[arg-type]
                stage=self.stage,
                progress=self.progress,
                message=self.message,
                filename=self.filename,
                duration=self.duration,
                error=self.error,
                result_ready=self.result_ready,
                created_at=self.created_at,
            )


class JobManager:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="lad-worker")
        self._load_existing()

    def _load_existing(self) -> None:
        for p in sorted(JOBS_DIR.glob("*/job.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                status = d.get("status")
                if status == "done" and d.get("error"):
                    d["error"] = None
                    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
                if status == "running":
                    d["status"] = "error"
                    d["error"] = "Сервер был перезапущен во время анализа"
                    d["message"] = "Прервано"
                    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
                job = Job(
                    id=d["id"], filename=d.get("filename", ""), options=d.get("options", {}),
                    dir=p.parent, status=d.get("status", "done"), stage=d.get("stage", ""),
                    progress=int(d.get("progress", 0)), message=d.get("message", ""),
                    error=d.get("error"), duration=d.get("duration"),
                    created_at=d.get("created_at", utcnow()),
                    result_ready=bool(d.get("result_ready")),
                )
                self._jobs[job.id] = job
            except Exception:
                log.warning("skip broken job file %s", p, exc_info=True)

    def create(self, filename: str, options: dict) -> Job:
        jid = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        jdir = JOBS_DIR / jid
        jdir.mkdir(parents=True, exist_ok=True)
        job = Job(id=jid, filename=filename, options=options, dir=jdir)
        with self._lock:
            self._jobs[jid] = job
        job.update(status="queued", stage="queued", progress=0, message="В очереди")
        return job

    def get(self, jid: str) -> Job | None:
        with self._lock:
            return self._jobs.get(jid)

    def submit(self, job: Job, fn: Callable[[Job], None]) -> None:
        def runner() -> None:
            job.update(status="running", stage="start", progress=1, message="Начинаем")
            try:
                fn(job)
            except Exception as exc:  # noqa: BLE001
                log.error("job %s failed: %s\n%s", job.id, exc, traceback.format_exc())
                job.update(status="error", message="Ошибка анализа", error=f"{type(exc).__name__}: {exc}")

        self._pool.submit(runner)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
