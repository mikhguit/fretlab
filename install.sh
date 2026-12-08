#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$PWD/.uv-cache}"
export TMPDIR="${TMPDIR:-$PWD/.tmp}"
mkdir -p "$TMPDIR"
uv venv -p 3.12 .venv
source .venv/bin/activate
uv pip install -r requirements.txt
# Basic Pitch ставим без TensorFlow/CoreML: на macOS нужен только ONNX.
uv pip install --no-deps basic-pitch==0.4.0
python - <<'PY'
import torch, transformers, onnxruntime, basic_pitch, demucs
print("OK: torch", torch.__version__, "| transformers", transformers.__version__,
      "| onnxruntime", onnxruntime.__version__, "| demucs", demucs.__version__)
PY
