"""OCR with RapidOCR: PP-OCRv5 detection + recognition on ONNX Runtime.

Device: the CUDA execution provider (onnxruntime-gpu) when an NVIDIA GPU is usable, else the CPU.
Model: PP-OCRv5 server on the GPU, mobile on the CPU, unless the request says otherwise. The GPU
fallback note: if CUDA fails to start or to run (for example a build without kernels for the GPU's
architecture), the helper logs it once and uses the CPU from then on.

The engine is created once and reused. RapidOCR downloads the PP-OCRv5 model files on first use
(install-deps.sh triggers that with `python -m spraycan_helper --warm-ocr`); afterwards everything is
offline. Models live in MODEL_DIR so reinstalling the venv does not download them again.
"""
import logging
import os
import shutil
import threading
import time

log = logging.getLogger("spraycan.ocr")

MODEL_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "spray-can", "models")
ENGINE_NAME = "rapidocr PP-OCRv5"
DEVICES, MODELS = ("auto", "cpu", "gpu"), ("auto", "mobile", "server")
_engines, _lock, _failed = {}, threading.Lock(), set()
_active = {"device": None, "model": None}


def gpu_available():
    """An NVIDIA GPU usable by ONNX Runtime: the CUDA provider is built in and a driver answers."""
    try:
        import onnxruntime
        if "CUDAExecutionProvider" not in onnxruntime.get_available_providers():
            return False
    except ImportError:
        return False
    return os.path.exists("/dev/nvidiactl") or shutil.which("nvidia-smi") is not None


def resolve(device="auto", model="auto"):
    """(device, model) to use: GPU when there is one (and it has not failed), server models on the
    GPU and mobile models on the CPU unless asked otherwise."""
    device = device if device in DEVICES else "auto"
    model = model if model in MODELS else "auto"
    if device == "auto":
        device = "gpu" if gpu_available() and "gpu" not in _failed else "cpu"
    elif device == "gpu" and (not gpu_available() or "gpu" in _failed):
        device = "cpu"
    if model == "auto":
        model = "server" if device == "gpu" else "mobile"
    return device, model


def params(device="cpu", model="mobile"):
    """RapidOCR settings selecting PP-OCRv5 det + rec (Chinese/English model) on ONNX Runtime;
    `device` cpu|gpu (CUDA execution provider), `model` mobile|server."""
    from rapidocr import EngineType, LangDet, LangRec, ModelType, OCRVersion
    kind = ModelType.SERVER if model == "server" else ModelType.MOBILE
    return {
        "Global.model_root_dir": MODEL_DIR,
        "Global.use_cls": False,  # UI text is upright; skipping the angle classifier saves time
        "Global.log_level": "warning",
        "EngineConfig.onnxruntime.use_cuda": device == "gpu",
        # RapidOCR's defaults (power-of-two arena growth, exhaustive cuDNN search) let a full-screen
        # scan with the server model hold about 10 GB of VRAM for the helper's life. Grow the arena only
        # by what is requested so it can shrink after each run (see _shrink_after_runs).
        "EngineConfig.onnxruntime.cuda_ep_cfg.arena_extend_strategy": "kSameAsRequested",
        "EngineConfig.onnxruntime.cuda_ep_cfg.cudnn_conv_algo_search": "HEURISTIC",
        "Det.engine_type": EngineType.ONNXRUNTIME, "Det.ocr_version": OCRVersion.PPOCRV5,
        "Det.model_type": kind, "Det.lang_type": LangDet.CH,
        "Rec.engine_type": EngineType.ONNXRUNTIME, "Rec.ocr_version": OCRVersion.PPOCRV5,
        "Rec.model_type": kind, "Rec.lang_type": LangRec.CH,
    }


def available():
    try:
        import onnxruntime  # noqa: F401
        import rapidocr  # noqa: F401
        return True
    except ImportError:
        return False


def active():
    """The device and model of the engine used last (or that would be used), for Ping."""
    if _active["device"] is None:
        device, model = resolve()
        return {"device": device, "model": model}
    return dict(_active)


