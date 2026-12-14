"""Labels, merging, collapsing, calibration, OCR coordinates, and the assembled result
(ports of NavigationTests / AppProfileTests where they apply)."""
import json

from spraycan_helper import labels, pipeline
from spraycan_helper.atspi_scan import _areas, calibrate
from spraycan_helper.merge import merge, merge_text
from spraycan_helper.ocr import resolve, to_logical
from spraycan_helper.targets import Target, collapsed, ordered, pruned


def test_labels_are_unique_prefix_free_fixed_length_and_deterministic():
    for count in (0, 1, 24, 25, 26, 27, 200, 676, 677, 1400, 3000):
        out = labels.generate(count)
        assert len(set(out)) == count
        assert len({len(l) for l in out}) <= 1
        assert not any(a != b and b.startswith(a) for a in out[:60] for b in out[:60])
        assert out == labels.generate(count)
    assert labels.generate(3) == ["a", "s", "d"]
    assert labels.generate(27)[:2] == ["aa", "as"]


def test_custom_alphabet_is_cleaned_and_respected():
    assert labels.alphabet("AAbB;c") == "abc"
    assert labels.alphabet("x") == labels.DEFAULT_ALPHABET
    assert all(set(l) <= set("hjkl") for l in labels.generate(40, "hjkl"))


def test_assign_follows_reading_order_ties_by_id():
    ts = [Target("b", 10, 10, 5, 5), Target("a", 10, 10, 5, 5), Target("c", 0, 0, 5, 5)]
    out = labels.assign(ordered(ts))
    assert [(t.id, t.label) for t in out] == [("c", "a"), ("a", "s"), ("b", "d")]


def test_ocr_merge_preserves_elements_and_adds_uncovered_text():
    accessible = Target("button", 10, 10, 100, 40)
    duplicate = Target("text", 30, 20, 40, 10, kind="ocr")
    missing = Target("missing", 300, 20, 40, 10, kind="ocr")
    assert [t.id for t in merge([accessible], [duplicate, missing])] == ["button", "missing"]


def test_ocr_text_on_known_elements_is_dropped():
    button = Target("button", 100, 100, 60, 24, name="Save")
    icon = Target("icon", 200, 100, 20, 20, name="Share")
    toolbar = Target("toolbar", 0, 0, 800, 40, name="Toolbar")

    def text(id, x, y, w, h, name):
        return Target(id, x, y, w, h, kind="ocr", name=name)
    inside = text("inside", 104, 98, 70, 28, "Save")
    beside = text("beside", 224, 102, 40, 16, "share")
    body = text("body", 300, 300, 120, 16, "Paragraph")
    edge = text("edge", 400, 30, 60, 40, "Tools")  # centered in a large element but mostly outside it
    far = text("far", 600, 500, 40, 16, "Save")
    out = merge_text([button, icon, toolbar], [inside, beside, body, far, edge])
    assert [t.id for t in out] == ["button", "icon", "toolbar", "body", "far", "edge"]
    assert any(t.id == "beside" for t in merge([button, icon], [beside]))


def test_rows_wrapping_one_control_and_near_duplicate_wrappers_collapse():
    def t(id, role, x, y, w, h, name=""):
        return Target(id, x, y, w, h, role=role, name=name)
    row = t("row", "table row", 0, 0, 215, 32)
    button = t("button", "button", 17, 4, 88, 24, "Bluetooth")
    folder = t("folder", "table row", 0, 70, 400, 20)
    opener = t("opener", "toggle button", 2, 72, 12, 16)
    list_row = t("list", "table row", 0, 40, 400, 20)
    triangle = t("tri", "toggle button", 2, 42, 12, 16)
    toggle = t("toggle", "check box", 360, 42, 30, 16)
    wrapper = t("wrap", "panel", 500, 0, 42, 26)
    inner = t("inner", "button", 501, 1, 40, 24)
    kept = [x.id for x in collapsed([row, button, list_row, triangle, toggle, wrapper, inner, folder, opener])]
    assert kept == ["button", "list", "tri", "toggle", "inner", "folder", "opener"]


def test_pruning_keeps_controls_and_one_label_per_row():
    window = (0, 0, 1500, 1000)

    def t(id, role, x, y, w, h):
        return Target(id, x, y, w, h, role=role)
    ts = [t("pane", "panel", 0, 0, 400, 1000), t("row", "panel", 10, 100, 380, 60), t("rowText", "static", 60, 110, 200, 20),
          t("rowInner", "panel", 50, 105, 300, 50), t("more", "button", 350, 110, 24, 24), t("other", "panel", 10, 170, 380, 60)]
    assert sorted(x.id for x in pruned(ts, window)) == ["more", "other", "row"]
    assert sorted(x.id for x in pruned(list(reversed(ts)), window)) == ["more", "other", "row"]


def test_calibration_matches_frame_or_buffer():
    frame, buffer = (780, 248, 360, 616), (755, 223, 410, 666)
    # GTK 4 reports the frame at its own origin.
    assert calibrate((0, 0, 360, 616), frame, buffer) == (780, 248, 1.0, "frame")
    # GTK 3 and Chromium report the whole surface, client-side shadows included.
    assert calibrate((0, 0, 410, 666), frame, buffer) == (755, 223, 1.0, "buffer")
    # XWayland-style real screen coordinates need (almost) no offset.
    dx, dy, k, basis = calibrate((780, 248, 360, 616), frame, buffer)
    assert (dx, dy, k) == (0, 0, 1.0)
    # Physical pixels at scale 2 are halved.
    assert calibrate((0, 0, 720, 1232), frame, buffer, scales=[2.0]) == (780, 248, 0.5, "frame")
    # Unknown sizes: align origins with the frame.
    assert calibrate((5, 5, 100, 100), frame, buffer)[3] == "frame-origin"


