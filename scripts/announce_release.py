"""Announce a release to Snickurz fans through GoHighLevel.

1. Writes the release name, link and notes into the Snickurz sub-account's
   custom values (Latest Release Name / URL / Notes).
2. Adds the `release-notify` tag to every contact tagged `snickurz-fans`
   (or just one contact when TEST_EMAIL is set). The GHL workflow
   "Snickurz - New Release Announcement" sends the email, then removes the tag.

Needs the GHL_TOKEN secret (a Snickurz Private Integration key with
contacts and custom values read/write).
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API = "https://services.leadconnectorhq.com"
LOCATION_ID = "NZY3wplk0tTc22y9Dmey"  # Snickurz sub-account
CUSTOM_VALUES = {
    "name": ("0CQIQHZUMtDqDGVO6IKY", "Latest Release Name"),
    "url": ("inQQRDqstBgh9jFK1eSM", "Latest Release URL"),
    "notes": ("a1Af5EFRss06k78Ym0Nz", "Latest Release Notes"),
}
FAN_TAG = "snickurz-fans"
TRIGGER_TAG = "release-notify"

TOKEN = os.environ.get("GHL_TOKEN", "")
if not TOKEN:
    sys.exit("GHL_TOKEN secret is missing.")


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        API + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Version": "2021-07-28",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            sys.exit(f"{method} {path} failed: {e.code} {e.read().decode()[:300]}")


def plain(text, limit=500):
    text = re.sub(r"[#*_`>\[\]]", "", text or "")
    text = re.sub(r"\(https?://[^)]+\)", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


name = os.environ.get("RELEASE_NAME", "").strip()
url = os.environ.get("RELEASE_URL", "").strip()
notes = plain(os.environ.get("RELEASE_NOTES", ""))
test_email = os.environ.get("TEST_EMAIL", "").strip().lower()

if not name or not url:
    sys.exit("Release name and link are required.")

# 1. Fill in the release details the email reads from.
for key, value in (("name", name), ("url", url), ("notes", notes or " ")):
    cv_id, cv_name = CUSTOM_VALUES[key]
    call("PUT", f"/locations/{LOCATION_ID}/customValues/{cv_id}", {"name": cv_name, "value": value})
print(f"Release details set: {name} -> {url}")

# 2. Find who to notify.
fans, page = [], 1
while True:
    res = call("POST", "/contacts/search", {
        "locationId": LOCATION_ID,
        "page": page,
        "pageLimit": 100,
        "filters": [{"field": "tags", "operator": "contains", "value": [FAN_TAG]}],
    })
    batch = res.get("contacts", [])
    fans.extend(batch)
    if len(batch) < 100:
        break
    page += 1

if test_email:
    fans = [c for c in fans if (c.get("email") or "").lower() == test_email]
    if not fans:
        sys.exit(f"Test mode: no {FAN_TAG} contact with email {test_email}.")

print(f"Notifying {len(fans)} contact(s){' (test mode)' if test_email else ''}.")

# 3. Re-arm and fire the trigger tag for each fan.
for c in fans:
    cid = c["id"]
    call("DELETE", f"/contacts/{cid}/tags", {"tags": [TRIGGER_TAG]})
    call("POST", f"/contacts/{cid}/tags", {"tags": [TRIGGER_TAG]})
    time.sleep(0.15)

print("Done.")
