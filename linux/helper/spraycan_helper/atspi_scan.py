"""AT-SPI scan of one window, over raw D-Bus with pipelined calls.

libatspi makes one blocking round trip per property (about 0.2 ms each against GTK 4), which is far
too slow for windows with hundreds of nodes. Instead this talks to the accessibility bus with Gio:
one `org.a11y.atspi.Cache.GetItems` call returns role, states, name, interfaces, and parent for every
object an app has cached; gaps (lazy caches, `MANAGES_DESCENDANTS` containers, apps without a cache)
are filled with pipelined calls, and extents are fetched in one pipelined batch for only the nodes
that matter. Nothing here touches libatspi's own connection, so it is safe on a worker thread.

Coordinates: on Wayland, toolkits report extents relative to their window (GTK 4: the frame; GTK 3:
the whole surface including client-side shadows). `calibrate` maps them to global logical px by
matching the top-level's extents against Mutter's frame or buffer rect.
"""
import logging
import math
import time

from gi.repository import Gio, GLib

log = logging.getLogger("spraycan.atspi")

# AT-SPI state bits and role numbers (stable values from the AT-SPI spec, atspi-constants.h).
ACTIVE, EDITABLE, ENABLED, FOCUSABLE, SENSITIVE, SHOWING, VISIBLE = 1, 7, 8, 11, 24, 25, 30
ROLE_NAMES = {}
try:
    import gi
    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi
    for _k in dir(Atspi.Role):
        _v = getattr(Atspi.Role, _k)
        if isinstance(_v, Atspi.Role):
            ROLE_NAMES[int(_v)] = Atspi.role_get_name(_v)
except (ImportError, ValueError):
    pass


def role_name(role):
    return ROLE_NAMES.get(role, str(role))


R = dict(alert=2, check_box=7, check_menu_item=8, column_header=10, combo_box=11, desktop_icon=13, dialog=16, file_chooser=19,
         filler=20, frame=23, icon=26, image=27, label=29, list=31, list_item=32, menu=33, menu_item=35, page_tab=37, panel=39,
         password_text=40, button=43, radio_button=44, radio_menu_item=45, scroll_pane=49, slider=51, spin_button=52, table_cell=56,
         table_column_header=57, text=61, toggle_button=62, unknown=67, viewport=68, window=69, paragraph=73, autocomplete=76,
         embedded=78, entry=79, caption=81, document_frame=82, heading=83, section=85, link=88, table_row=90, tree_item=91,
         document_text=94, document_web=95, grouping=99, static=116, push_button_menu=129, switch=130)
WINDOW_ROLES = {R[k] for k in ("frame", "window", "dialog", "alert", "file_chooser")}
ACTIONABLE = {R[k] for k in ("button", "toggle_button", "check_box", "radio_button", "link", "menu_item", "check_menu_item",
                             "radio_menu_item", "menu", "page_tab", "list_item", "table_cell", "tree_item", "table_row", "entry",
                             "password_text", "combo_box", "spin_button", "slider", "icon", "switch", "push_button_menu",
                             "desktop_icon", "column_header", "table_column_header", "autocomplete")}
ROWS = {R["table_row"], R["list_item"], R["tree_item"]}
# Inside a labelled row, only real controls get their own label; the row covers its cells and text.
ROW_CONTROLS = {R[k] for k in ("button", "toggle_button", "check_box", "radio_button", "combo_box", "link", "slider",
                               "spin_button", "switch", "push_button_menu")}
TEXT_ROLES = {R[k] for k in ("label", "static", "caption", "text", "paragraph", "heading")}
IMAGE_ROLES = {R["image"], R["icon"]}
# Containers that clip their children (scrolling viewports and web documents).
CLIP_ROLES = {R[k] for k in ("scroll_pane", "viewport", "document_web", "document_frame", "document_text", "embedded")}
SCROLL_ROLES = {R[k] for k in ("scroll_pane", "document_web", "document_frame", "document_text")}
# Generic roles that count as targets only when they expose a click-like action (web "div onclick").
GENERIC = {R[k] for k in ("panel", "section", "filler", "grouping", "image", "static", "paragraph", "heading", "unknown", "list")}
CLICK_ACTIONS = {"click", "press", "activate", "jump", "open", "toggle", "select", "expand or contract", "expand", "collapse"}

