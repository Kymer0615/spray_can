#!/usr/bin/env bash
# (Re)starts the isolated test shell with the working-tree extension, the mock helper and a GTK test window.
t=${1:?tmpdir}; d=$(cd "$(dirname "$0")" && pwd)
"$d/stop-test-shell.sh" "$t"; rm -rf "$t"
setsid "$d/run-test-shell.sh" "$t" > /dev/null 2>&1 < /dev/null &
for _ in $(seq 50); do [ -S "$t/run/wayland-0" ] && grep -q "GNOME Shell started" "$t/shell.log" 2>/dev/null && break; sleep 0.2; done
if [ -z "${SPRAYCAN_NO_WINDOW:-}" ]; then
  setsid "$d/env.sh" "$t" python3 "$d/test_window.py" > "$t/win.log" 2>&1 < /dev/null &
  sleep 2
fi
"$d/ctl.sh" "$t" eval 'Main.overview.hide(); "ok"' > /dev/null
sleep 1
