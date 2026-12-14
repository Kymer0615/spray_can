// Session controller: global shortcuts, keyboard capture, generation-guarded state machine, refresh
// policy, clicks and scrolling (port of AppController + NavigationSession + RefreshPolicy).
//
// Keyboard capture: the overlay takes the stage key focus (keys then bypass Wayland clients and reach
// the overlay) instead of Main.pushModal, because a stage grab would also swallow the synthesized
// pointer events that scroll and click the app under the pointer. Window-manager shortcuts are held
// back with the `filter-keybinding` hook while a session runs.
import Clutter from 'gi://Clutter';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import * as Keys from './keys.js';
import {Dictation} from './dictation.js';
import {alphabet, assignLabels, contains, grid, scrollFraction, scrollPointerPoint} from './grid.js';
import {Helper} from './helper.js';
import {Overlay} from './overlay.js';
import {Pointer} from './pointer.js';

const MODES = ['elements', 'grid', 'freestyle', 'scroll'];
export const BINDINGS = {elements: 'elements-mode', grid: 'grid-mode', freestyle: 'freestyle-mode', scroll: 'scroll-mode'};
const RETURN_THRESHOLD = 450;   // ms; Return held this long right-clicks (ReturnPress.threshold)
const REFRESH_DELAY = 250;      // ms debounce for window changes
const TITLE_INTERVAL = 1000;    // ms between title-only refreshes
const QUEUE_LIMIT = 32;
const nowMs = () => Math.floor(GLib.get_monotonic_time() / 1000);
const rectOf = r => ({x: r.x, y: r.y, w: r.width, h: r.height});

/** "<Shift><Control>k" → "⇧Ctrl+K", for status hints. */
export function acceleratorLabel(accel) {
    if (!accel) return '';
    const mods = [];
    if (/<Shift>/i.test(accel)) mods.push('⇧');
    if (/<(Control|Ctrl|Primary)>/i.test(accel)) mods.push('Ctrl+');
    if (/<Alt>/i.test(accel)) mods.push('Alt+');
    if (/<Super>/i.test(accel)) mods.push('Super+');
    const key = accel.replace(/<[^>]+>/g, '');
    return mods.join('') + key.charAt(0).toUpperCase() + key.slice(1);
}

export class Controller {
    constructor(extension) {
        this._extension = extension;
        this._settings = extension.getSettings();
        this._mouseSettings = new Gio.Settings({schema_id: 'org.gnome.desktop.peripherals.mouse'});
        this._pointer = new Pointer();
        this._helper = new Helper();
        this._overlay = null;
        this._timers = new Map();
        this._generation = 0;
        this._active = false;
        this._mode = 'elements';
        this._phase = 'idle';
        this._targets = [];
        this._areas = [];
        this._prefix = '';
        this._hasTyped = false;
        this._deferred = [];
        this._selecting = false;
        this._selected = null;
        this._status = '';
        this._showLabels = true;
        this._inherited = 0;
        this._pressed = new Set();
        this._window = null;
        this._windowIds = [];
        this._pendingReturn = null;
        this._lastReturnUp = 0;
        this._doubleArmed = null;
        this._followMode = null;
        this._pointerBeforeScroll = null;
        this._centerIndex = 0;
        this._scanning = false;
        this.onActiveChanged = null;   // (active) => void; the top-bar icon

        for (const mode of MODES) {
            Main.wm.addKeybinding(BINDINGS[mode], this._settings, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
                Shell.ActionMode.NORMAL, () => this._onBinding(mode));
        }
        this._dictation = new Dictation(this._settings, this._helper, this._pointer);
        Main.wm.addKeybinding('dictation', this._settings, Meta.KeyBindingFlags.IGNORE_AUTOREPEAT,
            Shell.ActionMode.NORMAL, () => {
                if (!this._active && !this._forwarding) this._dictation.begin();
            });
        this._filterId = global.window_manager.connect('filter-keybinding', (wm, binding) => this._filterBinding(binding));
        global.display.connectObject('notify::focus-window', () => this._focusChanged(), this);
        global.stage.connectObject('notify::key-focus', () => this._keyFocusChanged(), this);
        Main.layoutManager.connectObject('monitors-changed', () => this._monitorsChanged(), this);
    }

    destroy() {
        this._forwarding = null;
        this.cancel();
        this._disarmDouble();
        this._clearFollow();
        for (const mode of MODES) Main.wm.removeKeybinding(BINDINGS[mode]);
        Main.wm.removeKeybinding('dictation');
        this._dictation.destroy();
        this._dictation = null;
        global.window_manager.disconnect(this._filterId);
        global.display.disconnectObject(this);
        global.stage.disconnectObject(this);
        Main.layoutManager.disconnectObject(this);
        for (const id of this._timers.values()) GLib.source_remove(id);
        this._timers.clear();
        this._overlay?.destroy();
        this._overlay = null;
        this._pointer.destroy();
        this._helper.destroy();
        this._settings = this._mouseSettings = null;
    }

