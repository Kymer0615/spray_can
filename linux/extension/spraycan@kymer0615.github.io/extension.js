// Spray Can for GNOME Shell: keyboard-driven pointer control. See linux/docs/DESIGN.md.
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {Indicator} from './indicator.js';
import {Controller} from './session.js';

export default class SprayCanExtension extends Extension {
    enable() {
        this._controller = new Controller(this);
        this._settings = this.getSettings();
        this._settings.connectObject('changed::show-indicator', () => this._syncIndicator(), this);
        this._syncIndicator();
        // Test hooks for an isolated shell only; never active in a normal session.
        if (GLib.getenv('SPRAYCAN_DEV') === '1') {
            import('./dev.js').then(({DevService}) => {
                if (this._controller) this._dev = new DevService(this._controller);
            }).catch(e => logError(e, 'spraycan: dev service'));
        }
    }

    _syncIndicator() {
        const wanted = this._settings.get_boolean('show-indicator');
        if (wanted && !this._indicator) {
            this._indicator = new Indicator(this, this._controller);
            Main.panel.addToStatusArea(this.uuid, this._indicator);
            this._controller.onActiveChanged = active => this._indicator?.setActive(active);
        } else if (!wanted && this._indicator) {
            this._controller.onActiveChanged = null;
            this._indicator.destroy();
            this._indicator = null;
        }
    }

    disable() {
        this._dev?.destroy();
        this._dev = null;
        this._settings?.disconnectObject(this);
        this._settings = null;
        this._indicator?.destroy();
        this._indicator = null;
        this._controller?.destroy();
        this._controller = null;
    }
}
