# Spray Can for Ubuntu (GNOME on Wayland)

Keyboard-driven pointer control for GNOME Shell 46–50 on Wayland: labels for every control, a grid for everywhere else, a freestyle pointer mode, and smooth scrolling. It is the Linux port of the macOS app; the keys are the same (see [../docs/SHORTCUTS.md](../docs/SHORTCUTS.md)). The design and the extension/helper contract are in [docs/DESIGN.md](docs/DESIGN.md).

Two parts:

- **GNOME Shell extension** (`extension/spraycan@kymer0615.github.io/`): shortcuts, keyboard capture, overlay, pointer, clicks, scrolling, window screenshots for OCR.
- **Helper** (`helper/`): a Python D-Bus service started on demand. It reads the focused window through AT-SPI, runs OCR (RapidOCR, PP-OCRv5) and places labels. It never runs inside `gnome-shell`.

## Install

Needs the system packages `python3-gi`, `gir1.2-atspi-2.0`, `python3-venv` and `libglib2.0-bin` (all present on a normal Ubuntu desktop). No sudo:

```sh
linux/install.sh
```

It creates a venv in `~/.local/share/spray-can/venv` (with system site packages, for `gi`), installs the OCR runtime and models through `helper/install-deps.sh` (GPU packages on NVIDIA, CPU otherwise; this is the only network use), installs the helper (editable: keep this checkout where it is, or re-run the script after moving it), writes the D-Bus service file to `~/.local/share/dbus-1/services/`, copies the extension to `~/.local/share/gnome-shell/extensions/` and compiles its settings schema. It works over SSH and never enables or reloads anything in a running session. Then:

1. Log out and back in (GNOME on Wayland only loads new extensions at login).
2. `gnome-extensions enable spraycan@kymer0615.github.io`

Update: `git pull && linux/install.sh`, then log out and in. Remove: `linux/uninstall.sh` (`--purge` also resets settings).

## Use

| Mode | Default shortcut | Use it for |
| --- | --- | --- |
| Elements | ⇧Ctrl+J or ⇧Super+J | Buttons, links, rows, fields, OCR text |
| Grid | ⇧Ctrl+K or ⇧Super+K | Any point on any monitor |
| Freestyle | ⇧Ctrl+L or ⇧Super+L | Arrows move the pointer a sixth of a cell, Alt+arrows a full cell |
| Scroll | Super+J | HJKL, Shift for half pages, D/U, gg/G, Tab between areas; any other key exits and reaches the app |