def _create(device, model):
    from rapidocr import RapidOCR
    os.makedirs(MODEL_DIR, exist_ok=True)
    if device == "gpu":
        import onnxruntime
        # onnxruntime-gpu[cuda,cudnn] ships CUDA and cuDNN as pip wheels; load them before a session needs them.
        if hasattr(onnxruntime, "preload_dlls"):
            onnxruntime.preload_dlls()
    e = RapidOCR(params=params(device, model))
    # Models load lazily inside RapidOCR; load them now so the first scan is not slow.
    for loader in ("_load_det_model", "_load_rec_model"):
        if hasattr(e, loader):
            getattr(e, loader)()
    if device == "gpu":
        # RapidOCR quietly falls back to the CPU provider when CUDA cannot start; check what we got.
        sessions = [getattr(getattr(getattr(e, n, None), "session", None), "session", None) for n in ("text_det", "text_rec")]
        providers = [s.get_providers()[0] for s in sessions if s is not None and hasattr(s, "get_providers")]
        if providers and any(p != "CUDAExecutionProvider" for p in providers):
            raise RuntimeError("CUDA provider not active")
        _shrink_after_runs(sessions)
        # Run once: a GPU without kernels for its architecture fails here, not at load time.
        import numpy as np
        probe = np.full((64, 256, 3), 255, np.uint8)
        probe[24:40, 16:240] = 0
        e(probe, use_det=True, use_cls=False, use_rec=True)
    return e


def _shrink_after_runs(sessions):
    """Return the CUDA arena's free memory to the driver after every run, so between scans the helper
    keeps about 1 GB of VRAM instead of its peak (measured on an RTX 5090: server model 10 GB → 1 GB,
    scans about 10% slower). RapidOCR calls session.run without run options, so wrap it."""
    import onnxruntime
    options = onnxruntime.RunOptions()
    options.add_run_config_entry("memory.enable_memory_arena_shrinkage", "gpu:0")
    for session in sessions:
        if session is not None:
            run = session.run
            session.run = lambda names, feed, run_options=None, _run=run: _run(names, feed, options)


def engine(device="auto", model="auto"):
    """The shared engine for (device, model), created once; switching drops the previous one. A GPU
    that fails to start falls back to the CPU for the rest of the helper's life (logged once)."""
    with _lock:
        device, model = resolve(device, model)
        key = (device, model)
        if key not in _engines:
            started = time.monotonic()
            try:
                _engines[key] = _create(device, model)
            except Exception as error:
                if device != "gpu":
                    raise
                log.warning("ocr: GPU init failed (%s), using CPU", type(error).__name__)
                _failed.add("gpu")
                device, model = "cpu", ("mobile" if model == "server" else model)
                key = (device, model)
                if key not in _engines:
                    _engines[key] = _create(device, model)
            log.info("ocr engine %s/%s ready in %.0f ms", device, model, (time.monotonic() - started) * 1000)
        # Keep only the engine in use: a GPU engine left behind after switching would hold its VRAM.
        for other in [k for k in _engines if k != key]:
            del _engines[other]
        _active.update(device=device, model=model)
        return _engines[key]


def to_logical(box, image_rect, scale):
    """Image px quadrilateral → axis-aligned (x, y, w, h) in global logical px."""
    xs, ys = [p[0] for p in box], [p[1] for p in box]
    s = scale or 1.0
    x0, y0 = image_rect[0] + min(xs) / s, image_rect[1] + min(ys) / s
    return (x0, y0, (max(xs) - min(xs)) / s, (max(ys) - min(ys)) / s)


def recognize(image, image_rect, scale, detect_only=False, min_score=0.5, device="auto", model="auto"):
    """Text lines in `image` (a path or array) as [{"rect": (x, y, w, h), "text": str, "score": float}]
    in global logical px. With detect_only, only boxes (text "") — fast, for keeping text clear."""
    e = engine(device, model)
    if _active["device"] == "cpu" and (scale or 1.0) > 1.0:
        # On the CPU, detection cost grows with pixels while recognition (resized to a fixed line
        # height) does not; at 1x logical px detection is ~3x faster with the same lines found.
        import cv2
        img = cv2.imread(image) if isinstance(image, str) else image
        if img is not None:
            image = cv2.resize(img, None, fx=1.0 / scale, fy=1.0 / scale, interpolation=cv2.INTER_AREA)
            scale = 1.0
    out = e(image, use_det=True, use_cls=False, use_rec=not detect_only)
    boxes = getattr(out, "boxes", None)
    if boxes is None:
        return []
    texts = getattr(out, "txts", None) or [""] * len(boxes)
    scores = getattr(out, "scores", None) or [1.0] * len(boxes)
    lines = []
    for box, text, score in zip(boxes, texts, scores):
        if not detect_only and (score < min_score or not str(text).strip()):
            continue
        rect = to_logical(box.tolist() if hasattr(box, "tolist") else box, image_rect, scale)
        if rect[2] > 1 and rect[3] > 1:
            lines.append({"rect": rect, "text": "" if detect_only else str(text), "score": float(score)})
    # Reading order, so OCR target ids are deterministic.
    lines.sort(key=lambda line: (round(line["rect"][1]), line["rect"][0]))
    return lines
