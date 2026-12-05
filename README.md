# MonuClip stencil art

Free sandblast stencil art for monuments: line art with closed shapes, ready to cut. Made by MonuCore with AI and released into the public domain under **CC0** — use it for anything, including stones you sell. No credit needed.

- **In MonuShop:** Art Library → Online. Search by number, name or subject; click a design to download just that one.
- **Anywhere else:** `catalog.json` lists every design (number, name, subject, tags, file, preview). Files are served free at `https://cdn.jsdelivr.net/gh/MonuCore-Tech/monuclip-art@main/<path>`.

| Folder | What's in it |
|---|---|
| `svg/<subject>/` | the stencil art, one SVG per design |
| `thumb/` | small previews |
| `catalog.json` | the list the programs read (only designs that pass the checks below) |
| `held.json`, `HELD.md` | designs held back from the list, and why (their files stay in `svg/` and `thumb/`) |
| `scripts/` | `sync.py` (fills the repo and writes the list), `measure.py` (measures each design), `rules.py` (the size and check rules), `metrics.json` (what was measured), `hold.json` (designs held by hand) |
| `sources.csv` | where each design comes from (the sync job fills `svg/` and `thumb/` from it) |

## Real sizes

The files are 2048 px squares with no inches in them, so each `catalog.json` entry says how big the design is meant to be:

| Field | Meaning |
|---|---|
| `intendedHeightIn` | height of the drawing, in inches, when its **longest side** is the length set for its category (below). The other side follows the art's own proportions. |
| `lineWidthIn` | the thinnest black line at that height, measured from the art: 2 x the distance to the line's edge along the line centres (distance transform of the black layer), taking the 5th percentile so a few tapered tips do not set the number. Pieces too small to count as a line (specks) are left out. |
| `minHeightIn` | the smallest height at which that thinnest line is still 0.09 in (the blast minimum): `intendedHeightIn x 0.09 / lineWidthIn`. Below this, MonuShop has to rebuild the lines (Min Line) instead of just scaling. |

Longest side by category: scenes 12 in; animals, religious, western 8 in; floral, family, occupation, sports, pets 6 in; military 5 in; symbols and emblems 4 in; corners 3 in; borders 12 in; flourishes 6 in; anything else 6 in. The table is in `scripts/rules.py`.

`scripts/sync.py` keeps these fields on every run. Where a design has no measurement it keeps the value from the old catalog; a column of the same name in `sources.csv` (`intendedHeightIn`, `lineWidthIn`, `minHeightIn`) wins over a measured value. New designs are measured by `scripts/measure.py`, which `sync.py` runs when the packages in the workflow are installed.

## Layers

Every stencil SVG is two top-level groups with one path each: the **frost face** (`fill="#E5E5E5"`, class `fil1`) underneath and the **black line work** (`fill="black"`, class `fil0`) on top. MonuShop and any other program can tell them apart by that fill. Keep it that way for new art: no other colours, strokes, effects, text or images.

## Cut-ready checks

`scripts/sync.py` holds a design back (leaves it out of `catalog.json`, lists it in `HELD.md`) when any of these fails at its intended height:

- every shape is closed;
- no piece (black or frost, including holes) is smaller than 0.09 in both ways, the same test as MonuShop's Cut Check;
- only black and frost, no strokes or effects;
- black line work and frost face are two separate layers;
- the preview picture shows the design (not blank).

Check line widths and specks after scaling art to fit; MonuShop does this when the art comes in.

Organisation emblems (fraternal orders, service seals, scouting) are not published here.

"MonuClip" and "MonuCore" are names of MonuCore; the art itself is CC0.
