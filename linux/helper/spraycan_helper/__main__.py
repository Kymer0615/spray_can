"""Spray Can helper: session D-Bus service (io.github.kymer0615.SprayCan.Helper) and a CLI for manual tests.

Threads: the main thread runs the GLib main loop that serves D-Bus; one worker thread runs scans and
OCR in order (they block), so Ping and Cancel stay responsive. A newer Scan generation, or Cancel,
stops older work early. Logs go to stderr (the journal under D-Bus activation): timings and counts
only, never element names or recognized text.
"""
import argparse
import json
import logging
import os
import queue
import sys
import threading
import time

from gi.repository import Gio, GLib

from . import dictation, ocr, pipeline
from .atspi_scan import Scanner

VERSION = "0.1.0"
BUS_NAME = "io.github.kymer0615.SprayCan.Helper"
OBJECT_PATH = "/io/github/kymer0615/SprayCan/Helper"
INTERFACE = "io.github.kymer0615.SprayCan.Helper1"
XML = f"""<node><interface name="{INTERFACE}">
  <method name="Ping"><arg type="s" name="info" direction="out"/></method>
  <method name="Scan"><arg type="s" name="request" direction="in"/><arg type="s" name="result" direction="out"/></method>
  <method name="Cancel"><arg type="u" name="generation" direction="in"/><arg type="b" name="ok" direction="out"/></method>
  <method name="DictateStart"><arg type="s" name="options" direction="in"/><arg type="s" name="result" direction="out"/></method>
  <method name="DictateStop"><arg type="s" name="options" direction="in"/><arg type="s" name="result" direction="out"/></method>
</interface></node>"""
log = logging.getLogger("spraycan")


def enable_accessibility():
    """Chromium, Electron, and Firefox build their accessibility trees only when assistive technology
    is on. `org.a11y.Status.IsEnabled` on the session bus's org.a11y.Bus service is that switch (it
    also sets the toolkit-accessibility GSetting). Only set it when it is off. Apps already running
    may need a restart to notice; stubborn Electron apps want --force-renderer-accessibility or
    ACCESSIBILITY_ENABLED=1."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        enabled = bus.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Get",
                                GLib.Variant("(ss)", ("org.a11y.Status", "IsEnabled")), GLib.VariantType("(v)"),
                                Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        if not enabled:
            bus.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Set",
                          GLib.Variant("(ssv)", ("org.a11y.Status", "IsEnabled", GLib.Variant("b", True))), None,
                          Gio.DBusCallFlags.NONE, 2000, None)
            log.info("accessibility switched on (org.a11y.Status.IsEnabled)")
        return True
    except GLib.Error as error:
        log.warning("could not enable accessibility: %s", error.message)
        return False


def _box(d):
    return (float(d["x"]), float(d["y"]), float(d["w"]), float(d["h"]))


class Worker:
    """Runs Scan requests one at a time. `stop()` for a request is true once a newer generation
    arrived or Cancel named it."""

    def __init__(self):
        self.jobs = queue.Queue()
        self.latest, self.cancelled = 0, 0
        self.scanner = Scanner()
        self.last = None  # (key, time, scan): the OCR pass reuses the first pass's scan
        self.busy_until = time.monotonic()
        threading.Thread(target=self._run, name="scan", daemon=True).start()

    def submit(self, request, reply):
        gen = int(request.get("generation", 0))
        self.latest = max(self.latest, gen)
        self.jobs.put((request, reply))

    def cancel(self, generation):
        self.cancelled = max(self.cancelled, int(generation))

    def _stale(self, gen):
        return gen < self.latest or gen <= self.cancelled

    def _run(self):
        while True:
            request, reply = self.jobs.get()
            try:
                result = self.process(request)
            except Exception:  # never leave the caller waiting
                log.exception("scan failed")
                result = {"generation": request.get("generation", 0), "status": "error", "message": "internal error",
                          "targets": [], "areas": [], "timing_ms": {}}
            self.busy_until = time.monotonic()
            reply(json.dumps(result, ensure_ascii=False))

    def process(self, req):
        gen = int(req.get("generation", 0))
        if self._stale(gen):
            return {"generation": gen, "status": "partial", "message": "cancelled", "targets": [], "areas": [], "timing_ms": {}}
        stop = lambda: self._stale(gen)  # noqa: E731
        started = time.monotonic()
        key = (gen, req.get("pid"), req.get("window_title"), json.dumps(req.get("frame_rect"), sort_keys=True), req.get("mode"))
        if self.last and self.last[0] == key and started - self.last[1] < 5:
            scan, reused = self.last[2], True
        else:
            scan, reused = self.scanner.scan(req, stop), False
            self.last = (key, time.monotonic(), scan)
        t_scan = time.monotonic()
        lines, detected = run_ocr(req.get("ocr") or {}, stop)
        t_ocr = time.monotonic()
        if stop():
            scan = dict(scan, status="partial", message="cancelled")
        timing = {"scan": 0 if reused else round((t_scan - started) * 1000, 1), "ocr": round((t_ocr - t_scan) * 1000, 1)}
        result = pipeline.build(req, scan, lines, timing, detected)
        c = scan.get("counts", {})
        log.info("scan gen=%d mode=%s status=%s targets=%d areas=%d elements=%d ocr_lines=%d walked=%d calls=%d basis=%s timing=%s",
                 gen, req.get("mode", "elements"), result["status"], len(result["targets"]), len(result["areas"]), c.get("elements", 0),
                 len(lines), c.get("walked", 0), c.get("calls", 0), scan.get("toolkit_basis"), result["timing_ms"])
        return result


def run_ocr(opts, stop=lambda: False):
    """(OCR lines that become targets, detection-only boxes). The image is the extension's screenshot."""
    path = opts.get("image_path")
    if not (opts.get("enabled") or opts.get("detect_only")) or not path or not os.path.exists(path) or stop():
        return [], []
    if not ocr.available():
        return [], []
    try:
        lines = ocr.recognize(path, _box(opts["image_rect"]), float(opts.get("image_scale", 1.0)),
                              detect_only=not opts.get("enabled"), device=opts.get("device", "auto"), model=opts.get("model", "auto"))
    except Exception as error:
        log.warning("ocr failed: %s", type(error).__name__)
        return [], []
    return (lines, []) if opts.get("enabled") else ([], lines)


