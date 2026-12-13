"""Label placement: a port of Sources/SprayCanCore/HintLayout.swift.

Rectangles are (x0, y0, x1, y1) tuples in global logical px, top-left origin. Labels touch their
element without covering its text or icon; a label that cannot touch is displaced and draws a
connector. The search picks the lexicographically best score exactly like the Swift version
(the early exit there is a lower bound, so evaluation order only affects speed). To keep hundreds of
labels fast in Python, candidate geometry is vectorized with numpy and every "nearby" filter goes
through a uniform grid instead of scanning all items.
"""
import functools
import math
from dataclasses import dataclass, field

import numpy as np

GAP = 2.0
REACH = 3.0
NEAREST = 40  # candidates scored per round before the exact lower-bound check may skip the rest
POSITIONS = ("leading", "trailing", "above", "below", "center")
# Contract names (DESIGN.md) → HintPosition.
POSITION_NAMES = {"left": "leading", "right": "trailing", "above": "above", "below": "below", "on": "center"}


# Rect helpers. Intersection tests are inclusive (touching counts), like CGRect.intersects.
def inset(r, dx, dy):
    x0, y0, x1, y1 = r[0] + dx, r[1] + dy, r[2] - dx, r[3] - dy
    return None if x1 < x0 or y1 < y0 else (x0, y0, x1, y1)


def hits(a, b):
    return a is not None and b is not None and a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    if w <= 0:
        return 0.0
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if h > 0 else 0.0


def overlap(a, b):
    # Labels keep a 2 px gap between them: compare both grown by 2.
    w = min(a[2], b[2]) - max(a[0], b[0]) + 4
    if w <= 0:
        return 0.0
    h = min(a[3], b[3]) - max(a[1], b[1]) + 4
    return w * h if h > 0 else 0.0


def contains(outer, inner):
    return outer is not None and outer[0] <= inner[0] and outer[1] <= inner[1] and inner[2] <= outer[2] and inner[3] <= outer[3]


def union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def gap_between(a, b):
    return math.hypot(max(0.0, a[0] - b[2], b[0] - a[2]), max(0.0, a[1] - b[3], b[1] - a[3]))


def xywh(r):
    return (r[0], r[1], r[2] - r[0], r[3] - r[1])


def rect(x, y, w, h):
    return (x, y, x + w, y + h)


class Grid:
    """Uniform bucket grid: `query` returns indices whose stored box may touch a rect, in index order.
    Boxes may be re-added after a move; callers re-check exact geometry, so stale entries are harmless."""

    def __init__(self, cell=96.0):
        self.cell, self.cells = cell, {}

    def add(self, i, r):
        c = self.cell
        for cx in range(math.floor(r[0] / c), math.floor(r[2] / c) + 1):
            for cy in range(math.floor(r[1] / c), math.floor(r[3] / c) + 1):
                self.cells.setdefault((cx, cy), []).append(i)

    def query(self, r):
        c, found = self.cell, set()
        for cx in range(math.floor(r[0] / c), math.floor(r[2] / c) + 1):
            for cy in range(math.floor(r[1] / c), math.floor(r[3] / c) + 1):
                found.update(self.cells.get((cx, cy), ()))
        return sorted(found)


@dataclass(frozen=True)
class Item:
    id: str
    target: tuple  # (x0, y0, x1, y1)
    size: tuple  # (w, h)
    fixed: bool = False
    # The element has a visible title (a button or sidebar item), so its frame is mostly icon and text.
    titled: bool = False

    @property
    def estimated_content(self):
        """Where an element's own text or icon probably is when nothing better is known:
        a left-aligned band for wide rows, menu items, and links, otherwise its middle."""
        x0, y0, x1, y1 = self.target
        w, h = x1 - x0, y1 - y0
        if w > h * 2.5:
            return rect(x0 + 6, y0 + h * 0.2, max(0.0, w * 0.6 - 6), h * 0.6)
        return inset(self.target, w * 0.25, h * 0.25)


