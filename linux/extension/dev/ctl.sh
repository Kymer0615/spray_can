#!/usr/bin/env bash
# Test controls for the isolated shell: ctl.sh <tmpdir> key|down|up <accel> | state | eval <js> | shot <png>
t=${1:?tmpdir}; cmd=$2; shift 2
run() { "$(dirname "$0")/env.sh" "$t" "$@"; }
dev() { run gdbus call --session -d io.github.kymer0615.SprayCan.Dev -o /io/github/kymer0615/SprayCan/Dev -m "io.github.kymer0615.SprayCan.Dev1.$1" "${@:2}"; }
case $cmd in
  key) dev Key "$1" >/dev/null ;;
  down) dev KeyDown "$1" >/dev/null ;;
  up) dev KeyUp "$1" >/dev/null ;;
  state) dev State | sed -e "s/^('//" -e "s/',)$//" ;;
  eval) run gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell -m org.gnome.Shell.Eval "$1" ;;
  shot) run gdbus call --session -d org.gnome.Shell -o /org/gnome/Shell/Screenshot -m org.gnome.Shell.Screenshot.Screenshot true false "$1" ;;
esac
