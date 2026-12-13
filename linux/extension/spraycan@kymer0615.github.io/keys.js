// Key mapping: port of SprayCanCore KeyMap / ScrollKeys. macOS ⌘ is Super here, ⌃ is Ctrl, ⌥ is Alt.
import Clutter from 'gi://Clutter';

export const SHIFT = 1, CTRL = 2, ALT = 4, SUPER = 8;

export function modifiers(state) {
    let m = 0;
    if (state & Clutter.ModifierType.SHIFT_MASK) m |= SHIFT;
    if (state & Clutter.ModifierType.CONTROL_MASK) m |= CTRL;
    if (state & Clutter.ModifierType.MOD1_MASK) m |= ALT;
    if (state & (Clutter.ModifierType.SUPER_MASK | Clutter.ModifierType.MOD4_MASK)) m |= SUPER;
    return m;
}

// The modifier a modifier key itself stands for, so its release can be observed.
export function modifierOfKey(sym) {
    switch (sym) {
    case Clutter.KEY_Shift_L: case Clutter.KEY_Shift_R: return SHIFT;
    case Clutter.KEY_Control_L: case Clutter.KEY_Control_R: return CTRL;
    case Clutter.KEY_Alt_L: case Clutter.KEY_Alt_R: case Clutter.KEY_Meta_L: case Clutter.KEY_Meta_R: return ALT;
    case Clutter.KEY_Super_L: case Clutter.KEY_Super_R: case Clutter.KEY_Hyper_L: case Clutter.KEY_Hyper_R: return SUPER;
    case Clutter.KEY_Caps_Lock: case Clutter.KEY_Num_Lock: case Clutter.KEY_ISO_Level3_Shift: return -1;
    default: return 0;
    }
}

// Physical US key positions (evdev codes): labels stay deterministic with any layout or IME.
const PHYSICAL = {
    2: '1', 3: '2', 4: '3', 5: '4', 6: '5', 7: '6', 8: '7', 9: '8', 10: '9', 11: '0', 12: '-', 13: '=',
    16: 'q', 17: 'w', 18: 'e', 19: 'r', 20: 't', 21: 'y', 22: 'u', 23: 'i', 24: 'o', 25: 'p', 26: '[', 27: ']',
    30: 'a', 31: 's', 32: 'd', 33: 'f', 34: 'g', 35: 'h', 36: 'j', 37: 'k', 38: 'l', 39: ';', 40: "'", 41: '`',
    43: '\\', 44: 'z', 45: 'x', 46: 'c', 47: 'v', 48: 'b', 49: 'n', 50: 'm', 51: ',', 52: '.', 53: '/',
};

/** A captured key: evdev code, keysym, physical character, modifiers. */
export function describe(event) {
    const code = event.get_key_code() - 8;
    const sym = event.get_key_symbol();
    const mods = modifiers(event.get_state());
    let text = PHYSICAL[code] ?? '';
    if (mods & SHIFT && text === ',') text = '<';
    if (mods & SHIFT && text === '.') text = '>';
    return {code, sym, text, mods, time: event.get_time()};
}

export const isReturn = sym => sym === Clutter.KEY_Return || sym === Clutter.KEY_KP_Enter || sym === Clutter.KEY_ISO_Enter;
export const isEscape = sym => sym === Clutter.KEY_Escape;
export const isTab = sym => sym === Clutter.KEY_Tab || sym === Clutter.KEY_ISO_Left_Tab || sym === Clutter.KEY_KP_Tab;
const ARROWS = {
    [Clutter.KEY_Left]: [-1, 0], [Clutter.KEY_Right]: [1, 0], [Clutter.KEY_Down]: [0, 1], [Clutter.KEY_Up]: [0, -1],
    [Clutter.KEY_KP_Left]: [-1, 0], [Clutter.KEY_KP_Right]: [1, 0], [Clutter.KEY_KP_Down]: [0, 1], [Clutter.KEY_KP_Up]: [0, -1],
};
export const arrow = sym => ARROWS[sym] ?? null;

