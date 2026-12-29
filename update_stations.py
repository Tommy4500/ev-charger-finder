#!/usr/bin/env python3
"""Rebuilds stations-au.js from the latest open data, and replaces it only if the new list looks healthy.
Run weekly by .github/workflows/update-stations.yml. To run it by hand:
    pip install pyarrow==27.0.0 shapely==2.2.0 && python update_stations.py
Chargers added by hand belong in extra_stations.json ("until": "YYYY-MM-DD" takes a temporary one out after that day): anything typed into stations-au.js is lost at the next rebuild.
Prices checked by hand belong in known_prices.json ("for": "non-tesla" or "all" says a Tesla site's price applies to other cars; leave it "" if unknown).
--allow-big-change skips the comparison with the current list (never the basic checks).
"""
import argparse, datetime, json, os, re, subprocess, sys, tempfile, urllib.request
from collections import Counter
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
OCM = 'https://github.com/openchargemap/ocm-export'
RELEASES = 'https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/?list-type=2&prefix=release/&delimiter=/'
SOURCES = {'ocm': 'Open Charge Map', 'osm': 'OpenStreetMap', 'net': 'network listings'}
MIN_COUNT = {'ocm': 1000, 'osm': 1000, 'net': 500}  # fewer than this is never a complete download
MIN_KEPT = 0.90   # share of today's chargers, per source, that must still be there
MIN_STATE = 0.80  # the same per state, for states with at least 40 chargers
MAX_GROWTH = 1.5
# (the sources always hold a few misplaced chargers, so up to 1% may fall outside Australia)
STATES = {'NSW', 'VIC', 'QLD', 'WA', 'SA', 'TAS', 'ACT', 'NT'}

def read_bundle(path):
    text = open(path, encoding='utf-8').read()
    m = re.search(r'window\.EVCF_BUNDLE=(\{.*\});\s*\Z', text, re.S)
    if not m: raise ValueError(f'{os.path.basename(path)} is cut short or not a station file')
    b = json.loads(m.group(1))
    if not all(isinstance(b.get(k), list) for k in (*SOURCES, 'hand')): raise ValueError('a station source is missing')
    return b

state = lambda x: x.get('st') or (x.get('tags') or {}).get('addr:state') or ''
has_plugs = lambda x: bool(x.get('c')) or any(k.startswith('socket:') for k in x.get('tags') or {})
tag = lambda x, *ks: any((x.get('tags') or {}).get(k) for k in ks)
findable = lambda x: bool(x.get('town') or x.get('pc')) or tag(x, 'addr:suburb', 'addr:city', 'addr:place', 'addr:postcode')
has_street = lambda x: bool(x.get('addr') or x.get('near')) or tag(x, 'addr:street')
key = lambda x: f"{x.get('type', '')}{x.get('id')}"

def problems(new, old, extra, prices, allow_big_change=False):
    """Every reason not to publish the new list; empty means it is healthy."""
    bad = []
    for k, name in SOURCES.items():
        rows = new[k]; ids = {key(x) for x in rows}
        if len(rows) < MIN_COUNT[k]: bad.append(f'{name}: only {len(rows)} chargers, expected at least {MIN_COUNT[k]}')
        if len(ids) != len(rows): bad.append(f'{name}: {len(rows) - len(ids)} chargers share an id')
        off = sum(not (isinstance(x.get('lat'), (int, float)) and isinstance(x.get('lon'), (int, float)) and -44 <= x['lat'] <= -9 and 112 <= x['lon'] <= 154.5) for x in rows)
        if off > 0.01 * len(rows): bad.append(f'{name}: {off} chargers are not in Australia')
        placed = sum(state(x) in STATES for x in rows)
        if placed < 0.95 * len(rows): bad.append(f'{name}: only {placed} of {len(rows)} chargers have a state')
        found = sum(map(findable, rows))
        if found < 0.97 * len(rows): bad.append(f'{name}: only {found} of {len(rows)} chargers have a suburb or postcode')
    if new['hand'] != extra: bad.append('the chargers in extra_stations.json did not all carry over')
    if new.get('prices', []) != prices: bad.append('the prices in known_prices.json did not all carry over')
    if len({key(x) for x in extra}) != len(extra): bad.append('extra_stations.json has a repeated id')
    if old is None or allow_big_change: return bad
    for k, name in SOURCES.items():
        a, b = {key(x) for x in old[k]}, {key(x) for x in new[k]}
        if len(a & b) < MIN_KEPT * len(a): bad.append(f'{name}: {len(a - b)} of {len(a)} current chargers would disappear')
        if len(b) > MAX_GROWTH * len(a): bad.append(f'{name}: jumped from {len(a)} to {len(b)} chargers')
        p, q = sum(map(has_plugs, old[k])), sum(map(has_plugs, new[k]))
        if q < MIN_KEPT * p: bad.append(f'{name}: chargers with plug details fell from {p} to {q}')
        p, q = sum(map(has_street, old[k])), sum(map(has_street, new[k]))
        if q < MIN_KEPT * p: bad.append(f'{name}: chargers with a street fell from {p} to {q}')
    a, b = (Counter(state(x) for k in SOURCES for x in bundle[k]) for bundle in (old, new))
    for s in sorted(STATES):
        if a[s] >= 40 and b[s] < MIN_STATE * a[s]: bad.append(f'{s}: fell from {a[s]} to {b[s]} listings')
    return bad

