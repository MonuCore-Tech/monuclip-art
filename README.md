# MonuClip stencil art

Free sandblast stencil art for monuments: line art with closed shapes, ready to cut. Made by MonuCore with AI and released into the public domain under **CC0** — use it for anything, including stones you sell. No credit needed.

- **In MonuShop:** Art Library → Online. Search by number, name or subject; click a design to download just that one.
- **Anywhere else:** `catalog.json` lists every design (number, name, subject, tags, file, preview). Files are served free at `https://cdn.jsdelivr.net/gh/MonuCore-Tech/monuclip-art@main/<path>`.

| Folder | What's in it |
|---|---|
| `svg/<subject>/` | the stencil art, one SVG per design |
| `svg/Ornaments/` | corners (left/right mirror pairs), panel borders and frames, top-of-die flourishes; made in this repo, not synced |
| `thumb/` | small previews |
| `catalog.json` | the list the programs read (only designs that pass the checks below) |
| `held.json`, `HELD.md` | designs held back from the list, and why (their files stay in `svg/` and `thumb/`) |
| `granites/<stone>/` | seamless 12 in granite fills for proofs: `polish.jpg`, `frost.jpg`, `rough.jpg` (2048 px), two rock-pitch strips `pitch-h.jpg` (2048 x 256, 24 x 3 in, for a pitched top edge) and `pitch-v.jpg` (256 x 2048, 3 x 24 in, for pitched sides), and `granite.json` (display name, tile size, and a `pitching` block giving each strip's true size). The strips sit outside `finishes` so older readers ignore them. Finish brightness follows the shop rule that natural stone reads lighter than polish: frost is made from the polish (`magick polish.jpg -evaluate multiply 0.55 -evaluate add 50%`), and rough and both pitch strips are scaled by 0.7 and lifted so their average sits 30% of the way from the polish brightness to white. On every stone, polish is darkest, rock pitch and rough are lighter, and frost is lightest. Folder names are lowercase with dashes, e.g. `india-red`. |
| `granites/index.json` | the list of granite fills (files, sizes, SHA-256); rebuild with `python3 scripts/build_granite_index.py` |
| `scripts/` | `sync.py` (fills the repo and writes the list), `measure.py` (measures each design), `rules.py` (the size and check rules), `metrics.json` (what was measured), `hold.json` (designs held by hand), `despeckle.py` + `cleaned.json` (specks removed from repo copies) |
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

Every stencil SVG has exactly one path per colour: the **frost face** (`fill="#E5E5E5"`, class `fil1`) underneath and the **black line work** (`fill="black"` or `#000000`, class `fil0`) on top. Synced MonuClip files put each in its own group; ornaments keep both in one group. MonuShop flattens groups and tells the layers apart by fill. Keep it that way for new art: no other colours, strokes, effects, text or images.

## Cut-ready checks

`scripts/sync.py` holds a design back (leaves it out of `catalog.json`, lists it in `HELD.md`) when any of these fails at its intended height:

- every shape is closed;
- no piece (black or frost, including holes) is smaller than 0.09 in both ways, the same test as MonuShop's Cut Check;
- only black and frost, no strokes or effects;
- black line work and frost face are two separate layers;
- the preview picture shows the design (not blank).

## Cleaned copies (specks removed)

Some repo copies differ from their source file in storage: `scripts/despeckle.py` removed specks (isolated black or frost pieces under 0.09 in both ways at the intended height, together with the matching hole in the other layer) and drew a new preview. Real line work is never removed. A design whose detail is made of tiny openings or dots (mesh, seeds, stipple shading) is left as it is and held back as **stipple-heavy**. `scripts/cleaned.json` records the source SHA-256, the cleaned SHA-256 and exactly which pieces went, so if the sync ever downloads a source file again it repeats the same cleaning (standard library only) and checks the result. The `sha256` in `catalog.json` is always the hash of the file in this repo. The storage files are not changed.

Check line widths and specks after scaling art to fit; MonuShop does this when the art comes in.

Ornament entries (`"source": "repo"`) state their own `intendedHeightIn`, `lineWidthIn` and `minHeightIn` (the size the art is cut-ready at); the sync keeps them, checks them at that stated height, and keeps any other field such as `pair` (a corner's mirror twin). A held repo-made entry is kept in `held.json` until it passes.

Organisation emblems (fraternal orders, service seals, scouting) are not published here.

"MonuClip" and "MonuCore" are names of MonuCore; the art itself is CC0.