MAX_DEPTH, MAX_NODES, BIG_LIST = 40, 5000, 300
# Window-relative extents: GTK 4 answers screen coordinates with 0,0 origins on Wayland, and every
# toolkit reports the top-level itself at its own origin, so calibration covers both cases.
WINDOW_COORDS = 1
NO_START = Gio.DBusCallFlags.NO_AUTO_START
ACC, COMP, ACTION, TEXT = "org.a11y.atspi.Accessible", "org.a11y.atspi.Component", "org.a11y.atspi.Action", "org.a11y.atspi.Text"
PROPS = "org.freedesktop.DBus.Properties"


def calibrate(ext, frame, buffer, scales=(), tol=3.0):
    """Maps toolkit extents to global logical px. `ext` is the top-level's (x, y, w, h) as the toolkit
    reports it; `frame`/`buffer` are Mutter's rects. Returns (dx, dy, k, basis): global = app * k + d.
    The top-level's size says which rect it describes (GTK 4 reports the frame, GTK 3 the buffer with
    its shadows); toolkits that report real screen coordinates (XWayland) give an offset near zero."""
    ex, ey, ew, eh = ext
    for k in [1.0] + [1.0 / s for s in scales if s and abs(s - 1.0) > 0.01] + [s for s in scales if s and abs(s - 1.0) > 0.01]:
        for basis, rect in (("frame", frame), ("buffer", buffer)):
            if rect and rect[2] > 0 and abs(ew * k - rect[2]) <= tol and abs(eh * k - rect[3]) <= tol:
                return (rect[0] - ex * k, rect[1] - ey * k, k, basis)
    if not frame:
        return (0.0, 0.0, 1.0, "none")
    # Unknown size (a partial or odd top-level): assume its origin is the frame's.
    return (frame[0] - ex, frame[1] - ey, 1.0, "frame-origin")


def _rect(d):
    return (float(d["x"]), float(d["y"]), float(d["w"]), float(d["h"])) if d else None


