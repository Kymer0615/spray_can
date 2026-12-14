// Push-to-talk dictation: hold the shortcut (⌥Space by default), speak, release. The helper records the
// default microphone and transcribes locally; the text is pasted into the window that had focus.
//
// The shortcut's keys are released while the keyboard focus is ours (a hidden actor), so their releases
// end the recording and nothing leaks into the app. The text goes in through the clipboard and the
// app's paste key (Ctrl+Shift+V in terminals, Ctrl+V elsewhere); the previous clipboard text comes back
// afterwards.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import * as Keys from './keys.js';

const KEY_V = 47, KEY_SPACE = 57;
const MAX_MS = 120000;
const TERMINALS = /ghostty|terminal|kitty|alacritty|konsole|xterm|urxvt|wezterm|tilix|terminator|foot|kgx|console|ptyxis|blackbox|rio|warp|tabby|hyper/i;

export class Dictation {
    constructor(settings, helper, pointer) {
        this._settings = settings;
        this._helper = helper;
        this._pointer = pointer;
        this._state = 'idle';          // idle → recording → transcribing → idle
        this._timers = new Map();
        this._actor = new St.Widget({width: 0, height: 0, reactive: true, can_focus: true, opacity: 0});
        Main.layoutManager.uiGroup.add_child(this._actor);
        this._actor.connect('key-press-event', (a, e) => this._keyPress(e));
        this._actor.connect('key-release-event', (a, e) => this._keyRelease(e));
        this._pill = new St.BoxLayout({style_class: 'spraycan-dictation', visible: false, reactive: false});
        this._dot = new St.Label({style_class: 'spraycan-dictation-dot', text: '●', y_align: Clutter.ActorAlign.CENTER});
        this._label = new St.Label({style_class: 'spraycan-dictation-label', y_align: Clutter.ActorAlign.CENTER});
        this._pill.add_child(this._dot);
        this._pill.add_child(this._label);
        Main.layoutManager.addTopChrome(this._pill);
    }

    get busy() { return this._state !== 'idle'; }

    // ---- shortcut ----
    /** The shortcut was pressed. Starts recording; the release of its keys stops it. */
    begin() {
        if (this._state !== 'idle') return;
        this._state = 'recording';
        this._window = global.display.focus_window;
        this._startedAt = GLib.get_monotonic_time();
        this._sawRelease = false;
        global.stage.set_key_focus(this._actor);
        this._show('Listening… release to type · Esc cancels', true);
        this._helper.dictateStart(this._options()).then(r => {
            if (r.status === 'unavailable') this._fail('Dictation unavailable · re-run install.sh');
        }).catch(e => this._fail(`Helper unavailable: ${e.message}`));
        // Fallback when a release never reaches us (focus taken by a shell popup, key released elsewhere).
        this._every('watch', 100, () => {
            if (this._state !== 'recording') return GLib.SOURCE_REMOVE;
            const mods = Keys.modifiers(global.get_pointer()[2]);
            const elapsed = (GLib.get_monotonic_time() - this._startedAt) / 1000;
            if (elapsed > MAX_MS || (global.stage.get_key_focus() !== this._actor && !(mods & Keys.ALT))) {
                this._timers.delete('watch');
                this._finish(false);
                return GLib.SOURCE_REMOVE;
            }
            return GLib.SOURCE_CONTINUE;
        });
    }

    _options(extra = {}) {
        const s = this._settings;
        return {language: s.get_string('dictation-language'), model: s.get_string('dictation-model'), ...extra};
    }

    _keyPress(event) {
        if (this._state !== 'recording') return Clutter.EVENT_STOP;
        if (Keys.isEscape(event.get_key_symbol())) this._finish(true);
        return Clutter.EVENT_STOP;
    }

    _keyRelease(event) {
        if (this._state !== 'recording') return Clutter.EVENT_STOP;
        const code = event.get_key_code() - 8;
        // Space or Alt (the shortcut's keys by default) or any modifier: letting go ends the recording.
        if (code === KEY_SPACE || Keys.modifierOfKey(event.get_key_symbol()) > 0) this._finish(false);
        return Clutter.EVENT_STOP;
    }

