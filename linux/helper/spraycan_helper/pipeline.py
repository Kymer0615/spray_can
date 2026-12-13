"""Turns a scan (and optional OCR) into the Scan result of the D-Bus contract (linux/docs/DESIGN.md)."""
import time

from . import colors, labels, layout, merge, targets
from .targets import Target

WEB_TOOLKITS = {"chromium", "gecko"}


def _box(d):
    return (float(d["x"]), float(d["y"]), float(d["w"]), float(d["h"])) if d else None


def _xyxy(r):
    return (r[0], r[1], r[0] + r[2], r[1] + r[3])


def collect(scan, ocr_lines, window, merge_text=True, toolkit=""):
    """Element and OCR targets after collapsing, pruning (full web trees), and OCR merging, in reading order."""
    elements = [Target(e["id"], *e["rect"], kind="element", role=e["role"], name=e["name"]) for e in scan.get("elements", [])]
    elements = targets.collapsed(elements)
    if toolkit.lower() in WEB_TOOLKITS and window:
        # Full web trees mark page-sized wrappers as pressable; keep controls and one label per row.
        elements = targets.pruned(elements, window)
    text = [Target(f"o{i}", *line["rect"], kind="ocr", role="text", name=line["text"]) for i, line in enumerate(ocr_lines or [])]
    merged = (merge.merge_text if merge_text else merge.merge)(elements, text) if text else elements
    return targets.ordered(merged)


def build(req, scan, ocr_lines=None, timing=None, detected=None):
    """The full result dict for one Scan request. `ocr_lines` become OCR targets; `detected` are extra
    text boxes (detection-only OCR) that only keep labels off text. Scroll mode returns areas only."""
    started = time.monotonic()
    if req.get("mode") == "scroll":
        return _result(req, scan, [], timing, started)
    opts = req.get("labels") or {}
    ocr = req.get("ocr") or {}
    window = _box(req.get("frame_rect"))
    found = collect(scan, ocr_lines, window, ocr.get("merge_text", True), scan.get("toolkit", ""))
    labels.assign(found, opts.get("alphabet") or labels.DEFAULT_ALPHABET)
    char_w, char_h = float(opts.get("char_w", 9.0)), float(opts.get("char_h", 15.0))
    pad_x, pad_y = float(opts.get("pad_x", 4.0)), float(opts.get("pad_y", 2.0))
    position = layout.POSITION_NAMES.get(opts.get("position", "right"), "trailing")
    # Content kept clear: tight OCR boxes first, then AT-SPI text frames OCR did not cover.
    detected = [_xyxy(line["rect"]) for line in (ocr_lines or []) + (detected or [])]
    content = layout.text_content(detected, [_xyxy(r) for r in scan.get("texts", [])])
    icons = [_xyxy(r) for r in scan.get("icons", [])]
    displays = [_box(d) for d in req.get("displays") or []] or ([window] if window else [])
    groups = {}
    for t in found:
        cx, cy = t.x + t.w / 2, t.y + t.h / 2
        # The display holding the element's center lays it out; off-display centers go to the nearest.
        best = min(range(len(displays)), key=lambda i: (0 if _inside(displays[i], cx, cy) else 1, _distance(displays[i], cx, cy), i)) if displays else -1
        groups.setdefault(best, []).append(t)
    placements = {}
    for index, members in sorted(groups.items()):
        bounds = _xyxy(displays[index]) if index >= 0 else (-1e5, -1e5, 1e5, 1e5)
        items = [layout.Item(t.id, t.rect, (len(t.label) * char_w + 2 * pad_x, char_h + 2 * pad_y), titled=bool(t.name)) for t in members]
        inside = [c for c in content if layout.hits(c, bounds)]
        # Icons only matter where text is known too (as on macOS: no content means estimates rule).
        images = [c for c in icons if layout.hits(c, bounds)] if inside else []
        for p in layout.place(items, bounds, position, content=inside, icons=images):
            placements[p.id] = p
    palette = colors.scheme(opts.get("color_scheme"))
    groups_by_id = layout.color_groups(list(placements.values()), [colors.lab(h) for h in palette]) if opts.get("color_coding", True) else {}
    out = []
    for t in found:
        p = placements[t.id]
        f = p.frame
        color = groups_by_id.get(t.id)
        out.append({
            "id": t.id, "label": t.label, "kind": t.kind, "role": t.role, "name": t.name,
            "x": _r(t.x), "y": _r(t.y), "w": _r(t.w), "h": _r(t.h),
            "click": {"x": _r(t.x + t.w / 2), "y": _r(t.y + t.h / 2)},
            "badge": {"x": _r(f[0]), "y": _r(f[1]), "w": _r(f[2] - f[0]), "h": _r(f[3] - f[1])},
            "connector": {"x1": _r(p.start[0]), "y1": _r(p.start[1]), "x2": _r(p.anchor[0]), "y2": _r(p.anchor[1])} if p.displaced else None,
            "color": None if color is None else "#" + palette[color].lower(),
            "text_color": None if color is None else colors.text_color(palette[color]),
        })
    return _result(req, scan, out, timing, started)


def _result(req, scan, out, timing, started):
    timing = dict(timing or {})
    timing["layout"] = round((time.monotonic() - started) * 1000, 1)
    areas = [{"id": a["id"], "x": _r(a["rect"][0]), "y": _r(a["rect"][1]), "w": _r(a["rect"][2]), "h": _r(a["rect"][3]), "name": a["name"]}
             for a in scan.get("areas", [])]
    return {"generation": req.get("generation", 0), "status": scan.get("status", "ok"), "message": scan.get("message", ""),
            "targets": out, "areas": areas, "timing_ms": timing}


def _inside(r, x, y):
    return r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]


def _distance(r, x, y):
    return max(r[0] - x, 0, x - r[0] - r[2]) + max(r[1] - y, 0, y - r[1] - r[3])


def _r(v):
    return round(float(v), 1)
