// Preferences window (Adw): shortcuts, labels, OCR, clicks, scrolling, appearance.
import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import Gtk from 'gi://Gtk';
import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';

const SHORTCUTS = [
    ['elements-mode', 'Elements', 'Buttons, links, rows, fields and OCR text'],
    ['grid-mode', 'Grid', 'Any point on any display'],
    ['freestyle-mode', 'Freestyle', 'Move the pointer in small or full-cell steps'],
    ['scroll-mode', 'Scroll', 'HJKL scrolling, half pages, top and bottom'],
    ['dictation', 'Dictation', 'Hold, speak, release: the text is typed where the cursor is'],
];

function switchRow(settings, key, title, subtitle = '') {
    const row = new Adw.SwitchRow({title, subtitle});
    settings.bind(key, row, 'active', Gio.SettingsBindFlags.DEFAULT);
    return row;
}

function spinRow(settings, key, title, lower, upper, step, digits = 0, subtitle = '') {
    const row = new Adw.SpinRow({
        title, subtitle, digits,
        adjustment: new Gtk.Adjustment({lower, upper, step_increment: step, page_increment: step * 4}),
    });
    settings.bind(key, row, 'value', Gio.SettingsBindFlags.DEFAULT);
    return row;
}

// Enum keys: [nick, label] pairs shown in a combo row.
function comboRow(settings, key, title, options, subtitle = '') {
    const row = new Adw.ComboRow({title, subtitle, model: Gtk.StringList.new(options.map(([, label]) => label))});
    const sync = () => {
        const i = options.findIndex(([nick]) => nick === settings.get_string(key));
        if (i >= 0 && row.selected !== i) row.selected = i;
    };
    sync();
    row.connect('notify::selected', () => settings.set_string(key, options[row.selected][0]));
    const id = settings.connect(`changed::${key}`, sync);
    row.connect('destroy', () => settings.disconnect(id));
    return row;
}

// Accelerators are edited as text ("<Shift><Control>j, <Shift><Super>j") and validated with GTK.
function shortcutRow(settings, key, title, subtitle) {
    const row = new Adw.EntryRow({title, tooltip_text: subtitle, show_apply_button: true});
    const label = new Gtk.ShortcutLabel({accelerator: '', valign: Gtk.Align.CENTER, disabled_text: 'Disabled'});
    row.add_suffix(label);
    const load = () => {
        const accels = settings.get_strv(key);
        row.text = accels.join(', ');
        label.accelerator = accels.join(' ');
    };
    load();
    row.connect('apply', () => {
        const accels = row.text.split(',').map(a => a.trim()).filter(Boolean);
        const valid = accels.every(a => {
            const [ok, keyval] = Gtk.accelerator_parse(a);
            return ok && keyval !== 0;
        });
        if (valid) settings.set_strv(key, accels);
        else row.add_css_class('error');
        load();
    });
    row.connect('changed', () => row.remove_css_class('error'));
    const id = settings.connect(`changed::${key}`, load);
    row.connect('destroy', () => settings.disconnect(id));
    return row;
}

