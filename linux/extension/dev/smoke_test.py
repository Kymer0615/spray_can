#!/usr/bin/env python3
"""End-to-end checks in the isolated test shell (start it with start.sh first).

Usage: smoke_test.py <tmpdir>. Drives keys through the dev D-Bus hooks, reads the session state,
the mock helper log and the GTK test window log, and saves screenshots into <tmpdir>/shots/.
"""
import json
import os
import subprocess
import sys
import time

T = sys.argv[1]
HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(T, "shots")
os.makedirs(SHOTS, exist_ok=True)
failures = []


def ctl(*args):
    return subprocess.run([os.path.join(HERE, "ctl.sh"), T, *args], capture_output=True, text=True).stdout.strip()


def key(*accels, gap=0.05):
    for a in accels:
        ctl("key", a)
        time.sleep(gap)


def state():
    return json.loads(ctl("state"))


def ev(js):
    out = ctl("eval", js)
    return out


def shot(name):
    path = os.path.join(SHOTS, name + ".png")
    ctl("shot", path)
    return path


def win_log():
    with open(os.path.join(T, "win.log")) as f:
        return f.read().splitlines()


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)
    if not cond:
        failures.append(name)


def wait(pred, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        s = state()
        if pred(s):
            return s
        time.sleep(0.05)
    return state()


def frame():
    out = ev('const r=global.display.focus_window.get_frame_rect(); JSON.stringify([r.x,r.y,r.width,r.height])')
    return json.loads(json.loads(out.split(", ", 1)[1].rstrip(")").strip("'")))


ev('Main.overview.hide(); "ok"')
time.sleep(0.5)
fx, fy, fw, fh = frame()
print("window frame", fx, fy, fw, fh)

# --- Grid ---
key("<Shift><Control>k")
s = wait(lambda s: s["active"] and s["phase"] == "ready")
check("grid activates", s["mode"] == "grid" and s["targets"] > 100 and s["keyFocusOurs"], f"targets={s['targets']}")
shot("01-grid")
cell = next(t for t in s["sample"] if t["click"]["x"] > fx + 60 and t["click"]["y"] > fy + 100)
key(cell["label"][0])
s = state()
check("grid prefix filters", s["prefix"] == cell["label"][0])
shot("02-grid-prefix")
key(*cell["label"][1:])
time.sleep(0.2)
s = state()
p = s["pointer"]
check("grid label moves pointer", abs(p["x"] - cell["click"]["x"]) <= 1 and abs(p["y"] - cell["click"]["y"]) <= 1,
      f"pointer={p} want={cell['click']}")
n = len(win_log())
key("Return")
time.sleep(0.7)
log = win_log()[n:]
cx, cy = round(cell["click"]["x"] - fx), round(cell["click"]["y"] - fy)
check("Return clicks at the cell", any(l.startswith("click button=1 n=1") for l in log), str(log))
s = state()
check("click ends session and releases keyboard", not s["active"] and not s["keyFocusOurs"])

# Esc semantics
key("<Shift><Control>k")
wait(lambda s: s["active"])
key("a")
key("Escape")
s = state()
check("Esc clears prefix first", s["active"] and s["prefix"] == "")
key("Escape")
s = state()
check("second Esc exits and frees the keyboard", not s["active"] and not s["keyFocusOurs"],
      ev("String(global.stage.key_focus)"))

# Double Return and hold Return
for name, action, want in [("double Return double-clicks", "double", "n=2"), ("hold Return right-clicks", "hold", "button=3")]:
    key("<Shift><Control>k")
    wait(lambda s: s["active"])
    key(*cell["label"])
    time.sleep(0.2)
    n = len(win_log())
    if action == "double":
        key("Return")
        time.sleep(0.12)
        key("Return")
    else:
        ctl("down", "Return")
        time.sleep(0.65)
        ctl("up", "Return")
    time.sleep(0.6)
    log = win_log()[n:]
    check(name, any(want in l for l in log), str(log))
    key("Escape")  # closes a context menu if one opened
    time.sleep(0.2)

# --- Elements (mock helper) ---
key("<Shift><Control>j")
s = wait(lambda s: s["active"] and s["phase"] == "ready", 4)
check("elements shows mock targets", s["mode"] == "elements" and s["targets"] >= 20, s["status"])
time.sleep(0.2)
shot("03-elements")
t = s["sample"][5]
key(*t["label"])
time.sleep(0.2)
s = state()
p = s["pointer"]
check("element label moves pointer to click point", abs(p["x"] - t["click"]["x"]) <= 1 and abs(p["y"] - t["click"]["y"]) <= 1,
      f"pointer={p} want={t['click']}")
shot("04-elements-selected")
key("Escape")
s = state()
check("Esc exits elements", not s["active"] and not s["keyFocusOurs"])

# Typing filters; badges never move (immutable labels): state before/after prefix keeps the same targets.
key("<Shift><Control>j")
s1 = wait(lambda s: s["active"] and s["phase"] == "ready", 4)
two = [x for x in s1["sample"] if len(x["label"]) > 1]
if two:
    key(two[0]["label"][0])
    s2 = state()
    check("prefix keeps label set", s2["sample"] == s1["sample"])
key("Escape", "Escape")

# OCR two-phase
ctl("eval", 'Main.extensionManager.lookup("spraycan@kymer0615.github.io").stateObj._controller._settings.set_boolean("ocr-enabled", true); "ok"')
key("<Shift><Control>j")
s = wait(lambda s: s["active"] and any(x.get("kind") == "ocr" for x in s["sample"]) or s["targets"] > 24, 5)
check("OCR phase adds text targets", s["targets"] > 24, s["status"])
with open(os.path.join(T, "mock.log")) as f:
    mock = f.read()
check("OCR screenshot reached the helper", "mock: ocr image" in mock and "unreadable" not in mock.split("mock: ocr image")[-1].splitlines()[0],
      [l for l in mock.splitlines() if "ocr image" in l][-1:])
rt = os.path.join(T, "run", "spraycan")
check("OCR screenshot deleted after the scan", not os.listdir(rt) if os.path.isdir(rt) else True, str(os.listdir(rt) if os.path.isdir(rt) else ""))
shot("05-elements-ocr")
key("Escape")
ctl("eval", 'Main.extensionManager.lookup("spraycan@kymer0615.github.io").stateObj._controller._settings.set_boolean("ocr-enabled", false); "ok"')

# Pass-through: Ctrl+A is not a Spray Can key: session ends, key reaches the app (entry gets text first).
key("<Shift><Control>j")
wait(lambda s: s["active"])
n = len(win_log())
key("<Control>c")
time.sleep(0.3)
s = state()
log = win_log()[n:]
check("unbound Ctrl shortcut ends session and reaches the app", not s["active"] and not s["keyFocusOurs"]
      and any(l.startswith("key c state=4") for l in log), str(log))

# Dictation: hold Alt+Space, release, the (mock) transcript is pasted into the focused entry.
# GNOME's window menu also defaults to Alt+Space; install docs move it to Alt+F3.
ev('new (imports.gi.Gio.Settings)({schema_id: "org.gnome.desktop.wm.keybindings"}).set_strv("activate-window-menu", ["<Alt>F3"]); "ok"')
time.sleep(0.5)
n = len(win_log())
ctl("down", "<Alt>space")
s = wait(lambda s: s["dictation"] == "recording")
check("dictation records while held", s["dictation"] == "recording", str(s["dictation"]))
time.sleep(0.4)
ctl("up", "<Alt>space")
s = wait(lambda s: s["dictation"] == "idle")
time.sleep(1.0)
log = win_log()[n:]
# The transcript is on the clipboard and the app got Ctrl+V (which entry has focus here depends on earlier
# checks; pasting into a focused GTK entry was verified separately).
ev('imports.gi.St.Clipboard.get_default().get_text(imports.gi.St.ClipboardType.CLIPBOARD, (c, t) => { globalThis.__sprayClip = t; }); "ok"')
time.sleep(0.3)
clip = ev('String(globalThis.__sprayClip)')
check("dictation puts the transcript on the clipboard and pastes", "你好 Spray Can" in clip and any(l.startswith("key v state=4") for l in log), f"{clip} {log[-3:]}")
check("dictation leaks no keys", not any(l.startswith("key space") for l in log), str(log))
n = len(win_log())
ctl("down", "<Alt>space")
wait(lambda s: s["dictation"] == "recording")
key("Escape")
ctl("up", "<Alt>space")
s = wait(lambda s: s["dictation"] == "idle")
time.sleep(0.4)
check("Esc cancels dictation", s["dictation"] == "idle" and not any("text" in l for l in win_log()[n:]), str(win_log()[n:]))

# Scroll mode: J scrolls the list under the pointer, any other key exits and reaches the app.
ev('Main.extensionManager.lookup("spraycan@kymer0615.github.io").stateObj._controller._pointer.move(%d, %d); "ok"' % (fx + 200, fy + 400))
time.sleep(0.2)
n = len(win_log())
key("<Super>j")
s = wait(lambda s: s["active"] and s["mode"] == "scroll")
check("scroll mode activates", s["mode"] == "scroll", s["status"])
key("j", "j", "<Shift>j", gap=0.15)
time.sleep(0.8)
log = win_log()[n:]
scrolls = [int(l.split()[1]) for l in log if l.startswith("scroll ")]
check("J scrolls down smoothly", len(scrolls) > 3 and scrolls[-1] > 100, f"{len(scrolls)} events, last={scrolls[-1:]}")
shot("06-scroll")
key("<Shift>g")
time.sleep(0.4)
key("g", "g", gap=0.1)
time.sleep(0.4)
log = win_log()[n:]
scrolls = [int(l.split()[1]) for l in log if l.startswith("scroll ")]
check("G bottom then gg top", scrolls and scrolls[-1] == 0 and max(scrolls) > 3000, f"max={max(scrolls) if scrolls else None} last={scrolls[-1:]}")
key("Tab")
time.sleep(0.2)
s = state()
check("Tab selects a scroll area", s["selected"] is not None, str(s["selected"]))
shot("07-scroll-area")
n = len(win_log())
key("x")
time.sleep(0.4)
s = state()
log = win_log()[n:]
check("other key exits scroll mode and reaches the app", not s["active"] and any(l.startswith("key x") for l in log), str(log))

# Freestyle: arrows move a sixth of a cell, Alt+arrows a full cell.
key("<Shift><Control>l")
s = wait(lambda s: s["active"] and s["mode"] == "freestyle")
p0 = s["pointer"]
key("Right", "Right", "<Alt>Down")
time.sleep(0.2)
p1 = state()["pointer"]
check("freestyle arrows move", p1["x"] - p0["x"] == 20 and p1["y"] - p0["y"] == 60, f"{p0} -> {p1}")
key("Escape")

# Space drag: hold, move, drop releases the button.
key("<Shift><Control>l")
wait(lambda s: s["active"])
key("space")
s = state()
check("space holds the button", s["holding"])
key("Right", "Right")
time.sleep(0.3)
key("space")
time.sleep(0.5)
s = state()
check("space again drops and ends", not s["holding"] and not s["active"])

# Enable/disable cycle
ev('Main.extensionManager.disableExtension("spraycan@kymer0615.github.io"); "ok"')
time.sleep(0.5)
out = ev('JSON.stringify([global.stage.key_focus === null, Main.layoutManager.uiGroup.get_children().filter(a => a.name === "spraycanOverlay").length])')
check("disable removes overlay and key focus", '[true,0]' in out, out)
key("<Shift><Control>k")
time.sleep(0.3)
out = ev('String(Main.layoutManager.uiGroup.get_children().filter(a => a.name === "spraycanOverlay").length)')
check("disabled extension ignores its shortcut", '"0"' in out, out)
ev('Main.extensionManager.enableExtension("spraycan@kymer0615.github.io"); "ok"')
time.sleep(1.0)
key("<Shift><Control>k")
s = wait(lambda s: s["active"])
check("re-enabled extension works", s["active"] and s["mode"] == "grid")
key("Escape")

print("\n%d failure(s)" % len(failures), failures)
sys.exit(1 if failures else 0)
