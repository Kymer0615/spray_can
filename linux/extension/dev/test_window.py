#!/usr/bin/env python3
"""GTK 4 test window for the isolated test shell: logs clicks (button, press count, window
coordinates), scroll position and typed text to stdout so tests can check what reached the app."""
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402


def log(*args):
    print(*args, flush=True)


def activate(app):
    win = Gtk.ApplicationWindow(application=app, title="Spray Can test window")
    win.set_default_size(900, 700)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    entry = Gtk.Entry()
    entry.connect("changed", lambda e: log(f"text {e.get_text()!r}"))
    box.append(entry)
    scroller = Gtk.ScrolledWindow(vexpand=True)
    listbox = Gtk.ListBox()
    for i in range(300):
        listbox.append(Gtk.Label(label=f"Row {i}", xalign=0))
    scroller.set_child(listbox)
    scroller.get_vadjustment().connect("value-changed", lambda a: log(f"scroll {a.get_value():.0f}"))
    box.append(scroller)
    win.set_child(box)
    click = Gtk.GestureClick(button=0)
    click.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    click.connect("pressed", lambda g, n, x, y: log(f"click button={g.get_current_button()} n={n} x={x:.0f} y={y:.0f}"))
    win.add_controller(click)
    keys = Gtk.EventControllerKey()
    keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    keys.connect("key-pressed", lambda c, val, code, state: log(f"key {Gdk.keyval_name(val)} state={int(state)}") and False)
    win.add_controller(keys)
    win.present()
    log("window ready")


app = Gtk.Application(application_id="io.github.kymer0615.SprayCan.TestWindow")
app.connect("activate", activate)
sys.exit(app.run([]))
