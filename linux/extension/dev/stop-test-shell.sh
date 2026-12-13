#!/usr/bin/env bash
# Stops every process started inside the isolated test shell (matched by its private XDG_RUNTIME_DIR).
t=${1:?tmpdir}
for p in /proc/[0-9]*; do
  [ -r "$p/environ" ] || continue
  if { tr '\0' '\n' < "$p/environ"; } 2>/dev/null | grep -qx "XDG_RUNTIME_DIR=$t/run"; then kill "${p#/proc/}" 2>/dev/null; fi
done
sleep 1
fusermount3 -u "$t/run/doc" 2>/dev/null; fusermount3 -u "$t/run/gvfs" 2>/dev/null
true
