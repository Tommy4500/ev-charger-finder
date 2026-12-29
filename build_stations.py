#!/usr/bin/env python3
"""Builds stations-au.js, the station file bundled with EV Charge Finder Australia.
Sources: Open Charge Map's GitHub export (CC BY 4.0), and Overture Maps' monthly release, which
carries OpenStreetMap chargers (ODbL) and network store-locator listings (AllThePlaces CC0, Uberall via Overture CDLA).
Usage: git clone --depth 1 https://github.com/openchargemap/ocm-export ; pip install pyarrow shapely
       python build_stations.py ocm-export 2026-12-16.0 stations-au.js
"""
import sys, os, re, json, glob, hashlib, datetime
import pyarrow.dataset as ds, pyarrow.compute as pc, pyarrow.fs as pfs
import shapely
ocm_dir, release, out = sys.argv[1:4]
s3 = pfs.S3FileSystem(anonymous=True, region='us-west-2', proxy_options=os.environ.get('HTTPS_PROXY') or None)
def table(theme, typ, cols, extra):
    d = ds.dataset(f'overturemaps-us-west-2/release/{release}/theme={theme}/type={typ}/', filesystem=s3, format='parquet')
    b = lambda k: pc.field('bbox', k)
    f = (b('xmin') > 112) & (b('xmin') < 154.5) & (b('ymin') > -44) & (b('ymin') < -9.5) & extra
    return d.to_table(columns=cols, filter=f).to_pylist()
mid = lambda r: (round((r['bbox']['ymin'] + r['bbox']['ymax']) / 2, 5), round((r['bbox']['xmin'] + r['bbox']['xmax']) / 2, 5))

# suburbs, to name places that come without a town
areas = [a for a in table('divisions', 'division_area', ['names', 'subtype', 'region', 'geometry', 'bbox'],
         (pc.field('country') == 'AU') & pc.field('subtype').isin(['locality', 'macrohood']))]
geoms = shapely.from_wkb([a['geometry'] for a in areas]); tree = shapely.STRtree(geoms)
def suburb(lat, lon):
    hit = tree.query(shapely.Point(lon, lat), predicate='intersects')
    if not len(hit): return '', ''
    a = areas[min(hit, key=lambda i: geoms[i].area)]
    return a['names']['primary'], (a['region'] or '').replace('AU-', '')

# Open Charge Map, trimmed exactly as the app's slim() does
load = lambda p: json.load(open(p, encoding='utf-8'))
ref = load(f'{ocm_dir}/data/referencedata.json')
idx = lambda k: {o['ID']: o for o in ref[k]}
ops, stat, use, plug = idx('Operators'), idx('StatusTypes'), idx('UsageTypes'), idx('ConnectionTypes')
ocm = []
for p in sorted(glob.glob(f'{ocm_dir}/data/AU/*.json')):
    s = load(p); a = s.get('AddressInfo') or {}; op = ops.get(s.get('OperatorID')) or {}; st = stat.get(s.get('StatusTypeID')) or {}
    if s.get('StatusTypeID') in (150, 200, 210): continue  # planned or removed
    if not a.get('Latitude'): continue
    t = lambda v: (v or '').strip()
    x = {'id': s['ID'], 't': t(a.get('Title')) or 'Charging station', 'addr': t(a.get('AddressLine1')), 'town': t(a.get('Town')), 'st': t(a.get('StateOrProvince')),
         'pc': t(a.get('Postcode')), 'lat': round(a['Latitude'], 5), 'lon': round(a['Longitude'], 5), 'acc': t(a.get('AccessComments')), 'op': t(op.get('Title')),
         'x': ' '.join(filter(None, [op.get('Title'), op.get('WebsiteURL'), s.get('GeneralComments')])), 'cost': t(s.get('UsageCost')),
         'usage': t((use.get(s.get('UsageTypeID')) or {}).get('Title')), 'ok': st.get('IsOperational'), 'status': t(st.get('Title')), 'n': s.get('NumberOfPoints'),
         'ver': s.get('DateLastVerified') or s.get('DateLastStatusUpdate') or '',
         'c': [{'t': t((plug.get(c.get('ConnectionTypeID')) or {}).get('Title')), 'kw': c.get('PowerKW') or 0, 'cur': c.get('CurrentTypeID'), 'q': c.get('Quantity') or 1} for c in s.get('Connections') or []]}
    town, state = suburb(x['lat'], x['lon']); x['town'] = x['town'] or town; x['st'] = state or x['st']
    ocm.append(x)

