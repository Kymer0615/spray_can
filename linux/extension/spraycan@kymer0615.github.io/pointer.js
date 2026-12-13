// Synthesized pointer and keyboard input through Clutter virtual devices (port of MouseDriver).
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {scrollStep} from './grid.js';
import {ALT, CTRL, SHIFT, SUPER} from './keys.js';

// evdev codes of the left modifier keys.
const MODIFIER_CODES = [[SHIFT, 42], [CTRL, 29], [ALT, 56], [SUPER, 125]];

const now = () => GLib.get_monotonic_time();

function seat() {
    const backend = global.stage.context?.get_backend?.() ?? Clutter.get_default_backend();
    return backend.get_default_seat();
}

export class Pointer {
    constructor() {
        const s = seat();
        this._pointer = s.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
        this._keyboard = s.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        this.holding = false;
        this._posted = null;
        this._dragSteps = [];
        this._dragTimer = 0;
        this._afterDrag = [];
        this._lastDrag = null;
        this._timers = new Set();
        this._clickGeneration = 0;
        this._pendingRelease = null;
        this._scroll = {x: 0, y: 0};
        this._scrollTimer = 0;
        this._fraction = 0.18;
    }

    // Motion is applied asynchronously; Return must use the just-posted destination.
    get point() {
        if (this._posted) return this._posted;
        const [x, y] = global.get_pointer();
        return {x, y};
    }

    resetPosition() { this._posted = null; }