def _intersect(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    return (x0, y0, x1 - x0, y1 - y0) if x1 > x0 and y1 > y0 else None


def _valid(e):
    # GTK reports unrealized widgets at INT_MIN and some wrappers with garbage sizes.
    return e is not None and e[2] > 0 and e[3] > 0 and e[2] < 100000 and e[3] < 100000 and abs(e[0]) < 1e6 and abs(e[1]) < 1e6


class Node:
    __slots__ = ("ref", "role", "states", "name", "ifaces", "parent", "index", "cc", "kids", "fetched")

    def __init__(self, ref, role=0, states=0, name="", ifaces=(), parent=None, index=-1, cc=0):
        self.ref, self.role, self.states, self.name, self.ifaces = ref, role, states, name, set(ifaces)
        self.parent, self.index, self.cc, self.kids, self.fetched = parent, index, cc, [], False

    def has(self, bit):
        return self.states >> bit & 1


def _states(au):
    return (au[0] if len(au) > 0 else 0) | ((au[1] if len(au) > 1 else 0) << 32)


class Scanner:
    def __init__(self):
        self.ctx = GLib.MainContext.new()
        self.conn = None
        self.pids, self.toolkits = {}, {}

    # --- D-Bus plumbing -------------------------------------------------------------------------
    def _connect(self):
        if self.conn is not None and not self.conn.is_closed():
            return self.conn
        session = Gio.bus_get_sync(Gio.BusType.SESSION)
        addr = session.call_sync("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus", "GetAddress", None,
                                 GLib.VariantType("(s)"), Gio.DBusCallFlags.NONE, 2000, None).unpack()[0]
        flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        self.conn = Gio.DBusConnection.new_for_address_sync(addr, flags, None, None)
        self.pids, self.toolkits = {}, {}
        return self.conn

    def _sync(self, bus, path, iface, method, args=None, timeout=1000):
        return self.conn.call_sync(bus, path, iface, method, args, None, NO_START, timeout, None).unpack()

    def _many(self, calls, deadline, stop=lambda: False, timeout=1500):
        """Runs (bus, path, iface, method, args) calls concurrently; unanswered or failed calls give None."""
        results = [None] * len(calls)
        if not calls:
            return results
        pending = [len(calls)]
        conn = self.conn

        def done(c, res, i):
            try:
                results[i] = c.call_finish(res).unpack()
            except GLib.Error:
                pass
            pending[0] -= 1

        def send():
            # Keep a bounded number in flight so a slow app is not flooded.
            while state[0] < len(calls) and state[0] - (len(calls) - pending[0]) < 256:
                bus, path, iface, method, args = calls[state[0]]
                conn.call(bus, path, iface, method, args, None, NO_START, timeout, None, done, state[0])
                state[0] += 1

        state = [0]
        self.ctx.push_thread_default()
        # A periodic tick bounds each blocking iteration, so the deadline and stop() are honored.
        tick = GLib.timeout_source_new(20)
        tick.set_callback(lambda *a: True)
        tick.attach(self.ctx)
        try:
            send()
            while pending[0] > 0 and time.monotonic() < deadline and not stop():
                self.ctx.iteration(True)
                send()
        finally:
            tick.destroy()
            self.ctx.pop_thread_default()
        return results

    # --- tree ---------------------------------------------------------------------------------
    def _info(self, refs, nodes, deadline, stop):
        """Fetches role, states, interfaces, name, and child count for refs missing from the cache."""
        calls = []
        for bus, path in refs:
            calls += [(bus, path, ACC, "GetRole", None), (bus, path, ACC, "GetState", None), (bus, path, ACC, "GetInterfaces", None),
                      (bus, path, PROPS, "Get", GLib.Variant("(ss)", (ACC, "Name"))),
                      (bus, path, PROPS, "Get", GLib.Variant("(ss)", (ACC, "ChildCount")))]
        out = self._many(calls, deadline, stop)
        for i, ref in enumerate(refs):
            role, states, ifaces, name, cc = out[5 * i:5 * i + 5]
            if role is None:
                continue
            node = nodes.get(ref) or Node(ref)
            node.role, node.states = role[0], _states(states[0]) if states else 0
            node.ifaces = set(ifaces[0]) if ifaces else set()
            node.name = name[0] if name else ""
            node.cc = cc[0] if cc else 0
            nodes[ref] = node

    def _children(self, parents, nodes, deadline, stop):
        """Lists children of nodes whose cached children are incomplete, then fetches their info."""
        out = self._many([(p.ref[0], p.ref[1], ACC, "GetChildren", None) for p in parents], deadline, stop)
        unknown = []
        for parent, res in zip(parents, out):
            parent.fetched = True
            if res is None:
                continue
            refs = [tuple(r) for r in res[0]]
            if len(refs) > BIG_LIST:
                refs = self._visible_slice(parent, refs)
            parent.kids = refs
            for i, ref in enumerate(refs):
                if ref not in nodes:
                    unknown.append(ref)
                    nodes[ref] = Node(ref, parent=parent.ref, index=i)
                else:
                    nodes[ref].parent, nodes[ref].index = parent.ref, i
        if unknown:
            self._info(unknown, nodes, deadline, stop)

    def _visible_slice(self, parent, refs):
        """Long child lists (tree views, big tables) are ordered top to bottom: binary search the rows
        that intersect the parent's visible extent instead of reading thousands of them."""
        try:
            px, py, pw, ph = self._sync(parent.ref[0], parent.ref[1], COMP, "GetExtents", GLib.Variant("(u)", (WINDOW_COORDS,)))[0]

            def top(i):
                x, y, w, h = self._sync(refs[i][0], refs[i][1], COMP, "GetExtents", GLib.Variant("(u)", (WINDOW_COORDS,)))[0]
                return y, h
            lo, hi = 0, len(refs)
            while lo < hi:  # first row whose bottom reaches the visible top
                mid = (lo + hi) // 2
                y, h = top(mid)
                if h > 0 and y + h <= py:
                    lo = mid + 1
                else:
                    hi = mid
            first, hi = lo, len(refs)
            while lo < hi:  # first row starting below the visible bottom
                mid = (lo + hi) // 2
                y, h = top(mid)
                if y < py + ph or h <= 0:
                    lo = mid + 1
                else:
                    hi = mid
            return refs[max(0, first - 8):min(len(refs), lo + 8)][:BIG_LIST]
        except GLib.Error:
            return refs[:BIG_LIST]

    # --- app and window ---------------------------------------------------------------------------
    def _apps(self, deadline):
        apps = [tuple(a) for a in self._sync("org.a11y.atspi.Registry", "/org/a11y/atspi/accessible/root", ACC, "GetChildren")[0]]
        missing = [a for a in apps if a[0] not in self.pids]
        out = self._many([("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixProcessID",
                           GLib.Variant("(s)", (a[0],))) for a in missing], deadline)
        for a, res in zip(missing, out):
            self.pids[a[0]] = res[0] if res else -1
        return apps

    def _windows(self, apps, deadline):
        """(app, window ref, name, states, role) for every top-level of the given apps."""
        lists = self._many([(a[0], a[1], ACC, "GetChildren", None) for a in apps], deadline)
        refs = [(a, tuple(w)) for a, res in zip(apps, lists) if res for w in res[0]]
        calls = []
        for _, (bus, path) in refs:
            calls += [(bus, path, PROPS, "Get", GLib.Variant("(ss)", (ACC, "Name"))), (bus, path, ACC, "GetState", None),
                      (bus, path, ACC, "GetRole", None)]
        out = self._many(calls, deadline)
        return [(a, w, (out[3 * i] or [""])[0], _states(out[3 * i + 1][0]) if out[3 * i + 1] else 0, (out[3 * i + 2] or [0])[0])
                for i, (a, w) in enumerate(refs)]

    @staticmethod
    def _choose(windows, title):
        """Prefer the top-level named like the window, then the active one, then any showing one."""
        def score(item):
            _, ref, name, states, role = item
            return (role in WINDOW_ROLES, bool(title) and name == title, states >> ACTIVE & 1,
                    bool(title) and bool(name) and (name in title or title in name), states >> SHOWING & 1)
        best = max(windows, key=score, default=None) if windows else None
        return best if best and best[4] in WINDOW_ROLES | {0} else None

    # --- scan ---------------------------------------------------------------------------------------
    def scan(self, req, stop=lambda: False):
        """Returns a dict: status, message, elements, texts, icons, areas, calibration, counts, timings."""
        started = time.monotonic()
        budget = max(100, min(int(req.get("budget_ms", 850)), 5000)) / 1000
        deadline = started + budget
        out = dict(status="ok", message="", elements=[], texts=[], icons=[], areas=[], counts={}, calibration=None)
        try:
            self._connect()
            return self._scan(req, out, started, deadline, stop)
        except GLib.Error as error:
            # The bus or the app went away; reconnect next time.
            self.conn = None
            out.update(status="error", message=f"a11y bus: {error.domain}:{error.code}")
            return out

    def _scan(self, req, out, started, deadline, stop):
        pid, title = int(req.get("pid", 0)), req.get("window_title") or ""
        frame, buffer = _rect(req.get("frame_rect")), _rect(req.get("buffer_rect"))
        apps = self._apps(deadline)
        mine = [a for a in apps if self.pids.get(a[0]) == pid]
        windows = self._windows(mine, deadline) if mine else []
        chosen = self._choose(windows, title)
        if chosen is None and title:
            # Sandboxed apps (Flatpak) reach the bus through a proxy with another pid: match the title.
            others = self._windows([a for a in apps if a not in mine], deadline)
            named = [w for w in others if w[2] == title]
            chosen = self._choose(named, title)
        if chosen is None:
            out.update(status="no-app", message="no accessible window for this pid")
            return out
        app, win_ref = chosen[0], chosen[1]
        if app[0] not in self.toolkits:
            try:
                self.toolkits[app[0]] = self._sync(app[0], app[1], PROPS, "Get", GLib.Variant("(ss)", ("org.a11y.atspi.Application", "ToolkitName")))[0]
            except GLib.Error:
                self.toolkits[app[0]] = ""
        out["toolkit"] = self.toolkits[app[0]]
        t_apps = time.monotonic()
        nodes = {}
        try:
            items = self._sync(app[0], "/org/a11y/atspi/cache", "org.a11y.atspi.Cache", "GetItems", timeout=int(max(0.1, deadline - time.monotonic()) * 1000))[0]
        except GLib.Error:
            items = []
        for obj, _app, parent, index, cc, ifaces, name, role, _desc, states in items:
            ref = tuple(obj)
            nodes[ref] = Node(ref, role, _states(states), name, ifaces, tuple(parent), index, cc)
        for node in nodes.values():
            p = nodes.get(node.parent)
            if p is not None and p is not node:
                p.kids.append(node.ref)
        for node in nodes.values():
            # Cached order: by index where known, else by object path (creation order) for determinism.
            node.kids.sort(key=lambda r: (nodes[r].index if nodes[r].index >= 0 else 1 << 30, len(r[1]), r[1]))
        if win_ref not in nodes:
            nodes[win_ref] = Node(win_ref, chosen[4], chosen[3], chosen[2], (ACC, COMP), app, 0, -1)
        t_cache = time.monotonic()
        # Walk; fetch missing children in waves (one per level of gaps) until complete or out of time.
        partial = False
        while True:
            entries, gaps, truncated = self._walk(nodes, win_ref)
            partial = partial or truncated
            if not gaps:
                break
            if time.monotonic() > deadline or stop():
                partial = True
                break
            self._children(gaps, nodes, deadline, stop)
        t_walk = time.monotonic()
        # One pipelined batch: extents for everything that matters, actions for generic candidates.
        calls, kinds = [], []
        for e in entries:
            bus, path = e["ref"]
            calls.append((bus, path, COMP, "GetExtents", GLib.Variant("(u)", (WINDOW_COORDS,))))
            kinds.append(("ext", e))
            if e["maybe"]:
                calls.append((bus, path, ACTION, "GetActions", None))
                kinds.append(("act", e))
            if e["text"] and TEXT in nodes[e["ref"]].ifaces:
                calls.append((bus, path, PROPS, "Get", GLib.Variant("(ss)", (TEXT, "CharacterCount"))))
                kinds.append(("chars", e))
        results = self._many(calls, deadline, stop)
        if any(r is None for r in results):
            partial = partial or time.monotonic() > deadline
        for (kind, e), res in zip(kinds, results):
            if kind == "ext":
                e["ext"] = tuple(float(v) for v in res[0]) if res else None
            elif kind == "act":
                names = {a[0].lower() for a in res[0]} if res else set()
                e["clickable"] = bool(names & CLICK_ACTIONS)
            elif res and 0 < res[0] <= 4096:
                e["chars"] = res[0]
        # Label widgets fill their allocation; the text's own extent is much tighter, and labels can
        # then sit beside it inside a button. GTK 4 treats the range end as inclusive.
        end_pad = 1 if out["toolkit"] == "GTK" else 0
        texts = [e for e in entries if e.get("chars") and _valid(e.get("ext"))]
        tight = self._many([(e["ref"][0], e["ref"][1], TEXT, "GetRangeExtents", GLib.Variant("(iiu)", (0, e["chars"] + end_pad, WINDOW_COORDS)))
                            for e in texts], deadline, stop)
        for e, res in zip(texts, tight):
            if res and _valid(res[:4]) and _intersect(res[:4], e["ext"]):
                e["text_ext"] = tuple(float(v) for v in res[:4])
        t_ext = time.monotonic()
        win = next((e for e in entries if e["ref"] == win_ref), None)
        if not win or not _valid(win.get("ext")):
            out.update(status="partial" if partial else "error", message="window has no extents")
            return out
        scales = [d.get("scale", 1.0) for d in req.get("displays", [])]
        dx, dy, k, basis = calibrate(win["ext"], frame, buffer, scales)
        out["calibration"] = dict(dx=dx, dy=dy, k=k, basis=basis, window_ext=list(win["ext"]))
        window_rect = frame or (win["ext"][0] * k + dx, win["ext"][1] * k + dy, win["ext"][2] * k, win["ext"][3] * k)
        by_ref = {e["ref"]: e for e in entries}

        def global_rect(e, key="ext"):
            x, y, w, h = e[key]
            return (x * k + dx, y * k + dy, w * k, h * k)
        # Clip every node to the window and its visible clipping ancestors.
        for e in entries:
            if not _valid(e.get("ext")):
                e["rect"] = None
                continue
            r = _intersect(global_rect(e), window_rect)
            for c in e["clips"]:
                ce = by_ref.get(c)
                if r is None or ce is None or not _valid(ce.get("ext")):
                    continue
                r = _intersect(r, global_rect(ce))
            e["rect"] = r if r and r[2] >= 2 and r[3] >= 2 else None
            if e["rect"] and e.get("text_ext"):
                e["text_rect"] = _intersect(global_rect(e, "text_ext"), e["rect"])
        n = 0
        for e in entries:
            r = e["rect"]
            if r is None:
                continue
            node = nodes[e["ref"]]
            if e["target"] or (e["maybe"] and e.get("clickable")):
                out["elements"].append(dict(id=f"e{n}", rect=r, role=role_name(node.role), name=node.name or ""))
                n += 1
            if e["text"]:
                out["texts"].append(e.get("text_rect") or r)
            if e["image"] and r[2] < 200 and r[3] < 200:
                out["icons"].append(r)
            if e["scroll"] and r[2] >= 40 and r[3] >= 40:
                out["areas"].append(dict(rect=r, name=node.name or "", order=len(out["areas"])))
        out["areas"] = _areas(out["areas"], window_rect)
        if partial:
            out["status"] = "partial"
        out["counts"] = dict(cached=len(items), nodes=len(nodes), walked=len(entries), elements=len(out["elements"]),
                             texts=len(out["texts"]), icons=len(out["icons"]), areas=len(out["areas"]), calls=len(calls))
        out["timings"] = dict(apps=_ms(t_apps - started), cache=_ms(t_cache - t_apps), walk=_ms(t_walk - t_cache), extents=_ms(t_ext - t_walk))
        out["toolkit_basis"] = basis
        return out

    def _walk(self, nodes, root):
        """Preorder walk of showing nodes. Returns (entries worth reading extents for, nodes whose
        children must be fetched, whether limits cut the walk short)."""
        entries, gaps, count, truncated = [], [], 0, False
        stack = [(root, 0, (), False)]
        while stack:
            ref, depth, clips, in_row = stack.pop()
            node = nodes.get(ref)
            if node is None:
                continue
            count += 1
            if count > MAX_NODES:
                truncated = True
                break
            # Hidden subtrees (closed menus, other stack pages) are skipped whole.
            if depth > 0 and not node.has(SHOWING):
                continue
            role = node.role
            enabled = node.has(SENSITIVE) or node.has(ENABLED)
            actionable = (role in ACTIONABLE or (role == R["text"] and node.has(EDITABLE))) and enabled
            if in_row and role not in ROW_CONTROLS:
                actionable = False
            maybe = not actionable and not in_row and enabled and role in GENERIC and ACTION in node.ifaces
            text = role in TEXT_ROLES and not node.has(EDITABLE)
            entry = dict(ref=ref, clips=clips, target=actionable, maybe=maybe, text=text, image=role in IMAGE_ROLES,
                         scroll=role in SCROLL_ROLES, clip=role in CLIP_ROLES)
            if depth == 0 or actionable or maybe or text or entry["image"] or entry["scroll"] or entry["clip"]:
                if COMP in node.ifaces or depth == 0:
                    entries.append(entry)
            if depth >= MAX_DEPTH:
                truncated = True
                continue
            if not node.fetched and (node.cc < 0 or len(node.kids) < node.cc):
                gaps.append(node)
                continue
            child_clips = clips + (ref,) if entry["clip"] else clips
            row = in_row or (actionable and role in ROWS)
            for kid in reversed(node.kids):
                stack.append((kid, depth + 1, child_clips, row))
        return entries, gaps, truncated


def _areas(areas, window):
    """Scroll areas, largest and most central first; near-duplicates (a viewport inside its pane) dropped."""
    cx, cy = window[0] + window[2] / 2, window[1] + window[3] / 2
    ranked = sorted(areas, key=lambda a: (-a["rect"][2] * a["rect"][3], math.hypot(a["rect"][0] + a["rect"][2] / 2 - cx, a["rect"][1] + a["rect"][3] / 2 - cy), a["order"]))
    kept = []
    for a in ranked:
        r = a["rect"]
        if any((s := _intersect(r, b["rect"])) and s[2] * s[3] >= 0.9 * r[2] * r[3] for b in kept):
            continue
        kept.append(a)
    return [dict(id=f"a{i}", rect=a["rect"], name=a["name"]) for i, a in enumerate(kept)]


def _ms(seconds):
    return round(seconds * 1000, 1)
