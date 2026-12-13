"""Label color schemes (port of Appearance.swift): CIELAB distances drive color grouping."""
import math

LABEL_PALETTE = ["E5484D", "F76B15", "FFC53D", "30A46C", "05A2C2", "0090FF", "8E4EC6", "D6409F"]
SCHEMES = {
    "vivid": LABEL_PALETTE,
    # Soft fills with dark text; gentler on busy screens.
    "pastel": ["F4A7B9", "9FE2E0", "FBE7A1", "B9C3F7", "C7DDB5", "FFC8A2", "A9D6F5", "E0BBE4"],
    # Okabe-Ito based: distinguishable with red-green color blindness.
    "colorblind": ["E69F00", "0072B2", "009E73", "882255", "1A1A1A", "999999", "DDCC77", "D55E00"],
    # Deep, saturated colors with white text; stands out on light windows.
    "bold": ["B3123B", "1B7340", "303F9F", "6D4C41", "A84300", "5D6B00", "6A1B9A", "37474F"],
    # Bright colors that stand out on dark windows.
    "neon": ["B6FF3B", "A66BFF", "FF4545", "22E5FF", "FFC23B", "2BFF88", "FF3DD8", "3BFFD1"],
}


def scheme(name):
    """Hex colors of a scheme; unknown names fall back to vivid like LabelColorScheme.named."""
    return SCHEMES.get(name or "", LABEL_PALETTE)


def lab(hex_color):
    """Six-digit sRGB hex → CIELAB (D65), where Euclidean distance approximates perceived difference."""
    rgb = int(hex_color, 16) if len(hex_color) == 6 else 0

    def linear(shift):
        c = ((rgb >> shift) & 255) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = linear(16), linear(8), linear(0)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def f(t):
        return math.copysign(abs(t) ** (1 / 3), t) if t > 0.008856 else 7.787 * t + 16 / 116

    return (116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z)))


def distance(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def text_color(hex_color):
    """Black-ish or white label text, whichever reads better (same rule as Settings.textColor)."""
    rgb = int(hex_color, 16)
    lum = 0.2126 * ((rgb >> 16) & 255) / 255 + 0.7152 * ((rgb >> 8) & 255) / 255 + 0.0722 * (rgb & 255) / 255
    return "#141414" if lum > 0.55 else "#ffffff"
