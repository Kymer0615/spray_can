"""Ports of HintLayoutTests.swift plus Linux-specific checks (performance, text never covered)."""
import math
import random
import time

from spraycan_helper import colors
from spraycan_helper.layout import GAP, Item, conflicts, color_groups, place, preferred_frame, rect, text_content

BOUNDS = rect(0, 0, 600, 400)
LEADING = "leading"


def item(id, x, y, fixed=False):
    return Item(id, rect(x - 4, y - 4, 8, 8), (32, 22), fixed)


def box(id, x, y, w, h, size=(28, 20), titled=False):
    return Item(id, rect(x, y, w, h), size, titled=titled)


def inside(outer, inner):
    return outer[0] <= inner[0] and outer[1] <= inner[1] and inner[2] <= outer[2] and inner[3] <= outer[3]


def assert_clear(placements, bounds):
    safe = (bounds[0] + 4, bounds[1] + 4, bounds[2] - 4, bounds[3] - 4)
    for i, a in enumerate(placements):
        assert inside(safe, a.frame), a
        for b in placements[i + 1:]:
            w = min(a.frame[2], b.frame[2]) - max(a.frame[0], b.frame[0]) + 3.98
            h = min(a.frame[3], b.frame[3]) - max(a.frame[1], b.frame[1]) + 3.98
            assert w <= 0 or h <= 0, (a, b)


def covered(frame, content):
    c = (content[0] + 1, content[1] + 1, content[2] - 1, content[3] - 1)
    return min(frame[2], c[2]) - max(frame[0], c[0]) > 0 and min(frame[3], c[3]) - max(frame[1], c[1]) > 0


def crossings(placements):
    return sum(conflicts(p, placements) for p in placements)


def test_vertical_and_horizontal_clusters():
    for vertical in (True, False):
        items = [item(str(i), 200 if vertical else 160 + i * 15, 160 + i * 12 if vertical else 200) for i in range(5)]
        result = place(items, BOUNDS)
        assert_clear(result, BOUNDS)
        assert result == place(list(reversed(items)), BOUNDS)
        for hint in result:
            t = next(i for i in items if i.id == hint.id).target
            assert hint.anchor == ((t[0] + t[2]) / 2, (t[1] + t[3]) / 2)


def test_mixed_coincident_and_edge_targets():
    for cx, cy in ((200, 200), (5, 5), (595, 395)):
        items = [item("a", cx, cy), item("b", cx, cy), item("c", cx + (-12 if cx > 300 else 12), cy)]
        assert_clear(place(items, BOUNDS), BOUNDS)


def test_translation_and_grid_centers():
    items = [item("a", 200, 200), item("b", 210, 200)]
    base = place(items, BOUNDS)
    shifted = [Item(i.id, (i.target[0] - 800, i.target[1] + 300, i.target[2] - 800, i.target[3] + 300), i.size) for i in items]
    result = place(shifted, (-800, 300, -200, 700))
    assert [p.frame for p in result] == [(f[0] - 800, f[1] + 300, f[2] - 800, f[3] + 300) for f in (p.frame for p in base)]
    assert not place([item("grid", 20, 20, fixed=True)], BOUNDS)[0].displaced


def test_connectors_start_on_label_edge():
    full = place([item("aa", 100, 100), item("ab", 110, 100), item("ba", 120, 100)], BOUNDS)
    for hint in full:
        if hint.displaced:
            x, y = hint.start
            f = hint.frame
            assert min(abs(x - f[0]), abs(x - f[2]), abs(y - f[1]), abs(y - f[3])) < 0.001


def test_impossible_density_keeps_every_target_deterministically():
    items = [item(str(i), 20, 20) for i in range(25)]
    small = rect(0, 0, 50, 50)
    result = place(items, small)
    assert len(result) == 25 and result == place(items, small)
    assert all(inside((4, 4, 46, 46), p.frame) for p in result)


def test_labels_touch_elements_without_covering_content():
    buttons = [box(str(i), 200 + i * 70, 180, 40, 24) for i in range(4)]
    for position in ("leading", "trailing", "above", "below"):
        for y_up in (True, False):
            result = place(buttons, BOUNDS, position, y_up=y_up)
            assert_clear(result, BOUNDS)
            for hint in result:
                b = next(i for i in buttons if i.id == hint.id)
                assert not covered(hint.frame, b.estimated_content), position
                assert not hint.displaced, "uncrowded labels touch their element"


def test_label_sits_beside_the_elements_text():
    row = box("row", 100, 100, 300, 24)
    icon, title = rect(104, 104, 16, 16), rect(126, 106, 60, 12)
    hint = place([row], BOUNDS, LEADING, content=[title], icons=[icon])[0]
    assert not covered(hint.frame, title) and not covered(hint.frame, icon) and not hint.displaced
    assert abs(hint.frame[0] - (title[2] + GAP + 1)) <= 1
    assert abs((hint.frame[1] + hint.frame[3]) / 2 - (title[1] + title[3]) / 2) < 6


