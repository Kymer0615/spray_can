// Spray Can for GNOME Shell: keyboard-driven pointer control. See linux/docs/DESIGN.md.
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

import {Controller} from './session.js';

export default class SprayCanExtension extends Extension {
    enable() {
        this._controller = new Controller(this);
        // Test hooks for an isolated shell only; never active in a normal session.
        if (GLib.getenv('SPRAYCAN_DEV') === '1') {
            import('./dev.js').then(({DevService}) => {
                if (this._controller) this._dev = new DevService(this._controller);
            }).catch(e => logError(e, 'spraycan: dev service'));
        }
    }

    disable() {
        this._dev?.destroy();
        this._dev = null;
        this._controller?.destroy();
        this._controller = null;
    }
}