DICTATION = dictation.Dictation()


def ping():
    return {"version": VERSION, "ocr_available": ocr.available(), "ocr_engine": ocr.ENGINE_NAME,
            "ocr_device": ocr.active()["device"], "ocr_model": ocr.active()["model"],
            "dictation_available": dictation.available(), "dictation_engine": dictation.ENGINE_NAME,
            "dictation_device": DICTATION.active["device"], "dictation_model": DICTATION.active["model"]}


def _options(params):
    try:
        opts = json.loads(params.unpack()[0] or "{}")
    except ValueError:
        opts = None
    return opts if isinstance(opts, dict) else None


def serve(idle_exit):
    worker = Worker()
    loop = GLib.MainLoop()
    info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]

    def method(conn, sender, path, iface, name, params, invocation):
        def reply_s(text):
            invocation.return_value(GLib.Variant("(s)", (text,)))  # thread-safe
        if name == "Ping":
            reply_s(json.dumps(ping()))
        elif name == "Cancel":
            worker.cancel(params.unpack()[0])
            invocation.return_value(GLib.Variant("(b)", (True,)))
        elif name == "Scan":
            try:
                request = json.loads(params.unpack()[0])
                if not isinstance(request, dict):
                    raise ValueError
            except ValueError:
                invocation.return_dbus_error(f"{INTERFACE}.Error.BadRequest", "request is not a JSON object")
                return
            worker.submit(request, reply_s)
        elif name in ("DictateStart", "DictateStop"):
            opts = _options(params)
            if opts is None:
                invocation.return_dbus_error(f"{INTERFACE}.Error.BadRequest", "options are not a JSON object")
                return
            if not dictation.available():
                reply_s(json.dumps({"status": "unavailable", "text": "", "message": "pw-record or faster-whisper missing"}))
                return
            worker.busy_until = time.monotonic()

            def run():
                try:
                    result = DICTATION.start(opts) if name == "DictateStart" else DICTATION.stop(opts)
                except Exception as error:
                    log.exception("dictation failed")
                    result = {"status": "error", "text": "", "message": type(error).__name__}
                worker.busy_until = time.monotonic()
                reply_s(json.dumps(result, ensure_ascii=False))
            threading.Thread(target=run, name="dictation", daemon=True).start()

    def acquired(conn, name):
        conn.register_object(OBJECT_PATH, info, method, None, None)

    def lost(conn, name):
        log.error("lost or could not own %s", name)
        loop.quit()

    def idle_check():
        if idle_exit and worker.jobs.empty() and not DICTATION.recording and time.monotonic() - worker.busy_until > idle_exit:
            log.info("idle for %d s, exiting (D-Bus activation restarts the helper)", idle_exit)
            loop.quit()
            return False
        return True

    enable_accessibility()
    # Register the object when the bus connects, before the name is owned: a D-Bus-activated call is
    # delivered as soon as we own the name, so registering later loses that first call.
    owner = Gio.bus_own_name(Gio.BusType.SESSION, BUS_NAME, Gio.BusNameOwnerFlags.NONE, acquired, None, lost)
    # Warm the OCR engine off the request path so the first OCR scan does not pay for model loading.
    threading.Thread(target=_warm, name="ocr-warm", daemon=True).start()
    GLib.timeout_add_seconds(60, idle_check)
    log.info("helper %s serving %s", VERSION, BUS_NAME)
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    Gio.bus_unown_name(owner)


