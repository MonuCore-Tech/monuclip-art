"""Measure every design: its drawn size, black line width, smallest piece, closed shapes, layers, preview.

Needs numpy, opencv-python-headless, cairosvg, pillow, svgpathtools (the sync workflow installs them).
Writes scripts/metrics.json, keyed by design id and tied to the SVG's SHA-256, so a design is
only measured again when its file changes. Units here are pixels of the 2048 x 2048 canvas;
scripts/rules.py turns them into inches.

  python scripts/measure.py            measure designs that are new or changed
  python scripts/measure.py --all      measure everything again
"""
import csv, hashlib, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
METRICS = os.path.join(ROOT, "scripts", "metrics.json")
CANVAS = 2048
LINE_PERCENTILE = 5          # "thinnest line" = 5th percentile of stroke width along the line centres
FROST = "#e5e5e5"
BLACKS = {"black", "#000", "#000000"}


def _layers(svg):
    """Top-level groups with their fill and path data."""
    out = []
    for g in re.findall(r"<g\b[^>]*>(.*?)</g>", svg, re.S):
        for m in re.finditer(r"<path\b([^>]*?)/?>", g, re.S):
            a = m.group(1)
            fill = re.search(r'\bfill="([^"]*)"', a)
            d = re.search(r'\bd="([^"]*)"', a)
            out.append({"fill": (fill.group(1).strip().lower() if fill else None), "d": d.group(1) if d else ""})
    return out


def _raster(svg_text, only_fill=None):
    """Render to a 2048 px alpha mask (True where ink). only_fill keeps one layer."""
    import cairosvg, cv2, numpy as np
    s = svg_text
    if only_fill:  # drop every path of another colour (groups are kept; MonuShop flattens them anyway)
        def keep(m):
            return m.group(0) if re.search(r'fill="%s"' % re.escape(only_fill), m.group(0), re.I) else ""
        s = re.sub(r"<path\b[^>]*>", keep, s, flags=re.S)
    png = cairosvg.svg2png(bytestring=s.encode("utf-8"), output_width=CANVAS, output_height=CANVAS)
    a = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    return a[:, :, 3] > 127


def _subpaths(d):
    """Per-subpath (width, height, closed) in canvas pixels (the group scales path units by 0.1)."""
    from svgpathtools import parse_path
    out = []
    for sp in parse_path(d).continuous_subpaths():
        x0, x1, y0, y1 = sp.bbox()
        out.append(((x1 - x0) * 0.1, (y1 - y0) * 0.1, bool(sp.isclosed())))
    return out


def _line_width(mask, min_piece_px, percentile=LINE_PERCENTILE):
    """Thinnest-line width in px: low percentile of 2 x distance-to-edge along the line centres."""
    import cv2, numpy as np
    m = mask.astype(np.uint8)
    # leave out pieces too small to count as lines (specks are reported separately)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    keep = np.zeros(n, bool)
    keep[1:] = (np.maximum(stats[1:, cv2.CC_STAT_WIDTH], stats[1:, cv2.CC_STAT_HEIGHT]) >= min_piece_px)
    m = keep[lab].astype(np.uint8)
    if not m.any():
        return None
    dt = cv2.distanceTransform(m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
    ridge = (dt >= cv2.dilate(dt, np.ones((3, 3), np.uint8))) & (dt >= 1)
    w = 2 * dt[ridge] - 1
    return float(np.percentile(w, percentile)) if w.size else None


def preview_info(path):
    """How much of the preview picture is ink (not white). None if missing or unreadable."""
    if not path or not os.path.exists(path):
        return None
    from PIL import Image
    import numpy as np
    try:
        g = np.asarray(Image.open(path).convert("L"))
    except Exception:
        return None
    return float((g < 235).mean())


def measure_one(args):
    id_, svg_path, thumb_path, sha = args
    try:
        raw = open(svg_path, "rb").read()
        svg = raw.decode("utf-8", "replace")
        layers = _layers(svg)
        frost = [l for l in layers if l["fill"] == FROST]
        black = [l for l in layers if l["fill"] in BLACKS]
        other_fills = sorted({str(l["fill"]) for l in layers if l["fill"] != FROST and l["fill"] not in BLACKS})
        groups = len(re.findall(r"<g\b", svg))
        extras = [t for t in ("stroke=", "style=", "<image", "Gradient", "opacity", "<text", "<use", "<filter", "<mask", "<clipPath") if t in svg]
        union = _raster(svg)
        ys, xs = union.nonzero()
        if not xs.size:
            return id_, {"sha256": sha, "empty": True}
        box_w, box_h = int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)
        res = {"sha256": sha, "boxW": box_w, "boxH": box_h,
               "groups": groups, "frostPaths": len(frost), "blackPaths": len(black),
               "otherFills": other_fills, "extras": extras}
        for name, ls in (("black", black), ("frost", frost)):
            subs = [s for l in ls for s in _subpaths(l["d"])]
            res[name + "Subpaths"] = len(subs)
            res[name + "Open"] = sum(1 for s in subs if not s[2])
            res[name + "MinPiecePx"] = round(min((max(s[0], s[1]) for s in subs), default=0), 2)
            # the 20 smallest pieces: enough to tell which ones are specks at any height
            res[name + "SmallPx"] = sorted(round(max(s[0], s[1]), 2) for s in subs)[:20]
        bm = _raster(svg, "black") if black else None
        res["blackInkPx"] = int(bm.sum()) if bm is not None else 0
        res["linePx"] = _line_width(bm, 4) if bm is not None else None
        res["linePxMedian"] = _line_width(bm, 4, 50) if bm is not None else None
        res["previewInk"] = preview_info(thumb_path)
        return id_, res
    except Exception as e:  # report, never crash the run
        return id_, {"sha256": sha, "error": f"{type(e).__name__}: {e}"}


def update(rows, redo=False):
    """Measure designs (rows of sources.csv) that are new or changed. Returns and saves the metrics."""
    try:
        metrics = json.load(open(METRICS, encoding="utf-8"))
    except Exception:
        metrics = {}
    jobs = []
    for r in rows:  # every design in sources.csv, including ones held back from the catalog
        svg_rel, thumb_rel = rules.svg_rel(r), rules.thumb_rel(r)
        if not os.path.exists(os.path.join(ROOT, svg_rel)):
            continue
        old = metrics.get(r["id"])
        file_sha = hashlib.sha256(open(os.path.join(ROOT, svg_rel), "rb").read()).hexdigest()  # cleaned copies differ from the source
        if redo or not old or old.get("sha256") != file_sha or "linePxMedian" not in old:
            t = os.path.join(ROOT, thumb_rel)
            jobs.append((r["id"], os.path.join(ROOT, svg_rel), t if os.path.exists(t) else None, file_sha))
    print(f"measuring {len(jobs)} design(s)", flush=True)
    if jobs:
        with ProcessPoolExecutor() as pool:
            for n, (id_, r) in enumerate(pool.map(measure_one, jobs, chunksize=4), 1):
                metrics[id_] = r
                if n % 100 == 0:
                    print(f"{n}/{len(jobs)}", flush=True)
    metrics = dict(sorted(metrics.items()))  # repo-made designs are measured too, so nothing is pruned here
    json.dump(metrics, open(METRICS, "w", encoding="utf-8"), indent=0, sort_keys=True)
    return metrics


def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "sources.csv"), encoding="utf-8")))
    update(rows, redo="--all" in sys.argv)
    print("done")


if __name__ == "__main__":
    main()
