"""Publish the repo-approved art to the Cloudflare R2 bucket behind the art CDN.

The repo stays the reviewed source of record. This script only copies what catalog.json lists
(plus granites/ when present) to R2 and writes the CDN copy of catalog.json. Held designs are never
uploaded. It is safe to rerun: a file is uploaded only when its content differs from R2.

  python scripts/cdn_publish.py                 # dry run: prints the plan and counts, touches nothing
  python scripts/cdn_publish.py --out dist-cdn  # also writes the CDN catalog.json to a folder
  python scripts/cdn_publish.py --upload        # really uploads (needs the three R2_* variables below)

Needs for --upload only:  pip install boto3
  R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY   (an R2 API token limited to the monu-art bucket)
  R2_BUCKET (default monu-art)

Layout in the bucket (see docs/CDN.md):
  catalog.json                      the one list every program reads
  svg/<folder>/<id>.svg             sandblast stencils   (same path as in this repo)
  thumb/<id>.webp                   sandblast previews   (same path as in this repo)
  granites/<stone>/...              granite fills
Other kinds (laser/, starter/, niche/) are added by their own catalog sources, see docs/CDN.md.
"""
import argparse, hashlib, json, mimetypes, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CDN_BASE = "https://art.monuclip.com/"
TYPES = {".svg": "image/svg+xml", ".webp": "image/webp", ".png": "image/png", ".json": "application/json",
         ".jpg": "image/jpeg", ".dxf": "application/dxf", ".eps": "application/postscript"}
FILE_CACHE = "public, max-age=86400, stale-while-revalidate=604800"   # files change rarely; purge on change
CATALOG_CACHE = "public, max-age=300"                                  # the list is the part that moves


def ctype(path):
    return TYPES.get(os.path.splitext(path)[1].lower()) or mimetypes.guess_type(path)[0] or "application/octet-stream"


def build_plan():
    cat = json.load(open(os.path.join(ROOT, "catalog.json"), encoding="utf-8"))
    files, problems = {}, []
    for it in cat["items"]:
        for k in ("svg", "thumb"):
            rel = it.get(k)
            if rel:
                if os.path.exists(os.path.join(ROOT, rel)):
                    files[rel] = os.path.join(ROOT, rel)
                else:
                    problems.append(f"missing {rel} for {it['id']}")
    gdir = os.path.join(ROOT, "granites")
    if os.path.isdir(gdir):
        for d, _, fs in os.walk(gdir):
            for f in fs:
                p = os.path.join(d, f)
                files[os.path.relpath(p, ROOT).replace(os.sep, "/")] = p
    # CDN copy of the catalog: same schema, same relative paths, CDN base, a kind on every item.
    out = dict(cat)
    out["base"] = CDN_BASE
    out["items"] = [dict(i, kind=i.get("kind", "sandblast")) for i in cat["items"]]
    out["kinds"] = sorted({i["kind"] for i in out["items"]})
    return out, files, problems


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upload", action="store_true")
    ap.add_argument("--out", help="folder to write the CDN catalog.json to")
    a = ap.parse_args()
    cdn_cat, files, problems = build_plan()
    size = sum(os.path.getsize(p) for p in files.values())
    print(f"catalog items: {len(cdn_cat['items'])}  files to publish: {len(files)}  size: {size/1048576:.1f} MB")
    for p in problems:
        print("PROBLEM", p)
    if problems:
        sys.exit(1)
    body = json.dumps(cdn_cat, ensure_ascii=False, indent=1).encode("utf-8")
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        open(os.path.join(a.out, "catalog.json"), "wb").write(body)
        print("wrote", os.path.join(a.out, "catalog.json"))
    if not a.upload:
        print("dry run: nothing uploaded")
        return
    import boto3  # noqa: imported late so the dry run needs nothing installed
    from concurrent.futures import ThreadPoolExecutor
    bucket = os.environ.get("R2_BUCKET", "monu-art")
    s3 = boto3.client("s3", endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
                      aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"], aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
                      region_name="auto")
    have = {}
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        for o in page.get("Contents", []):
            have[o["Key"]] = o["ETag"].strip('"')

    def put(item):
        key, path = item
        if have.get(key) == md5(path):
            return 0
        s3.upload_file(path, bucket, key, ExtraArgs={"ContentType": ctype(key), "CacheControl": FILE_CACHE})
        return 1
    with ThreadPoolExecutor(16) as ex:
        n = sum(ex.map(put, files.items()))
    # catalog last, so the list never points at a file that is not there yet
    s3.put_object(Bucket=bucket, Key="catalog.json", Body=body, ContentType="application/json", CacheControl=CATALOG_CACHE)
    print(f"uploaded {n} changed files, {len(files) - n} unchanged, catalog.json written")


if __name__ == "__main__":
    main()