# OpenStreetMap elements in the same shape the Overpass API returns, so the app reads both the same way
KEEP = re.compile(r'^(access|motorcar|name|operator|brand|network|fee|charge|capacity|check_date|survey:date|output|charging_station:output|charge_point:output|maxpower|addr:.*|socket:[a-z0-9_]+(:output)?)$')
osm = []
for r in table('base', 'infrastructure', ['source_tags', 'sources', 'bbox'], pc.field('class') == 'charging_station'):
    rid = next(s['record_id'] for s in r['sources'] if s['dataset'] == 'OpenStreetMap').split('@')[0]
    lat, lon = mid(r); tags = {k: v for k, v in r['source_tags'] or [] if KEEP.match(k)}
    town, state = suburb(lat, lon)
    if not any(tags.get(k) for k in ('addr:suburb', 'addr:city', 'addr:place')) and town: tags['addr:suburb'] = town
    if state: tags['addr:state'] = state
    osm.append({'type': {'n': 'node', 'w': 'way', 'r': 'relation'}[rid[0]], 'id': int(rid[1:]), 'lat': lat, 'lon': lon, 'tags': tags})

# Sites the charging networks list themselves
NETS = [(r'chargefox', 'Chargefox'), (r'ampcharge', 'Ampol AmpCharge'), (r'bp ?pulse', 'bp pulse')]
net = []
for r in table('places', 'place', ['id', 'names', 'addresses', 'sources', 'taxonomy', 'operating_status', 'bbox'], pc.field('taxonomy', 'primary') == 'ev_charging_station'):
    if not any(s['dataset'] in ('AllThePlaces', 'Uberall') for s in r['sources']) or 'closed' in (r['operating_status'] or ''): continue
    name = r['names']['primary']; op = next((o for rx, o in NETS if re.search(rx, name, re.I)), None)
    if not op: continue
    lat, lon = mid(r); town, state = suburb(lat, lon); a = (r['addresses'] or [{}])[0]
    seen = max((s['update_time'] or '')[:10] for s in r['sources'] if s['dataset'] != 'Overture')
    net.append({'id': 'net-' + hashlib.sha1(r['id'].encode()).hexdigest()[:10], 'op': op, 't': f'{op} – {town}' if town else f'{op} charging', 'addr': a.get('freeform') or '',
                'town': town, 'st': state, 'pc': a.get('postcode') or '', 'lat': lat, 'lon': lon, 'ver': seen})
# Sites checked by hand that no open source has yet (extra_stations.json, next to this script)
extra = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'extra_stations.json')
today = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
hand = [x for x in (load(extra) if os.path.exists(extra) else []) if x.get('until', today) >= today]  # "until" is the last day of a temporary site
# Prices checked by hand (known_prices.json, next to this script). The app puts them on the matching site, in place of the recorded price
known = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'known_prices.json')
prices = load(known) if os.path.exists(known) else []
b = {'date': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'), 'ocm': ocm, 'osm': osm, 'net': net, 'hand': hand, 'prices': prices}
open(out, 'w', encoding='utf-8').write('/* Station data: Open Charge Map (CC BY 4.0); OpenStreetMap contributors (ODbL) and network listings via Overture Maps. Built by build_stations.py */\nwindow.EVCF_BUNDLE='
    + json.dumps(b, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/').replace('\u2028', ' ').replace('\u2029', ' ') + ';\n')
print(len(ocm), 'OCM', len(osm), 'OSM', len(net), 'network', len(hand), 'by hand', len(prices), 'known prices')