def preferred_frame(position, target, size, y_up=False):
    """The preferred label frame before collision avoidance (HintPlacementStyle.frame)."""
    w, h = size
    x0, y0, x1, y1 = target
    x, y = (x0 + x1) / 2 - w / 2, (y0 + y1) / 2 - h / 2
    top = y1 + GAP if y_up else y0 - GAP - h
    bottom = y0 - GAP - h if y_up else y1 + GAP
    if position == "leading":
        x = x0 - GAP - w
    elif position == "trailing":
        x = x1 + GAP
    elif position == "above":
        y = top
    elif position == "below":
        y = bottom
    return (x, y, x + w, y + h)


@dataclass
class Placement:
    id: str
    frame: tuple
    anchor: tuple
    home: tuple
    target: tuple
    displaced: bool = field(init=False)
    start: tuple = field(init=False)  # connector start on the label's edge
    box: tuple = field(init=False, compare=False)

    def __post_init__(self):
        t = self.target
        if t[2] > t[0] or t[3] > t[1]:
            self.displaced = not hits(inset(self.frame, -GAP - 1, -GAP - 1), t)
        else:
            self.displaced = math.hypot((self.frame[0] + self.frame[2]) / 2 - self.home[0], (self.frame[1] + self.frame[3]) / 2 - self.home[1]) > 1
        f = self.frame
        cx, cy = (f[0] + f[2]) / 2, (f[1] + f[3]) / 2
        dx, dy = self.anchor[0] - cx, self.anchor[1] - cy
        s = min(math.inf if dx == 0 else (f[2] - f[0]) / 2 / abs(dx), math.inf if dy == 0 else (f[3] - f[1]) / 2 / abs(dy), 1.0)
        self.start = (cx + dx * s, cy + dy * s)
        self.box = union(self.frame, self.target)  # a connector never leaves this box

    def moved(self, frame):
        return Placement(self.id, frame, self.anchor, self.home, self.target)


def _crosses(a, b, c, d):
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def _segment_hits(a, b, r):
    if r is None or r[2] <= r[0] or r[3] <= r[1]:
        return False
    if r[0] <= a[0] < r[2] and r[1] <= a[1] < r[3] or r[0] <= b[0] < r[2] and r[1] <= b[1] < r[3]:
        return True
    # Cheap reject: the segment's bounding box misses the rectangle.
    if max(a[0], b[0]) < r[0] or min(a[0], b[0]) > r[2] or max(a[1], b[1]) < r[1] or min(a[1], b[1]) > r[3]:
        return False
    c = ((r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3]))
    return any(_crosses(a, b, c[k], c[(k + 1) % 4]) for k in range(4))


def conflicts(hint, others, skip=None):
    """Crossings between this label's connector and other connectors or labels, and other connectors through this label."""
    count = 0
    for index, other in enumerate(others):
        if index == skip or other.id == hint.id:
            continue
        if hint.displaced:
            if other.displaced and _crosses(hint.start, hint.anchor, other.start, other.anchor):
                count += 1
            if _segment_hits(hint.start, hint.anchor, inset(other.frame, 1, 1)):
                count += 1
        if other.displaced and _segment_hits(other.start, other.anchor, inset(hint.frame, 1, 1)):
            count += 1
    return count


_rings = {}


def _ring_offsets(w, h):
    """Rings around the preferred spot in half-label steps (the connector fallbacks)."""
    key = (w, h)
    if key not in _rings:
        out = []
        for step in (1, 2, 3, 4, 6):
            for x in range(-step, step + 1):
                for y in range(-step, step + 1):
                    if (abs(x) == step or abs(y) == step) and (step < 6 or (x % 2 == 0 and y % 2 == 0)):
                        out.append((x / 2 * (w + 4), y / 2 * (h + 4)))
        _rings[key] = np.array(out)
    return _rings[key]


