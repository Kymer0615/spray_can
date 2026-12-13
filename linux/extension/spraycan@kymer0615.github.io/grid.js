// Pure geometry: grid cells, label assignment, HUD placement, scroll easing (ports of SprayCanCore).

/** Label characters in preference order; vi keys take H J K L for movement. */
export function alphabet(setting, vi) {
    let chars = [...new Set((setting || 'asdfghjklqwertyuiopzxcvbnm').toLowerCase().replace(/[^a-z]/g, ''))];
    if (vi) chars = chars.filter(c => !'hjkl'.includes(c));
    return chars.length >= 2 ? chars.join('') : 'asdfgqwertyuiopzxcvbnm';
}

/** Fixed-length prefix-free labels in target order (port of HintLabels.assign). */
export function assignLabels(targets, keys) {
    let length = 1, capacity = keys.length;
    while (capacity < targets.length) {
        length++;
        capacity *= keys.length;
    }
    return targets.map((target, index) => {
        let n = index;
        const letters = new Array(length);
        for (let p = length - 1; p >= 0; p--) {
            letters[p] = keys[n % keys.length];
            n = Math.floor(n / keys.length);
        }
        return {...target, label: letters.join('')};
    });
}

/** Cells covering every monitor (port of Geometry.grid). */
export function grid(monitors, cellSize) {
    const cells = [];
    monitors.forEach((m, display) => {
        const size = Math.max(24, cellSize);
        const columns = Math.max(1, Math.ceil(m.width / size)), rows = Math.max(1, Math.ceil(m.height / size));
        const w = m.width / columns, h = m.height / rows;
        for (let row = 0; row < rows; row++) {
            for (let col = 0; col < columns; col++) {
                const x = m.x + col * w, y = m.y + row * h;
                cells.push({id: `grid-${display}-${row}-${col}`, kind: 'grid', x, y, w, h, click: {x: x + w / 2, y: y + h / 2}});
            }
        }
    });
    return cells;
}

export function contains(r, x, y) {
    return x >= r.x && y >= r.y && x < r.x + r.w && y < r.y + r.h;
}

function overlap(a, b) {
    const w = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
    const h = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
    return w > 0 && h > 0 ? w * h : 0;
}

/** First candidate with the least overlap; the pointer is never covered (port of HUDPlacement.choose). */
export function chooseSpot(candidates, avoid, pointer) {
    const box = pointer ? {x: pointer.x - 40, y: pointer.y - 40, w: 80, h: 80} : null;
    let best = null, bestCost = Infinity;
    for (const frame of candidates) {
        let cost = avoid.reduce((t, r) => t + overlap(frame, r), 0);
        if (box && overlap(frame, box) > 0) cost += 1e9;
        if (cost < bestCost) {
            best = frame;
            bestCost = cost;
        }
        if (cost === 0) break;
    }
    return best;
}

/** Share of the remaining distance sent per 120 Hz tick, or null for instant (port of ScrollAnimation). */
export function scrollFraction(smoothness) {
    if (smoothness <= 0.001) return null;
    const level = Math.min(1, Math.max(0, smoothness));
    return level <= 0.75 ? 0.5 - (0.5 - 0.18) * level / 0.75 : 0.18 - (0.18 - 0.07) * (level - 0.75) / 0.25;
}

export function scrollStep(remaining, fraction) {
    if (Math.abs(remaining) < 1) return [0, remaining];
    const magnitude = Math.min(Math.floor(Math.abs(remaining)), Math.max(1, Math.round(Math.abs(remaining * fraction))));
    const step = remaining < 0 ? -magnitude : magnitude;
    return [step, remaining - step];
}

/** Pointer position inside a scroll area, or null to leave it (port of ScrollPointerPlacement). */
export function scrollPointerPoint(placement, f) {
    const dx = Math.min(12, f.w / 2), dy = Math.min(12, f.h / 2);
    switch (placement) {
    case 'right-edge': return {x: f.x + f.w - dx, y: f.y + f.h / 2};
    case 'left-edge': return {x: f.x + dx, y: f.y + f.h / 2};
    case 'bottom-edge': return {x: f.x + f.w / 2, y: f.y + f.h - dy};
    case 'bottom-right': return {x: f.x + f.w - Math.min(16, f.w / 2), y: f.y + f.h - Math.min(16, f.h / 2)};
    case 'center': return {x: f.x + f.w / 2, y: f.y + f.h / 2};
    default: return null;
    }
}

/** Black or white text, whichever reads better on a fill (same luminance rule as the macOS app). */
export function textColorOn(hex) {
    const rgb = parseInt(hex.replace('#', ''), 16) || 0;
    const l = 0.2126 * ((rgb >> 16) & 255) / 255 + 0.7152 * ((rgb >> 8) & 255) / 255 + 0.0722 * (rgb & 255) / 255;
    return l > 0.55 ? '#141414' : '#ffffff';
}

export function parseColor(hex, fallback = [0.5, 0.5, 0.5]) {
    const m = /^#?([0-9a-f]{6})$/i.exec(hex ?? '');
    if (!m) return fallback;
    const v = parseInt(m[1], 16);
    return [((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255];
}
