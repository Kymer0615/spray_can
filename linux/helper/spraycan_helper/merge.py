"""OCR/element merging: ports of Geometry.merge and Geometry.mergeText (Navigation.swift)."""


def _intersection_area(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w >= 0 and h >= 0 else None


def merge(existing, added):
    """Appends added targets that do not overlap an existing one by more than 65% of the smaller."""
    result = list(existing)
    for t in added:
        if t.w <= 1 or t.h <= 1:
            continue
        duplicate = False
        for other in result:
            if t.id == other.id:
                duplicate = True
                break
            shared = _intersection_area(t.rect, other.rect)
            if shared is not None and shared / max(1.0, min(t.area, other.area)) > 0.65:
                duplicate = True
                break
        if not duplicate:
            result.append(t)
    return result


def merge_text(elements, text):
    """OCR text is dropped where an element already labels it: text mostly inside an element, centered
    on an element not much larger than the text, or next to an element with the same title. A large
    element does not claim text that merely reaches into it."""
    def normalized(s):
        return (s or "").strip().lower()

    def known(c):
        a = max(1.0, c.area)
        cx, cy = c.x + c.w / 2, c.y + c.h / 2
        words = normalized(c.name)
        for e in elements:
            if e.x - 4 <= cx <= e.x + e.w + 4 and e.y - 4 <= cy <= e.y + e.h + 4 and e.area <= a * 8:
                return True
            if not words or normalized(e.name) != words:
                continue
            reach = max(c.h, 8)
            if e.x - reach <= c.x + c.w and c.x <= e.x + e.w + reach and e.y - reach <= c.y + c.h and c.y <= e.y + e.h + reach:
                return True
        return False
    return merge(elements, [c for c in text if not known(c)])
