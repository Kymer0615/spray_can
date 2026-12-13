"""Label generation (port of HintLabels.assign): fixed length for one result, so labels are prefix-free."""

DEFAULT_ALPHABET = "asdfghjklqwertyuiopzxcvbnm"


def alphabet(chars):
    """Unique lowercase label characters in preference order; falls back to the default when fewer than two."""
    out = []
    for ch in (chars or "").lower():
        if ch.isalnum() and ch.isascii() and ch not in out:
            out.append(ch)
    return "".join(out) if len(out) >= 2 else DEFAULT_ALPHABET


def generate(count, chars=DEFAULT_ALPHABET):
    """`count` labels of equal length in counting order (first characters vary slowest)."""
    keys = alphabet(chars)
    k = len(keys)
    length, capacity = 1, k
    while capacity < count:
        length += 1
        capacity *= k
    labels = []
    for index in range(count):
        n, letters = index, [keys[0]] * length
        for pos in range(length - 1, -1, -1):
            letters[pos] = keys[n % k]
            n //= k
        labels.append("".join(letters))
    return labels


def assign(targets, chars=DEFAULT_ALPHABET):
    """Labels targets in the given order (callers sort them deterministically first)."""
    for target, label in zip(targets, generate(len(targets), chars)):
        target.label = label
    return targets
