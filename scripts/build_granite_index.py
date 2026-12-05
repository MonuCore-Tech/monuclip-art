"""Rebuild granites/index.json from the granite folders. Run from the repo root:
    python3 scripts/build_granite_index.py
Each folder holds granite.json: {"name", "tileInches", "finishes": {slot: file}, optional "pitching": {"h"|"v": {"file", "inches": [w, h]}}}."""
import hashlib, json, os, datetime
ROOT = 'granites'
def entry(path):
    return {'file': path, 'bytes': os.path.getsize(path), 'sha256': hashlib.sha256(open(path, 'rb').read()).hexdigest()}
items = []
for d in sorted(os.listdir(ROOT)):
    folder = f'{ROOT}/{d}'
    if not os.path.isdir(folder):
        continue
    g = json.load(open(f'{folder}/granite.json'))
    it = {'id': d, 'name': g['name'], 'folder': folder, 'tileInches': g['tileInches'], 'json': f'{folder}/granite.json',
          'finishes': {s: entry(f'{folder}/{f}') for s, f in g['finishes'].items()}}
    if g.get('pitching'):
        it['pitching'] = {k: {**entry(f"{folder}/{v['file']}"), 'inches': v['inches']} for k, v in g['pitching'].items()}
    items.append(it)
idx = {'name': 'MonuClip granite fills', 'license': 'CC0-1.0', 'updated': datetime.date.today().isoformat(), 'count': len(items),
       'base': 'https://cdn.jsdelivr.net/gh/MonuCore-Tech/monuclip-art@main/', 'items': items}
json.dump(idx, open(f'{ROOT}/index.json', 'w'), indent=1)
open(f'{ROOT}/index.json', 'a').write('\n')
print(len(items), 'granites indexed')
