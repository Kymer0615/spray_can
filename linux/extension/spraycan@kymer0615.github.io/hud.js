// Small status card: mode, status, typed prefix. Kept off labels and the pointer (port of HUDPlacement).
import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {chooseSpot, contains} from './grid.js';

const TITLES = {elements: 'Elements', grid: 'Grid', freestyle: 'Freestyle', scroll: 'Scroll'};

export const Hud = GObject.registerClass(
class SprayCanHud extends St.BoxLayout {
    _init() {
        super._init({style_class: 'spraycan-hud', reactive: false, x_expand: false, y_expand: false});
        const text = new St.BoxLayout({y_align: Clutter.ActorAlign.CENTER, x_expand: true});
        // GNOME 48+ replaced `vertical` with `orientation`.
        if ('orientation' in text) text.orientation = Clutter.Orientation.VERTICAL;
        else text.vertical = true;
        this._title = new St.Label({style_class: 'spraycan-hud-title'});
        this._status = new St.Label({style_class: 'spraycan-hud-status'});
        this._status.clutter_text.ellipsize = 3; // Pango.EllipsizeMode.END
        text.add_child(this._title);
        text.add_child(this._status);
        this._prefix = new St.Label({style_class: 'spraycan-hud-prefix', y_align: Clutter.ActorAlign.CENTER});
        this.add_child(text);
        this.add_child(this._prefix);
    }

    /** avoid: rects (global logical px) the card should not cover; pointer: {x, y}. */
    update(mode, status, prefix, avoid, pointer) {
        this._title.text = `Spray Can · ${TITLES[mode] ?? mode}`;
        this._status.text = status;
        this._prefix.text = prefix ? prefix.toUpperCase() : 'esc';
        const monitors = Main.layoutManager.monitors;
        let index = monitors.findIndex(m => contains({x: m.x, y: m.y, w: m.width, h: m.height}, pointer.x, pointer.y));
        if (index < 0) index = Main.layoutManager.primaryIndex;
        const area = Main.layoutManager.getWorkAreaForMonitor(index);
        const [, w] = this.get_preferred_width(-1);
        const [, h] = this.get_preferred_height(w);
        const left = area.x + 24, center = area.x + (area.width - w) / 2, right = area.x + area.width - w - 24;
        const bottom = area.y + area.height - h - 24, top = area.y + 24;
        // Bottom center is preferred; the top and corners keep the card off labels and the pointer.
        const spots = [[center, bottom], [center, top], [left, bottom], [right, bottom], [left, top], [right, top]]
            .map(([x, y]) => ({x: Math.round(x), y: Math.round(y), w, h}));
        const spot = chooseSpot(spots, avoid, pointer) ?? spots[0];
        this.set_position(spot.x, spot.y);
    }
});
