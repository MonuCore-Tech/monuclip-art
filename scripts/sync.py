"""Fill this repo from sources.csv: download each design's stencil SVG and preview,
check the SVG against its SHA-256, size it, check it is cut-ready, and write catalog.json.
Runs in GitHub Actions (.github/workflows/sync.yml); safe to rerun (only missing files download).

Beyond the download (standard library only), three things happen to every design:
  * size     intendedHeightIn / lineWidthIn / minHeightIn, from scripts/metrics.json (made by
             scripts/measure.py, which needs numpy + opencv + cairosvg) using scripts/rules.py.
             A sources.csv column with the same name overrides the measured value, and a value
             already in the old catalog.json is kept when nothing newer exists.
  * clean    a repo copy can differ from its source: scripts/despeckle.py removed specks and
             recorded exactly which pieces in scripts/cleaned.json. If such a file is missing, sync
             downloads the source and repeats that cleaning, so the cleaning is never undone.
             catalog.json carries the SHA-256 of the file in the repo.
  * check    cut-ready rules in scripts/rules.py. A design that fails, or is listed in
             scripts/hold.json, is left out of catalog.json (its files stay in the repo) and
             written to held.json + HELD.md with the reason.
"""
import csv, hashlib, json, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rules
import despeckle  # standard-library part only, unless new specks have to be found

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "monuclip-art-sync/1.0"}
SIZE_FIELDS = ("intendedHeightIn", "lineWidthIn", "minHeightIn")


def enc(url):
    """Encode spaces and & in folder names ("Deer & Elk")."""
    p = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(p._replace(path=urllib.parse.quote(urllib.parse.unquote(p.path), safe="/")))


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(enc(url), headers=UA), timeout=30) as r:
                return r.read()
        except Exception as e:  # network hiccup: wait and retry
            if i == tries - 1:
                raise
            time.sleep(2 + 3 * i)


def load_json(path, default):
    try:
        return json.load(open(os.path.join(ROOT, path), encoding="utf-8"))
    except Exception:
        return default


def number(v):
    try:
        return float(v) if v is not None and str(v).strip() != "" else None
    except ValueError:
        return None


