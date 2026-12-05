"""Remove specks (isolated pieces smaller than 0.09 in both ways at the intended height) from the
repo copies of held designs. The source files in storage are never touched.

  python scripts/despeckle.py          clean every design that is held only for specks
  python scripts/despeckle.py ID ...   clean just these

Writes scripts/cleaned.json: for each design, the source SHA-256, the cleaned SHA-256 and the exact
pieces removed (by position in each layer's path), so scripts/sync.py can repeat the same cleaning,
with the standard library only, if it ever downloads the source file again.
A design where cleaning would remove too much (stipple shading) is left as it is and marked
"stipple-heavy"; sync.py keeps it held.
Finding specks and rendering previews needs svgpathtools, cairosvg, numpy, opencv and pillow.
"""
import csv, hashlib, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLEANED = os.path.join(ROOT, "scripts", "cleaned.json")
LAYERS = {"black": ("black", "#000", "#000000"), "frost": ("#e5e5e5",)}
NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
# cleaning that removes more than this is "stipple-heavy": the design is left alone and stays held
STIPPLE_MAX_INK_CHANGE = 0.03   # 3% of a layer's ink
STIPPLE_MAX_PIECES = 400        # pieces removed from one layer
TEXTURE_MAX_HOLES = 8           # tiny holes in the black line work that may be filled


# ---------- standard library part (sync.py uses this)
def split_subpaths(d):
    """[(text, absolute_start_xy, starts_relative)] for each subpath, text exactly as in the file."""
    starts = [m.start() for m in re.finditer(r"[Mm]", d)]
    out, prev = [], (0.0, 0.0)
    for i, s in enumerate(starts):
        text = d[s:starts[i + 1] if i + 1 < len(starts) else len(d)]
        nums = NUM.findall(text[1:])
        x, y = float(nums[0]), float(nums[1])
        rel = text[0] == "m"
        start = (prev[0] + x, prev[1] + y) if rel else (x, y)
        out.append((text, start, rel))
        prev = start  # every subpath ends with z, so the next relative move starts from here
    return out, d[:starts[0]] if starts else d


def _absolute(text, start):
    """Rewrite a subpath's leading relative move as an absolute one (same shape)."""
    m = re.match(r"m\s*" + NUM.pattern + r"[\s,]*" + NUM.pattern, text)
    rest = text[m.end():]
    if re.match(r"[\s,]*[-+.\d]", rest):  # implicit relative line-to pairs after the move
        rest = " l" + rest
    def fmt(v):
        return str(int(v)) if float(v).is_integer() else repr(v)
    return f"M{fmt(start[0])} {fmt(start[1])}" + rest


def remove_subpaths(d, drop):
    """The path data with subpaths at positions in `drop` removed; the rest unchanged."""
    if not drop:
        return d
    subs, head = split_subpaths(d)
    out, prev_kept = [head], -1
    for i, (text, start, rel) in enumerate(subs):
        if i in drop:
            continue
        if rel and prev_kept != i - 1:
            text = _absolute(text, start)
        out.append(text)
        prev_kept = i
    return "".join(out)


def clean_svg(svg, remove):
    """Apply {"black": [i, ...], "frost": [...]} to an SVG's two layer paths. Nothing else changes."""
    def fix(m):
        attrs = m.group(0)
        fill = re.search(r'\bfill="([^"]*)"', attrs)
        layer = next((k for k, v in LAYERS.items() if fill and fill.group(1).strip().lower() in v), None)
        if not layer or not remove.get(layer):
            return attrs
        return re.sub(r'(\bd=")([^"]*)(")', lambda dm: dm.group(1) + remove_subpaths(dm.group(2), set(remove[layer])) + dm.group(3), attrs, count=1)
    return re.sub(r"<path\b[^>]*>", fix, svg, flags=re.S)


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ---------- analysis part (needs the measuring packages)
def _pieces(d):
    """Each subpath in file order: bbox (canvas px), size = max(w, h), signed area of its outline."""
    from svgpathtools import parse_path
    subs, _ = split_subpaths(d)
    out = []
    for text, start, rel in subs:
        p = parse_path(_absolute(text, start) if rel else text)
        x0, x1, y0, y1 = p.bbox()
        pts = [seg.start for seg in p] + [p[-1].end]
        area = 0.5 * sum((a.real * b.imag - b.real * a.imag) for a, b in zip(pts, pts[1:]))
        out.append({"box": (x0 * 0.1, x1 * 0.1, y0 * 0.1, y1 * 0.1), "size": max(x1 - x0, y1 - y0) * 0.1, "area": area})
    big = max(out, key=lambda q: abs(q["area"]))
    for q in out:  # the largest outline is an outer edge; the opposite direction is a hole
        q["hole"] = (q["area"] > 0) != (big["area"] > 0)
    return out


def _overlap(a, b, pad=2):
    return a[0] - pad <= b[1] and b[0] - pad <= a[1] and a[2] - pad <= b[3] and b[2] - pad <= a[3]


def _box(svg):
    import measure
    m = measure._raster(svg)
    ys, xs = m.nonzero()
    return int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)


def _ink_change(before, after, layer):
    import measure
    fill = LAYERS[layer][0] if layer == "frost" else "black"
    a, b = measure._raster(before, fill), measure._raster(after, fill)
    return float((a ^ b).sum()) / max(1, int(a.sum()))


def render_thumb(svg, path, size=320):
    import cairosvg, io
    from PIL import Image
    png = cairosvg.svg2png(bytestring=svg.encode("utf-8"), output_width=size, output_height=size, background_color="white")
    Image.open(io.BytesIO(png)).convert("RGB").save(path, "WEBP", quality=85, method=6)