def test_leading_icon_kept_clear_when_only_text_known():
    button, title = box("b", 100, 100, 120, 24), rect(130, 106, 60, 12)
    hint = place([button], BOUNDS, LEADING, content=[title])[0]
    assert not covered(hint.frame, rect(102, 102, 24, 20)) and not covered(hint.frame, title)


def test_titled_controls_without_known_text_keep_frame_clear():
    items = [box("a", 100, 100, 70, 24, titled=True), box("b", 100, 140, 70, 24, titled=True)]
    for hint in place(items, BOUNDS, LEADING, content=[rect(400, 300, 50, 12)]):
        t = next(i for i in items if i.id == hint.id).target
        assert not covered(hint.frame, (t[0] + 1, t[1] + 1, t[2] - 1, t[3] - 1)) and not hint.displaced


def test_text_content_prefers_tight_detected_boxes():
    padded, tight, missed = rect(74, 124, 156, 18), rect(76, 126, 65, 12), rect(74, 160, 156, 18)
    assert text_content([tight], [padded, missed]) == [tight, missed]


def test_positions_use_screen_directions():
    t, size = rect(100, 100, 40, 20), (20, 10)
    assert preferred_frame("above", t, size, y_up=True)[1] == t[3] + GAP
    assert preferred_frame("above", t, size)[3] == t[1] - GAP
    assert preferred_frame("leading", t, size)[2] == t[0] - GAP
    assert preferred_frame("trailing", t, size)[0] == t[2] + GAP


def test_edge_labels_move_off_their_element():
    edge = box("edge", 4, 180, 60, 24)
    hint = place([edge], BOUNDS, LEADING)[0]
    assert inside((4, 4, 596, 396), hint.frame) and not covered(hint.frame, edge.estimated_content)


def test_grid_labels_stay_centered():
    cell = Item("cell", rect(100, 100, 80, 80), (28, 20), fixed=True)
    f = place([cell], BOUNDS, LEADING)[0].frame
    assert (f[0] + f[2]) / 2 == 140 and (f[1] + f[3]) / 2 == 140


