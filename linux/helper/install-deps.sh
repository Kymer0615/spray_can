#!/usr/bin/env bash
# Installs the helper's OCR and dictation dependencies into a venv and downloads the models (needs network once;
# the helper itself never goes online). Usage: install-deps.sh <venv-python>
#   - NVIDIA GPU (nvidia-smi answers): rapidocr + onnxruntime-gpu with the CUDA 12 / cuDNN 9 runtime
#     from pip (nvidia-* wheels), so no system CUDA and no sudo are needed; downloads PP-OCRv5 server
#     (GPU default) and mobile (CPU fallback) models.
#   - otherwise: rapidocr + onnxruntime (CPU); downloads PP-OCRv5 mobile.
#   - dictation: faster-whisper (CTranslate2) + zhconv; downloads large-v3-turbo on a GPU, small on the CPU.
#     Recording uses pw-record (PipeWire, part of a normal Ubuntu desktop).
# Set SPRAYCAN_OCR_DEVICE=cpu to force the CPU build; SPRAYCAN_NO_DICTATION=1 skips dictation.
set -euo pipefail
PY=${1:?usage: install-deps.sh <venv-python>}
HERE=$(cd "$(dirname "$0")" && pwd)
pip() { "$PY" -m pip install --disable-pip-version-check -q "$@"; }

if [ "${SPRAYCAN_OCR_DEVICE:-auto}" != cpu ] && command -v nvidia-smi >/dev/null && nvidia-smi -L >/dev/null 2>&1; then
    echo "spray-can: NVIDIA GPU found, installing onnxruntime-gpu (CUDA 12)"
    # The CPU and GPU packages both provide the onnxruntime module; keep only the GPU one.
    "$PY" -m pip uninstall -y -q onnxruntime >/dev/null 2>&1 || true
    pip rapidocr "onnxruntime-gpu[cuda,cudnn]" numpy pytest
    # faster-whisper depends on the CPU onnxruntime (for its VAD): drop it again after installing.
    [ -n "${SPRAYCAN_NO_DICTATION:-}" ] || pip faster-whisper zhconv
    "$PY" -m pip uninstall -y -q onnxruntime >/dev/null 2>&1 || true
    # Removing the CPU package deletes the shared onnxruntime/ files: restore the GPU build's copy.
    pip --force-reinstall --no-deps onnxruntime-gpu
    tiers=(gpu/server cpu/mobile)
else
    echo "spray-can: no NVIDIA GPU, installing onnxruntime (CPU)"
    pip rapidocr onnxruntime numpy pytest
    [ -n "${SPRAYCAN_NO_DICTATION:-}" ] || pip faster-whisper zhconv
    tiers=(cpu/mobile)
fi
# Download and load the models for each tier (RapidOCR fetches them on first initialisation).
PYTHONPATH="$HERE${PYTHONPATH:+:$PYTHONPATH}" "$PY" -m spraycan_helper --warm-ocr "${tiers[@]}"
[ -n "${SPRAYCAN_NO_DICTATION:-}" ] || PYTHONPATH="$HERE${PYTHONPATH:+:$PYTHONPATH}" "$PY" -m spraycan_helper --warm-dictation