def test_ocr_boxes_map_to_logical_px():
    box = [[200, 100], [400, 100], [400, 140], [200, 140]]
    assert to_logical(box, (1000, 50, 0, 0), 2.0) == (1100, 100, 100, 20)
    assert to_logical(box, (0, 0, 0, 0), 1.0) == (200, 100, 200, 40)


def test_ocr_device_and_model_resolution():
    device, model = resolve("cpu", "auto")
    assert (device, model) == ("cpu", "mobile")
    assert resolve("cpu", "server") == ("cpu", "server")
    assert resolve("bogus", "bogus")[1] in ("mobile", "server")


def test_scroll_areas_rank_largest_first_and_drop_nested_duplicates():
    window = (0, 0, 1000, 800)
    areas = [dict(rect=(0, 0, 200, 800), name="side", order=0), dict(rect=(200, 0, 800, 800), name="main", order=1),
             dict(rect=(202, 2, 796, 796), name="viewport", order=2)]
    out = _areas(areas, window)
    assert [a["name"] for a in out] == ["main", "side"] and [a["id"] for a in out] == ["a0", "a1"]


def request(**extra):
    req = {"generation": 7, "mode": "elements", "pid": 1, "frame_rect": {"x": 0, "y": 0, "w": 1200, "h": 800},
           "displays": [{"x": 0, "y": 0, "w": 1920, "h": 1080, "scale": 1.0}],
           "labels": {"alphabet": "asdfghjklqwertyuiopzxcvbnm", "char_w": 9.0, "char_h": 15.0, "pad_x": 4.0, "pad_y": 2.0,
                      "position": "right", "color_coding": True, "color_scheme": "vivid"}}
    req.update(extra)
    return req


def fake_scan(n=40):
    elements = [dict(id=f"e{i}", rect=(20 + (i % 8) * 120, 20 + (i // 8) * 40, 80, 24), role="button", name=f"B{i}") for i in range(n)]
    texts = [(e["rect"][0] + 8, e["rect"][1] + 5, 30, 14) for e in elements]
    return {"status": "ok", "message": "", "elements": elements, "texts": texts, "icons": [], "areas": [{"id": "a0", "rect": (0, 0, 1200, 800), "name": ""}]}


def test_result_matches_the_contract():
    lines = [{"rect": (600, 600, 120, 16), "text": "Paragraph", "score": 0.9}, {"rect": (28, 25, 30, 14), "text": "B0", "score": 0.9}]
    result = pipeline.build(request(ocr={"enabled": True, "merge_text": True}), fake_scan(), lines, {"scan": 1, "ocr": 2})
    json.dumps(result)
    assert result["generation"] == 7 and result["status"] == "ok"
    assert set(result["timing_ms"]) == {"scan", "ocr", "layout"}
    ts = result["targets"]
    assert len(ts) == 41 and sum(t["kind"] == "ocr" for t in ts) == 1  # the text on button B0 merged away
    assert len({t["label"] for t in ts}) == 41 and len({len(t["label"]) for t in ts}) == 1
    for t in ts:
        assert set(t) == {"id", "label", "kind", "role", "name", "x", "y", "w", "h", "click", "badge", "connector", "color", "text_color"}
        assert t["color"].startswith("#") and len(t["color"]) == 7
        assert t["badge"]["w"] == len(t["label"]) * 9 + 8 and t["badge"]["h"] == 19
    assert result["areas"][0]["id"] == "a0"


def test_result_is_deterministic_under_reversed_input():
    scan = fake_scan(120)
    a = pipeline.build(request(), scan)
    b = pipeline.build(request(), dict(scan, elements=list(reversed(scan["elements"])), texts=list(reversed(scan["texts"]))))
    strip = lambda r: [{k: v for k, v in t.items()} for t in r["targets"]]  # noqa: E731
    assert strip(a) == strip(b)


def test_scroll_mode_returns_areas_only_and_colors_can_be_off():
    assert pipeline.build(request(mode="scroll"), fake_scan())["targets"] == []
    req = request()
    req["labels"]["color_coding"] = False
    assert all(t["color"] is None and t["text_color"] is None for t in pipeline.build(req, fake_scan())["targets"])


def test_dictation_reads_pcm_with_or_without_header(tmp_path):
    import struct
    import wave

    from spraycan_helper import dictation

    samples = [0, 16384, -16384, 32767]
    path = tmp_path / "clip.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(struct.pack("<4h", *samples))
    audio = dictation._read_pcm(str(path))
    assert list(audio) == [s / 32768.0 for s in samples]
    # A recorder killed before finishing the header: the data chunk is still found.
    raw = path.read_bytes()
    broken = tmp_path / "broken.wav"
    broken.write_bytes(raw[:4] + b"\0\0\0\0" + raw[8:])
    assert len(dictation._read_pcm(str(broken))) == 4