/** What a key does in Elements, Grid and Freestyle modes; `m` excludes inherited activation modifiers for labels. */
export function action(key, m, vi) {
    const c = key.text, sym = key.sym;
    if (isEscape(sym) || (c === 'g' && m === CTRL) || (c === '.' && (m === SUPER || m === CTRL))) return {type: 'escape'};
    if (c === 'h' && m === SUPER) return {type: 'hide'};
    if (c === ',' && m === SUPER) return {type: 'settings'};
    if (sym === Clutter.KEY_BackSpace || sym === Clutter.KEY_Delete || sym === Clutter.KEY_KP_Delete) return {type: 'backspace'};
    if (c === '=') {
        if (m === CTRL) return {type: 'toggleLines'};
        if (m === (CTRL | SHIFT)) return {type: 'toggleLabels'};
        if (m === (SUPER | SHIFT)) return {type: 'cellSize', direction: 1};
        if (m === SUPER) return {type: 'contrast', direction: 1};
        if (!(m & (CTRL | SUPER | ALT))) return {type: 'hold'};
    }
    if (c === '-') {
        if (m === (SUPER | SHIFT)) return {type: 'cellSize', direction: -1};
        if (m === SUPER) return {type: 'contrast', direction: -1};
    }
    // Space presses and holds the button, then drops it, keeping the same labels.
    if (sym === Clutter.KEY_space && m === 0) return {type: 'hold'};
    if (isReturn(sym)) return {type: 'click', button: 1};
    if (!(m & (CTRL | SUPER))) {
        if (c === '[') return {type: 'click', button: 2};
        if (c === ']') return {type: 'click', button: 3};
        if (c === '\\') return {type: 'doubleClick'};
    }
    const a = arrow(sym);
    if (a) {
        const [x, y] = a;
        if (m === SHIFT) return {type: 'scroll', x, y};
        // ⌘ arrows: Super, or Ctrl (Toshy turns the Cmd key into Ctrl).
        if (m === SUPER || m === CTRL) return {type: 'edge', x, y};
        return {type: 'move', x, y, full: m === ALT};
    }
    if (vi) {
        const directions = {h: [-1, 0], l: [1, 0], j: [0, 1], k: [0, -1]};
        const d = directions[c];
        if (d) {
            if (m === SHIFT) return {type: 'edge', x: d[0], y: d[1]};
            if (m === 0 || m === CTRL) return {type: 'move', x: d[0], y: d[1], full: m === CTRL};
        }
        if (c === 'm' && m === SHIFT) return {type: 'center'};
        if (m === CTRL) {
            if (c === 'b') return {type: 'scroll', x: 0, y: -1};
            if (c === 'f') return {type: 'scroll', x: 0, y: 1};
            if (c === 'i') return {type: 'scroll', x: -1, y: 0};
            if (c === 'a') return {type: 'scroll', x: 1, y: 0};
        }
    } else {
        if (m === CTRL) {
            switch (c) {
            case 'p': return {type: 'move', x: 0, y: -1, full: false};
            case 'n': return {type: 'move', x: 0, y: 1, full: false};
            case 'b': return {type: 'move', x: -1, y: 0, full: false};
            case 'f': return {type: 'move', x: 1, y: 0, full: false};
            case 'a': return {type: 'edge', x: -1, y: 0};
            case 'e': return {type: 'edge', x: 1, y: 0};
            case 'l': return {type: 'center'};
            }
        }
        if (m === ALT) {
            switch (c) {
            case 'a': return {type: 'move', x: 0, y: -1, full: true};
            case 'e': return {type: 'move', x: 0, y: 1, full: true};
            case 'b': return {type: 'move', x: -1, y: 0, full: true};
            case 'f': return {type: 'move', x: 1, y: 0, full: true};
            }
        }
        if (m === (ALT | SHIFT)) {
            if (c === '<') return {type: 'edge', x: 0, y: -1};
            if (c === '>') return {type: 'edge', x: 0, y: 1};
        }
        if (m === SHIFT) {
            if (c === 'p') return {type: 'scroll', x: 0, y: -1};
            if (c === 'n') return {type: 'scroll', x: 0, y: 1};
            if (c === 'b') return {type: 'scroll', x: -1, y: 0};
            if (c === 'f') return {type: 'scroll', x: 1, y: 0};
        }
    }
    if (m === 0 && /^[a-z]$/.test(c)) return {type: 'label', char: c};
    return {type: 'none'};
}

/** Keys that belong to scroll mode; anything else ends it and goes to the app (port of ScrollKeys.keeps). */
export function scrollKeeps(key, m) {
    if (isEscape(key.sym)) return true;
    if (key.text === '[' && m === CTRL) return true;
    if (m !== 0 && m !== SHIFT) return false;
    if (isTab(key.sym) || arrow(key.sym)) return true;
    return ['h', 'j', 'k', 'l', 'd', 'u', 'g'].includes(key.text);
}

export function scrollLetter(sym) {
    return {[Clutter.KEY_Left]: 'h', [Clutter.KEY_Right]: 'l', [Clutter.KEY_Down]: 'j', [Clutter.KEY_Up]: 'k'}[sym] ?? null;
}