def _pieces(t, rects, ids):
    """The element's text pieces (indices into rects), first (leftmost on its top line) first."""
    inside = inset(t, 1, 1)
    if inside is None:
        return []
    found = [rects[i] for i in ids if hits(inside, rects[i]) and area(inside, rects[i]) >= (rects[i][2] - rects[i][0]) * (rects[i][3] - rects[i][1]) / 2]

    def cmp(a, b):
        ma, mb = (a[1] + a[3]) / 2, (b[1] + b[3]) / 2
        if abs(ma - mb) > min(a[3] - a[1], b[3] - b[1]) / 2:
            return -1 if ma < mb else 1
        return -1 if a[0] < b[0] else (1 if b[0] < a[0] else 0)
    return sorted(found, key=functools.cmp_to_key(cmp))


def place(items, bounds, position="center", content=(), icons=(), y_up=False):
    """Places labels touching their elements without covering `content` (text and icons that must stay
    readable). With no content known, each element's estimated content is kept clear instead.
    `icons` are kept clear like text but never treated as an element's main text.
    Returns placements in id order."""
    ordered = sorted(items, key=lambda i: i.id)
    n = len(ordered)
    safe = inset(bounds, 4, 4) or bounds
    has_content = len(content) > 0

    def centered(item):
        return preferred_frame("center" if item.fixed else position, item.target, item.size, y_up)

    def constrain(f):
        w, h = f[2] - f[0], f[3] - f[1]
        x = min(max(f[0], safe[0]), max(safe[0], safe[2] - w))
        y = min(max(f[1], safe[1]), max(safe[1], safe[3] - h))
        return (x, y, x + w, y + h)

    # Element frames: covering another element's padding is only lightly discouraged.
    elements = [inset(it.target, 2, 2) if not it.fixed else None for it in ordered]
    # Text and icons labels must not cover. Detected boxes include padding; trimming them lets labels fit in tight rows.
    source = list(content) if has_content else [it.estimated_content for it in ordered if not it.fixed]
    text = [inset(r, 1, 2.5 if has_content else 1) for r in source if r is not None and r[2] - r[0] > 2 and r[3] - r[1] > 5]
    text = [r for r in text if r is not None]
    text_grid = Grid()
    for i, r in enumerate(text):
        text_grid.add(i, r)

    pieces_cache = {}

    def pieces(index):
        if index not in pieces_cache:
            t = ordered[index].target
            pieces_cache[index] = _pieces(t, text, text_grid.query(t))
        return pieces_cache[index]

    obstacles = text + [inset(r, 1, 1) for r in icons if r[2] - r[0] > 2 and r[3] - r[1] > 2]
    fallback = {}
    if has_content:
        for index, it in enumerate(ordered):
            if it.fixed:
                continue
            t = it.target
            mine = pieces(index)
            if not mine:
                # Compact titled controls (sidebar items, buttons) are mostly icon and text: keep all of it clear.
                tw, th = t[2] - t[0], t[3] - t[1]
                estimate = t if it.titled and th <= 32 and tw <= 400 else it.estimated_content
                if estimate is not None and estimate[2] - estimate[0] > 2 and estimate[3] - estimate[1] > 2:
                    fallback[it.id] = estimate
                    obstacles.append(inset(estimate, 1, 1))
                continue
            # Detected text misses icons; a control's leading space before its first text usually holds one.
            first = min(mine, key=lambda r: r[0])
            lead = first[0] - t[0]
            if lead < 12 or lead > max(48, (t[3] - t[1]) * 2):
                continue
            side = min(t[3] - t[1] - 2, max(first[3] - first[1], 16))
            my = (first[1] + first[3]) / 2
            ys = sorted((my - side / 2, my + side / 2))
            obstacles.append((t[0] + 1, ys[0], t[0] + 1 + lead - 3, ys[1]))
    reserved_frames = [constrain(centered(it)) for it in ordered]
    # Everything static in one table and one grid: element frames (kind 0), text and icons (kind 1),
    # and the spots later labels prefer (kind 2), with the index of the item each belongs to.
    rows = [(e, 0, i) for i, e in enumerate(elements) if e is not None] + [(r, 1, -1) for r in obstacles] + [(r, 2, i) for i, r in enumerate(reserved_frames)]
    S = np.array([r[0] for r in rows], dtype=float).reshape(-1, 4)
    S_kind = np.array([r[1] for r in rows], dtype=int)
    S_owner = np.array([r[2] for r in rows], dtype=int)
    S_grow = np.where(S_kind == 2, 4.0, 0.0)  # spots, like labels, keep a 2 px gap
    static_grid = Grid(96.0)
    for k, r in enumerate(rows):
        static_grid.add(k, r[0])

    result = []  # placements by ordered index
    box_grid = Grid()  # label-plus-element boxes of placed labels (re-added after moves)
    sx0, sy0, sx1, sy1 = safe

    # Candidate spots do not depend on other labels: generate them for every item, then score their
    # geometry in one numpy pass. A candidate's rank is its index in the Swift frame list (ties break by rank).
    PX, PY, params, rings, slots, homes = [], [], [], [], {}, {}
    for index, item in enumerate(ordered):
        if item.fixed:
            continue
        tx0, ty0, tx1, ty1 = item.target
        tmx, tmy = (tx0 + tx1) / 2, (ty0 + ty1) / 2
        w, h = item.size
        original = centered(item)
        homes[index] = ((original[0] + original[2]) / 2, (original[1] + original[3]) / 2)
        # The element's main text: its first piece of text (or its estimate), so its label can sit right next to it.
        mine = pieces(index)
        c = mine[0] if mine else fallback.get(item.id) or (item.estimated_content if not has_content else None)
        pts = [(original[0], original[1])]
        if position != "center":
            if c is not None:
                for y in ((c[1] + c[3]) / 2 - h / 2, tmy - h / 2):
                    pts += [(c[2] + GAP + 1, y), (c[0] - GAP - 1 - w, y)]
                for x in (c[0], c[2] - w):
                    pts += [(x, c[3] + GAP + 1), (x, c[1] - GAP - 1 - h)]
            xs = (tx0 + 1, tmx - w / 2, tx1 - w - 1)
            ys = (ty0 + 1, tmy - h / 2, ty1 - h - 1)
            # On the element's padding: inner corners and edge midpoints.
            if w + 2 <= tx1 - tx0 and h + 2 <= ty1 - ty0:
                pts += [(x, y) for x in xs for y in ys if not (x == xs[1] and y == ys[1])]
            # Straddling each edge and corner.
            sx = (tx0 - w / 2, tmx - w / 2, tx1 - w / 2)
            sy = (ty0 - h / 2, tmy - h / 2, ty1 - h / 2)
            pts += [(x, y) for x in sx for y in sy if not (x == sx[1] and y == sy[1])]
            # Flush outside each side, slid along it, and outside the corners.
            pts += [(x, y) for x in (tx0 - GAP - w, tx1 + GAP) for y in ys + (ty0 - h - GAP, ty1 + GAP)]
            pts += [(x, y) for y in (ty0 - GAP - h, ty1 + GAP) for x in xs]
        for x, y in pts:
            PX.append(x)
            PY.append(y)
        # Last resort: rings around the preferred spot (added below, after these); these get a connector.
        ring = _ring_offsets(w, h)
        rings.append(ring)
        slots[index] = len(params)
        cc = c if c is not None else (0.0, 0.0, 0.0, 0.0)
        params.append((w, h, tx0, ty0, tx1, ty1, cc[0], cc[1], cc[2], cc[3], c is not None, homes[index][0], homes[index][1], original[0], original[1], len(pts), len(ring)))
    if params:
        Q = np.array(params, dtype=float)
        m = len(params)
        fixed_n, ring_n = Q[:, 15].astype(int), Q[:, 16].astype(int)
        # Global layout: every item's own spots, then every item's ring spots.
        item_of = np.concatenate((np.repeat(np.arange(m), fixed_n), np.repeat(np.arange(m), ring_n)))
        R = np.concatenate(rings) + np.repeat(Q[:, 13:15], ring_n, axis=0)
        P0 = np.concatenate((np.array(PX, dtype=float), R[:, 0]))
        P1 = np.concatenate((np.array(PY, dtype=float), R[:, 1]))
        within = np.concatenate((np.arange(len(PX)) - np.repeat(np.cumsum(fixed_n) - fixed_n, fixed_n),
                                 np.arange(len(R)) - np.repeat(np.cumsum(ring_n) - ring_n, ring_n) + np.repeat(fixed_n, ring_n)))
        # Scatter into item-major order, so each item's candidates are one contiguous run in rank order.
        total = fixed_n + ring_n
        run_start = np.cumsum(total) - total
        position_of = run_start[item_of] + within
        P0c, P1c, item_c, RK = np.empty_like(P0), np.empty_like(P1), np.empty_like(item_of), np.empty(len(P0))
        P0c[position_of], P1c[position_of], item_c[position_of], RK[position_of] = P0, P1, item_of, within
        P0, P1, item_of = P0c, P1c, item_c
        W, H, TX0, TY0, TX1, TY1, CX0, CY0, CX1, CY1, HASC, HX, HY = Q[item_of, :13].T
        GX = np.minimum(np.maximum(P0, sx0), np.maximum(sx0, sx1 - W))
        GY = np.minimum(np.maximum(P1, sy0), np.maximum(sy0, sy1 - H))
        GX1, GY1 = GX + W, GY + H
        # Anything within the standard gap counts as touching.
        GD = np.maximum(0.0, np.hypot(np.maximum(0.0, np.maximum(GX - TX1, TX0 - GX1)), np.maximum(0.0, np.maximum(GY - TY1, TY0 - GY1))) - GAP - 1)
        # Beside the main text on the same line reads best; above or below it is a fallback. With the
        # element's text known, the preferred side only breaks ties.
        same_line = np.minimum(GY1, CY1) - np.maximum(GY, CY0) >= np.minimum(H, CY1 - CY0) / 2
        near = np.hypot(np.maximum(0.0, np.maximum(GX - CX1, CX0 - GX1)), np.maximum(0.0, np.maximum(GY - CY1, CY0 - GY1))) * 4 + np.where(same_line, 0.0, 40.0)
        GP = np.where(HASC > 0, near, 0.0) + np.hypot(GX + W / 2 - HX, GY + H / 2 - HY) * np.where(HASC > 0, 0.2, 1.0)
        # The part of each candidate's cost that does not depend on other labels: a lower bound on its cost.
        GL = GD + np.maximum(0.0, GD - REACH * (H + 4)) * 6 + GP * 0.01
        GG = np.stack((GX, GY, GX1, GY1, GL, RK), axis=1)

    def search(index, use_reserved):
        """The best spot for one label given the labels placed so far and spots reserved for later ones.
        Like the Swift early exit, the candidates with the lowest cost bound are tried first: if the best
        of them is clear and cheaper than the next one's bound, no other candidate can win."""
        slot = slots[index]
        a = int(run_start[slot])
        # Candidates with the lowest bound first; the stable sort keeps rank order among ties.
        ranked = a + np.argsort(GL[a:a + int(total[slot])], kind="stable")
        best, best_score, lo = None, None, 0
        while lo < len(ranked):
            hi = lo + NEAREST
            cand, score = evaluate(index, use_reserved, ranked[lo:hi])
            if best_score is None or score < best_score:
                best, best_score = cand, score
            if hi >= len(ranked) or (best_score[:3] == (0.0, 0.0, 0.0) and best_score[3] < float(GL[ranked[hi]])):
                break
            lo = hi
        return best, best_score

    def evaluate(index, use_reserved, ks):
        item = ordered[index]
        t = item.target
        w, h = item.size
        anchor, home = ((t[0] + t[2]) / 2, (t[1] + t[3]) / 2), homes[index]
        sub = GG[ks]
        X, Y, X1, Y1, bound, ranks = sub.T
        lo, hi = sub[:, :2].min(axis=0).tolist(), sub[:, 2:4].max(axis=0).tolist()
        region = (min(t[0], lo[0]) - 4, min(t[1], lo[1]) - 4, max(t[2], hi[0]) + 4, max(t[3], hi[1]) + 4)
        # Only labels whose label-plus-element box reaches this area can interact.
        placed = []
        for j in box_grid.query(region):
            p = result[j] if j < len(result) else None
            if p is not None and j != index and p.id != item.id and hits(p.box, region):
                placed.append(p)
        keys = np.array(static_grid.query(region), dtype=int)
        kind, owner = S_kind[keys], S_owner[keys]
        blocked = kind == 1
        if position == "center":
            # "On the element" keeps the label on its own element even over its text.
            own = t if item.fixed else inset(t, 1, 1)
            if own is not None:
                r = S[keys]
                blocked &= ~((own[0] <= r[:, 0]) & (own[1] <= r[:, 1]) & (r[:, 2] <= own[2]) & (r[:, 3] <= own[3]))
        # Lightly discouraged: other elements' padding, and spots later labels prefer.
        extra = ((kind == 0) & (owner != index)) * 0.05
        if use_reserved:
            extra = extra + ((kind == 2) & (owner > index)) * 0.02
        n = len(placed)
        weights = np.zeros((n + len(keys), 3))
        weights[:n, 0] = 1
        weights[n:, 1] = blocked
        weights[n:, 2] = extra
        R = np.concatenate((np.array([p.frame for p in placed], dtype=float).reshape(-1, 4), S[keys]))
        G = np.concatenate((np.full(n, 4.0), S_grow[keys]))
        # Score = (label collisions, covered text, connector conflicts, cost, rank), compared
        # lexicographically. Everything but conflicts is computed for all candidates at once.
        wid = np.minimum(X1[:, None], R[:, 2]) - np.maximum(X[:, None], R[:, 0]) + G
        hei = np.minimum(Y1[:, None], R[:, 3]) - np.maximum(Y[:, None], R[:, 1]) + G
        collisions, covered, penalty = ((np.maximum(wid, 0.0) * np.maximum(hei, 0.0)) @ weights).T
        cost = bound + penalty
        # Only candidates with the least (collisions, covered) can win; among those, the cheapest
        # without conflicts wins, so conflicts are counted in cost order until one is clear.
        least = collisions == collisions.min()
        pool = np.flatnonzero(least & (covered == covered[least].min()))
        if len(pool) > 1:
            pool = pool[np.lexsort((ranks[pool], cost[pool]))]
        placed_displaced = None
        best, best_score = None, None
        for i in pool.tolist():
            x, y = float(X[i]), float(Y[i])
            cand = Placement(item.id, (x, y, x + w, y + h), anchor, home, t)
            if not cand.displaced and placed_displaced is None:
                placed_displaced = [p for p in placed if p.displaced]
            crossings = float(conflicts(cand, placed if cand.displaced else placed_displaced))
            score = (float(collisions[i]), float(covered[i]), crossings, float(cost[i]), float(ranks[i]))
            if best_score is None or score < best_score:
                best, best_score = cand, score
            if crossings == 0:
                break
        return best, best_score

    for index, item in enumerate(ordered):
        if item.fixed:
            f = centered(item)
            t = item.target
            p = Placement(item.id, f, ((t[0] + t[2]) / 2, (t[1] + t[3]) / 2), ((f[0] + f[2]) / 2, (f[1] + f[3]) / 2), t)
        else:
            # Reserve uncrowded future centers so early labels do not push a collision down a row.
            p = search(index, True)[0]
        result.append(p)
        box_grid.add(index, p.box)
    # Without connectors nothing can cross.
    if not any(p.displaced for p in result):
        return result

    def near_indices(r, exclude=()):
        return [j for j in box_grid.query(r) if j not in exclude and hits(r, result[j].box)]

    _uncross(result, box_grid, near_indices)
    # Labels placed early could not see later connectors; re-place any that still conflict. Bounded:
    # on pathologically dense screens, where most labels conflict, it would not converge anyway.
    conflicting = sum(1 for i, p in enumerate(result) if conflicts(p, [result[j] for j in near_indices(p.box, (i,))]) > 0)
    for _ in range(2 if conflicting <= 150 else 0):
        changed = False
        for index, item in enumerate(ordered):
            if item.fixed:
                continue
            hint = result[index]
            fw = hint.frame[2] - hint.frame[0]
            near = inset(hint.box, -2 * fw, -2 * fw)
            placed = [result[j] for j in near_indices(near) if result[j].id != hint.id]
            crossings = conflicts(hint, placed)
            if crossings == 0:
                continue
            own = inset(item.target, 1, 1)
            covered = 0.0
            for key in static_grid.query(hint.frame):
                o = rows[key][0]
                if rows[key][1] == 1 and not (position == "center" and contains(own, o)):
                    covered += area(hint.frame, o)
            current = (sum(overlap(hint.frame, p.frame) for p in placed), covered, float(crossings))
            cand, score = search(index, False)
            if score[:3] < current:
                result[index] = cand
                box_grid.add(index, cand.box)
                changed = True
        if not changed:
            break
    return result


