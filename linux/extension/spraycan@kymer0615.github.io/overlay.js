// Overlay above every window: badges (St), one Cairo canvas per monitor for grid lines, element
// shading, outlines, connectors and the selection ring, plus the HUD. Never reactive: pointer
// events (real and synthesized) fall through to the windows below.
import Clutter from 'gi://Clutter';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {Hud} from './hud.js';
import {parseColor, textColorOn} from './grid.js';

const PAD_X = 4, PAD_Y = 2;

function rgba(hex, alpha) {
    const [r, g, b] = parseColor(hex);
    return `rgba(${Math.round(r * 255)},${Math.round(g * 255)},${Math.round(b * 255)},${alpha})`;
}

function roundedRect(cr, x, y, w, h, r) {
    r = Math.min(r, w / 2, h / 2);
    cr.newSubPath();
    cr.arc(x + w - r, y + r, r, -Math.PI / 2, 0);
    cr.arc(x + w - r, y + h - r, r, 0, Math.PI / 2);
    cr.arc(x + r, y + h - r, r, Math.PI / 2, Math.PI);
    cr.arc(x + r, y + r, r, Math.PI, 1.5 * Math.PI);
    cr.closePath();
}

const escapeMarkup = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export class Overlay {
    constructor(settings) {
        this._settings = settings;
        this.actor = new St.Widget({name: 'spraycanOverlay', reactive: false, visible: false});
        Main.layoutManager.uiGroup.add_child(this.actor);
        // Holds the stage key focus. Clutter only delivers keys to reactive actors; at 0×0 it is never
        // picked, so pointer events still reach the windows below.
        this.keyActor = new Clutter.Actor({reactive: true, width: 0, height: 0});
        this.actor.add_child(this.keyActor);
        this._canvasLayer = new St.Widget({reactive: false});
        this._badgeLayer = new St.Widget({reactive: false, style_class: 'spraycan-badges'});
        this.hud = new Hud();
        this.actor.add_child(this._canvasLayer);
        this.actor.add_child(this._badgeLayer);
        this.actor.add_child(this.hud);
        this._canvases = [];
        this._badges = new Map();
        this._hints = [];
        this._state = {mode: 'grid', prefix: '', selected: null, targets: []};
        this.rebuild();
    }

    /** Re-creates per-monitor canvases and re-measures the font (monitors or font size changed). */
    rebuild() {
        this._canvases.forEach(c => c.destroy());
        this._canvases = Main.layoutManager.monitors.map(m => {
            const area = new St.DrawingArea({x: m.x, y: m.y, width: m.width, height: m.height, reactive: false});
            area.connect('repaint', () => this._repaint(area, m));
            this._canvasLayer.add_child(area);
            return area;
        });
        this.actor.set_size(global.stage.width, global.stage.height);
        this._badgeLayer.style = `font-size: ${this._settings.get_double('font-size')}px;`;
        this.metrics = this._measure();
    }

    // Badge sizes come from the real font, so the helper's layout matches what is drawn.
    _measure() {
        // St only resolves styles (the font) for mapped actors.
        const shown = this.actor.visible, badges = this._badgeLayer.visible;
        this.actor.show();
        this._badgeLayer.show();
        const probe = new St.Label({text: 'MMMMMMMMMM', style_class: 'spraycan-badge-text'});
        this._badgeLayer.add_child(probe);
        probe.ensure_style();
        const [, w] = probe.get_preferred_width(-1);
        const [, h] = probe.get_preferred_height(-1);
        probe.destroy();
        this._badgeLayer.visible = badges;
        this.actor.visible = shown;
        return {char_w: w / 10, char_h: h, pad_x: PAD_X, pad_y: PAD_Y};
    }

    show() {
        Main.layoutManager.uiGroup.set_child_above_sibling(this.actor, null);
        [this._canvasLayer, this._badgeLayer, this.hud].forEach(a => a.show());
        this.actor.show();
    }

    /** Shown but empty: only holds the keyboard focus (the short double-click window after a click). */
    catchKeys() {
        this.clear();
        [this._canvasLayer, this._badgeLayer, this.hud].forEach(a => a.hide());
        this.actor.show();
    }

    hide() {
        this.actor.hide();
        this.clear();
    }

    clear() {
        this._badgeLayer.destroy_all_children();
        this._badges.clear();
        this._hints = [];
        this._state.targets = [];
        this._state.prefix = null; // forces the next update to restyle every badge
    }

    _badgeRect(t) {
        if (t.badge) return t.badge;
        const {char_w, char_h, pad_x, pad_y} = this.metrics;
        const w = Math.ceil(t.label.length * char_w + 2 * pad_x), h = Math.ceil(char_h + 2 * pad_y);
        // Grid labels stay centered in their cells; anything else without a placement sits inside its left edge.
        if (t.kind === 'grid') return {x: Math.round(t.x + (t.w - w) / 2), y: Math.round(t.y + (t.h - h) / 2), w, h};
        return {x: Math.round(t.x + 2), y: Math.round(t.y + (t.h - h) / 2), w, h};
    }

    /** New label set (only on publish; labels never move after the first character). */
    setTargets(targets, mode) {
        this.clear();
        this._state.targets = targets;
        this._state.mode = mode;
        if (mode === 'scroll' || mode === 'freestyle') return;
        const s = this._settings;
        const coding = s.get_boolean('color-coding');
        const opacity = s.get_double('label-opacity');
        const gridStyle = `background-color: ${rgba(s.get_string('label-color'), opacity)};`;
        const textStyle = `color: ${s.get_string('text-color')};`;
        for (const t of targets) {
            const rect = this._badgeRect(t);
            const color = coding && t.color ? t.color : null;
            const ocr = t.kind === 'ocr';
            const fill = color ? `background-color: ${color};` : ocr ? `background-color: ${rgba(s.get_string('ocr-color'), opacity)};` : gridStyle;
            const ink = color ? t.text_color ?? textColorOn(color) : null;
            const bin = new St.Bin({
                style_class: ocr && color ? 'spraycan-badge spraycan-badge-ocr' : 'spraycan-badge',
                style: ocr && color ? `${fill} border-color: ${rgba(ink, 0.7)};` : fill,
                x: rect.x, y: rect.y, width: rect.w, height: rect.h, reactive: false,
            });
            const label = new St.Label({
                style_class: 'spraycan-badge-text', style: ink ? `color: ${ink};` : textStyle,
                text: t.label.toUpperCase(), x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER,
            });
            bin.set_child(label);
            this._badgeLayer.add_child(bin);
            const hint = {target: t, rect, color, ink, bin, label};
            this._badges.set(t.id, hint);
            this._hints.push(hint);
        }
    }

    /** Visible labels and their elements, for keeping the HUD clear. */
    occupied() {
        const out = [];
        for (const h of this._hints) {
            if (!h.bin.visible) continue;
            out.push(h.rect);
            if (h.target.kind !== 'grid') out.push(h.target);
        }
        return out;
    }

    /** Prefix filtering, typed-letter emphasis, selection ring, HUD. */
    update({prefix, selected, status, pointer, showLabels}) {
        const changed = prefix !== this._state.prefix || showLabels !== this._state.showLabels;
        this._state.prefix = prefix;
        this._state.selected = selected;
        this._state.showLabels = showLabels;
        if (changed) {
            const highlight = this._settings.get_string('highlight-color');
            const P = prefix.toUpperCase();
            for (const h of this._hints) {
                const show = showLabels && h.target.label.startsWith(prefix);
                h.bin.visible = show;
                if (!show) continue;
                const text = h.target.label.toUpperCase();
                if (!prefix) {
                    h.label.clutter_text.set_text(text);
                    continue;
                }
                // On colored badges the highlight color can vanish (mint on yellow); dim the typed part instead.
                const typed = h.color ? `<span fgalpha="45%">${escapeMarkup(P)}</span>`
                    : `<span foreground="${highlight}">${escapeMarkup(P)}</span>`;
                h.label.clutter_text.set_markup(typed + escapeMarkup(text.slice(P.length)));
            }
        }
        this._canvases.forEach(c => c.queue_repaint());
        const avoid = this.occupied();
        if (selected) avoid.push(selected);
        this.hud.update(this._state.mode, status, prefix, avoid, pointer);
    }

    _repaint(area, m) {
        const cr = area.get_context();
        try {
            this._draw(cr, m);
        } catch (e) {
            logError(e, 'spraycan: repaint');
        }
        cr.$dispose();
    }

    _draw(cr, m) {
        const s = this._settings, st = this._state;
        const inMonitor = r => r.x < m.x + m.width && r.x + r.w > m.x && r.y < m.y + m.height && r.y + r.h > m.y;
        cr.translate(-m.x, -m.y);
        if (st.mode === 'grid' && s.get_boolean('show-grid-lines')) {
            const [r, g, b] = parseColor(s.get_string('grid-color'));
            cr.setSourceRGBA(r, g, b, 0.45);
            cr.setLineWidth(0.5);
            for (const t of st.targets) {
                if (t.kind === 'grid' && inMonitor(t)) cr.rectangle(t.x, t.y, t.w, t.h);
            }
            cr.stroke();
        }
        const shading = s.get_string('shading');
        const shade = shading === 'always' || (shading === 'typing' && st.prefix);
        const opacity = s.get_double('shading-opacity');
        const visible = this._hints.filter(h => h.bin.visible && h.target.kind !== 'grid');
        // Shade each element in its label's color, under its outline, connector, and badge.
        for (const h of visible) {
            if (!shade || !h.color || !inMonitor(h.target)) continue;
            const t = h.target;
            const [r, g, b] = parseColor(h.color);
            // Large panes get a lighter tint so they don't wash out everything inside them.
            cr.setSourceRGBA(r, g, b, opacity * (t.w * t.h > 40000 ? 0.6 : 1));
            roundedRect(cr, t.x - 2, t.y - 2, t.w + 4, t.h + 4, 4);
            cr.fill();
        }
        // While a label is being typed, outline the remaining elements in their label's color.
        if (st.prefix) {
            cr.setLineWidth(1.5);
            for (const h of visible) {
                if (!h.color || !inMonitor(h.target)) continue;
                const t = h.target;
                const [r, g, b] = parseColor(h.color);
                cr.setSourceRGBA(r, g, b, 1);
                roundedRect(cr, t.x - 2, t.y - 2, t.w + 4, t.h + 4, 4);
                cr.stroke();
            }
        }
        const grid = parseColor(s.get_string('grid-color'));
        for (const h of visible) {
            const c = h.target.connector;
            if (!c) continue;
            const [r, g, b] = h.color ? parseColor(h.color) : grid;
            cr.setSourceRGBA(r, g, b, h.color ? 1 : 0.8);
            cr.setLineWidth(h.color ? 1.5 : 1);
            cr.moveTo(c.x1, c.y1);
            cr.lineTo(c.x2, c.y2);
            cr.stroke();
            // The dot marks the element end (x2, y2).
            cr.arc(c.x2, c.y2, 2, 0, 2 * Math.PI);
            cr.fill();
        }
        if (st.selected) {
            const [r, g, b] = parseColor(s.get_string('highlight-color'));
            const f = st.selected;
            cr.setSourceRGBA(r, g, b, 1);
            cr.setLineWidth(2);
            roundedRect(cr, f.x - 4, f.y - 4, f.w + 8, f.h + 8, 7);
            cr.stroke();
        }
    }

    destroy() {
        this.clear();
        this._canvases = [];
        this.actor.destroy();
        this.actor = null;
    }
}