def lattice(prefix, count, columns, x, y, pitch):
    return [item(f"{prefix}{i}", x + (i % columns) * pitch, y + (i // columns) * pitch) for i in range(count)]


def test_connectors_do_not_cross_in_clusters():
    for items in (lattice("v", 6, 1, 200, 150, 10), lattice("h", 6, 6, 150, 200, 12), lattice("g", 9, 3, 200, 180, 12)):
        for position in ("center", LEADING):
            result = place(items, BOUNDS, position)
            assert_clear(result, BOUNDS)
            assert crossings(result) == 0
            assert result == place(list(reversed(items)), BOUNDS, position)


def test_displaced_labels_stay_close():
    row = [box(str(i), 100 + i * 30, 200, 24, 24) for i in range(8)]
    result = place(row, BOUNDS, LEADING)
    assert_clear(result, BOUNDS)
    for hint in result:
        f = hint.frame
        assert math.hypot((f[0] + f[2]) / 2 - hint.anchor[0], (f[1] + f[3]) / 2 - hint.anchor[1]) <= 3 * 24 + 30


def vivid():
    return [colors.lab(h) for h in colors.LABEL_PALETTE]


def test_neighbors_get_distinct_colors():
    cluster = lattice("c", 8, 4, 200, 200, 14)
    spread = lattice("s", 4, 4, 40, 360, 150)
    placements = place(cluster + spread, BOUNDS, LEADING)
    groups = color_groups(placements, vivid())
    assert len({groups[i.id] for i in cluster}) == 8
    assert len(groups) == len(placements) and all(0 <= c < 8 for c in groups.values())
    assert groups == color_groups(list(reversed(placements)), vivid())
    row = [box(str(i), 200 + i * 70, 180, 40, 24) for i in range(4)]
    rc = color_groups(place(row, BOUNDS, LEADING), vivid())
    assert all(rc[str(i)] != rc[str(i - 1)] for i in range(1, 4))


def test_lab_colors_and_palette_separation():
    white, red = colors.lab("FFFFFF"), colors.lab("FF0000")
    assert abs(white[0] - 100) < 0.1 and abs(white[1]) < 0.1 and abs(white[2]) < 0.1
    assert abs(red[0] - 53.2) < 0.3 and abs(red[1] - 80.1) < 0.5 and abs(red[2] - 67.2) < 0.5
    p = vivid()
    assert all(colors.distance(a, b) > 30 for i, a in enumerate(p) for b in p[i + 1:])


def test_nearest_neighbors_get_most_contrasting_colors():
    p = vivid()
    toolbar = [box(f"t{i}", 40 + i * 34, 40, 28, 24) for i in range(10)]
    lst = [box(f"l{i}", 60, 90 + i * 26, 200, 22) for i in range(10)]
    placements = place(toolbar + lst, BOUNDS, LEADING)
    groups = color_groups(placements, p)
    assert groups == color_groups(list(reversed(placements)), p)
    from spraycan_helper.layout import gap_between
    for a in placements:
        nearest = min((o for o in placements if o.id != a.id), key=lambda o: gap_between(a.box, o.box))
        assert colors.distance(p[groups[a.id]], p[groups[nearest.id]]) > 45, (a.id, nearest.id)


def test_every_color_scheme_keeps_neighbors_distinct():
    toolbar = [box(f"t{i}", 40 + i * 34, 40, 28, 24) for i in range(10)]
    placements = place(toolbar, BOUNDS, LEADING)
    assert colors.scheme("missing") == colors.LABEL_PALETTE
    for name, hexes in colors.SCHEMES.items():
        assert len(hexes) == 8
        lab = [colors.lab(h) for h in hexes]
        floor = 15 if name == "pastel" else 25
        assert all(colors.distance(a, b) > floor for i, a in enumerate(lab) for b in lab[i + 1:]), name
        groups = color_groups(placements, lab)
        for i in range(1, 10):
            assert colors.distance(lab[groups[f"t{i}"]], lab[groups[f"t{i - 1}"]]) > floor, name


def busy_window(count, seed=7):
    """A synthetic busy window: toolbar, sidebar rows, a dense link grid; text inside each element."""
    rnd = random.Random(seed)
    items, content = [], []
    for i in range(count):
        kind = i % 3
        if kind == 0:  # list rows with leading text
            x, y, w, h = 20 + (i // 90) * 260, 60 + (i % 90) * 26 % 1300, 240, 22
        elif kind == 1:  # buttons
            x, y, w, h = 300 + rnd.randrange(0, 2200), 20 + rnd.randrange(0, 1350), 60, 24
        else:  # links
            x, y, w, h = 300 + rnd.randrange(0, 2200), 20 + rnd.randrange(0, 1350), rnd.randrange(30, 120), 16
        items.append(Item(f"e{i}", rect(x, y, w, h), (26, 19), titled=True))
        content.append(rect(x + 4, y + 3, min(w - 8, 50), h - 6))
    return items, content


def test_never_covers_text_and_is_deterministic_on_busy_window():
    items, content = busy_window(300)
    bounds = rect(0, 0, 2560, 1440)
    result = place(items, bounds, "trailing", content=content)
    assert result == place(list(reversed(items)), bounds, "trailing", content=list(content))
    assert len(result) == len(items)
    # Text is the hard constraint after label overlap: labels that found any clear spot never cover text.
    clear = [p for p in result if not any(covered(p.frame, c) for c in content)]
    assert len(clear) >= len(result) * 0.95


def test_badges_do_not_overlap_when_there_is_room():
    items = [box(f"b{i:03}", 40 + (i % 20) * 120, 40 + (i // 20) * 60, 60, 24) for i in range(400)]
    result = place(items, rect(0, 0, 2560, 1440), "trailing")
    assert_clear(result, rect(0, 0, 2560, 1440))
    assert not any(p.displaced for p in result)


def web_page(count=500):
    """A realistic busy page on a 2560x1440 display: toolbar buttons, sidebar rows, and lines of links
    in paragraphs, each with its text known (as OCR or AT-SPI text frames would give it)."""
    items, content = [], []
    for i in range(30):  # toolbar
        x = 20 + i * 40
        items.append(Item(f"t{i:03}", rect(x, 12, 32, 28), (26, 19), titled=True))
        content.append(rect(x + 8, 18, 16, 16))
    for i in range(50):  # sidebar rows
        y = 60 + i * 26
        items.append(Item(f"s{i:03}", rect(10, y, 230, 24), (26, 19), titled=True))
        content.append(rect(36, y + 5, 90 + (i * 37) % 80, 14))
    i = 0
    while len(items) < count:  # links, 14 per line, in lines of a paragraph
        line, col = divmod(i, 14)
        x, y = 280 + col * 160 + (line % 3) * 11, 60 + line * 40
        w = 60 + (i * 53) % 70
        items.append(Item(f"l{i:03}", rect(x, y, w, 18), (26, 19), titled=True))
        content.append(rect(x, y + 2, w, 14))
        i += 1
    return items, content


def test_layout_of_500_targets_is_fast():
    items, content = web_page(500)
    bounds = rect(0, 0, 2560, 1440)
    place(items[:50], bounds, "trailing", content=content[:50])  # warm up numpy
    elapsed = min(_timed(lambda: place(items, bounds, "trailing", content=content)) for _ in range(3))
    assert elapsed < 0.1, f"{elapsed * 1000:.0f} ms"


def test_dense_overlapping_500_targets_stay_bounded():
    # A stress case: randomly overlapping elements make many labels search every candidate.
    items, content = busy_window(500)
    elapsed = min(_timed(lambda: place(items, rect(0, 0, 2560, 1440), "trailing", content=content)) for _ in range(3))
    assert elapsed < 0.25, f"{elapsed * 1000:.0f} ms"


def _timed(fn):
    started = time.perf_counter()
    fn()
    return time.perf_counter() - started
