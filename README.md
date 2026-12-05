# MonuClip stencil art

Free sandblast stencil art for monuments: line art with closed shapes, ready to cut. Made by MonuCore with AI and released into the public domain under **CC0** — use it for anything, including stones you sell. No credit needed.

- **In MonuShop:** Art Library → Online. Search by number, name or subject; click a design to download just that one.
- **Anywhere else:** `catalog.json` lists every design (number, name, subject, tags, file, preview). Files are served free at `https://cdn.jsdelivr.net/gh/MonuCore-Tech/monuclip-art@main/<path>`.

| Folder | What's in it |
|---|---|
| `svg/<subject>/` | the stencil art, one SVG per design |
| `svg/Ornaments/` | corners (left/right mirror pairs), panel borders and frames, top-of-die flourishes; made in this repo, not synced |
| `thumb/` | small previews |
| `catalog.json` | the list the programs read |
| `sources.csv` | where each design comes from (the sync job fills `svg/` and `thumb/` from it) |

Check line widths and specks after scaling art to fit; MonuShop does this when the art comes in.

Ornament entries also carry `intendedHeightIn` (the size the art is cut-ready at), `lineWidthIn` (thinnest line at that size) and `minHeightIn` (smallest height where the thinnest line is still 0.09 in). Corner entries name their mirror twin in `pair`.

Organisation emblems (fraternal orders, service seals, scouting) are not published here.

"MonuClip" and "MonuCore" are names of MonuCore; the art itself is CC0.
