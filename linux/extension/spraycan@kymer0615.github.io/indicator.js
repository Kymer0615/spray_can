// Top-bar icon and menu, like the macOS menu-bar item: start a mode, see its shortcut, toggle OCR,
// open the preferences. The icon fills in while a mode is active.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {acceleratorLabel, BINDINGS} from './session.js';

const ENTRIES = [['elements', 'Elements'], ['grid', 'Grid'], ['freestyle', 'Freestyle'], ['scroll', 'Scroll']];
const MENU_CLOSE_DELAY = 150;   // ms; let the menu release its keyboard grab before a mode takes it

export const Indicator = GObject.registerClass(
class Indicator extends PanelMenu.Button {
    _init(extension, controller) {
        super._init(0.5, 'Spray Can');
        this._extension = extension;
        this._controller = controller;
        this._settings = extension.getSettings();
        const icons = extension.dir.get_child('icons');
        this._gicons = {
            idle: new Gio.FileIcon({file: icons.get_child('spraycan-idle-symbolic.svg')}),
            active: new Gio.FileIcon({file: icons.get_child('spraycan-active-symbolic.svg')}),
        };
        this._icon = new St.Icon({gicon: this._gicons.idle, style_class: 'system-status-icon'});
        this.add_child(this._icon);
        this._timer = 0;
        // Rebuilt on open so shortcut changes show without a reload.
        this.menu.connectObject('open-state-changed', (menu, open) => {
            if (open) this._rebuild();
        }, this);
        this._rebuild();
    }

    setActive(active) {
        this._icon.gicon = active ? this._gicons.active : this._gicons.idle;
    }

    _rebuild() {
        this.menu.removeAll();
        const title = new PopupMenu.PopupMenuItem('Spray Can', {reactive: false});
        title.label.add_style_class_name('spraycan-menu-title');
        this.menu.addMenuItem(title);
        for (const [mode, label] of ENTRIES)
            this._addItem(label, acceleratorLabel(this._settings.get_strv(BINDINGS[mode])[0]), () => this._start(mode));
        const dictation = acceleratorLabel(this._settings.get_strv('dictation')[0]);
        if (dictation) this._addItem('Dictation (hold)', dictation, null);
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        const ocr = new PopupMenu.PopupSwitchMenuItem('Label text with OCR', this._settings.get_boolean('ocr-enabled'));
        ocr.connect('toggled', (item, state) => this._settings.set_boolean('ocr-enabled', state));
        this.menu.addMenuItem(ocr);
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this.menu.addAction('Settings…', () => this._extension.openPreferences());
    }

    _addItem(label, shortcut, activate) {
        const item = new PopupMenu.PopupMenuItem(label, {reactive: !!activate});
        if (shortcut) {
            item.add_child(new St.Label({
                text: shortcut, x_expand: true, x_align: Clutter.ActorAlign.END,
                y_align: Clutter.ActorAlign.CENTER, style_class: 'spraycan-menu-shortcut',
            }));
        }
        if (activate) item.connect('activate', activate);
        this.menu.addMenuItem(item);
    }

    _start(mode) {
        if (this._timer) GLib.source_remove(this._timer);
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, MENU_CLOSE_DELAY, () => {
            this._timer = 0;
            this._controller.start(mode);
            return GLib.SOURCE_REMOVE;
        });
    }

    destroy() {
        if (this._timer) GLib.source_remove(this._timer);
        this._timer = 0;
        this.menu.disconnectObject(this);
        this._settings = null;
        super.destroy();
    }
});