Type a label to move the pointer; **Return** clicks (twice: double-click, hold: right-click), `[` middle, `]` right, `\` double-click, **Space** or `=` holds the button to drag (again to drop), Shift+arrows scroll, **Esc** clears the typed letters, then exits. Ctrl and Super shortcuts that Spray Can doesn't use (Ctrl+C, Super+A, Alt+Tab …) end the session and reach the desktop and the app. Settings: `gnome-extensions prefs spraycan@kymer0615.github.io` (or Super+, during a session). The spray-can icon in the top bar starts a mode, turns OCR on or off and opens the settings; it fills in while a mode is active (hide it in the settings under Top bar).

Differences from macOS: ⌘ is Super. ⌘-arrows (edge jumps) also work as Ctrl+arrows. A physical mouse click during a session works normally (the overlay is click-through), but Spray Can's keyboard stays captured until Esc or a click from the keyboard.

### Toshy

With [Toshy](https://github.com/RedBearAK/toshy) the Win/Cmd key acts as Cmd, so physical **⇧⌘J arrives as ⇧Ctrl+J** and physical **⌃J as Super+J**. That is why the defaults bind both the Ctrl and the Super variants and Scroll is Super+J. Do not bind bare Ctrl+J (terminals use it). Toshy's own app keymaps can intercept a combination before GNOME sees it: its Chrome override turns ⇧⌘J into Ctrl+J (Downloads), so Elements does nothing in Chrome. Fix it in the `user_apps` slice of `~/.config/toshy/toshy_config.py`, which Toshy matches before its app overrides:

```python
keymap("User - Spray Can modes", {
    C("Shift-RC-j"): C("Shift-C-j"),
    C("Shift-RC-k"): C("Shift-C-k"),
    C("Shift-RC-l"): C("Shift-C-l"),
}, when = lambda ctx: cnfg.screen_has_focus and not ctx_app_is_remote)
```

Then restart Toshy (`systemctl --user restart toshy-config`). If Toshy remaps a combination differently in some other app class, add it there too, or rebind in the preferences (comma-separated GTK accelerators such as `<Shift><Control>j, <Shift><Super>j`).

## Dictation

Hold **⌥Space** (Alt+Space), speak, release: the words are typed where the cursor is. Recording uses the default microphone (Settings → Sound → Input); transcription runs on this computer with Whisper (faster-whisper): large-v3-turbo on an NVIDIA GPU (about 0.2–0.5 s after release), the small model on the CPU. The language is detected per clip (Chinese comes out in simplified characters); pin one in the preferences. **Esc** while holding cancels.

- The text goes in through the clipboard and the app's paste key: Ctrl+Shift+V in terminals (Ghostty, GNOME Terminal, kitty …), Ctrl+V elsewhere; the previous clipboard text is put back afterwards. Override the paste key in the preferences if an app needs it.
- `install.sh` moves GNOME's window menu from Alt+Space to Alt+F3 (only if you had not changed it).
- With Toshy, physical ⌥Space arrives unchanged. Do not add a Toshy remap for it: Toshy sends remapped combinations as a quick tap, which would end the recording at once. Toshy's JetBrains keymap remaps Alt+Space, so dictation does not work in JetBrains IDEs; rebind dictation in the preferences if you need it there.
- The first install downloads the Whisper model (about 1.6 GB for large-v3-turbo) into `~/.cache/huggingface/`. `SPRAYCAN_NO_DICTATION=1 linux/install.sh` skips dictation.

## Permissions and privacy

GNOME needs no permission prompts: the extension runs inside the shell, and the helper reads the accessibility bus of your own session. Window screenshots for OCR are written to `$XDG_RUNTIME_DIR/spraycan/` (private, in RAM) and deleted right after the scan. Dictation audio is recorded to the same private RAM folder and deleted as soon as it is transcribed. No network at runtime (except that picking a different Whisper model in the preferences downloads it on first use), no analytics; logs contain timings and counts, never typed keys, element names or recognized text. The exception is the `debug-log` setting (off by default, troubleshooting only): while it is on, the shell log records every key pressed during a session. Turn it off with `gsettings --schemadir ~/.local/share/gnome-shell/extensions/spraycan@kymer0615.github.io/schemas set org.gnome.shell.extensions.spraycan debug-log false`.

## Chromium, Electron and Firefox

These only build a full accessibility tree when assistive technology is on. The helper turns on `org.a11y.Status IsEnabled`, which is enough for most of them after the app restarts. Google Chrome (tested with 159) and stubborn Electron apps (VS Code, Slack, Spotify …) still expose only their window frames and need `--force-renderer-accessibility`. Copy their `.desktop` file to `~/.local/share/applications/` and add the flag to every `Exec=` line, e.g. for Chrome:

```sh
sed 's#^Exec=/usr/bin/google-chrome-stable#& --force-renderer-accessibility#' \
  /usr/share/applications/google-chrome.desktop > ~/.local/share/applications/google-chrome.desktop
```

Then quit the app completely (including background processes) and start it from the launcher. When an app exposes nothing useful, turn on OCR in the preferences or use the grid.

## Troubleshooting

- Shell side: `journalctl --user -f /usr/bin/gnome-shell` (lines start with `spraycan:`). Extension state: `gnome-extensions info spraycan@kymer0615.github.io`.
- Helper: `journalctl --user -f | grep -i spraycan`; run it by hand with `~/.local/share/spray-can/venv/bin/python -m spraycan_helper`; ping it with
  `gdbus call --session -d io.github.kymer0615.SprayCan.Helper -o /io/github/kymer0615/SprayCan/Helper -m io.github.kymer0615.SprayCan.Helper1.Ping`.
- "Helper unavailable" in the status card: the service file is missing or points to a removed venv; re-run `install.sh`.
- A shortcut does nothing: another binding owns it (Settings → Keyboard → Shortcuts), or Toshy sends a different combination; check with `wev` or rebind.
- Labels missing in Chromium/Electron apps: see above.
- Keys typed during a session do nothing: turn on `debug-log` (see Permissions and privacy), log out and in if the extension was just updated, try again, and read the `spraycan[debug]:` lines in the shell log.

## Development

`extension/dev/` holds test tools that never touch your session: `start.sh <tmpdir>` runs an isolated headless GNOME Shell (private D-Bus, XDG and runtime dirs) with the working-tree extension, a mock helper (`mock_helper.py`) and a GTK test window; `smoke_test.py <tmpdir>` drives it end to end through a dev-only D-Bus hook (enabled only by `SPRAYCAN_DEV=1` in that shell's environment) and saves screenshots; `stop-test-shell.sh <tmpdir>` cleans up. View shell logs in `<tmpdir>/shell.log`.
