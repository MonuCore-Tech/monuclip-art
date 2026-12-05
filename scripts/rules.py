"""The size and cut-ready rules, in plain Python (standard library only) so sync.py can use them.

Sizes come from scripts/metrics.json (pixels, made by scripts/measure.py); this file turns them
into inches and decides what is held back. Change a number here and rerun sync.py to re-judge.
"""

BLAST_MIN_IN = 0.09     # thinnest blastable line, and the smallest piece that counts (MonuShop hardLine / speck)
MIN_PREVIEW_INK = 0.02  # a preview with less than 2% ink counts as blank

# Intended size of a design = how long its LONGEST side is when it goes on a stone, by category (inches).
# Smaller for emblems and corners, larger for scenes. The other side follows the art's own proportions.
LONG_SIDE_IN = {
    "scenic": 12, "animals": 8, "religious": 8, "western": 8,
    "floral": 6, "family": 6, "occupation": 6, "sports": 6, "pets": 6,
    "military": 5, "symbols": 4,
    "corner": 3, "flourish": 6, "border": 12, "emblem": 4,
}
DEFAULT_LONG_SIDE_IN = 6


def safe(s):
    return "".join(c for c in s if c.isalnum() or c in " -_").strip() or "Other"


def svg_rel(row):
    return row.get("svg") or f"svg/{safe(row['folder'])}/{row['id']}.svg"


def thumb_rel(row):
    return row.get("thumb") or f"thumb/{row['id']}.webp"


def intended_height_in(category, box_w, box_h):
    """Height in inches when the longest side is LONG_SIDE_IN[category]."""
    long_side = LONG_SIDE_IN.get((category or "").lower(), DEFAULT_LONG_SIDE_IN)
    return round(long_side * box_h / max(box_w, box_h), 2)


def size_fields(category, m, h_in=None):
    """The three catalog fields from one design's metrics, or None if it can't be measured.
    h_in: a stated intended height (wins over the category rule)."""
    if not m or "boxH" not in m or not m.get("linePx"):
        return None
    h_in = h_in or intended_height_in(category, m["boxW"], m["boxH"])
    line_in = m["linePx"] * h_in / m["boxH"]
    return {
        "intendedHeightIn": h_in,
        "lineWidthIn": round(line_in, 4),
        "minHeightIn": round(h_in * BLAST_MIN_IN / line_in, 1),
    }


def failures(category, m, h_in=None):
    """Why a design must be held back (list of short reasons; empty = cut-ready)."""
    if not m:
        return []
    if m.get("error") or m.get("empty"):
        return ["could not be read: " + str(m.get("error", "empty drawing"))]
    why = []
    if m.get("blackOpen") or m.get("frostOpen"):
        why.append(f"open shapes ({m.get('blackOpen', 0) + m.get('frostOpen', 0)})")
    if m.get("otherFills") or m.get("extras"):
        why.append("colours or effects other than black and frost: " + ", ".join(list(m.get("otherFills", [])) + list(m.get("extras", []))))
    if m.get("frostPaths") != 1 or m.get("blackPaths") != 1:  # one path per colour; grouping does not matter
        why.append("black line work and frost face are not two separate layers")
    h_in = h_in or intended_height_in(category, m["boxW"], m["boxH"])  # a stated height wins
    px_per_in = m["boxH"] / h_in
    speck_px = BLAST_MIN_IN * px_per_in
    for layer in ("black", "frost"):
        n = sum(1 for p in m.get(layer + "SmallPx", []) if p < speck_px)
        if n:
            why.append(f"{n}{'+' if n >= 20 else ''} {layer} piece(s) under {BLAST_MIN_IN} in at {h_in} in tall")
    ink = m.get("previewInk")
    if ink is None:
        why.append("no preview image")
    elif ink < MIN_PREVIEW_INK:
        why.append("preview is blank or nearly empty")
    return why


def reason_kind(why):
    """Group a reason for the HELD.md count (strip the numbers)."""
    import re
    if why.startswith("stipple-heavy"):
        return "stipple-heavy (the detail is made of specks or tiny openings; cleaning would strip it)"
    if "under" in why and "piece" in why:
        return "pieces smaller than %s in at the intended height (specks)" % BLAST_MIN_IN
    return re.sub(r"\d+", "N", why)