export default class SprayCanPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const settings = this.getSettings();
        window._settings = settings;
        window.set_default_size(640, 760);

        const general = new Adw.PreferencesPage({title: 'General', icon_name: 'input-keyboard-symbolic'});
        const shortcuts = new Adw.PreferencesGroup({
            title: 'Shortcuts',
            description: 'Comma-separated GTK accelerators. With Toshy, physical ⇧⌘J arrives as <Shift><Control>j and ⌃J as <Super>j.',
        });
        for (const [key, title, subtitle] of SHORTCUTS) shortcuts.add(shortcutRow(settings, key, title, subtitle));
        general.add(shortcuts);

        const panel = new Adw.PreferencesGroup({title: 'Top bar'});
        panel.add(switchRow(settings, 'show-indicator', 'Show icon in the top bar', 'Its menu starts a mode, turns OCR on or off and opens these settings'));
        general.add(panel);

        const targets = new Adw.PreferencesGroup({title: 'Targets'});
        targets.add(switchRow(settings, 'ocr-enabled', 'Label text with OCR', 'On-device text recognition of the focused window (Elements mode)'));
        targets.add(comboRow(settings, 'ocr-device', 'OCR device', [['auto', 'Automatic'], ['cpu', 'CPU'], ['gpu', 'GPU']],
            'Automatic uses an NVIDIA GPU when there is one (about 1 GB of VRAM); the CPU is slower but uses none'));
        targets.add(comboRow(settings, 'ocr-model', 'OCR model', [['auto', 'Automatic'], ['mobile', 'Mobile (fast)'], ['server', 'Server (accurate)']]));
        targets.add(switchRow(settings, 'merge-text', 'Skip text an element label already covers'));
        targets.add(spinRow(settings, 'cell-size', 'Grid cell size', 32, 240, 4, 0, 'Small steps are a sixth of a cell'));
        targets.add(spinRow(settings, 'scan-budget-ms', 'Scan time limit (ms)', 200, 5000, 50));
        general.add(targets);

        const dictation = new Adw.PreferencesGroup({title: 'Dictation', description: 'Recorded and transcribed on this computer (Whisper)'});
        dictation.add(comboRow(settings, 'dictation-model', 'Speech model', [['auto', 'Automatic'], ['large-v3-turbo', 'Large v3 Turbo (GPU)'],
            ['medium', 'Medium'], ['small', 'Small (CPU)'], ['base', 'Base (fastest)']]));
        dictation.add(comboRow(settings, 'dictation-language', 'Language', [['', 'Detect automatically'], ['zh', 'Chinese'], ['en', 'English'],
            ['ja', 'Japanese'], ['ko', 'Korean'], ['es', 'Spanish'], ['fr', 'French'], ['de', 'German']]));
        dictation.add(comboRow(settings, 'dictation-paste', 'Paste with', [['auto', 'Automatic (Ctrl+Shift+V in terminals)'], ['ctrl-v', 'Ctrl+V'],
            ['ctrl-shift-v', 'Ctrl+Shift+V']]));
        general.add(dictation);

        const clicks = new Adw.PreferencesGroup({title: 'Keys and clicks'});
        clicks.add(switchRow(settings, 'return-twice-double-click', 'Press Return twice to double-click'));
        clicks.add(switchRow(settings, 'hold-return-right-click', 'Hold Return to right-click'));
        clicks.add(switchRow(settings, 'instant-click', 'Click as soon as a label is complete'));
        clicks.add(switchRow(settings, 'pass-through', 'Let desktop shortcuts work during navigation',
            'Ctrl and Super shortcuts Spray Can doesn\'t use end the session and reach the app'));
        clicks.add(switchRow(settings, 'vi-keys', 'vi movement keys', 'H J K L move; they leave the label alphabet'));
        general.add(clicks);

        const scrolling = new Adw.PreferencesGroup({title: 'Scrolling'});
        scrolling.add(spinRow(settings, 'scroll-smoothness', 'Scroll smoothness', 0, 1, 0.05, 2, '0 scrolls instantly'));
        scrolling.add(comboRow(settings, 'scroll-pointer', 'Pointer in scroll mode', [
            ['stay', 'Don\'t move'], ['right-edge', 'Right edge'], ['left-edge', 'Left edge'],
            ['bottom-edge', 'Bottom edge'], ['bottom-right', 'Bottom-right corner'], ['center', 'Center'],
        ]));
        general.add(scrolling);
        window.add(general);

        const appearance = new Adw.PreferencesPage({title: 'Appearance', icon_name: 'applications-graphics-symbolic'});
        const labels = new Adw.PreferencesGroup({title: 'Labels'});
        labels.add(comboRow(settings, 'label-position', 'Preferred side', [
            ['left', 'Left'], ['right', 'Right'], ['above', 'Above'], ['below', 'Below'], ['on', 'On the element'],
        ]));
        labels.add(spinRow(settings, 'font-size', 'Font size', 8, 28, 1));
        labels.add(spinRow(settings, 'label-opacity', 'Background opacity', 0.4, 1, 0.05, 2, 'Labels that are not color-coded'));
        appearance.add(labels);
        const colors = new Adw.PreferencesGroup({title: 'Color coding'});
        colors.add(switchRow(settings, 'color-coding', 'Color-code labels and elements'));
        colors.add(comboRow(settings, 'color-scheme', 'Color scheme', [
            ['vivid', 'Vivid'], ['pastel', 'Pastel'], ['colorblind', 'Color-blind safe'], ['bold', 'Bold'], ['neon', 'Neon'],
        ]));
        colors.add(comboRow(settings, 'shading', 'Element shading', [['always', 'Always'], ['typing', 'While typing'], ['off', 'Off']]));
        colors.add(spinRow(settings, 'shading-opacity', 'Shading opacity', 0.02, 0.6, 0.02, 2));
        colors.add(switchRow(settings, 'show-grid-lines', 'Grid lines', 'Ctrl+= toggles during navigation'));
        appearance.add(colors);
        window.add(appearance);
    }
}
