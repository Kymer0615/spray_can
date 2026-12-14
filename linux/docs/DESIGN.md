# Spray Can for Ubuntu (GNOME Wayland) — design

Target: Ubuntu 24.04+ with GNOME Shell 46–50 on Wayland (developed on Ubuntu 26.04 / GNOME 50.1). X11 sessions are not a goal. Same user-facing behavior as the macOS app (`README.md`, `docs/SHORTCUTS.md`, `docs/ARCHITECTURE.md`): four modes (Elements, Grid, Freestyle, Scroll), label typing, Return/`[`/`]`/`\` clicks, Space/`=` drag, arrows nudge, Esc.

## Why two processes

On GNOME Wayland a normal process cannot register global shortcuts, keep a click-through window above every other window, grab the keyboard, move the pointer, or capture the screen. A GNOME Shell extension can do all of these inside the compositor. But walking accessibility trees and running OCR are slow and blocking and must never run inside `gnome-shell` (it would freeze the desktop). So:

| Part | Path | Language | Does |
| --- | --- | --- | --- |
| Shell extension | `linux/extension/spraycan@kymer0615.github.io/` | GJS (ES modules, GNOME 45+ extension API) | global keybindings, modal keyboard capture, overlay drawing (badges, connectors, shading, grid, HUD), pointer move/click/drag/scroll via a Clutter virtual input device, window geometry from Mutter, window screenshots for OCR, refresh on focus/move/resize, settings (GSettings) and prefs window |
| Helper | `linux/helper/spraycan_helper/` | Python 3 (system `python3-gi` for AT-SPI + a venv with RapidOCR) | AT-SPI scan of the focused window, OCR (RapidOCR, PP-OCRv5), OCR/element merging, label assignment, label placement (port of `HintLayout`), color groups (port of `colorGroups`), scroll-area discovery |

They talk over the **session D-Bus**. The helper is D-Bus-activated (service file installed by `linux/install.sh`), so the extension just calls it.

## D-Bus interface (contract between the two parts)

- Bus name: `io.github.kymer0615.SprayCan.Helper`
- Object path: `/io/github/kymer0615/SprayCan/Helper`
- Interface: `io.github.kymer0615.SprayCan.Helper1`

All payloads are JSON strings (`s`), so either side can evolve fields without changing D-Bus signatures. Unknown fields are ignored; missing optional fields take the defaults below.

### `Ping() → s`
`{"version": "0.1.0", "ocr_available": true, "ocr_engine": "rapidocr PP-OCRv5", "ocr_device": "gpu", "ocr_model": "server"}`

`ocr_device` (`cpu`|`gpu`) and `ocr_model` (`mobile`|`server`) are what an OCR request with `"auto"` would use (or used last).

### `Scan(s request) → s result`

Request:
```json
{
  "generation": 7,
  "mode": "elements",                 // "elements" | "scroll"
  "pid": 12345,                       // Meta.Window.get_pid()
  "window_title": "Files",            // Meta.Window.get_title()
  "frame_rect":  {"x":100,"y":80,"w":1200,"h":800},   // Meta.Window.get_frame_rect(), global logical px
  "buffer_rect": {"x":76,"y":56,"w":1248,"h":848},    // Meta.Window.get_buffer_rect()
  "budget_ms": 850,                   // scan time budget; helper returns partial results when exceeded
  "displays": [{"x":0,"y":0,"w":2560,"h":1440,"scale":1.0}],   // monitors, global logical px
  "ocr": {                            // optional; omitted or enabled=false → no OCR
    "enabled": true,
    "image_path": "/run/user/1000/spraycan/window-7.png",  // screenshot of image_rect, written by the extension
    "image_rect": {"x":100,"y":80,"w":1200,"h":800},       // what the image shows, global logical px
    "image_scale": 2.0,               // image px per logical px (monitor scale)
    "merge_text": true,               // port of Geometry.mergeText (true) vs Geometry.merge (false)
    "device": "auto",                 // optional: auto|cpu|gpu — auto = CUDA when an NVIDIA GPU works, else CPU
    "model": "auto",                  // optional: auto|mobile|server — auto = server on GPU, mobile on CPU
    "detect_only": false              // optional: with enabled=false, run text detection only (no recognition, no OCR targets)
                                      //   and use the boxes just to keep labels off text; fast enough for the first Scan
  },
  "labels": {
    "alphabet": "asdfghjklqwertyuiopzxcvbnm",   // label characters, in preference order
    "char_w": 9.0, "char_h": 15.0,              // measured by the extension for the badge font
    "pad_x": 4.0, "pad_y": 2.0,                 // badge padding
    "position": "right",                         // preferred side: left|right|above|below|on
    "color_coding": true,
    "color_scheme": "vivid"                      // vivid|pastel|colorblind|bold|neon (same palettes as Appearance.swift)
  }
}
```

Result:
```json
{
  "generation": 7,
  "status": "ok",                     // "ok" | "partial" (budget hit) | "no-app" (AT-SPI app for pid not found) | "error"
  "message": "",
  "targets": [
    {
      "id": "e12", "label": "as", "kind": "element",   // "element" | "ocr"
      "role": "push button", "name": "Open",
      "x": 140, "y": 120, "w": 80, "h": 28,             // element rect, global logical px
      "click": {"x": 180, "y": 134},                    // where to click (center unless the element says otherwise)
      "badge": {"x": 222, "y": 125, "w": 26, "h": 19},  // where to draw the label, global logical px
      "connector": null,                                // or {"x1":..,"y1":..,"x2":..,"y2":..} when the badge does not touch its element; (x1,y1) at the badge, (x2,y2) at the element (drawn with a dot)
      "color": "#ff5a5f", "text_color": "#000000"       // badge fill and text; null color = no color coding (use theme)
    }
  ],
  "areas": [ {"id":"a0","x":100,"y":120,"w":900,"h":700,"name":"Files list"} ],  // scroll mode: scrollable areas, largest/most central first
  "timing_ms": {"scan": 120, "ocr": 0, "layout": 8}
}
```

Rules:
- **Coordinates** are global logical pixels = GNOME stage coordinates (top-left origin), the same space as `Meta.Window.get_frame_rect()` and `Clutter.VirtualInputDevice.notify_absolute_motion`. AT-SPI on Wayland often reports extents relative to the window rather than the screen; the helper calibrates by comparing the AT-SPI top-level frame's extents with `frame_rect`/`buffer_rect` (use whichever size matches) and offsets every element by the difference.
- **Labels** are prefix-free, fixed length for one result (port `Navigation.swift` label generation), deterministic for the same input (ties broken by id). Typing filters visibility only; badges never move after the first character (extension side).
- **Generation**: the extension increments it on every activation/refresh and ignores results whose generation is stale. `Cancel(u generation)` lets the helper stop work early (best effort).
- **Scroll mode** (`"mode": "scroll"`): `targets` is empty; only `areas` is filled.
- **OCR device/model**: a GPU that fails to initialise or run falls back to the CPU for the rest of the helper's life (logged). On the CPU the screenshot is downscaled to 1 image px per logical px before detection (≈3× faster, same lines found in tests). On the GPU the CUDA arena grows only by what is requested and shrinks after every run, so between scans the helper holds about 1 GB of VRAM; RapidOCR's defaults kept about 10 GB after a full-screen scan with the server model (RTX 5090, 2026-12-14). Changing the device or model drops the previous engine, but a CUDA context (about 0.5 GB) stays until the helper restarts.
- Two-phase OCR: the extension first calls `Scan` without OCR and shows labels at once; if OCR is on it then calls `Scan` again with OCR and, if the user has not typed anything yet and the generation is unchanged, replaces the label set with the merged one.

### `Cancel(u generation) → b`

### `DictateStart(s options) → s` and `DictateStop(s options) → s`

Push-to-talk dictation. `options` (JSON): `language` (Whisper code, empty: detect per clip), `model` (`auto` | `large-v3-turbo` | `medium` | `small` | `base`), `device` (`auto` | `gpu` | `cpu`), `target` (optional PipeWire source; default microphone otherwise); `DictateStop` also takes `cancel` (bool).

- `DictateStart` starts `pw-record` (16 kHz mono s16) into `$XDG_RUNTIME_DIR/spraycan/dictation.wav` and loads the model in the background; returns `{"status": "recording"}` or `{"status": "unavailable"}` (no `pw-record` or faster-whisper).
- `DictateStop` stops the recorder (SIGINT), deletes the file after reading it, and transcribes with faster-whisper: `auto` is large-v3-turbo float16 on CUDA, small int8 on the CPU, falling back to the CPU if the GPU load fails. Chinese gets a simplified-script prompt and a zhconv pass. Returns `{"status": "ok" | "empty" | "short" | "cancelled" | "idle" | "error", "text", "language", "seconds", "timing_ms", "device", "model"}`. Clips under 0.3 s are `short`; clips are cut at 120 s.
- Both run on their own threads (not the scan worker). The helper does not exit for idleness while recording. Logs hold durations, language and character counts, never text.

Extension side (`dictation.js`): the `dictation` binding (default `<Alt>space`, held) calls `DictateStart` and moves the stage key focus to a hidden actor, so the release of Space or a modifier (or Esc: cancel) is seen there and nothing leaks into the app; a 100 ms watch stops the recording if that focus is lost and Alt is up, or after 120 s. A pill at the bottom of the window's monitor shows Listening / Transcribing. The text is pasted into the focused window: clipboard (St.Clipboard) + Ctrl+V, or Ctrl+Shift+V when the window's class/app id looks like a terminal (`dictation-paste` overrides); the paste waits until no modifier is down, and the previous clipboard text is restored 1.5 s later if the clipboard still holds the transcript. GNOME's `activate-window-menu` also defaults to `<Alt>space`; `install.sh` moves it to `<Alt>F3` when unchanged. With Toshy, Alt+Space must stay unmapped: Toshy combo remaps are emitted as taps, which would end a hold at once.

## Extension behavior

- Keybindings (GSettings, rebindable): Elements `['<Shift><Control>j','<Shift><Super>j']`, Grid `['<Shift><Control>k','<Shift><Super>k']`, Freestyle `['<Shift><Control>l','<Shift><Super>l']`, Scroll `['<Super>j']`. Rationale: with Toshy (Win key acts as Cmd) physical ⇧⌘J reaches the shell as ⇧Ctrl+J and physical ⌃J as Super+J; without Toshy, Super is the Cmd position. Do not bind bare `<Control>j` (terminals use it).
- Activation: the overlay (all monitors, never reactive) takes the stage key focus, so keys bypass Wayland clients and reach Spray Can, while real and synthesized pointer events still reach the windows below. (`Main.pushModal` was the first plan, but its stage grab also swallows the virtual pointer's scroll and click events, which scroll mode and Shift+arrows need.) Window-manager shortcuts are held back with the `filter-keybinding` hook during a session. Plain/Shift/Alt keys are Spray Can's; Ctrl/Super shortcuts (and blocked WM shortcuts) Spray Can has no binding for end the session and are re-sent to the app via a virtual keyboard once the physical key is released (Mutter drops a synthesized press of a key that is still down) (port of "Let macOS shortcuts work during navigation").
- Pointer: one `Clutter.VirtualInputDevice` (pointer) for motion, buttons (left 1 / middle 2 / right 3), and smooth scroll (`notify_scroll_continuous`). Drags glide in small steps.
- Grid, Freestyle: extension only (no helper). Grid covers every monitor; cell size from settings (default 60 logical px); label characters from the same alphabet.
- Elements, Scroll: extension sends `Scan` for the focused window. Refresh (debounced 250 ms) on focus-window change, window move/resize/close, title change (at most once per second, only with no partial label).
- Screenshot for OCR: `Shell.Screenshot.screenshot_area` (or equivalent in-shell API) of the window's frame rect into `$XDG_RUNTIME_DIR/spraycan/`, deleted after the scan.
- HUD: small status card (mode, typed prefix, scanning/partial/OCR status), kept off labels and the pointer like `HUDPlacement.choose`.
- Overlay drawing: badges as `St` widgets (monospace bold), connectors and element shading in one `St.DrawingArea` (Cairo). Must handle hundreds of badges quickly.
- Settings (GSettings schema `org.gnome.shell.extensions.spraycan`): keybindings, alphabet, cell size, OCR on/off, merge text, label position, color coding + scheme, shading (always/typing/off) + opacity, badge font size, scroll smoothness, pointer-in-scroll-mode, double-Return, hold-Return-right-click, pass-through shortcuts, vi keys, top-bar icon. `prefs.js` with Adw for the common ones.
- Top-bar icon (`indicator.js`, like the macOS menu-bar item; `show-indicator`): a `PanelMenu.Button` with the symbolic icons in `icons/` (the macOS `MenuIdle`/`MenuActive` artwork, strokes turned into fills because GNOME fills every path of a symbolic icon). The menu lists the modes with their shortcuts, the dictation shortcut, an OCR switch and Settings…; a mode starts 150 ms after the menu closes so the menu's keyboard grab is gone. `Controller.onActiveChanged` swaps the icon.

## Helper behavior

- AT-SPI via `gi.repository.Atspi` (system package). Find the application whose `get_process_id()` equals `pid`, then its top-level window/frame matching `window_title` (prefer the one with STATE_ACTIVE). Traverse with limits (time budget, depth ≤ 40, ≤ 5000 nodes), skip invisible/not-showing subtrees and closed menus, clip to the window and visible ancestors. Collect actionable elements (roles such as push button, toggle button, check box, radio button, link, menu item, page tab, list item, table cell, tree item, entry, combo box, spin button, slider, icon; or anything with an Action interface / focusable+sensitive), plus static text and image frames (for label placement's "keep text clear").
- Apply the same collapsing as `TargetCollection.collapsed` (drop wrappers equal to a smaller control inside; rows that only wrap one control).
- Chromium/Electron/Firefox only build full trees when assistive technology is on: on start, the helper reads `org.a11y.Status.IsEnabled` on the session bus's `org.a11y.Bus` service (`/org/a11y/bus`) and sets it to true only if it is false (this also flips the `toolkit-accessibility` GSetting). Apps already running may need a restart. Electron apps (VS Code tested) exposed no web tree until launched with `ACCESSIBILITY_ENABLED=1` and/or `--force-renderer-accessibility`.
- OCR: RapidOCR with PP-OCRv5 mobile detection + recognition (ONNX Runtime, CPU). Load the model once at helper start (lazily on first OCR request is fine), reuse it. Convert image px → logical px with `image_scale` and `image_rect`. Then `merge_text` as in `Geometry.mergeText`.
- Layout: port `Sources/SprayCanCore/HintLayout.swift` (placement, connectors, swap/refinement passes, `colorGroups` with the CIELAB palettes from `Appearance.swift`) faithfully enough that labels touch their element, sit beside its text, never cover text or icons, and stay deterministic. Keep per-label work local and bounded (hundreds of targets).
- Logging to the journal (stderr) with timings and counts only, never element names or OCR text.

## Install / layout

```
linux/
  README.md                       user + developer docs (install, permissions, Chromium/Electron note, troubleshooting)
  install.sh                      per-user install, no sudo: venv at ~/.local/share/spray-can/venv (--system-site-packages for gi),
                                  helper/install-deps.sh <venv-python> (rapidocr + onnxruntime or onnxruntime-gpu, models), helper package, D-Bus service file in
                                  ~/.local/share/dbus-1/services/, extension into ~/.local/share/gnome-shell/extensions/, compile schemas, enable
  uninstall.sh
  docs/DESIGN.md                  this file
  extension/spraycan@kymer0615.github.io/  metadata.json, extension.js, ... , schemas/*.gschema.xml, prefs.js, stylesheet.css
  helper/pyproject.toml
  helper/spraycan_helper/         __main__.py (D-Bus service), atspi_scan.py, ocr.py, merge.py, labels.py, layout.py, colors.py
  helper/tests/                   pytest: labels, layout determinism/no-overlap, merge, calibration, color groups
```

The OCR model files are downloaded by `install.sh` (RapidOCR fetches them on first initialisation); after that everything runs offline. No telemetry, no network at runtime.
