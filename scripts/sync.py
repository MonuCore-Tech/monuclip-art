"""Fill this repo from sources.csv: download each design's stencil SVG and preview,
check the SVG against its SHA-256, and write catalog.json. Standard library only.
Runs in GitHub Actions (.github/workflows/sync.yml); safe to rerun (only missing files download)."""
import csv, hashlib, json, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "monuclip-art-sync/1.0"}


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


def safe(s):
    return "".join(c for c in s if c.isalnum() or c in " -_").strip() or "Other"


def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "sources.csv"), encoding="utf-8")))
    def fetch(r):
        svg_rel = f"svg/{safe(r['folder'])}/{r['id']}.svg"
        thumb_rel = f"thumb/{r['id']}.webp"
        svg_abs, thumb_abs = os.path.join(ROOT, svg_rel), os.path.join(ROOT, thumb_rel)
        try:
            if not os.path.exists(svg_abs):
                data = get(r["svg_url"])
                if hashlib.sha256(data).hexdigest() != r["sha256"]:
                    raise ValueError("SVG does not match its SHA-256")
                os.makedirs(os.path.dirname(svg_abs), exist_ok=True)
                open(svg_abs, "wb").write(data)
            if not os.path.exists(thumb_abs) and r.get("thumb_url"):
                try:
                    data = get(r["thumb_url"])
                    os.makedirs(os.path.dirname(thumb_abs), exist_ok=True)
                    open(thumb_abs, "wb").write(data)
                except Exception:
                    pass  # a missing preview never blocks the design
        except Exception as e:
            return None, f"{r['id']}: {e}"
        return {
            "id": r["id"], "name": r["name"], "category": r["category"], "folder": r["folder"],
            "tags": [t for t in r["tags"].split("|") if t],
            "svg": svg_rel, "thumb": thumb_rel if os.path.exists(thumb_abs) else None,
            "bytes": os.path.getsize(svg_abs), "sha256": r["sha256"],
        }, None

    items, problems = [], []
    with ThreadPoolExecutor(16) as pool:
        for n, (item, problem) in enumerate(pool.map(fetch, rows), 1):
            if item:
                items.append(item)
            else:
                problems.append(problem)
            if n % 50 == 0:
                print(f"{n}/{len(rows)} checked, {len(problems)} problem(s)", flush=True)
    # Keep designs that live only in this repo ("source": "repo", e.g. svg/Ornaments/) and any extra
    # fields (sizes etc.) already in catalog.json, so a sync never drops them.
    try:
        prev = json.load(open(os.path.join(ROOT, "catalog.json"), encoding="utf-8")).get("items", [])
    except Exception:
        prev = []
    prev_by_id = {p["id"]: p for p in prev}
    for it in items:
        for k, v in prev_by_id.get(it["id"], {}).items():
            it.setdefault(k, v)
    ids = {it["id"] for it in items}
    items += [p for p in prev if p.get("source") == "repo" and p["id"] not in ids
              and os.path.exists(os.path.join(ROOT, p["svg"]))]
    catalog = {
        "name": "MonuClip stencil art", "license": "CC0-1.0",
        "updated": time.strftime("%Y-%m-%d"), "count": len(items),
        "base": "https://cdn.jsdelivr.net/gh/MonuCore-Tech/monuclip-art@main/",
        "items": items,
    }
    old = None
    try:
        old = json.load(open(os.path.join(ROOT, "catalog.json"), encoding="utf-8"))
    except Exception:
        pass
    if not old or old.get("items") != items:
        json.dump(catalog, open(os.path.join(ROOT, "catalog.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"{len(items)} designs in the catalog; {len(problems)} problem(s)")
    for p in problems:
        print("  " + p)
    return 1 if problems and not items else 0


if __name__ == "__main__":
    sys.exit(main())