    // ---- timers ----
    _later(name, ms, fn) {
        this._clear(name);
        const id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            this._timers.delete(name);
            fn();
            return GLib.SOURCE_REMOVE;
        });
        this._timers.set(name, id);
    }

    _clear(name) {
        const id = this._timers.get(name);
        if (id) GLib.source_remove(id);
        this._timers.delete(name);
    }

    // ---- keyboard capture ----
    _ensureOverlay() {
        if (this._overlay) return this._overlay;
        this._overlay = new Overlay(this._settings);
        this._overlay.keyActor.connect('key-press-event', (a, e) => this._keyPress(e));
        this._overlay.keyActor.connect('key-release-event', (a, e) => this._keyRelease(e));
        return this._overlay;
    }

    _debug(message) {
        if (this._settings.get_boolean('debug-log')) console.log(`spraycan[debug]: ${message}`);
    }

    _grabKeys() {
        this._capturing = true;
        global.stage.set_key_focus(this._overlay.keyActor);
    }

    // Only gives the keyboard back if nothing else has taken it meanwhile (a switcher, the overview).
    _releaseKeys() {
        this._capturing = false;
        if (this._overlay && global.stage.get_key_focus() === this._overlay.keyActor) global.stage.set_key_focus(null);
    }

    _keyFocusChanged() {
        if (!this._overlay) return;
        const focus = global.stage.get_key_focus();
        this._debug(`key focus -> ${focus === this._overlay.keyActor ? 'ours' : focus?.toString() ?? 'null'} capturing=${this._capturing}`);
        // A closing shell modal (menu, overview) restores the focus it found, possibly ours from an
        // ended session: never keep the keyboard outside a session.
        if (!this._capturing) {
            if (focus === this._overlay.keyActor) {
                this._later('unfocus', 0, () => {
                    if (!this._capturing && global.stage.get_key_focus() === this._overlay?.keyActor)
                        global.stage.set_key_focus(null);
                });
            }
            return;
        }
        if (focus === this._overlay.keyActor) return;
        // Dropped back to the stage (e.g. a window got focus): take it again; anything else ends the session.
        if (focus === null && !global.stage.get_grab_actor?.()) {
            this._later('regrab', 0, () => {
                if (this._capturing && global.stage.get_key_focus() === null && !global.stage.get_grab_actor?.())
                    global.stage.set_key_focus(this._overlay.keyActor);
            });
            return;
        }
        this._capturing = false;
        if (this._forwarding) this._flushForward();
        if (this._doubleArmed) this._disarmDouble();
        else this.cancel();
    }

    _filterBinding(binding) {
        if (!this._capturing) return false;
        const name = binding.get_name();
        this._debug(`filter-keybinding ${name} mods=${binding.get_modifiers()} inherited=${this._inherited}`);
        if (Object.values(BINDINGS).includes(name)) {
            // A label can itself be J/K/L: modifiers still held from activation must not re-activate.
            const mods = Keys.modifiers(global.get_pointer()[2]);
            return mods !== 0 && (mods & ~this._inherited) === 0;
        }
        // Unmodified bindings (media keys, Print) keep working without ending the session.
        if (!binding.get_modifiers()) return false;
        this._blocked = global.get_current_time();
        return true;
    }

    _onBinding(mode) {
        this._inherited = Keys.modifiers(global.get_pointer()[2]);
        this._debug(`binding ${mode} inherited=${this._inherited}`);
        this.activate(mode);
    }

    /** Starts a mode from outside a key binding (the top-bar menu). */
    start(mode) {
        this._onBinding(mode);
    }

    _notifyActive() {
        if (this._notifiedActive === this._active) return;
        this._notifiedActive = this._active;
        this.onActiveChanged?.(this._active);
    }

    _keyPress(event) {
        const key = Keys.describe(event);
        this._debug(`press code=${key.code} sym=0x${key.sym.toString(16)} text=${JSON.stringify(key.text)} mods=${key.mods} ` +
            `state=0x${event.get_state().toString(16)} inherited=${this._inherited} active=${this._active} phase=${this._phase} ` +
            `mode=${this._mode} prefix=${JSON.stringify(this._prefix)} forwarding=${!!this._forwarding} double=${!!this._doubleArmed} ` +
            `flags=${event.get_flags()} device=${event.get_source_device()?.get_device_name?.() ?? '?'}`);
        if (Keys.modifierOfKey(key.sym)) return Clutter.EVENT_STOP;
        // Compositor key repeat is flagged; tracking presses ourselves would go stale whenever the
        // keyboard focus moves between a press and its release.
        const repeated = (event.get_flags() & Clutter.EventFlags.FLAG_REPEATED) !== 0;
        this._pressed.add(key.code);
        this._inherited &= key.mods;
        const blocked = this._blocked === key.time;
        this._blocked = null;
        if (this._forwarding) {
            if (!repeated) this._forwarding.push({code: key.code, mods: key.mods, released: false});
            return Clutter.EVENT_STOP;
        }
        if (this._doubleArmed) {
            this._doubleKey(key, repeated);
            return Clutter.EVENT_STOP;
        }
        if (!this._active) return Clutter.EVENT_STOP;
        key.labelMods = key.mods & ~this._inherited;
        key.repeated = repeated;
        // Ctrl/Super shortcuts (and window-manager shortcuts) Spray Can doesn't use go to the desktop and app.
        const own = key.labelMods;
        const none = Keys.action(key, own, this._vi).type === 'none';
        if (this._settings.get_boolean('pass-through') && none && (blocked || own & (Keys.CTRL | Keys.SUPER))) {
            this._passThrough(key);
            return Clutter.EVENT_STOP;
        }
        // In scroll mode, a key that isn't a scroll key or a shortcut ends the mode and reaches the app.
        if (this._mode === 'scroll' && !(own & (Keys.CTRL | Keys.SUPER)) && !Keys.scrollKeeps(key, own)) {
            this._passThrough(key);
            return Clutter.EVENT_STOP;
        }
        this._handle(key);
        return Clutter.EVENT_STOP;
    }

    _keyRelease(event) {
        const code = event.get_key_code() - 8, sym = event.get_key_symbol();
        this._debug(`release code=${code} sym=0x${sym.toString(16)} inherited=${this._inherited}`);
        this._pressed.delete(code);
        const mod = Keys.modifierOfKey(sym);
        if (mod > 0) this._inherited &= ~mod;
        if (this._forwarding) {
            this._forwarding.forEach(k => {
                if (k.code === code) k.released = true;
            });
            if (this._forwarding.every(k => k.released)) this._flushForward();
            return Clutter.EVENT_STOP;
        }
        if (Keys.isReturn(sym) && this._active) this._returnReleased(event.get_time());
        return Clutter.EVENT_STOP;
    }

    _passThrough(key) {
        const mode = this._mode;
        this._debug(`pass-through code=${key.code} mods=${key.mods}`);
        // ⌘Tab-style switching: follow wherever focus lands, like the macOS app.
        const switching = (Keys.isTab(key.sym) || key.text === '`') && key.mods & (Keys.ALT | Keys.SUPER);
        this.cancel();
        if (switching && (mode === 'elements' || mode === 'scroll')) this._follow(mode);
        this._forward(key);
    }

    // Keys meant for the app are re-sent once released: the compositor drops a synthesized press of a
    // key that is still physically down. Until then only the keyboard is held; nothing is drawn.
    _forward(key) {
        if (!this._forwarding) {
            this._forwarding = [];
            this._overlay.catchKeys();
            this._grabKeys();
            this._later('forward', 800, () => this._flushForward());
        }
        this._forwarding.push({code: key.code, mods: key.mods, released: !this._pressed.has(key.code)});
        if (this._forwarding.every(k => k.released)) this._flushForward();
    }

    _flushForward() {
        const keys = this._forwarding ?? [];
        this._forwarding = null;
        this._clear('forward');
        this._releaseKeys();
        this._overlay?.hide();
        keys.forEach(k => this._pointer.sendKey(k.mods, k.code));
    }

    get _vi() { return this._settings.get_boolean('vi-keys'); }

    // ---- activation ----
    activate(mode) {
        if (this._forwarding) this._flushForward();
        this._clear('refresh');
        this._cancelReturn();
        this._disarmDouble();
        if (this._scanning) this._helper.cancel(this._generation);
        this._pointer.release();
        this._pointer.resetPosition();
        // Leaving or refreshing scroll mode: put the pointer back before anything else uses it.
        this._restoreScrollPointer();
        this._clearFollow();
        this._windowChanged = false;
        const win = global.display.focus_window;
        const generation = ++this._generation;
        Object.assign(this, {
            _mode: mode, _phase: 'discovering', _targets: [], _areas: [], _prefix: '', _hasTyped: false,
            _deferred: [], _selecting: false, _selected: null, _active: true, _partial: false, _ocrBusy: false,
            _scrollIndex: 0, _scrolledEarly: false, _previousG: false, _scrollUnderPointer: false,
        });
        this._notifyActive();
        const overlay = this._ensureOverlay();
        overlay.rebuild();
        overlay.setTargets([], mode);
        overlay.show();
        this._grabKeys();
        this._lastScan = nowMs();
        // Watch from the start, so changes during a scan are not missed.
        this._watchWindow(mode === 'elements' || mode === 'scroll' ? win : null);
        this._status = mode === 'freestyle' ? 'Move with arrows · Return to click' : 'Finding targets…';
        if (mode === 'scroll') this._startScrollingWindow(win);
        this._render();
        if (mode === 'grid' || mode === 'freestyle') {
            const monitors = Main.layoutManager.monitors;
            const cells = mode === 'grid' ? grid(monitors, this._settings.get_double('cell-size')) : [];
            this._publish(assignLabels(cells, alphabet(this._settings.get_string('alphabet'), this._vi)), generation);
            this._debug(`${mode}: ${this._targets.length} targets, label "${this._targets[0]?.label ?? ''}", key focus ours=${global.stage.get_key_focus() === this._overlay.keyActor}`);
            return;
        }
        if (!win) {
            this._publish([], generation);
            this._status = 'No focused window';
            this._render();
            return;
        }
        this._discover(generation, mode, win).catch(e => logError(e, 'spraycan: discovery'));
    }

    _request(generation, mode, win, shot) {
        const s = this._settings;
        const m = this._overlay.metrics;
        const request = {
            generation, mode,
            pid: win.get_pid(),
            window_title: win.get_title() ?? '',
            frame_rect: rectOf(win.get_frame_rect()),
            buffer_rect: rectOf(win.get_buffer_rect()),
            budget_ms: s.get_int('scan-budget-ms'),
            displays: Main.layoutManager.monitors.map(d => ({x: d.x, y: d.y, w: d.width, h: d.height, scale: d.geometry_scale ?? 1})),
            ocr: {enabled: false},
            labels: {
                alphabet: alphabet(s.get_string('alphabet'), this._vi),
                char_w: m.char_w, char_h: m.char_h, pad_x: m.pad_x, pad_y: m.pad_y,
                position: s.get_string('label-position'),
                color_coding: s.get_boolean('color-coding'),
                color_scheme: s.get_string('color-scheme'),
            },
        };
        if (shot) {
            request.ocr = {enabled: true, image_path: shot.path, image_rect: shot.rect, image_scale: shot.scale,
                merge_text: s.get_boolean('merge-text'), device: s.get_string('ocr-device'), model: s.get_string('ocr-model')};
        }
        return request;
    }

    _current(generation) { return this._active && this._generation === generation; }

    async _discover(generation, mode, win) {
        const started = nowMs();
        let result;
        this._scanning = true;
        try {
            result = await this._helper.scan(this._request(generation, mode, win, null));
        } catch (e) {
            if (!this._current(generation)) return;
            console.warn(`spraycan: helper scan failed: ${e.message}`);
            this._publish([], generation);
            this._status = mode === 'scroll' ? 'Helper unavailable · scrolling the window' : 'Helper unavailable · see linux/README.md';
            this._render();
            return;
        } finally {
            if (this._generation === generation) this._scanning = false;
        }
        if (!this._current(generation) || (result.generation !== undefined && result.generation !== generation)) return;
        this._partial = result.status === 'partial';
        console.log(`spraycan: scan ${mode} ${nowMs() - started} ms, status ${result.status}, targets ${result.targets?.length ?? 0}, areas ${result.areas?.length ?? 0}`);
        if (mode === 'scroll') {
            this._finishScroll(result, win, generation);
            return;
        }
        this._publish(this._labelled(result.targets ?? []), generation);
        if (result.status === 'no-app') this._status = 'App not found in accessibility · try the grid';
        if (result.status === 'error') this._status = 'Scan failed · try the grid';
        this._render();
        if (this._settings.get_boolean('ocr-enabled')) await this._readText(generation, win);
    }

    // The helper assigns labels; anything unlabelled (older helper) gets labels here.
    _labelled(targets) {
        const valid = targets.filter(t => [t.x, t.y, t.w, t.h].every(Number.isFinite));
        if (valid.every(t => t.label)) return valid;
        return assignLabels(valid, alphabet(this._settings.get_string('alphabet'), this._vi));
    }

    /** Second phase: OCR merged in, shown only if nothing was typed meanwhile. */
    async _readText(generation, win) {
        if (global.display.focus_window !== win) return;
        this._ocrBusy = true;
        this._updateStatus();
        this._render();
        let shot = null;
        try {
            shot = await this._screenshot(generation);
            if (!this._current(generation)) return;
            this._scanning = true;
            const started = nowMs();
            const result = await this._helper.scan(this._request(generation, 'elements', win, shot));
            if (!this._current(generation) || (result.generation !== undefined && result.generation !== generation)) return;
            console.log(`spraycan: OCR scan ${nowMs() - started} ms, status ${result.status}, targets ${result.targets?.length ?? 0}`);
            this._ocrBusy = false;
            if (this._hasTyped || this._prefix || this._deferred.length || this._selecting) return;
            if (result.status === 'ok' || result.status === 'partial') this._publish(this._labelled(result.targets ?? []), generation);
        } catch (e) {
            if (this._current(generation)) console.warn(`spraycan: text recognition failed: ${e.message}`);
        } finally {
            if (shot) GLib.unlink(shot.path);
            if (this._generation === generation) this._scanning = false;
            if (this._current(generation) && this._ocrBusy) {
                this._ocrBusy = false;
                this._updateStatus();
                this._render();
            }
        }
    }

    // The focused window's own image (not the screen), so the overlay never ends up in the OCR input.
    _screenshot(generation) {
        return new Promise((resolve, reject) => {
            const dir = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'spraycan']);
            GLib.mkdir_with_parents(dir, 0o700);
            const path = GLib.build_filenamev([dir, `window-${generation}.png`]);
            const file = Gio.File.new_for_path(path);
            const stream = file.replace(null, false, Gio.FileCreateFlags.PRIVATE, null);
            const shooter = new Shell.Screenshot();
            shooter.screenshot_window(true, false, stream, (o, res) => {
                try {
                    const [, area] = shooter.screenshot_window_finish(res);
                    stream.close(null);
                    const [, width] = GdkPixbuf.Pixbuf.get_file_info(path);
                    const rect = {x: area.x, y: area.y, w: area.width, h: area.height};
                    resolve({path, rect, scale: rect.w > 0 && width > 0 ? width / rect.w : 1});
                } catch (e) {
                    try {
                        stream.close(null);
                    } catch {}
                    GLib.unlink(path);
                    reject(e);
                }
            });
        });
    }

    _publish(targets, generation) {
        if (generation !== this._generation || this._phase === 'idle') return;
        // Once a user types, late results may not reassign a label.
        if (this._phase !== 'discovering' && this._hasTyped) return;
        this._targets = targets;
        this._phase = 'ready';
        this._overlay.setTargets(this._mode === 'scroll' ? [] : targets, this._mode);
        this._updateStatus();
        this._render();
        this._drain();
    }

    cancel() {
        if (this._active) this._debug(`cancel from ${new Error().stack.split('\n').slice(1, 3).map(l => l.trim()).join(' <- ')}`);
        this._clearFollow();
        this._windowChanged = false;
        this._cancelReturn();
        this._clear('refresh');
        if (this._scanning) this._helper.cancel(this._generation);
        this._scanning = false;
        this._generation++;
        Object.assign(this, {_phase: 'idle', _targets: [], _areas: [], _prefix: '', _hasTyped: false, _deferred: [],
            _selecting: false, _active: false, _selected: null});
        this._pointer.release();
        this._pointer.resetPosition();
        this._releaseKeys();
        this._overlay?.hide();
        this._unwatchWindow();
        this._restoreScrollPointer();
        this._notifyActive();
    }

    _updateStatus() {
        const s = this._settings;
        const grid = acceleratorLabel(s.get_strv('grid-mode')[0]);
        const freestyle = acceleratorLabel(s.get_strv('freestyle-mode')[0]);
        let status;
        if (this._mode === 'freestyle') {
            status = 'Move with arrows · Return to click';
        } else if (this._mode === 'scroll') {
            status = !this._areas.length ? `No scroll areas · ${freestyle} for pointer scrolling`
                : this._scrollUnderPointer ? 'Scrolling under the pointer · HJKL scroll · Tab moves to content'
                    : 'HJKL scroll · Tab changes area · Esc exits';
        } else if (this._mode === 'grid') {
            status = `${this._targets.length} cells · Type a label · Return clicks`;
        } else {
            status = this._targets.length ? `${this._targets.length} targets · Type a label · Return clicks`
                : `No targets found · ${grid} opens the grid`;
            if (this._partial) status += ' · Partial scan';
            if (this._ocrBusy) status += ' · Reading text…';
        }
        if (this._windowChanged) status = `Window changed · ${status}`;
        this._status = status;
    }

    _render() {
        if (!this._active || !this._overlay) return;
        this._overlay.update({prefix: this._prefix, selected: this._selected, status: this._status,
            pointer: this._pointer.point, showLabels: this._showLabels});
    }

    // ---- keys during a session ----
    _handle(key) {
        const isLetter = /^[a-z]$/.test(key.text);
        const act = Keys.action(key, isLetter ? key.labelMods : key.mods, this._vi);
        this._debug(`handle labelMods=${key.labelMods} action=${JSON.stringify(act)} targets=${this._targets.length}`);
        if (act.type === 'hide' || act.type === 'settings') {
            this.cancel();
            if (act.type === 'settings') this._extension.openPreferences();
            return;
        }
        if (act.type === 'escape' || (this._mode === 'scroll' && key.text === '[' && key.labelMods === Keys.CTRL)) {
            if (this._deferred.length) {
                this._deferred = [];
                this._status = 'Input cleared';
                this._render();
            } else if (this._prefix) {
                this._prefix = '';
                this._updateStatus();
                this._render();
            } else {
                this.cancel();
            }
            return;
        }
        if (this._mode === 'scroll' && this._phase === 'discovering' && this._areas.length) {
            this._scrolledEarly = true;
            this._handleScroll(key);
            return;
        }
        if (this._phase === 'discovering' || this._selecting) {
            if (this._deferred.length < QUEUE_LIMIT) {
                this._deferred.push(key);
            } else {
                this._status = 'Input queue full · Esc clears';
                this._render();
            }
            return;
        }
        if (this._mode === 'scroll') {
            this._handleScroll(key);
            return;
        }
        // Inherited activation modifiers affect labels only, never modified click actions.
        const labelAction = Keys.action(key, key.labelMods, this._vi);
        if (this._mode !== 'freestyle' && labelAction.type === 'label') {
            if (!key.repeated) this._type(labelAction.char);
            this._render();
            return;
        }
        switch (act.type) {
        case 'click':
            if (act.button === 1 && key.mods === 0 && !this._pointer.holding && this._settings.get_boolean('hold-return-right-click'))
                this._pressReturn(key);
            else
                this._performClick(act.button, 1, key.mods);
            break;
        case 'doubleClick':
            this._performClick(1, 2, key.mods);
            break;
        case 'hold':
            // Space or = presses and holds; labels stay, so the next label drags. Pressing again drops.
            if (key.repeated) break;
            if (this._pointer.holding) {
                this._performClick(1, 1, 0);
            } else {
                this._pointer.hold();
                this._status = 'Holding · Type a label to drag · Space or Return drops';
                this._render();
            }
            break;
        case 'backspace':
            this._prefix = this._prefix.slice(0, -1);
            this._render();
            break;
        case 'move': {
            const step = this._settings.get_double('cell-size') / (act.full ? 1 : 6);
            const p = this._pointer.point;
            this._move(p.x + act.x * step, p.y + act.y * step);
            break;
        }
        case 'edge': {
            const m = this._monitorAtPointer(), p = this._pointer.point;
            this._move(act.x === 0 ? p.x : act.x < 0 ? m.x + 1 : m.x + m.width - 1,
                act.y === 0 ? p.y : act.y < 0 ? m.y + 1 : m.y + m.height - 1);
            break;
        }
        case 'center': {
            const m = this._monitorAtPointer();
            const points = [[m.x + m.width / 2, m.y + m.height / 2], [m.x + 1, m.y + 1], [m.x + m.width - 1, m.y + 1],
                [m.x + m.width - 1, m.y + m.height - 1], [m.x + 1, m.y + m.height - 1]];
            const [x, y] = points[this._centerIndex++ % points.length];
            this._move(x, y);
            break;
        }
        case 'scroll':
            this._pointer.scroll(act.x * 40, act.y * 40, this._scrollFraction);
            if (this._mode === 'elements') this._scheduleRefresh('elements');
            break;
        case 'toggleLines':
            this._settings.set_boolean('show-grid-lines', !this._settings.get_boolean('show-grid-lines'));
            this._render();
            break;
        case 'toggleLabels':
            this._showLabels = !this._showLabels;
            this._render();
            break;
        case 'cellSize':
            this._settings.set_double('cell-size', Math.min(240, Math.max(32, this._settings.get_double('cell-size') + act.direction * 12)));
            if (this._mode === 'grid') this.activate('grid');
            break;
        case 'contrast':
            this._settings.set_double('label-opacity', Math.min(1, Math.max(0.4, this._settings.get_double('label-opacity') + act.direction * 0.05)));
            this._overlay.setTargets(this._mode === 'scroll' ? [] : this._targets, this._mode);
            this._render();
            break;
        }
    }

    get _scrollFraction() { return scrollFraction(this._settings.get_double('scroll-smoothness')); }

    _type(char) {
        this._hasTyped = true;
        const next = this._prefix + char;
        const matches = this._targets.filter(t => t.label?.startsWith(next));
        if (!matches.length) {
            this._status = 'No matching label · Esc clears your input';
            return;
        }
        const exact = matches.find(t => t.label === next);
        if (exact) {
            this._prefix = '';
            this._select(exact);
            return;
        }
        this._prefix = next;
        this._updateStatus();
    }

    _select(target) {
        this._selected = {x: target.x, y: target.y, w: target.w, h: target.h};
        const c = target.click ?? {x: target.x + target.w / 2, y: target.y + target.h / 2};
        this._pointer.move(c.x, c.y);
        this._status = this._pointer.holding ? 'Holding · Type a label to drag · Space or Return drops'
            : target.kind === 'ocr' ? 'Text location · Return clicks here' : 'Target selected · Return clicks · = starts dragging';
        this._render();
        if (this._settings.get_boolean('instant-click') && !this._pointer.holding) this._performClick(1, 1, 0);
        else this._drain();
    }

    _monitorAtPointer() {
        const p = this._pointer.point, monitors = Main.layoutManager.monitors;
        return monitors.find(m => contains({x: m.x, y: m.y, w: m.width, h: m.height}, p.x, p.y)) ?? Main.layoutManager.primaryMonitor;
    }

    // Clamps at the current monitor's edge when the destination is outside every monitor.
    _move(x, y) {
        this._selected = null;
        const inside = Main.layoutManager.monitors.some(m => contains({x: m.x, y: m.y, w: m.width, h: m.height}, x, y));
        if (!inside) {
            const m = this._monitorAtPointer();
            x = Math.min(Math.max(x, m.x), m.x + m.width - 1);
            y = Math.min(Math.max(y, m.y), m.y + m.height - 1);
        }
        this._pointer.move(x, y);
        this._render();
    }

    // ---- clicks ----
    /** Return clicks on release; held past the threshold it right-clicks without waiting for release. */
    _pressReturn(key) {
        if (key.repeated || this._pendingReturn) return;
        // Already released (queued during discovery): decide from the measured hold.
        if (this._lastReturnUp >= key.time) {
            this._performClick(this._lastReturnUp - key.time >= RETURN_THRESHOLD ? 3 : 1, 1, 0);
            return;
        }
        this._pendingReturn = {down: key.time};
        this._later('return', Math.max(0, RETURN_THRESHOLD - (nowMs() - key.time)), () => {
            if (!this._pendingReturn) return;
            this._pendingReturn = null;
            this._performClick(3, 1, 0);
        });
    }

    _returnReleased(time) {
        this._lastReturnUp = time;
        const pending = this._pendingReturn;
        if (!pending) return;
        this._cancelReturn();
        this._performClick(time - pending.down >= RETURN_THRESHOLD ? 3 : 1, 1, 0);
    }

    _cancelReturn() {
        this._pendingReturn = null;
        this._clear('return');
    }

    _performClick(button, count, mods) {
        const generation = this._generation;
        // A plain single left click (not a drop) can become a double-click with a second Return.
        const doubleable = button === 1 && count === 1 && !mods && !this._pointer.holding &&
            this._settings.get_boolean('return-twice-double-click');
        const point = this._pointer.point;
        // Hide the overlay and give the keyboard back before clicking; the target app keeps focus.
        this._selecting = true;
        this._overlay.hide();
        this._releaseKeys();
        this._pointer.click(button, count, () => {
            if (generation !== this._generation) return;
            this.cancel();
            if (doubleable) this._armDoubleClick(point);
        });
    }

    // After a Return click a second Return within the double-click time double-clicks; any other key
    // goes to the app. The keyboard is held only for that short window.
    _armDoubleClick(point) {
        const interval = this._mouseSettings.get_int('double-click') || 400;
        this._doubleArmed = {point, until: nowMs() + interval};
        this._overlay.catchKeys();
        this._grabKeys();
        this._later('double', interval, () => this._disarmDouble());
    }

    _disarmDouble() {
        if (!this._doubleArmed) return;
        this._doubleArmed = null;
        this._clear('double');
        this._releaseKeys();
        this._overlay?.hide();
    }

    _doubleKey(key, repeated) {
        const armed = this._doubleArmed;
        this._disarmDouble();
        if (!repeated && Keys.isReturn(key.sym) && key.mods === 0 && nowMs() <= armed.until) {
            this._pointer.move(armed.point.x, armed.point.y);
            this._pointer.resetPosition();
            this._pointer.click(1, 1, null);
        } else {
            this._forward(key);
        }
    }

    _drain() {
        while (this._active && !this._selecting && this._phase === 'ready' && this._deferred.length)
            this._handle(this._deferred.shift());
    }

    // ---- refresh policy ----
    _watchWindow(win) {
        this._unwatchWindow();
        if (!win) return;
        this._window = win;
        this._windowIds = [
            win.connect('position-changed', () => this._targetChanged('structural')),
            win.connect('size-changed', () => this._targetChanged('structural')),
            win.connect('unmanaged', () => {
                this._unwatchWindow();
                this._targetChanged('structural');
            }),
            win.connect('notify::title', () => this._targetChanged('title')),
        ];
    }

    _unwatchWindow() {
        this._windowIds.forEach(id => this._window.disconnect(id));
        this._windowIds = [];
        this._window = null;
    }

    _focusChanged() {
        if (this._followMode && !this._active) {
            this._resumeFollow(150);
            return;
        }
        if (this._active && global.display.focus_window !== this._window) this._targetChanged('structural');
    }

    /** The target window changed while a session was active (port of RefreshPolicy.decide). */
    _targetChanged(trigger) {
        if (!this._active) return;
        // A drag cannot follow a different window safely.
        if (this._pointer.holding) {
            this.cancel();
            return;
        }
        if (this._selecting || this._mode === 'grid' || this._mode === 'freestyle') return;
        const typing = this._prefix || this._deferred.length;
        if (trigger === 'title' && (typing || nowMs() - this._lastScan < TITLE_INTERVAL)) return;
        this._windowChanged = true;
        this._scheduleRefresh(this._mode);
    }

    /** Debounced re-scan of the focused window; a partly typed label is discarded. */
    _scheduleRefresh(mode) {
        if ((mode !== 'elements' && mode !== 'scroll') || this._pointer.holding) return;
        this._selected = null;
        this._later('refresh', REFRESH_DELAY, () => {
            if (!this._active || this._selecting || this._pointer.holding) return;
            const notice = this._windowChanged;
            this.activate(mode);
            this._windowChanged = notice;
            this._updateStatus();
            this._render();
        });
    }

    _follow(mode) {
        this._followMode = mode;
        // Abandon the follow if no switch completes, so labels never appear unexpectedly later.
        this._later('follow-expiry', 8000, () => this._clearFollow());
    }

    _clearFollow() {
        this._followMode = null;
        this._clear('follow');
        this._clear('follow-expiry');
    }

    _resumeFollow(delay) {
        this._later('follow', delay, () => {
            const mode = this._followMode;
            if (!mode || this._active) return;
            // Wait for the switcher to close and its modifiers to be released.
            const mods = Keys.modifiers(global.get_pointer()[2]);
            if (Main.actionMode !== Shell.ActionMode.NORMAL || mods & (Keys.ALT | Keys.SUPER | Keys.CTRL)) {
                this._resumeFollow(100);
                return;
            }
            this._clearFollow();
            this._inherited = 0;
            this.activate(mode);
            this._windowChanged = true;
            this._updateStatus();
            this._render();
        });
    }

    _monitorsChanged() {
        this.cancel();
        this._disarmDouble();
        this._overlay?.destroy();
        this._overlay = null;
    }

    // ---- scroll mode ----
    /** Scroll the focused window at once; the scan only finds the areas Tab moves between. */
    _startScrollingWindow(win) {
        this._areas = win ? [{id: 'scroll-0', ...rectOf(win.get_frame_rect())}] : [];
        const p = this._pointer.point;
        this._scrollUnderPointer = (this._areas.length && contains(this._areas[0], p.x, p.y)) ||
            this._settings.get_string('scroll-pointer') === 'stay';
        this._updateStatus();
        this._focusScrollArea();
    }

    _finishScroll(result, win, generation) {
        let areas = (result.areas ?? []).filter(a => a.w > 40 && a.h > 40);
        this._scrollUnderPointer = false;
        if (!areas.length) {
            // No accessible scroll areas: scroll the window, under the pointer when it is already there.
            const frame = rectOf(win.get_frame_rect());
            areas = [{id: 'scroll-0', ...frame}];
            const p = this._pointer.point;
            this._scrollUnderPointer = contains(frame, p.x, p.y);
        }
        // "Don't move" scrolls wherever the pointer already is; Tab still moves it into an area.
        if (this._settings.get_string('scroll-pointer') === 'stay' || this._scrolledEarly) this._scrollUnderPointer = true;
        this._areas = areas;
        this._scrollIndex = 0;
        this._publish(areas, generation);
        this._focusScrollArea();
    }

    _focusScrollArea() {
        if (!this._areas.length) return;
        if (this._scrollUnderPointer) {
            this._selected = null;
            this._render();
            return;
        }
        const area = this._areas[this._scrollIndex % this._areas.length];
        this._selected = {x: area.x, y: area.y, w: area.w, h: area.h};
        // Scroll events go wherever the pointer is, so it must be inside the area.
        const placement = this._settings.get_string('scroll-pointer');
        const point = scrollPointerPoint(placement === 'stay' ? 'right-edge' : placement, area);
        if (point) {
            this._pointerBeforeScroll ??= this._pointer.point;
            this._pointer.move(point.x, point.y);
        }
        this._render();
    }

    _restoreScrollPointer() {
        const p = this._pointerBeforeScroll;
        if (!p) return;
        this._pointerBeforeScroll = null;
        this._pointer.move(p.x, p.y);
        this._pointer.resetPosition();
    }

    _handleScroll(key) {
        if (!this._areas.length) return;
        if (Keys.isTab(key.sym)) {
            // The first Tab after scrolling under the pointer moves to the first area.
            if (this._scrollUnderPointer) {
                this._scrollUnderPointer = false;
                this._scrollIndex = 0;
            } else {
                const n = this._areas.length;
                this._scrollIndex = (this._scrollIndex + (key.mods & Keys.SHIFT ? n - 1 : 1)) % n;
            }
            this._previousG = false;
            this._updateStatus();
            this._focusScrollArea();
            return;
        }
        const frame = this._areas[this._scrollIndex % this._areas.length];
        const c = Keys.scrollLetter(key.sym) ?? key.text;
        const half = (key.mods & Keys.SHIFT) !== 0;
        const dx = half ? Math.round(frame.w / 2) : 55, dy = half ? Math.round(frame.h / 2) : 55;
        const f = this._scrollFraction;
        switch (c) {
        case 'h': this._pointer.scroll(-dx, 0, f); break;
        case 'l': this._pointer.scroll(dx, 0, f); break;
        case 'j': this._pointer.scroll(0, dy, f); break;
        case 'k': this._pointer.scroll(0, -dy, f); break;
        case 'd': this._pointer.scroll(0, Math.round(frame.h / 2), f); break;
        case 'u': this._pointer.scroll(0, -Math.round(frame.h / 2), f); break;
        case 'g':
            if (half) {
                this._pointer.scroll(0, 100000, f, true);
            } else if (this._previousG) {
                this._pointer.scroll(0, -100000, f, true);
            } else {
                this._previousG = true;
                return;
            }
            break;
        }
        this._previousG = false;
    }

    /** Dev-only snapshot (SPRAYCAN_DEV=1): no element names. */
    debugState() {
        const [x, y] = global.get_pointer();
        return {
            active: this._active, mode: this._mode, phase: this._phase, generation: this._generation,
            prefix: this._prefix, status: this._status, holding: this._pointer.holding,
            capturing: this._capturing ?? false, keyFocusOurs: !!this._overlay && global.stage.get_key_focus() === this._overlay.keyActor,
            doubleArmed: !!this._doubleArmed, dictation: this._dictation?._state, pointer: {x, y}, selected: this._selected, areas: this._areas.length,
            targets: this._targets.length,
            sample: this._targets.slice(0, 1000).map(t => ({id: t.id, label: t.label, click: t.click, kind: t.kind})),
        };
    }
}