def _uncross(result, box_grid, near_indices):
    """Swaps same-sized displaced labels whose connectors cross or pass through another label, while that helps."""
    for _ in range(2):
        changed = False
        for i in range(len(result)):
            if not result[i].displaced:
                continue
            reach = 2 * (result[i].frame[2] - result[i].frame[0])
            nearby = near_indices(inset(result[i].box, -reach, -reach), (i,))
            if conflicts(result[i], [result[j] for j in nearby]) == 0:
                continue
            for j in nearby:
                a, b = result[i], result[j]
                if not b.displaced or (a.frame[2] - a.frame[0], a.frame[3] - a.frame[1]) != (b.frame[2] - b.frame[0], b.frame[3] - b.frame[1]):
                    continue
                context = [result[k] for k in near_indices(union(a.box, b.box), (i, j))]
                before = conflicts(a, context + [b]) + conflicts(b, context)
                if before == 0:
                    continue
                sa, sb = a.moved(b.frame), b.moved(a.frame)
                if conflicts(sa, context + [sb]) + conflicts(sb, context) < before:
                    result[i], result[j] = sa, sb
                    box_grid.add(i, sa.box)
                    box_grid.add(j, sb.box)
                    changed = True
        if not changed:
            break


def text_content(detected, exposed):
    """Text to keep clear: tight detected (OCR) boxes, plus accessibility text frames where detection
    found nothing. Accessibility frames are exact in extent but often padded to a column's width."""
    def claimed(frame):
        for box in detected:
            if hits(box, frame) and area(box, frame) >= (box[2] - box[0]) * (box[3] - box[1]) / 2:
                return True
        return False
    return list(detected) + [f for f in exposed if not claimed(f)]


