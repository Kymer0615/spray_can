// Async calls to the D-Bus-activated Python helper; payloads are JSON strings (see linux/docs/DESIGN.md).
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

const NAME = 'io.github.kymer0615.SprayCan.Helper';
const PATH = '/io/github/kymer0615/SprayCan/Helper';
const IFACE = 'io.github.kymer0615.SprayCan.Helper1';
const XML = `<node><interface name="${IFACE}">
  <method name="Ping"><arg type="s" direction="out"/></method>
  <method name="Scan"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
  <method name="Cancel"><arg type="u" direction="in"/><arg type="b" direction="out"/></method>
  <method name="DictateStart"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
  <method name="DictateStop"><arg type="s" direction="in"/><arg type="s" direction="out"/></method>
</interface></node>`;

export class Helper {
    constructor() {
        this._cancellable = new Gio.Cancellable();
        this._proxy = null;
        this._info = Gio.DBusInterfaceInfo.new_for_xml(XML);
    }

    _getProxy() {
        // Created lazily; the call itself starts the helper through D-Bus activation.
        this._proxy ??= new Promise((resolve, reject) => {
            Gio.DBusProxy.new_for_bus(Gio.BusType.SESSION,
                Gio.DBusProxyFlags.DO_NOT_LOAD_PROPERTIES | Gio.DBusProxyFlags.DO_NOT_CONNECT_SIGNALS,
                this._info, NAME, PATH, IFACE, this._cancellable, (o, res) => {
                    try {
                        resolve(Gio.DBusProxy.new_for_bus_finish(res));
                    } catch (e) {
                        this._proxy = null;
                        reject(e);
                    }
                });
        });
        return this._proxy;
    }

    async _call(method, params, timeout) {
        const proxy = await this._getProxy();
        return new Promise((resolve, reject) => {
            proxy.call(method, params, Gio.DBusCallFlags.NONE, timeout, this._cancellable, (p, res) => {
                try {
                    resolve(p.call_finish(res).deep_unpack()[0]);
                } catch (e) {
                    reject(e);
                }
            });
        });
    }

    async ping() {
        return JSON.parse(await this._call('Ping', null, 5000));
    }

    /** Resolves to the parsed result; rejects on D-Bus errors or bad JSON. */
    async scan(request, timeout = 15000) {
        return JSON.parse(await this._call('Scan', new GLib.Variant('(s)', [JSON.stringify(request)]), timeout));
    }

    async dictateStart(options) {
        return JSON.parse(await this._call('DictateStart', new GLib.Variant('(s)', [JSON.stringify(options)]), 10000));
    }

    /** Stops recording and transcribes; long clips (or a first model download) can take a while. */
    async dictateStop(options) {
        return JSON.parse(await this._call('DictateStop', new GLib.Variant('(s)', [JSON.stringify(options)]), 180000));
    }

    cancel(generation) {
        // Best effort: errors (helper not running) don't matter.
        this._call('Cancel', new GLib.Variant('(u)', [generation >>> 0]), 1000).catch(() => {});
    }

    destroy() {
        this._cancellable.cancel();
        this._proxy = null;
    }
}
