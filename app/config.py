"""Конфигурация LAD.

Все тяжёлые кэши моделей (HuggingFace, Torch) намеренно живут внутри
проекта, чтобы сервис был переносимым и не зависел от прав на ~/.cache.
Переменные окружения выставляются до импорта torch/transformers.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = BASE_DIR / "web"
STATIC_DIR = WEB_DIR / "static"
DATA_DIR = Path(os.environ.get("LAD_DATA_DIR", BASE_DIR / "data"))
JOBS_DIR = DATA_DIR / "jobs"
MODELS_DIR = Path(os.environ.get("LAD_MODELS_DIR", BASE_DIR / "models"))
DEMO_DIR = WEB_DIR / "demo"

for _p in (DATA_DIR, JOBS_DIR, MODELS_DIR, DEMO_DIR):
    _p.mkdir(parents=True, exist_ok=True)

# Кэши моделей — только внутри workspace.
os.environ.setdefault("HF_HOME", str(MODELS_DIR / "hf"))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(MODELS_DIR / "hf" / "hub"))
os.environ.setdefault("TRANSFORMERS_CACHE", str(MODELS_DIR / "hf" / "transformers"))
os.environ.setdefault("TORCH_HOME", str(MODELS_DIR / "torch"))
os.environ.setdefault("XDG_CACHE_HOME", str(MODELS_DIR / "xdg"))
os.environ.setdefault("MPLCONFIGDIR", str(MODELS_DIR / "mpl"))
os.environ.setdefault("NUMBA_CACHE_DIR", str(MODELS_DIR / "numba"))

MAX_UPLOAD_MB = int(os.environ.get("LAD_MAX_UPLOAD_MB", "80"))
MAX_DURATION_SEC = float(os.environ.get("LAD_MAX_DURATION", "600"))
ANALYSIS_SR = 22_050
STEM_SR = 44_100
JOB_RETENTION_DAYS = 7

# Версии/идентификаторы моделей фиксируем здесь, чтобы отчёт и UI
# показывали ровно то, что запускалось.
BTC_MODEL_ID = "puar-playground/btc-chord"
DEMUCS_4S = "htdemucs"
DEMUCS_6S = "htdemucs_6s"

SUPPORTED_EXTENSIONS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".opus", ".aiff", ".aif"}
