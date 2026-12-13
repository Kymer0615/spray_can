// Development-only D-Bus hooks (loaded only with SPRAYCAN_DEV=1 in gnome-shell's environment):
// synthesize keys through a separate virtual keyboard and read the session state, for testing in an
// isolated headless shell. Also switches that shell to unsafe mode so org.gnome.Shell.Eval and
// org.gnome.Shell.Screenshot accept calls from test scripts.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

const XML = `<node><interface name="io.github.kymer0615.SprayCan.Dev1">
  <method name="Key"><arg type="s" direction="in" name="accel"/></method>
  <method name="KeyDown"><arg type="s" direction="in" name="accel"/></method>
  <method name="KeyUp"><arg type="s" direction="in" name="accel"/></method>
  <method name="State"><arg type="s" direction="out"/></method>
</interface></node>`;

const MODS = {shift: 'Shift_L', control: 'Control_L', ctrl: 'Control_L', primary: 'Control_L', alt: 'Alt_L', super: 'Super_L'};

function parse(accel) {
    const mods = [...accel.matchAll(/<(\w+)>/g)].map(m => Clutter[`KEY_${MODS[m[1].toLowerCase()]}`]);
    const name = accel.replace(/<[^>]+>/g, '');
    const sym = Clutter[`KEY_${name}`];
    if (sym === undefined) throw new Error(`unknown key ${name}`);
    return {mods, sym};
}

export class DevService {
    constructor(controller) {
        this._controller = controller;
        const seat = (global.stage.context?.get_backend?.() ?? Clutter.get_default_backend()).get_default_seat();
        this._keyboard = seat.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        this._object = Gio.DBusExportedObject.wrapJSObject(XML, this);
        this._object.export(Gio.DBus.session, '/io/github/kymer0615/SprayCan/Dev');
        this._nameId = Gio.bus_own_name_on_connection(Gio.DBus.session, 'io.github.kymer0615.SprayCan.Dev', 0, null, null);
        global.context.unsafe_mode = true;
        console.log('spraycan: dev service on the session bus');
    }

    _send(sym, state) {
        this._keyboard.notify_keyval(GLib.get_monotonic_time(), sym, state);
    }

    Key(accel) {
        const {mods, sym} = parse(accel);
        mods.forEach(m => this._send(m, Clutter.KeyState.PRESSED));
        this._send(sym, Clutter.KeyState.PRESSED);
        this._send(sym, Clutter.KeyState.RELEASED);
        mods.reverse().forEach(m => this._send(m, Clutter.KeyState.RELEASED));
    }

    KeyDown(accel) {
        const {mods, sym} = parse(accel);
        mods.forEach(m => this._send(m, Clutter.KeyState.PRESSED));
        this._send(sym, Clutter.KeyState.PRESSED);
    }

    KeyUp(accel) {
        const {mods, sym} = parse(accel);
        this._send(sym, Clutter.KeyState.RELEASED);
        mods.reverse().forEach(m => this._send(m, Clutter.KeyState.RELEASED));
    }

    State() {
        return JSON.stringify(this._controller.debugState());
    }

    destroy() {
        Gio.bus_unown_name(this._nameId);
        this._object.unexport();
        this._keyboard.run_dispose();
        // unsafe_mode stays on: this only ever runs in a disposable test shell.
    }
}
