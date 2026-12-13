"""Targets and collections: ports of Target / TargetCollection (Navigation.swift)."""
import bisect
import math
from dataclasses import dataclass


@dataclass
class Target:
    id: str
    x: float
    y: float
    w: float
    h: float
    kind: str = "element"  # "element" | "ocr"
    role: str = ""
    name: str = ""
    label: str = ""

    @property
    def rect(self):
        return (self.x, self.y, self.x + self.w, self.y + self.h)

    @property
    def area(self):
        return self.w * self.h


# Real controls (AT-SPI role names), which always keep their own label in a pruned web tree.
CONTROL_ROLES = {"button", "toggle button", "check box", "radio button", "combo box", "link", "entry", "password text",
                 "slider", "spin button", "menu item", "check menu item", "radio menu item", "menu", "page tab", "switch",
                 "push button menu"}
# Rows: a row that only wraps one titled control is that control (AXRow on macOS).
ROW_ROLES = {"table row", "list item", "tree item"}


def unique(targets):
    seen, out = set(), []
    for t in targets:
        if t.id not in seen and all(math.isfinite(v) for v in (t.x, t.y, t.w, t.h)):
            seen.add(t.id)
            out.append(t)
    return out


def _contains(outer, inner, slack):
    return outer[0] - slack <= inner[0] and outer[1] - slack <= inner[1] and inner[2] <= outer[2] + slack and inner[3] <= outer[3] + slack


def collapsed(targets):
    """Drops a target that is visually the same control as a smaller one inside it (a wrapper whose
    area is at most a quarter larger), keeping the innermost; and a row that only wraps one titled control."""
    by_size = sorted(unique(targets), key=lambda t: (t.area, t.id))
    kept, areas = [], []
    for t in by_size:
        r, a = t.rect, t.area
        # kept is sorted by area, so only its tail can be within a quarter of this area.
        if not any(_contains(r, k.rect, 2) for k in kept[bisect.bisect_left(areas, a / 1.25):]):
            kept.append(t)
            areas.append(a)
    # A row holding only an untitled helper, such as a disclosure triangle, keeps its own label.
    redundant = set()
    for row in (k for k in kept if k.role in ROW_ROLES):
        inside = [k for k in kept if k.id != row.id and _contains(row.rect, k.rect, 2)]
        if len(inside) == 1 and inside[0].name:
            redundant.add(row.id)
    ids = {k.id for k in kept} - redundant
    return [t for t in targets if t.id in ids]


def pruned(targets, window):
    """A full web tree marks many wrappers as pressable. Keep real controls, plus each generic pressable
    that is row-sized (at most 140 px tall and 15% of the window) and not inside another such one."""
    window_area = max(window[2] * window[3], 1)

    def row_sized(t):
        return t.h <= 140 and t.area <= window_area * 0.15
    rows = [t for t in targets if t.role not in CONTROL_ROLES and row_sized(t)]

    def inside(inner, outer):
        return inner.id != outer.id and _contains(outer.rect, inner.rect, 1) and outer.area > inner.area
    return [t for t in targets if t.role in CONTROL_ROLES or (row_sized(t) and not any(inside(t, r) for r in rows))]


def ordered(targets):
    """Reading order: top to bottom, left to right, ties by id."""
    return sorted(unique(targets), key=lambda t: (t.y, t.x, t.id))
