# Art CDN (Cloudflare R2)

One home for every free design, read by MonuShop, MonuDraw, MonuCore, MonuNiche, MonuClip, TMS and the Gifford and Rose Rock sites. Everything is CC0, so the bucket is public and nothing is signed.

| | |
|---|---|
| Bucket | `monu-art` (Cloudflare R2, account nick@monucore.com) |
| Address | `https://art.monuclip.com/` (R2 custom domain on the monuclip.com zone) |
| Source of record | this repo. A change reaches the CDN only after it is merged to `main` |
| Cost | R2 free tier: 10 GB stored, 1M writes and 10M reads a month, **no download (egress) fees**. About 0.1 GB is published today and about 6 GB if every source below is moved. A custom domain on a zone already in Cloudflare costs nothing |

## Paths

Same paths as this repo, so MonuShop only needs a new first base address.

```
catalog.json                          the one list (this repo's schema, plus "kind" on every item)
svg/<folder>/<id>.svg                 sandblast stencils
thumb/<id>.webp                       sandblast previews
granites/<stone>/granite.json + tiles granite fills (after PR #1 merges)
laser/<id>.png  laser/thumb/<id>.webp laser art (from the MonuClip database, 1,763 pieces)
starter/<id>.svg|dxf|eps|png          the 247 starter designs
niche/halftone/<id>.png               MonuNiche halftones (1,054)
niche/tonal/<id>.png + thumb/<id>.webp  MonuNiche tonal (1,763 + thumbs)
```

`catalog.json` keeps every field it has today. `base` becomes the CDN address, relative paths stay as they are, and each item gets `kind`: `sandblast`, `laser`, `granite`, `starter` or `niche`. A program that only wants sandblast art filters `kind === "sandblast"` (an item without `kind` is sandblast).

## Headers

* Files: `Cache-Control: public, max-age=86400, stale-while-revalidate=604800` (set on upload). After replacing a file, purge it in Cloudflare.
* `catalog.json`: `max-age=300`, so a new design shows up within five minutes.
* CORS (`docs/cdn/cors.json`): any origin, GET and HEAD only, so browsers and Electron can read it from any of our apps.

## Publishing

`python scripts/cdn_publish.py` is a dry run. `--upload` copies only what `catalog.json` lists (held designs never go up), skips files R2 already has, and writes `catalog.json` last. `docs/cdn/cdn-publish.workflow.yml` runs it on every merge to `main`; it needs repo secrets `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` (a token limited to the one bucket).

## Cutover

1. MonuShop: put `https://art.monuclip.com/` first in `BASES` in `app/online-art.js`, keep jsDelivr and raw.githubusercontent as fallbacks, release a new version. Old versions keep working from jsDelivr, so this repo keeps its files.
2. MonuClip: point `MONUCLIP_STORAGE` and `MONUCORE_STORAGE` origins in `lib/seo/image-routes.mjs` at the CDN.
3. MonuDraw and MonuCore editor: read `catalog.json` instead of listing the `artworks` bucket (`list_artwork_svgs`, `artwork-assets.ts`, `api/artworks/*`).
4. MonuNiche and the MonuCore finish files: stored absolute `.../artworks/...` links keep working until the bucket is closed; rewrite them first (see the inventory).
5. TMS: corner art and granite swatches.
6. Last, with Nick's yes: stop the `artworks` bucket being listable, then retire it.
