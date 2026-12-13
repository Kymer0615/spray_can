#!/usr/bin/env bash
# Removes the per-user Spray Can install. Settings are kept unless --purge is given.
set -euo pipefail

uuid=spraycan@kymer0615.github.io
data=${XDG_DATA_HOME:-$HOME/.local/share}

# Disabling is harmless when the shell isn't reachable (e.g. over SSH without a session bus).
gnome-extensions disable "$uuid" 2>/dev/null || true
rm -rf "$data/gnome-shell/extensions/$uuid"
rm -f "$data/dbus-1/services/io.github.kymer0615.SprayCan.Helper.service"
rm -rf "$data/spray-can"
rm -rf "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/spraycan"
if [ "${1:-}" = "--purge" ]; then
    dconf reset -f /org/gnome/shell/extensions/spraycan/ 2>/dev/null || true
    echo "Settings removed."
fi
echo "Spray Can removed. A running helper exits at logout; log out and back in to unload the extension."
