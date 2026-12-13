#!/usr/bin/env bash
# Isolated headless GNOME Shell for testing the extension from the working tree.
# Private D-Bus, XDG dirs and runtime dir: nothing touches the live session.
# Usage: run-test-shell.sh <tmpdir>   (writes <tmpdir>/bus with the private bus address)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
ext="$here/../spraycan@kymer0615.github.io"
uuid=spraycan@kymer0615.github.io
t=${1:?tmpdir}
if [ -z "${SPRAYCAN_INNER:-}" ]; then
  mkdir -p "$t"/{run,config,data,cache}; chmod 700 "$t/run"
  export XDG_RUNTIME_DIR="$t/run" XDG_CONFIG_HOME="$t/config" XDG_DATA_HOME="$t/data" XDG_CACHE_HOME="$t/cache"
  unset WAYLAND_DISPLAY DISPLAY DBUS_SESSION_BUS_ADDRESS XDG_SESSION_ID XDG_SEAT XDG_VTNR
  SPRAYCAN_INNER=1 exec dbus-run-session -- "$0" "$t"
fi
echo "$DBUS_SESSION_BUS_ADDRESS" > "$t/bus"
mkdir -p "$XDG_DATA_HOME/gnome-shell/extensions"
cp -r "$ext" "$XDG_DATA_HOME/gnome-shell/extensions/$uuid"
glib-compile-schemas "$XDG_DATA_HOME/gnome-shell/extensions/$uuid/schemas"
gsettings set org.gnome.shell enabled-extensions "['$uuid']"
gsettings set org.gnome.shell disable-extension-version-validation true
if [ -n "${SPRAYCAN_REAL_HELPER:-}" ]; then   # integration: the real helper from linux/helper
  PYTHONPATH="$here/../../helper" "${SPRAYCAN_VENV:-$HOME/.local/share/spray-can/venv}/bin/python" -m spraycan_helper > "$t/mock.log" 2>&1 &
else
  python3 "$here/mock_helper.py" > "$t/mock.log" 2>&1 &
fi
export SPRAYCAN_DEV=1
exec gnome-shell --headless --wayland --no-x11 --virtual-monitor "${SPRAYCAN_MONITOR:-1920x1080}" > "$t/shell.log" 2>&1
