#!/usr/bin/env bash
# Runs a command inside the isolated test shell's environment: env.sh <tmpdir> <command...>
t=${1:?tmpdir}; shift
export XDG_RUNTIME_DIR="$t/run" XDG_CONFIG_HOME="$t/config" XDG_DATA_HOME="$t/data" XDG_CACHE_HOME="$t/cache"
export DBUS_SESSION_BUS_ADDRESS=$(cat "$t/bus") WAYLAND_DISPLAY=wayland-0 GDK_BACKEND=wayland
unset DISPLAY XDG_SESSION_ID
exec "$@"