def latest_release():
    root = ET.fromstring(urllib.request.urlopen(RELEASES, timeout=60).read())
    found = [m.group(1) for e in root.iter() if (m := re.fullmatch(r'release/(\d{4}-\d\d-\d\d\.\d+)/', e.text or ''))]
    if not found: raise RuntimeError('no Overture Maps release found')
    return max(found, key=lambda r: (r[:10], int(r[11:])))

def build(work):
    ocm, out = os.path.join(work, 'ocm'), os.path.join(work, 'stations-au.js')
    # Only Australia and the lookup tables: 39 MB instead of 1.3 GB
    subprocess.run(['git', 'clone', '-q', '--depth', '1', '--filter=blob:none', '--sparse', OCM, ocm], check=True, timeout=300)
    subprocess.run(['git', '-C', ocm, 'sparse-checkout', 'set', '--no-cone', '/data/AU/', '/data/referencedata.json'], check=True, timeout=300)
    release = latest_release(); print('Overture Maps release', release, flush=True)
    subprocess.run([sys.executable, os.path.join(HERE, 'build_stations.py'), ocm, release, out], check=True, timeout=1200)
    return out

def note(text):
    print(text)
    if p := os.environ.get('GITHUB_STEP_SUMMARY'): open(p, 'a', encoding='utf-8').write(text + '\n\n')

def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('--allow-big-change', action='store_true')
    ap.add_argument('--built', help='check this already built file instead of downloading')
    args = ap.parse_args(argv); target = os.path.join(HERE, 'stations-au.js')
    with tempfile.TemporaryDirectory() as work:
        try:
            path = args.built or build(work)
            new = read_bundle(path)
            extra = json.load(open(os.path.join(HERE, 'extra_stations.json'), encoding='utf-8'))
            known = os.path.join(HERE, 'known_prices.json')
            prices = json.load(open(known, encoding='utf-8')) if os.path.exists(known) else []
            today = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
            extra = [x for x in extra if x.get('until', today) >= today]  # temporary sites, as in build_stations.py
            runs = {str(p['id']): p for p in prices if p.get('network')}
            for x in extra:  # who runs the charger, as in build_stations.py
                if (p := runs.get(str(x['id']))): x['op'] = p['op']; x['x'] = f"{x.get('x') or ''} {p['network']}".strip()
            old = read_bundle(target) if os.path.exists(target) else None
        except Exception as e:
            note(f'Station list not updated, the current one stays. {type(e).__name__}: {e}'); return 1
        bad = problems(new, old, extra, prices, args.allow_big_change)
        if bad: note('Station list not updated, the current one stays:\n- ' + '\n- '.join(bad)); return 1
        if old and all(old[k] == new[k] for k in (*SOURCES, 'hand')) and old.get('prices', []) == prices: note('No station changes.'); return 0
        # Write next to the target, then swap, so a crash can't leave half a file
        with open(path, 'rb') as f, open(target + '.tmp', 'wb') as g: g.write(f.read())
        os.replace(target + '.tmp', target)
        a, b = ({key(x) for k in (*SOURCES, 'hand') for x in bundle[k]} if bundle else set() for bundle in (old, new))
        note(f'Station list updated: {len(b - a)} listings added, {len(a - b)} removed, {len(b)} in total before duplicates are merged.')
    return 0

if __name__ == '__main__': sys.exit(main())
