#!/usr/bin/env bash
# Per-user install of Spray Can for GNOME (no sudo). Safe over SSH: needs no display and does not
# enable, reload or restart anything in a running session.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
uuid=spraycan@kymer0615.github.io
data=${XDG_DATA_HOME:-$HOME/.local/share}
prefix=$data/spray-can
venv=$prefix/venv
ext_src=$here/extension/$uuid
ext_dst=$data/gnome-shell/extensions/$uuid
service_in=$here/helper/io.github.kymer0615.SprayCan.Helper.service.in
service_dir=$data/dbus-1/services

say() { printf '\033[1m==>\033[0m %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

command -v python3 >/dev/null || die "python3 is required"
command -v glib-compile-schemas >/dev/null || die "glib-compile-schemas is required (package libglib2.0-bin)"
python3 -c 'import gi; gi.require_version("Atspi", "2.0"); from gi.repository import Atspi' 2>/dev/null \
    || die "AT-SPI bindings missing: install the system packages python3-gi and gir1.2-atspi-2.0"
python3 -c 'import venv, ensurepip' 2>/dev/null || die "python3-venv is required"
[ -f "$service_in" ] || die "missing $service_in (helper not present in this checkout?)"

# 1. Helper venv; system site packages give it gi/Atspi.
if [ ! -x "$venv/bin/python" ]; then
    say "Creating $venv"
    mkdir -p "$prefix"
    python3 -m venv --system-site-packages "$venv"
fi
py=$venv/bin/python
"$py" -m pip install --quiet --upgrade pip || true

# 2. OCR runtime and models: the helper's script picks GPU or CPU packages and pre-downloads the models
#    (the only network use; everything runs offline afterwards).
if [ -f "$here/helper/install-deps.sh" ]; then
    say "Installing OCR dependencies"
    bash "$here/helper/install-deps.sh" "$py"
    say "Installing the helper"
    "$py" -m pip install --quiet --no-deps --editable "$here/helper"
else
    say "Installing the helper and its dependencies (helper/install-deps.sh not found)"
    "$py" -m pip install --quiet --editable "$here/helper"
fi
"$py" -c 'import spraycan_helper' || die "the helper package does not import"

# 3. D-Bus activation file, so the extension starts the helper on demand.
mkdir -p "$service_dir"
sed "s|@PYTHON@|$py|g" "$service_in" > "$service_dir/io.github.kymer0615.SprayCan.Helper.service"
say "Installed $service_dir/io.github.kymer0615.SprayCan.Helper.service"

# 4. Extension files and compiled settings schema (dev/ tools stay in the repository).
rm -rf "$ext_dst"
mkdir -p "$ext_dst"
cp -r "$ext_src"/. "$ext_dst"/
glib-compile-schemas "$ext_dst/schemas"
say "Installed the extension into $ext_dst"

# 5. Dictation holds Alt+Space; GNOME's window menu has the same default. Move it to Alt+F3 (only if unchanged).
wm=org.gnome.desktop.wm.keybindings
if [ "$(gsettings get $wm activate-window-menu 2>/dev/null)" = "['<Alt>space']" ]; then
  gsettings set $wm activate-window-menu "['<Alt>F3']"
  say "Moved GNOME's window menu from Alt+Space to Alt+F3 (Alt+Space is now dictation)"
fi

cat <<EOF

Done. Next steps:
  1. Log out and back in (GNOME on Wayland loads new extensions only at login).
  2. gnome-extensions enable $uuid
  3. Press Shift+Ctrl+J (Elements), Shift+Ctrl+K (Grid), Shift+Ctrl+L (Freestyle), Super+J (Scroll);
     hold Alt+Space to dictate.
Logs: journalctl --user -f /usr/bin/gnome-shell   (helper: journalctl --user -f | grep -i spraycan)
EOF
