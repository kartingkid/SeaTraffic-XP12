"""Geometry-keyed supply defaults, independent of the runtime CSV format.
Auto is a Studio choice, resolved to the accepted concrete particle profile.
Never infer a funnel position from the overall bounding box of unknown models.
"""
import csv
import hashlib
import json
import math
from pathlib import Path

DEFAULTS=Path(__file__).with_name('fleet_geometry_defaults.json')
FIELDS='vessel_id funnel_id enabled x y z profile intensity idle_intensity'.split()

def fingerprint(path):
    records=[]
    for line in Path(path).read_text(encoding='utf-8',errors='replace').splitlines():
        fields=line.split('#',1)[0].split()
        if fields and fields[0] in ('VT','IDX','IDX10','TRIS'):
            records.append(' '.join(fields))
    return hashlib.sha256('\n'.join(records).encode()).hexdigest()

def size_class(length_m):
    """Same length cutoffs as runtime Auto wakes (half-length 20m/40m)."""
    length=float(length_m)
    if not math.isfinite(length) or length<=0: raise ValueError('Invalid vessel length')
    return 'small' if length<40 else 'medium' if length<80 else 'large'

def auto_profile(length_m):
    return dict(small='light_diesel',medium='marine_diesel',large='heavy_diesel')[size_class(length_m)]

def catalogue_row(path, ship_id):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        return next((r for r in csv.DictReader(f) if r['ship_id']==ship_id),None)

def safe_model(root, row):
    root=Path(root).resolve()
    p=(root/row['model']).resolve()
    if not p.is_relative_to(root) or not p.is_file():raise ValueError('Invalid vessel model: '+row['model'])
    return p

def supplied_defaults(model, ship):
    data=json.loads(DEFAULTS.read_text(encoding='utf-8'))
    d=data.get(fingerprint(model))
    if d is None:return []
    profile=auto_profile(ship['length_m'])
    return [dict(zip(FIELDS,map(str,(ship['ship_id'],i,1,p['x'],p['y'],p['z'],profile,0.5,0))))
            for i,p in enumerate(d['funnels'],1)]

def missing_defaults(ships, root, existing, local=None):
    """Add only wholly unconfigured IDs. Explicit Off/disabled and custom rows remain untouched.
    Local templates may be used for genuinely new models; supplied geometry defaults take
    second priority. Return unresolved IDs for manual visual editing.
    """
    import seatraffic_smoke as smoke
    occupied={r['vessel_id'] for r in existing}
    added=[]; unresolved=[]
    local=local or {}
    for ship in ships:
        sid=ship['ship_id']
        if sid in occupied:continue
        model=safe_model(root,ship)
        key=fingerprint(model)
        rows=smoke.template_rows(local[key],sid) if key in local else supplied_defaults(model,ship)
        if not rows:
            unresolved.append(sid); continue
        added+=rows; occupied.add(sid)
    smoke.validate(existing+added)
    return added,unresolved