    _later(ms, fn) {
        const id = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => {
            this._timers.delete(id);
            fn();
            return GLib.SOURCE_REMOVE;
        });
        this._timers.add(id);
        return id;
    }

    _cancelTimer(id) {
        if (id && this._timers.delete(id)) GLib.source_remove(id);
    }

    move(x, y) {
        const start = this._dragSteps.at(-1) ?? this._lastDrag ?? this.point;
        this._posted = {x, y};
        if (!this.holding) {
            this._motion(x, y);
            return;
        }
        // Some apps ignore a drag that jumps in one event: glide in small steps.
        const count = Math.max(4, Math.min(24, Math.floor(Math.hypot(x - start.x, y - start.y) / 20)));
        this._dragSteps = [];
        for (let i = 1; i <= count; i++)
            this._dragSteps.push({x: start.x + (x - start.x) * i / count, y: start.y + (y - start.y) * i / count});
        if (this._dragTimer) return;
        this._dragTimer = GLib.timeout_add(GLib.PRIORITY_HIGH, 12, () => this._stepDrag());
    }

    // A pointer resting on a screen edge can be held by a pressure barrier (the hot corner): a jump
    // away gets clamped and the clamped distance counts as pressure, opening the overview. One-pixel
    // nudges inward, one axis at a time, release it without building pressure.
    _motion(x, y) {
        const [cx, cy] = global.get_pointer();
        const m = Main.layoutManager.monitors.find(d => cx >= d.x && cy >= d.y && cx < d.x + d.width && cy < d.y + d.height);
        if (m) {
            const dx = cx <= m.x ? 1 : cx >= m.x + m.width - 1 ? -1 : 0;
            const dy = cy <= m.y ? 1 : cy >= m.y + m.height - 1 ? -1 : 0;
            if (dx) this._pointer.notify_relative_motion(now(), dx, 0);
            if (dy) this._pointer.notify_relative_motion(now(), 0, dy);
        }
        this._pointer.notify_absolute_motion(now(), x, y);
    }

    _stepDrag() {
        const next = this._dragSteps.shift();
        if (!next) {
            this._dragTimer = 0;
            const waiting = this._afterDrag;
            this._afterDrag = [];
            waiting.forEach(f => f());
            return GLib.SOURCE_REMOVE;
        }
        this._lastDrag = next;
        this._motion(next.x, next.y);
        return GLib.SOURCE_CONTINUE;
    }

    _whenSettled(fn) {
        if (this._dragTimer) this._afterDrag.push(fn);
        else fn();
    }

    hold() {
        if (this.holding) return;
        this.holding = true;
        this._lastDrag = this.point;
        this._pointer.notify_button(now(), Clutter.BUTTON_PRIMARY, Clutter.ButtonState.PRESSED);
    }

    /** Releases at once (cancellation); a glide in progress jumps to its end first. */
    release() {
        this.cancelScroll();
        this._clickGeneration++;
        this._pendingRelease?.();
        this._pendingRelease = null;
        if (this._dragTimer) GLib.source_remove(this._dragTimer);
        this._dragTimer = 0;
        const end = this._dragSteps.at(-1);
        if (end) this._pointer.notify_absolute_motion(now(), end.x, end.y);
        this._dragSteps = [];
        this._afterDrag = [];
        this._lastDrag = null;
        if (!this.holding) return;
        this._pointer.notify_button(now(), Clutter.BUTTON_PRIMARY, Clutter.ButtonState.RELEASED);
        this.holding = false;
    }

    /** button: 1 left, 2 middle, 3 right. A held drag drops where its glide ends. */
    click(button, count, done) {
        if (this.holding) {
            this._whenSettled(() => this._later(50, () => {
                this.release();
                done?.();
            }));
            return;
        }
        const generation = ++this._clickGeneration;
        const send = index => {
            if (generation !== this._clickGeneration) return;
            this._pointer.notify_button(now(), button, Clutter.ButtonState.PRESSED);
            this._pendingRelease = () => this._pointer.notify_button(now(), button, Clutter.ButtonState.RELEASED);
            // A real press interval for native controls, without blocking the compositor.
            this._later(20, () => {
                if (generation !== this._clickGeneration) return;
                this._pendingRelease?.();
                this._pendingRelease = null;
                if (index < count) this._later(20, () => send(index + 1));
                else done?.();
            });
        };
        send(1);
    }

    /** Positive y scrolls down (reveals content below), positive x right; eased at 120 Hz unless instant. */
    scroll(x, y, fraction, instant = false) {
        if (!fraction || instant) {
            this.cancelScroll();
            this._postScroll(x, y);
            return;
        }
        this._fraction = fraction;
        this._scroll.x += x;
        this._scroll.y += y;
        if (this._scrollTimer) return;
        this._scrollTimer = GLib.timeout_add(GLib.PRIORITY_HIGH, 8, () => {
            const [sx, rx] = scrollStep(this._scroll.x, this._fraction);
            const [sy, ry] = scrollStep(this._scroll.y, this._fraction);
            this._scroll = {x: rx, y: ry};
            if (sx === 0 && sy === 0) {
                this._scrollTimer = 0;
                this._scroll = {x: 0, y: 0};
                return GLib.SOURCE_REMOVE;
            }
            this._postScroll(sx, sy);
            return GLib.SOURCE_CONTINUE;
        });
    }

    cancelScroll() {
        if (this._scrollTimer) GLib.source_remove(this._scrollTimer);
        this._scrollTimer = 0;
        this._scroll = {x: 0, y: 0};
    }

    // Wayland clients receive smooth scroll deltas ×10 (mutter's axis step), so send pixels / 10.
    // Virtual devices are not affected by the natural-scrolling setting.
    _postScroll(x, y) {
        this._pointer.notify_scroll_continuous(now(), x / 10, y / 10,
            Clutter.ScrollSource.CONTINUOUS, Clutter.ScrollFinishFlags.NONE);
    }

    /**
     * Re-sends a key (evdev code) with its modifiers to whatever has focus. The compositor counts
     * presses per key across devices, so a modifier that is still physically held is not doubled.
     */
    sendKey(mods, code) {
        const modifiers = MODIFIER_CODES.filter(([bit]) => mods & bit).map(([, c]) => c);
        modifiers.forEach(c => this._keyboard.notify_key(now(), c, Clutter.KeyState.PRESSED));
        this._keyboard.notify_key(now(), code, Clutter.KeyState.PRESSED);
        this._keyboard.notify_key(now(), code, Clutter.KeyState.RELEASED);
        modifiers.reverse().forEach(c => this._keyboard.notify_key(now(), c, Clutter.KeyState.RELEASED));
    }

    destroy() {
        this.release();
        for (const id of this._timers) GLib.source_remove(id);
        this._timers.clear();
        this._pointer.run_dispose();
        this._keyboard.run_dispose();
        this._pointer = this._keyboard = null;
    }
}