def plan(row, svg):
    """Which pieces to drop so no piece is under 0.09 in at the (re-computed) intended height.

    A speck is a tiny patch of one colour inside another, so it is removed with its partner in the
    other layer (a tiny black dot and the matching hole in the frost under it):
      * tiny black island          -> removed, with any tiny frost hole under it (becomes frost or stone)
      * tiny frost island on stone -> removed
      * tiny hole in the frost     -> filled (removed)
      * tiny hole in the black (a frost fleck or bare stone inside a black line or area) is texture:
        a few are filled (with the frost fleck in them); more than TEXTURE_MAX_HOLES and the design
        is "stipple-heavy" - left as it is and held, because filling would close up mesh, seeds or
        shading.
    Returns (remove, cleaned_svg, intended_height, info)."""
    layers = {}
    for m in re.finditer(r"<path\b[^>]*>", svg, re.S):
        fill = re.search(r'\bfill="([^"]*)"', m.group(0)).group(1).strip().lower()
        layer = next(k for k, v in LAYERS.items() if fill in v)
        layers[layer] = _pieces(re.search(r'\bd="([^"]*)"', m.group(0)).group(1))
    B, F = layers.get("black", []), layers.get("frost", [])
    remove, cleaned, info = None, svg, {}
    for _ in range(4):  # removing edge specks can shrink the drawing a little; repeat until stable
        w, h = _box(cleaned)
        h_in = rules.intended_height_in(row["category"], w, h)
        limit = rules.BLAST_MIN_IN * h / h_in * 1.002  # a hair over, so a piece right at the limit is not left by rounding
        tb = [i for i, q in enumerate(B) if q["size"] < limit]
        tf = [i for i, q in enumerate(F) if q["size"] < limit]
        rb, rf = set(), set()
        black_holes = [i for i in tb if B[i]["hole"]]
        for i in tb:
            if not B[i]["hole"]:
                rb.add(i)
                rf.update(j for j in tf if F[j]["hole"] and _overlap(B[i]["box"], F[j]["box"]))
        flecks_in_black = {j for j in tf if not F[j]["hole"] and any(_overlap(B[i]["box"], F[j]["box"]) for i in black_holes)}
        rf.update(j for j in tf if F[j]["hole"])
        rf.update(j for j in tf if not F[j]["hole"] and j not in flecks_in_black)
        info = {"blackIslands": len(tb) - len(black_holes), "blackHoles": len(black_holes)}
        if len(black_holes) <= TEXTURE_MAX_HOLES:
            rb.update(black_holes)
            rf.update(flecks_in_black)
        new = {"black": sorted(rb), "frost": sorted(rf)}
        if new == remove:
            break
        remove = new
        cleaned = clean_svg(svg, remove)
    return remove, cleaned, h_in, info


def main():
    rows = {r["id"]: r for r in csv.DictReader(open(os.path.join(ROOT, "sources.csv"), encoding="utf-8"))}
    held = json.load(open(os.path.join(ROOT, "held.json"), encoding="utf-8"))["items"]
    ids = sys.argv[1:] or [h["id"] for h in held if any("piece(s) under" in r for r in h["reasons"])]
    try:
        done = json.load(open(CLEANED, encoding="utf-8"))
    except Exception:
        done = {}
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor() as pool:
        for n, (id_, entry) in enumerate(pool.map(_clean_one, [(rows[i]) for i in ids], chunksize=2), 1):
            if entry:
                done[id_] = entry
            if n % 50 == 0:
                print(f"{n}/{len(ids)}", flush=True)
    json.dump(done, open(CLEANED, "w", encoding="utf-8"), indent=1, sort_keys=True)
    c = {}
    for v in done.values():
        c[v["status"]] = c.get(v["status"], 0) + 1
    print("done", c)


def _clean_one(row):
    """Clean one design (worker process). Returns (id, cleaned.json entry or None)."""
    id_ = row["id"]
    svg_path = os.path.join(ROOT, rules.svg_rel(row))
    raw = open(svg_path, "rb").read()
    if sha(raw) != row["sha256"]:
        print(f"{id_}: repo file is not the source file (already cleaned?) - skipped")
        return id_, None
    svg = raw.decode("utf-8")
    remove, cleaned, h_in, info = plan(row, svg)
    change = {k: _ink_change(svg, cleaned, k) for k in remove if remove[k]}
    entry = {"sourceSha256": row["sha256"], "intendedHeightIn": h_in, **info,
             "removed": {k: len(v) for k, v in remove.items()},
             "inkChangePct": {k: round(100 * v, 2) for k, v in change.items()}}
    heavy = [k for k in remove if len(remove[k]) > STIPPLE_MAX_PIECES or change.get(k, 0) > STIPPLE_MAX_INK_CHANGE]
    why = [f"{k}: {len(remove[k])} pieces, {round(100 * change.get(k, 0), 1)}% of the layer" for k in heavy]
    if info["blackHoles"] > TEXTURE_MAX_HOLES:
        why.insert(0, f"{info['blackHoles']} tiny openings in the black line work (mesh, seeds or shading)")
    if why:
        entry["status"] = "stipple-heavy"
        entry["why"] = "; ".join(why)
    else:
        entry.update(status="cleaned", remove={k: v for k, v in remove.items() if v}, sha256=sha(cleaned.encode("utf-8")))
        open(svg_path, "w", encoding="utf-8", newline="").write(cleaned)
        render_thumb(cleaned, os.path.join(ROOT, rules.thumb_rel(row)))
    return id_, entry


if __name__ == "__main__":
    main()