def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "sources.csv"), encoding="utf-8")))
    cleaned = load_json("scripts/cleaned.json", {})

    def fetch(r):
        svg_rel, thumb_rel = rules.svg_rel(r), rules.thumb_rel(r)
        svg_abs, thumb_abs = os.path.join(ROOT, svg_rel), os.path.join(ROOT, thumb_rel)
        try:
            c = cleaned.get(r["id"], {})
            if not os.path.exists(svg_abs):
                data = get(r["svg_url"])
                if hashlib.sha256(data).hexdigest() != r["sha256"]:
                    raise ValueError("SVG does not match its SHA-256")
                if c.get("status") == "cleaned" and c.get("sourceSha256") == r["sha256"]:
                    # repeat the despeckle that was done to the repo copy (scripts/cleaned.json)
                    data = despeckle.clean_svg(data.decode("utf-8"), c["remove"]).encode("utf-8")
                    if hashlib.sha256(data).hexdigest() != c["sha256"]:
                        raise ValueError("cleaned SVG does not match its recorded SHA-256")
                os.makedirs(os.path.dirname(svg_abs), exist_ok=True)
                open(svg_abs, "wb").write(data)
            if not os.path.exists(thumb_abs) and c.get("status") == "cleaned":
                try:  # the stored preview shows the specks; draw a fresh one if the packages are here
                    despeckle.render_thumb(open(svg_abs, encoding="utf-8").read(), thumb_abs)
                except Exception:
                    pass
            if not os.path.exists(thumb_abs) and r.get("thumb_url"):
                try:
                    data = get(r["thumb_url"])
                    os.makedirs(os.path.dirname(thumb_abs), exist_ok=True)
                    open(thumb_abs, "wb").write(data)
                except Exception:
                    pass  # a missing preview never blocks the design (the check below holds it back)
        except Exception as e:
            return None, f"{r['id']}: {e}"
        return {
            "id": r["id"], "name": r["name"], "category": r["category"], "folder": r["folder"],
            "tags": [t for t in r["tags"].split("|") if t],
            "svg": svg_rel, "thumb": thumb_rel if os.path.exists(thumb_abs) else None,
            # the SHA-256 of the file actually here (a cleaned copy differs from the source)
            "bytes": os.path.getsize(svg_abs), "sha256": hashlib.sha256(open(svg_abs, "rb").read()).hexdigest(),
        }, None

    designs, problems = [], []
    with ThreadPoolExecutor(16) as pool:
        for n, (item, problem) in enumerate(pool.map(fetch, rows), 1):
            if item:
                designs.append(item)
            else:
                problems.append(problem)
            if n % 50 == 0:
                print(f"{n}/{len(rows)} checked, {len(problems)} problem(s)", flush=True)

    # ---- designs made in this repo ("source": "repo", e.g. svg/Ornaments/): not in sources.csv,
    # kept from the old catalog.json or, if they are held back, from held.json
    old_cat = load_json("catalog.json", {})
    old_items = {i["id"]: i for i in old_cat.get("items", [])}
    repo = {i["id"]: i for i in old_cat.get("items", []) if i.get("source") == "repo"}
    for h in load_json("held.json", {}).get("items", []):
        if h.get("item", {}).get("source") == "repo":
            repo.setdefault(h["id"], h["item"])
            old_items.setdefault(h["id"], h["item"])
    have = {d["id"] for d in designs}
    for i, it in repo.items():
        p = os.path.join(ROOT, it["svg"])
        if i in have or not os.path.exists(p):
            continue
        d = {**it, "sha256": hashlib.sha256(open(p, "rb").read()).hexdigest(), "bytes": os.path.getsize(p)}
        designs.append(d)
        # a row-like record so measuring and checking treat it like any other design
        rows.append({"id": i, "name": it["name"], "category": it.get("category", ""), "folder": it.get("folder", ""),
                     "svg": it["svg"], "thumb": it.get("thumb") or "", "sha256": d["sha256"],
                     **{k: it.get(k, "") for k in SIZE_FIELDS}})

    # ---- size and cut-ready check
    by_id = {r["id"]: r for r in rows}
    metrics = load_json("scripts/metrics.json", {})
    file_sha = {d["id"]: d["sha256"] for d in designs}
    need = [r for r in rows if r["id"] in file_sha and metrics.get(r["id"], {}).get("sha256") != file_sha[r["id"]]]
    if need:
        try:
            import measure  # needs numpy, opencv, cairosvg, pillow, svgpathtools
            metrics = measure.update(rows)
        except ImportError as e:
            print(f"WARNING: cannot measure {len(need)} new design(s) ({e}); they get no size fields and no cut-ready check")
    manual = load_json("scripts/hold.json", {})
    items, held, unsized = [], [], []
    for d in designs:
        r, m = by_id[d["id"]], metrics.get(d["id"])
        if m and m.get("sha256") != d["sha256"]:
            m = None
        fields = {}
        measured = rules.size_fields(d["category"], m, number(r.get("intendedHeightIn"))) if m else None
        old = old_items.get(d["id"], {})
        for k in SIZE_FIELDS:
            v = number(r.get(k))                                   # 1. a value written in sources.csv
            if v is None and measured:
                v = measured[k]                                    # 2. measured from the art
            if v is None and old.get("sha256") == d["sha256"]:
                v = old.get(k)                                     # 3. kept from the last catalog
            if v is not None:
                fields[k] = v
        if len(fields) < len(SIZE_FIELDS):
            unsized.append(d["id"])
        for k, v in old.items():  # keep any other field already in the catalog (pair, source, ...)
            if k not in d and k not in SIZE_FIELDS:
                d[k] = v
        reasons = list(rules.failures(d["category"], m, fields.get("intendedHeightIn")))
        if cleaned.get(d["id"], {}).get("status") == "stipple-heavy":
            reasons.insert(0, "stipple-heavy: the shading is made of specks; cleaning would strip it (" + cleaned[d["id"]].get("why", "") + ")")
        if d["id"] in manual:
            reasons.insert(0, manual[d["id"]])
        if reasons:
            h = {"id": d["id"], "name": d["name"], "category": d["category"], "reasons": reasons}
            if d.get("source") == "repo":
                h["item"] = {**d, **fields}  # the only copy of a repo-made entry while it is held
            held.append(h)
        else:
            items.append({**d, **fields})

    catalog = {
        "name": "MonuClip stencil art", "license": "CC0-1.0",
        "updated": time.strftime("%Y-%m-%d"), "count": len(items), "held": len(held),
        "base": "https://cdn.jsdelivr.net/gh/MonuCore-Tech/monuclip-art@main/",
        "sizes": {
            "unit": "inches",
            "intendedHeightIn": "height of the drawing when its longest side is the length set for its category (README)",
            "lineWidthIn": "thinnest black line (5th percentile of line width) at intendedHeightIn",
            "minHeightIn": f"smallest height at which the thinnest line is still {rules.BLAST_MIN_IN} in",
        },
        "items": items,
    }
    same = old_cat.get("items") == items and old_cat.get("held") == len(held)
    if not same:
        json.dump(catalog, open(os.path.join(ROOT, "catalog.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    write_held(held, len(designs))
    print(f"{len(items)} designs in the catalog; {len(held)} held back; {len(problems)} problem(s)")
    if unsized:
        print(f"WARNING: {len(unsized)} design(s) have no size fields (not measured yet): {', '.join(unsized[:10])}")
    for p in problems:
        print("  " + p)
    return 1 if problems and not items else 0


def write_held(held, total):
    """held.json for programs, HELD.md for people. Files of held designs stay in svg/ and thumb/."""
    held = sorted(held, key=lambda h: h["id"])
    json.dump({"count": len(held), "items": held}, open(os.path.join(ROOT, "held.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    kinds = {}
    for h in held:
        for why in h["reasons"]:
            key = rules.reason_kind(why)
            kinds.setdefault(key, set()).add(h["id"])
    lines = [
        "# Held back", "",
        f"{len(held)} of {total} designs are not in `catalog.json` because they failed a check, so MonuShop's Online art tab does not list them. "
        "Their files are still in `svg/` and `thumb/` (nothing is deleted). This file is rewritten by `scripts/sync.py`.", "",
        "Checks: closed shapes only; no piece under 0.09 in at the design's intended height; only black and frost; "
        "black line work and frost face as two separate layers; a preview that shows the design. "
        "Change a rule in `scripts/rules.py` (or add an id and reason to `scripts/hold.json`) and rerun the sync.", "",
        "## Count by reason", "",
    ]
    for key, ids in sorted(kinds.items(), key=lambda kv: -len(kv[1])):
        lines.append(f"- {key}: {len(ids)}")
    lines += ["", "## Designs", "", "| ID | Name | Why |", "|---|---|---|"]
    for h in held:
        lines.append(f"| {h['id']} | {h['name'].replace('|', '/')} | {'; '.join(h['reasons'])} |")
    open(os.path.join(ROOT, "HELD.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