def _warm(tiers=("auto/auto",)):
    if not ocr.available():
        return
    for tier in tiers:
        device, model = tier.split("/")
        try:
            ocr.engine(device, model)
        except Exception as error:
            log.warning("ocr warm-up %s failed: %s", tier, type(error).__name__)


def _rect(text):
    x, y, w, h = (float(v) for v in text.split(","))
    return {"x": x, "y": y, "w": w, "h": h}


def cli(args):
    """Manual test: scan a window (and optionally OCR a PNG) and print a summary without any names or text."""
    req = {"generation": 1, "mode": args.mode, "pid": args.scan_pid or 0, "window_title": args.title or "",
           "budget_ms": args.budget, "labels": {"position": "right"}}
    if args.frame:
        req["frame_rect"] = _rect(args.frame)
    if args.buffer:
        req["buffer_rect"] = _rect(args.buffer)
    if args.ocr:
        req["ocr"] = {"enabled": not args.detect_only, "detect_only": args.detect_only, "image_path": args.ocr,
                      "image_rect": _rect(args.rect or "0,0,0,0"), "image_scale": args.scale, "device": args.ocr_device, "model": args.ocr_model}
    started = time.monotonic()
    if args.scan_pid:
        enable_accessibility()
        scan = Scanner().scan(req)
    else:
        scan = {"status": "ok", "message": "", "elements": [], "texts": [], "icons": [], "areas": [], "counts": {}}
    t_scan = time.monotonic()
    lines, detected = run_ocr(req.get("ocr") or {})
    t_ocr = time.monotonic()
    result = pipeline.build(req, scan, lines, {"scan": round((t_scan - started) * 1000, 1), "ocr": round((t_ocr - t_scan) * 1000, 1)}, detected)
    kinds = {}
    for t in result["targets"]:
        kinds[t["kind"]] = kinds.get(t["kind"], 0) + 1
    roles = {}
    for e in scan.get("elements", []):
        roles[e["role"]] = roles.get(e["role"], 0) + 1
    summary = {"status": result["status"], "message": result["message"], "targets": len(result["targets"]), "by_kind": kinds,
               "element_roles": roles, "areas": len(result["areas"]), "ocr_lines": len(lines), "ocr_boxes": len(detected),
               "connectors": sum(1 for t in result["targets"] if t["connector"]),
               "label_length": len(result["targets"][0]["label"]) if result["targets"] else 0,
               "timing_ms": result["timing_ms"], "scan_timings": scan.get("timings"), "counts": scan.get("counts"),
               "toolkit": scan.get("toolkit"), "calibration": scan.get("calibration"), "ocr": ocr.active() if args.ocr else None}
    print(json.dumps(summary, indent=1))


def main(argv=None):
    p = argparse.ArgumentParser(prog="spraycan_helper", description=__doc__.splitlines()[0])
    p.add_argument("--scan-pid", type=int, help="scan the window of this process and print a summary")
    p.add_argument("--title", help="window title to pick among the app's windows")
    p.add_argument("--frame", help="window frame rect x,y,w,h (global logical px) for calibration")
    p.add_argument("--buffer", help="window buffer rect x,y,w,h")
    p.add_argument("--mode", default="elements", choices=("elements", "scroll"))
    p.add_argument("--budget", type=int, default=850, help="scan budget in ms")
    p.add_argument("--ocr", help="PNG to recognize")
    p.add_argument("--rect", help="what the PNG shows, x,y,w,h in logical px")
    p.add_argument("--scale", type=float, default=1.0, help="PNG px per logical px")
    p.add_argument("--detect-only", action="store_true", help="OCR detection only (text boxes)")
    p.add_argument("--ocr-device", default="auto", choices=ocr.DEVICES)
    p.add_argument("--ocr-model", default="auto", choices=ocr.MODELS)
    p.add_argument("--warm-ocr", nargs="*", metavar="DEVICE/MODEL", help="download and load OCR models (e.g. gpu/server cpu/mobile), then exit")
    p.add_argument("--dictate", metavar="WAV", help="transcribe a 16 kHz mono s16 WAV and print the result")
    p.add_argument("--warm-dictation", action="store_true", help="download and load the dictation model, then exit")
    p.add_argument("--idle-exit", type=int, default=1800, help="service: exit after this many idle seconds (0: never)")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, stream=sys.stderr,
                        format="%(name)s: %(message)s")
    for noisy in ("RapidOCR", "rapidocr"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    if args.warm_ocr is not None:
        tiers = args.warm_ocr or ["auto/auto"]
        _warm(tiers)
        print(json.dumps({"models": ocr.MODEL_DIR, "active": ocr.active(), "tiers": tiers}))
        return 0
    if args.warm_dictation:
        DICTATION.model()
        print(json.dumps({"dictation": DICTATION.active}))
        return 0
    if args.dictate:
        print(json.dumps(DICTATION.transcribe(dictation._read_pcm(args.dictate), {}), ensure_ascii=False))
        return 0
    if args.scan_pid or args.ocr:
        cli(args)
        return 0
    serve(args.idle_exit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
