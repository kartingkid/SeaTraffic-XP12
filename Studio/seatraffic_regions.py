"""Saved route collections; the existing workspace remains the active working copy.
Fleet resources and ships.csv are never switched. Run only one Studio instance.
"""
import csv
import hashlib
import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path
import seatraffic_core as core
import seatraffic_workspace as ws
import seatraffic_deploy as dep

NAMES = ('routes.txt', 'route_assignments.csv', 'route_settings.csv', 'route_terminals.csv')

def root():
    return ws.ROOT.parent / 'regions'

def database_id(source):
    p = Path(source) / 'routes.txt'
    if not p.exists(): return None
    with p.open(encoding='utf-8-sig') as f:
        header = []
        for line in f:
            if line.strip() and not line.lstrip().startswith('#'): break
            header.append(line)
    return core.metadata(header, 'database_id') or None

def active():
    return database_id(ws.ROOT)

def folder(db):
    return root() / str(uuid.UUID(db))

def names():
    result = {}
    for p in root().glob('*/region.json'):
        try:
            db = str(uuid.UUID(p.parent.name))
            result[db] = json.loads(p.read_text())['name']
        except (ValueError, KeyError, OSError):
            continue
    return result

def label_for(db):
    return names().get(db, 'Unknown region' if db else 'No region')

def label():
    return label_for(active())

def validate(source):
    h, routes, warnings = core.read_routes_file(source / 'routes.txt')
    core.validate_ids(routes)
    db = core.metadata(h, 'database_id')
    uuid.UUID(db)
    if any(not r.route_id for r in routes): raise ValueError('Missing route IDs')
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        for n in NAMES: shutil.copy2(source/n, stage/n)
        if (ws.ROOT/'ships.csv').exists(): shutil.copy2(ws.ROOT/'ships.csv', stage/'ships.csv')
        _, errors = core.inspect_config(stage, routes, h)
    if warnings or errors: raise ValueError('\n'.join((warnings+errors)[:15]))
    return db

def register(source, name):
    db = validate(source)
    dest = folder(db)
    if dest.exists(): raise ValueError('Database already registered: '+db)
    root().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root()) as tmp:
        stage = Path(tmp)/db; stage.mkdir()
        for n in NAMES: shutil.copy2(source/n, stage/n)
        (stage/'region.json').write_text(json.dumps({'name':name}, ensure_ascii=False), encoding='utf-8')
        stage.rename(dest)
    return db

def snapshot(name=None):
    db = active()
    if not db: raise ValueError('Save the current routes before switching')
    # Older workspaces may lack empty sidecars.
    for n in NAMES[1:]:
        if not (ws.ROOT/n).exists(): ws.write(n, [])
    if db not in names(): return register(ws.ROOT, name or 'Current workspace')
    validate(ws.ROOT)
    after = {n:dep.digest(ws.ROOT/n) for n in NAMES}
    dep.transaction(folder(db), ws.ROOT, after, 'RegionSnapshot-')
    return db

def create(name, routes, header=None):
    # A new collection always receives its own identity.
    header = [h for h in (header or core.DEFAULT_HEADER) if not h.strip().startswith(('# database_id=', '# next_route_id='))]
    for r in routes: r.route_id = ''
    header = core.ensure_ids(routes, header)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        (p/'routes.txt').write_text(core.format_routes_txt(routes,header), encoding='utf-8')
        for n in NAMES[1:]:
            with (p/n).open('w',newline='',encoding='utf-8') as f: csv.writer(f).writerow(ws.FIELDS[n])
        return register(p,name)

def switch(db):
    source = folder(db)
    if validate(source) != db: raise ValueError('Region identity mismatch')
    if active() == db: return None
    if active(): snapshot()
    ws.ROOT.mkdir(parents=True, exist_ok=True)
    return dep.transaction(ws.ROOT,source,{n:dep.digest(source/n) for n in NAMES},'RegionSwitch-')

def cache_path(region, bbox=None):
    key = region if bbox is None else 'custom-'+hashlib.sha256(json.dumps(list(bbox)).encode()).hexdigest()[:20]
    p = ws.ROOT.parent/'osm_cache'/(key+'.osm'); p.parent.mkdir(parents=True,exist_ok=True)
    return p


def archive_region(db):
    """Remove a saved inactive region from the list by moving its entire folder."""
    db = str(uuid.UUID(db))
    if db not in names(): raise ValueError('Region is not registered')
    if db == active(): raise ValueError('Cannot remove the active region')
    if len(names()) <= 1: raise ValueError('Cannot remove the last saved region')
    source = folder(db)
    if source.is_symlink() or not source.is_dir():
        raise ValueError('Region folder is not a regular directory')
    archive_root = root().parent / 'deleted_regions'
    archive_root.mkdir(exist_ok=True)
    if archive_root.is_symlink(): raise ValueError('Archive folder must not be a symbolic link')
    destination = archive_root / (db + '-' + uuid.uuid4().hex)
    source.rename(destination)
    return destination