def color_groups(placements, palette):
    """Gives each label a palette index that contrasts with its neighbors' colors, so each label and its
    element read as a pair. Neighbors are labels whose label-and-element areas lie within two label
    sizes; the nearer a neighbor, the more different its color must be. `palette` is CIELAB triples."""
    from .colors import distance
    if not palette:
        return {}
    hints = sorted(placements, key=lambda p: p.id)
    areas = [p.box for p in hints]
    reaches = [2 * max(p.frame[2] - p.frame[0], p.frame[3] - p.frame[1]) for p in hints]
    grid = Grid()
    for i, a in enumerate(areas):
        grid.add(i, a)
    gaps = []
    for i, a in enumerate(areas):
        r = reaches[i]
        found = {}
        for j in grid.query((a[0] - r, a[1] - r, a[2] + r, a[3] + r)):
            if j != i:
                g = gap_between(a, areas[j])
                if g <= r:
                    found[j] = g
        gaps.append(found)
    order = sorted(range(len(hints)), key=lambda i: (-len(gaps[i]), hints[i].id))
    dist = [[distance(a, b) for b in palette] for a in palette]
    assigned = {}
    for i in order:
        best, best_score = 0, -math.inf
        for color in range(len(palette)):
            # A color's score is its smallest difference from a neighbor's color, where farther
            # neighbors count as already partly different.
            values = [dist[color][assigned[j]] + g / reaches[i] * 20 for j, g in gaps[i].items() if j in assigned]
            value = min(values) if values else math.inf
            if value > best_score:
                best, best_score = color, value
        assigned[i] = best
    return {hints[i].id: c for i, c in assigned.items()}
