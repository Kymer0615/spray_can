#!/usr/bin/env python3
"""Mock of the Spray Can helper D-Bus service (see linux/docs/DESIGN.md) for testing the extension.

Returns fake targets laid out inside the requested window, with labels, badges, colors and a few
connectors in the documented JSON shape. Scroll scans return two areas. OCR scans add two "ocr"
targets and report the screenshot's size in `message` (and on stderr) so the test can check it.
"""
import json
import struct
import sys

from gi.repository import Gio, GLib

NAME = "io.github.kymer0615.SprayCan.Helper"
PATH = "/io/github/kymer0615/SprayCan/Helper"
XML = """<node><interface name="io.github.kymer0615.SprayCan.Helper1">
  <method name="Ping"><arg type="s" direction="out"/></method>
  <method name="Scan"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Cancel"><arg type="u" direction="in"/><arg type="b" direction="out"/></method>
  <method name="DictateStart"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
  <method name="DictateStop"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
</interface></node>"""
VIVID = ["#E5484D", "#F76B15", "#FFC53D", "#30A46C", "#05A2C2", "#0090FF", "#8E4EC6", "#D6409F"]
DELAY_MS = 120


def labels(n, keys):
    length, capacity = 1, len(keys)
    while capacity < n:
        length += 1
        capacity *= len(keys)
    out = []
    for i in range(n):
        letters = []
        for _ in range(length):
            letters.append(keys[i % len(keys)])
            i //= len(keys)
        out.append("".join(reversed(letters)))
    return out


def text_color(hex_color):
    v = int(hex_color[1:], 16)
    lum = 0.2126 * ((v >> 16) & 255) / 255 + 0.7152 * ((v >> 8) & 255) / 255 + 0.0722 * (v & 255) / 255
    return "#141414" if lum > 0.55 else "#ffffff"


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    return struct.unpack(">II", head[16:24])


def scan(req):
    f = req["frame_rect"]
    lab = req["labels"]
    if req["mode"] == "scroll":
        areas = [
            {"id": "a0", "x": f["x"] + 20, "y": f["y"] + 60, "w": f["w"] * 0.6, "h": f["h"] - 80, "name": "main"},
            {"id": "a1", "x": f["x"] + f["w"] * 0.65, "y": f["y"] + 60, "w": f["w"] * 0.3, "h": f["h"] - 80, "name": "side"},
        ]
        return {"generation": req["generation"], "status": "ok", "message": "", "targets": [], "areas": areas,
                "timing_ms": {"scan": DELAY_MS, "ocr": 0, "layout": 0}}
    rects = []
    cols, rows = 4, 6
    bw, bh = 110, 28
    for r in range(rows):
        for c in range(cols):
            rects.append(("element", f["x"] + 60 + c * (f["w"] - 120) / cols, f["y"] + 70 + r * (f["h"] - 120) / rows, bw, bh))
    message = ""
    ocr = req.get("ocr") or {}
    if ocr.get("enabled"):
        try:
            w, h = png_size(ocr["image_path"])
            message = f"ocr image {w}x{h} scale {ocr['image_scale']:.2f} rect {ocr['image_rect']}"
        except OSError as e:
            message = f"ocr image unreadable: {e}"
        print(f"mock: {message}", file=sys.stderr, flush=True)
        rects.append(("ocr", f["x"] + 60, f["y"] + f["h"] - 40, 140, 18))
        rects.append(("ocr", f["x"] + 260, f["y"] + f["h"] - 40, 90, 18))
    names = labels(len(rects), lab["alphabet"])
    targets = []
    for i, ((kind, x, y, w, h), label) in enumerate(zip(rects, names)):
        bw_ = len(label) * lab["char_w"] + 2 * lab["pad_x"]
        bh_ = lab["char_h"] + 2 * lab["pad_y"]
        connector = None
        if i % 7 == 3:  # displaced badge with a connector, above the element
            badge = {"x": x + w / 2 - bw_ / 2, "y": y - bh_ - 14, "w": bw_, "h": bh_}
            connector = {"x1": x + w / 2, "y1": badge["y"] + bh_, "x2": x + w / 2, "y2": y}
        else:  # touching the element's left edge, inside its padding
            badge = {"x": x + 2, "y": y + (h - bh_) / 2, "w": bw_, "h": bh_}
        color = VIVID[i % len(VIVID)] if lab.get("color_coding") else None
        targets.append({
            "id": f"{'o' if kind == 'ocr' else 'e'}{i}", "label": label, "kind": kind,
            "role": "push button" if kind == "element" else "text", "name": "",
            "x": x, "y": y, "w": w, "h": h, "click": {"x": x + w / 2, "y": y + h / 2},
            "badge": badge, "connector": connector,
            "color": color, "text_color": text_color(color) if color else None,
        })
    print(f"mock: scan gen={req['generation']} mode={req['mode']} char={lab['char_w']:.2f}x{lab['char_h']:.2f} "
          f"targets={len(targets)} ocr={bool(ocr.get('enabled'))}", file=sys.stderr, flush=True)
    return {"generation": req["generation"], "status": "ok", "message": message, "targets": targets, "areas": [],
            "timing_ms": {"scan": DELAY_MS, "ocr": 0, "layout": 1}}


def on_call(conn, sender, path, iface, method, params, invocation):
    if method == "Ping":
        invocation.return_value(GLib.Variant("(s)", (json.dumps({"version": "mock", "ocr_available": True, "ocr_engine": "mock"}),)))
    elif method == "Cancel":
        invocation.return_value(GLib.Variant("(b)", (True,)))
    elif method == "DictateStart":
        invocation.return_value(GLib.Variant("(s)", (json.dumps({"status": "recording"}),)))
    elif method == "DictateStop":
        opts = json.loads(params.unpack()[0])
        result = {"status": "cancelled", "text": ""} if opts.get("cancel") else \
            {"status": "ok", "text": "你好 Spray Can", "language": "zh", "seconds": 1.0, "timing_ms": {"transcribe": 5}}
        GLib.timeout_add(DELAY_MS, lambda: (invocation.return_value(GLib.Variant("(s)", (json.dumps(result),))), False)[1])
    elif method == "Scan":
        req = json.loads(params.unpack()[0])
        result = json.dumps(scan(req))
        # Answer asynchronously after a short delay, like a real scan.
        GLib.timeout_add(DELAY_MS, lambda: (invocation.return_value(GLib.Variant("(s)", (result,))), False)[1])


def main():
    info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]
    loop = GLib.MainLoop()

    def acquired(conn, name):
        conn.register_object(PATH, info, on_call, None, None)
        print("mock: helper ready", file=sys.stderr, flush=True)

    Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE, None, acquired, lambda *a: loop.quit())
    loop.run()


if __name__ == "__main__":
    main()