    // ---- stop, transcribe, paste ----
    async _finish(cancel) {
        if (this._state !== 'recording') return;
        this._state = 'transcribing';
        this._clear('watch');
        if (global.stage.get_key_focus() === this._actor) global.stage.set_key_focus(null);
        if (cancel) this._hide();
        else this._show('Transcribing…', false);
        let result;
        try {
            result = await this._helper.dictateStop(this._options({cancel}));
        } catch (e) {
            this._fail(`Dictation failed: ${e.message}`);
            return;
        }
        if (this._state !== 'transcribing') return;
        console.log(`spraycan: dictation ${result.status}, ${result.seconds ?? 0} s, ${result.language ?? '-'}, ${result.timing_ms?.transcribe ?? 0} ms`);
        if (result.status !== 'ok' || !result.text) {
            this._state = 'idle';
            if (result.status === 'empty') this._flash('No speech recognized');
            else if (result.status === 'error' || result.status === 'unavailable') this._flash(`Dictation failed: ${result.message ?? result.status}`);
            else this._hide();
            return;
        }
        await this._paste(result.text);
        this._state = 'idle';
        this._hide();
    }

    async _paste(text) {
        // Synthesized Ctrl+V while a real modifier is still down would become another shortcut.
        for (let i = 0; i < 30 && Keys.modifiers(global.get_pointer()[2]); i++) await this._sleep(50);
        const clipboard = St.Clipboard.get_default();
        const previous = await new Promise(resolve => clipboard.get_text(St.ClipboardType.CLIPBOARD, (c, t) => resolve(t)));
        clipboard.set_text(St.ClipboardType.CLIPBOARD, text);
        await this._sleep(40);
        const win = global.display.focus_window ?? this._window;
        const id = `${win?.get_wm_class() ?? ''} ${win?.get_gtk_application_id?.() ?? ''} ${win?.get_sandboxed_app_id?.() ?? ''}`;
        const paste = this._settings.get_string('dictation-paste');
        const terminal = paste === 'ctrl-shift-v' || (paste === 'auto' && TERMINALS.test(id));
        this._pointer.sendKey(terminal ? Keys.CTRL | Keys.SHIFT : Keys.CTRL, KEY_V);
        // Put the previous clipboard text back once the app has read ours (only if nothing replaced it).
        if (previous !== null && previous !== undefined) {
            this._later('restore', 1500, () => {
                clipboard.get_text(St.ClipboardType.CLIPBOARD, (c, current) => {
                    if (current === text) clipboard.set_text(St.ClipboardType.CLIPBOARD, previous);
                });
            });
        }
    }

    _fail(message) {
        if (this._state === 'idle') return;
        this._clear('watch');
        if (global.stage.get_key_focus() === this._actor) global.stage.set_key_focus(null);
        if (this._state === 'recording') this._helper.dictateStop({cancel: true}).catch(() => {});
        this._state = 'idle';
        this._flash(message);
    }

    // ---- indicator ----
    _show(text, recording) {
        this._clear('hide');
        this._label.text = text;
        this._dot.visible = recording;
        this._pill.show();
        const win = this._window;
        const index = win ? win.get_monitor() : Main.layoutManager.primaryIndex;
        const area = Main.layoutManager.getWorkAreaForMonitor(index >= 0 ? index : Main.layoutManager.primaryIndex);
        const [, w] = this._pill.get_preferred_width(-1);
        const [, h] = this._pill.get_preferred_height(w);
        this._pill.set_position(Math.round(area.x + (area.width - w) / 2), Math.round(area.y + area.height - h - 48));
    }

    _flash(text) {
        this._show(text, false);
        this._later('hide', 2000, () => this._hide());
    }

    _hide() {
        this._clear('hide');
        this._pill.hide();
    }

    // ---- timers ----
    _sleep(ms) {
        return new Promise(resolve => this._later(`sleep${ms}${Math.random()}`, ms, resolve));
    }

    _later(name, ms, fn) {
        this._clear(name);
        this._timers.set(name, GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            this._timers.delete(name);
            fn();
            return GLib.SOURCE_REMOVE;
        }));
    }

    _every(name, ms, fn) {
        this._clear(name);
        this._timers.set(name, GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            const r = fn();
            if (r === GLib.SOURCE_REMOVE) this._timers.delete(name);
            return r;
        }));
    }

    _clear(name) {
        const id = this._timers.get(name);
        if (id) GLib.source_remove(id);
        this._timers.delete(name);
    }

    destroy() {
        if (this._state === 'recording') this._helper.dictateStop({cancel: true}).catch(() => {});
        this._state = 'idle';
        for (const id of this._timers.values()) GLib.source_remove(id);
        this._timers.clear();
        if (global.stage.get_key_focus() === this._actor) global.stage.set_key_focus(null);
        this._actor.destroy();
        this._pill.destroy();
    }
}
