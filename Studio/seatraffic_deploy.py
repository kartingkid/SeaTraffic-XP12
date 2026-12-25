"""Studio catalogue, assignment and explicit deployment operations."""
import csv, hashlib, os, re, shutil, tempfile, json
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import seatraffic_workspace as ws
import seatraffic_core as core
import seatraffic_wakes as wakes

NAMES = ['routes.txt', *ws.FIELDS]
ROUTE_NAMES = tuple(n for n in NAMES if n != 'ships.csv')

def safe(root, rel):
    p = Path(rel)
    if p.is_absolute() or '..' in p.parts or '\\' in str(rel) or ':' in str(rel):
        raise ValueError('Unsafe resource path: '+str(rel))
    result = root / p
    if not result.resolve().is_relative_to(root.resolve()):
        raise ValueError('Resource outside folder: '+str(rel))
    return result

def resources(root, row):
    model = safe(root, row['model'])
    if core.is_wake_resource(model):
        raise ValueError('Wake resource cannot be registered as a vessel: '+str(model))
    if model.suffix != '.obj' or not model.is_file():
        raise ValueError('Missing OBJ: '+str(model))
    files = {model}
    objects = [model] + list(model.parent.glob(model.stem+'_*wake*.obj')) + list(model.parent.glob(model.stem+'_*ripple*.obj'))
    for obj in objects:
        files.add(obj)
        for line in obj.read_text(encoding='utf-8',errors='replace').splitlines():
            parts = line.strip().split(maxsplit=1)
            if len(parts)==2 and parts[0] in ('TEXTURE','TEXTURE_LIT','TEXTURE_NORMAL','TEXTURE_DRAPED','TEXTURE_DRAPED_NORMAL'):
                if parts[1] in ('none',''): continue
                tex = safe(root, (obj.parent.relative_to(root)/parts[1]))
                if not tex.is_file(): raise ValueError('Missing texture: '+str(tex))
                files.add(tex)
    files.update(root/rel for rel in wakes.existing_resources(root,row))
    return files

def individual_files(root, model):
    """Include orphan sidecar textures as well as OBJ references, so incomplete
    supplied groups are rejected rather than silently replaced by generation."""
    root=Path(root)
    files=set()
    for _, pairs in wakes.groups(model):
        for rel in {p for pair in pairs for p in pair}:
            # Source models can be selected outside the workspace, at root level.
            path=safe(root,rel)
            if path.exists():
                if not path.is_file(): raise ValueError('Invalid wake resource: '+str(rel))
                files.add(path)
    return files


def check_ship(row):
    for k in ws.FIELDS['ships.csv']:
        v=row.get(k,'')
        if not v or any(c in v for c in ',"\r\n'): raise ValueError('Invalid vessel field: '+k)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,63}',row['ship_id']): raise ValueError('Invalid ship ID')
    if len(row['name'].encode())>=128 or len(row['model'].encode())>=512: raise ValueError('Vessel name or path too long')
    if row['category'] not in core.TYPE_TOKENS: raise ValueError('Invalid category')
    if '..' in row['model'] or Path(row['model']).is_absolute() or any(c in row['model'] for c in '\\:') or not row['model'].endswith('.obj'):
        raise ValueError('Invalid runtime vessel model path')
    for k,lo,hi in [('length_m',1,1000),('beam_m',.1,300),('speed_knots',.1,100)]:
        if not lo<=float(row[k])<=hi: raise ValueError('Invalid '+k)
    if float(row['beam_m'])>float(row['length_m']): raise ValueError('Beam exceeds length')
    if row['wake_size'] not in ('auto','small','medium','large') or any(row[k] not in ('0','1') for k in ('enabled','wake_enabled')): raise ValueError('Invalid wake or enabled setting')

def import_resources(source):
    source=Path(source).resolve()
    files={source/p for p in wakes.shared_resources(source)}
    for row in ws.rows('ships.csv'):
        files.update(resources(source,row))
    if source==ws.ROOT.resolve():
        return len(files)
    # The user explicitly confirmed resource replacement. Stage and back up all
    # affected files, rather than copying half a wake set on a failed import.
    with tempfile.TemporaryDirectory(dir=ws.ROOT.parent) as tmp:
        stage=Path(tmp)
        for src in files:
            rel=src.relative_to(source)
            dst=managed(stage,rel);dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(src,dst)
        wakes.shared_resources(stage)
        for row in ws.rows('ships.csv'): resources(stage,row)
        after={str(src.relative_to(source)):digest(stage/src.relative_to(source)) for src in files}
        transaction(ws.ROOT,stage,after,'VesselResources-')
    return len(files)

def plan():
    for name in NAMES:
        if not (ws.ROOT/name).is_file(): raise ValueError('Missing '+name)
    h,r,w=core.read_routes_file(ws.ROOT/'routes.txt'); core.validate_ids(r)
    tables,errors=core.inspect_config(ws.ROOT,r,h)
    if errors or w: raise ValueError('\n'.join((errors+w)[:15]))
    files={ws.ROOT/n for n in NAMES} | {ws.ROOT/p for p in resource_paths(ws.ROOT,include_previews=False) | wakes.shared_resources(ws.ROOT)}
    for row in tables['route_settings.csv']: ws.validate('route_settings.csv',row)
    ships=tables['ships.csv']
    if len(ships)>4096: raise ValueError('Too many vessels')
    for row in ships:
        check_ship(row); files.update(resources(ws.ROOT,row))
    for row in tables['route_assignments.csv']:
        if row.get('enabled') not in ('0','1'): raise ValueError('Invalid assignment enabled flag')
    blocked=disabled_assignments(ships,tables['route_assignments.csv'])
    if blocked: raise ValueError('Assigned vessel disabled locally: '+', '.join(blocked)+'; enable in Vessel catalogue or disable the assignment.')
    files.update(ws.ROOT/p for p in smoke_paths(ws.ROOT))
    return sorted(p.relative_to(ws.ROOT) for p in files)

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()

RESOURCE_EXT = {'.obj','.png','.dds','.jpg','.jpeg','.bmp','.tga','.webp'}

def resource_paths(root, *, include_previews=True):
    from seatraffic_catalogue_assets import is_preview_resource
    # Registered model (and wake) texture references are added by plan()
    # independently, so a required texture is never lost by this filter.
    return {p.relative_to(root) for p in root.iterdir() if p.is_file() and p.suffix.lower() in RESOURCE_EXT and (include_previews or not is_preview_resource(p))} | {p.relative_to(root) for p in (root/'ships').rglob('*') if p.is_file() and p.suffix.lower() in RESOURCE_EXT and (include_previews or not is_preview_resource(p))}

SMOKE_ASSETS = {Path('smoke')/(profile+'_'+str(level)+ext) for profile in ('marine_diesel','light_diesel','heavy_diesel','steam') for level in (10,50,100) for ext in ('.obj','.pss')} | {Path('smoke/marine_smoke.png')}

def smoke_paths(root):
    config=managed(root,'vessel_smoke.csv')
    if not config.exists(): return set()
    from seatraffic_smoke import load
    rows=load(config)
    with managed(root,'ships.csv').open(newline='',encoding='utf-8-sig') as stream:
        ids={r['ship_id'] for r in csv.DictReader(stream)}
    if any(r['vessel_id'] not in ids for r in rows): raise ValueError('Smoke configuration references unknown vessel')
    present={p for p in SMOKE_ASSETS if managed(root,p).is_file()}
    if present!=SMOKE_ASSETS: raise ValueError('Incomplete workspace smoke assets')
    return {Path('vessel_smoke.csv')} | present

def managed(root, rel):
    rel=Path(rel)
    if not (str(rel) in (*NAMES, "visibility.conf", "vessel_smoke.csv") or rel in SMOKE_ASSETS or (rel.suffix.lower() in RESOURCE_EXT and (len(rel.parts)==1 or rel.parts[0]=='ships'))):
        raise ValueError('Unmanaged file: '+str(rel))
    p=safe(root,rel)
    if any(q.is_symlink() for q in [p,*p.parents] if q != root and q.is_relative_to(root)):
        raise ValueError('Symlink not supported: '+str(p))
    return p

def snapshot(root, paths, prefix):
    backup=ws.ROOT.parent/'backups'/(prefix+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True)
    before={}
    for rel in paths:
        p=managed(root,rel)
        before[str(rel)]=digest(p) if p.is_file() else None
        if p.exists():
            b=managed(backup,rel); b.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,b)
            if digest(b)!=before[str(rel)]: raise IOError('Backup checksum mismatch: '+str(rel))
    return backup,before

def verify_state(root, state):
    for rel,h in state.items():
        p=managed(root,rel)
        if (digest(p) if p.is_file() else None)!=h or (h is None and p.exists()):
            raise IOError('File state mismatch: '+str(p))

def apply_state(root, source, state):
    for rel,h in state.items():
        p=managed(root,rel)
        if h is None: p.unlink(missing_ok=True)
        else:
            p.parent.mkdir(parents=True,exist_ok=True); atomic_copy(managed(source,rel),p)
    verify_state(root,state)

def record(backup, target, before, after, status, identity=None):
    p=backup/'manifest.json'; tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(dict(version=1,target=str(target),before=before,after=after,status=status,backup_region=region_description(backup), **(identity or {})),indent=2),encoding='utf-8'); os.replace(tmp,p)

def target_check(target):
    target=Path(target).resolve()
    if target==ws.ROOT.resolve() or not (target/'64'/'lin.xpl').is_file(): raise ValueError('Select the installed Linux SeaTraffic plugin folder')
    return target

def transaction(target, source, after, prefix='Deployment-', operation=None):
    identity = None
    if operation:
        identity = dict(operation=operation, deployed_region=region_description(source) if operation not in ('vessels', 'recovery-vessels') else 'Vessel resources only', previous_region=region_description(target))
    verify_state(source,{k:v for k,v in after.items() if v is not None})
    backup,before=snapshot(target,after,prefix)
    record(backup,target,before,after,'pending',identity)
    try:
        apply_state(target,source,after)
        record(backup,target,before,after,'complete',identity)
    except Exception as error:
        try:
            apply_state(target,backup,before)
            record(backup,target,before,after,'recovered',identity)
        except Exception as recovery:
            raise RuntimeError(f'Deployment/recovery failed: {error}; {recovery}. Backup: {backup}') from recovery
        raise RuntimeError(f'Operation failed; original files restored. Backup: {backup}. {error}') from error
    return backup

def region_description(root):
    import seatraffic_regions as regions
    try:
        db = regions.database_id(root)
        return regions.label_for(db) if db else "Unknown region"
    except (OSError, ValueError):
        return "Unknown region"

def region_prefix(root):
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", region_description(root)).strip("-_")
    return (name[:80] or "Unknown-region") + "-"

def deploy(target, files):
    target=target_check(target)
    files=sorted(set(map(Path,files)) | smoke_paths(ws.ROOT) | wakes.shared_resources(ws.ROOT))
    if Path('vessel_smoke.csv') in files:
        for p in SMOKE_ASSETS:
            installed=managed(target,p)
            if p not in files and not installed.is_file(): raise ValueError('Missing installed smoke asset: '+str(p))
            if p in files and installed.exists() and digest(installed)!=digest(managed(ws.ROOT,p)):
                raise ValueError('Installed smoke asset differs; refusing overwrite: '+str(p))
    after={str(p):digest(managed(ws.ROOT,p)) for p in files}
    import seatraffic_lighting as lighting
    if lighting.enabled():
        with tempfile.TemporaryDirectory(prefix='StudioLighting-') as tmp:
            stage=Path(tmp)
            after=lighting.stage_deployment(stage, files)
            wakes.shared_resources(stage)
            return transaction(target,stage,after,region_prefix(ws.ROOT), operation="workspace")
    return transaction(target,ws.ROOT,after,region_prefix(ws.ROOT), operation="workspace")

def vessel_plan(target):
    target = target_check(target)
    catalogue = managed(ws.ROOT, 'ships.csv')
    with catalogue.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not set(ws.FIELDS['ships.csv']).issubset(reader.fieldnames or []):
            raise ValueError('Missing vessel catalogue columns')
        ships = list(reader)
    ids = set()
    files = {Path('ships.csv')} | wakes.shared_resources(ws.ROOT)
    if len(ships) > 4096: raise ValueError('Too many vessels')
    for row in ships:
        check_ship(row)
        if row['ship_id'] in ids: raise ValueError('Duplicate vessel ID')
        ids.add(row['ship_id'])
        files.update(x.relative_to(ws.ROOT) for x in resources(ws.ROOT, row))
    # Validate installed routes against the proposed catalogue, not the active region.
    with tempfile.TemporaryDirectory(prefix='StudioVesselCheck-') as tmp:
        check = Path(tmp)
        for name in NAMES:
            if name == 'ships.csv': shutil.copy2(catalogue, check/name)
            elif managed(target,name).is_file(): shutil.copy2(managed(target,name), check/name)
        h, routes, warnings = core.read_routes_file(check/'routes.txt')
        core.validate_ids(routes)
        tables, errors = core.inspect_config(check,routes,h)
        if warnings or errors: raise ValueError('Installed route compatibility: '+ '\n'.join(warnings+errors))
        # Refuse changing the meaning of an existing assigned ID.
        old, _ = core.inspect_config(target,routes,h)
        oldships = {r['ship_id']:r for r in old.get('ships.csv',[])}
        newships = {r['ship_id']:r for r in ships}
        for row in tables.get('route_assignments.csv',[]):
            sid = row['ship_id']
            if sid not in oldships:raise ValueError('Assigned vessel identity changed: '+sid)
            a,b=oldships[sid],newships[sid]
            if any(a.get(k)!=b.get(k) for k in ('model','category')):
                from seatraffic_catalogue_assets import verified_relocation
                if not verified_relocation(target,a,ws.ROOT,b):
                    raise ValueError('Assigned vessel identity changed: '+sid)
            if row.get('enabled')=='1' and newships[sid]['enabled']!='1':
                raise ValueError('Assigned vessel disabled: '+sid)
    return sorted(files | smoke_paths(ws.ROOT))

def deploy_vessels(target):
    target = target_check(target)
    files = sorted(set(vessel_plan(target)) | smoke_paths(ws.ROOT))
    for p in SMOKE_ASSETS.intersection(files):
        installed=managed(target,p)
        if installed.exists() and digest(installed)!=digest(managed(ws.ROOT,p)): raise ValueError("Installed smoke asset differs: "+str(p))
    import seatraffic_lighting as lighting
    with tempfile.TemporaryDirectory(prefix='StudioVessels-') as tmp:
        stage = Path(tmp)
        after = lighting.stage_deployment(stage, files)
        wakes.shared_resources(stage)
        if any(k not in ('ships.csv','vessel_smoke.csv') and Path(k) not in SMOKE_ASSETS and Path(k).suffix.lower() not in RESOURCE_EXT for k in after):
            raise ValueError('Unexpected vessel deployment file')
        return transaction(target, stage, after, 'Vessels-'+region_prefix(target), operation='vessels')

def validate_route_stage(stage, target):
    import uuid
    h, routes, warnings = core.read_routes_file(stage/'routes.txt')
    core.validate_ids(routes)
    uuid.UUID(core.metadata(h, 'database_id'))
    if any(not r.route_id for r in routes): raise ValueError('Missing route IDs')
    for name in (*ROUTE_NAMES[1:], 'ships.csv'):
        with (stage/name).open(encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            required=set(ws.FIELDS[name])
            if name=='route_settings.csv':
                optional=set(ws.schedule.FIELDS)
                if not optional.intersection(reader.fieldnames or []): required-=optional
            if not required.issubset(reader.fieldnames or []):
                raise ValueError('Missing columns: '+name)
            if any(None in row or None in row.values() for row in reader):
                raise ValueError('Malformed row: '+name)
    tables, errors = core.inspect_config(stage, routes, h)
    if warnings or errors: raise ValueError('Route compatibility: '+ '\n'.join(warnings+errors))
    ships = {row['ship_id']: row for row in tables['ships.csv']}
    if len(ships)>4096: raise ValueError('Too many installed vessels')
    for row in ships.values(): check_ship(row)
    for name in ('route_settings.csv','route_terminals.csv'):
        for row in tables[name]: ws.validate(name,row)
    for row in tables['route_assignments.csv']:
        if row['enabled'] not in ('0','1'): raise ValueError('Invalid assignment enabled flag')
        ship = ships[row['ship_id']]
        if row['enabled']=='1':
            if ship['enabled']!='1': raise ValueError('Assigned vessel disabled: '+row['ship_id'])
            resources(target,ship)
    return tables


def stage_routes(stage, target):
    blocked,needed=route_dependencies(target)
    if blocked: raise ValueError('Assigned vessel disabled locally: '+', '.join(blocked)+'; enable in Vessel catalogue.')
    if needed: raise ValueError('Deploy vessels first:\n'+'\n'.join(needed))
    for name in ROUTE_NAMES:
        if not managed(target,name).is_file(): raise ValueError('Installed route configuration incomplete; use full deployment first: '+name)
    for name in ROUTE_NAMES: shutil.copy2(managed(ws.ROOT,name),stage/name)
    shutil.copy2(managed(target,'ships.csv'),stage/'ships.csv')
    tables = validate_route_stage(stage,target)
    local = {row['ship_id']:row for row in ws.rows('ships.csv')}
    installed = {row['ship_id']:row for row in tables['ships.csv']}
    for row in tables['route_assignments.csv']:
        sid = row['ship_id']
        if sid not in local or any(local[sid].get(k)!=installed[sid].get(k) for k in ('model','category')):
            raise ValueError('Assigned vessel identity differs; deploy vessels first: '+sid)
    return {name:digest(stage/name) for name in ROUTE_NAMES}


def route_plan(target):
    target = target_check(target)
    with tempfile.TemporaryDirectory(prefix='StudioRouteCheck-') as tmp:
        return stage_routes(Path(tmp),target)


def deploy_routes(target, expected=None):
    target = target_check(target)
    with tempfile.TemporaryDirectory(prefix='StudioRoutes-') as tmp:
        stage = Path(tmp)
        after = stage_routes(stage,target)
        if expected is not None and after != expected:
            raise ValueError('Route configuration changed after confirmation; retry')
        if digest(stage/'ships.csv') != digest(managed(target,'ships.csv')):
            raise ValueError('Installed catalogue changed; retry')
        return transaction(target,stage,after,'Routes-'+region_prefix(stage),operation='routes')


def read_manifest(backup):
    m=json.loads((backup/'manifest.json').read_text(encoding='utf-8'))
    if m['version']!=1 or m['status'] not in ('complete','pending'): raise ValueError('Backup not eligible for restore')
    if set(m['before'])!=set(m['after']): raise ValueError('Invalid manifest')
    return m

def restore(backup):
    backup=Path(backup).resolve(); m=read_manifest(backup); target=target_check(m['target'])
    verify_state(backup,m['before'])
    if m['status']=='complete': verify_state(target,m['after'])
    if route_manifest(m):
        with tempfile.TemporaryDirectory(prefix='StudioRouteRestore-') as tmp:
            stage = Path(tmp)
            for name in ROUTE_NAMES:
                if m['before'].get(name) is None:
                    raise ValueError('Route recovery requires a complete previous route configuration')
                shutil.copy2(managed(backup,name),stage/name)
            shutil.copy2(managed(target,'ships.csv'),stage/'ships.csv')
            validate_route_stage(stage,target)
    return transaction(target,backup,m['before'],region_prefix(target), operation='recovery-visibility' if visibility_manifest(m) else 'recovery-vessels' if vessel_manifest(backup,m) else 'recovery-routes' if route_manifest(m) else 'recovery')

def vessel_manifest(backup, manifest):
    return manifest.get('operation') in ('vessels', 'recovery-vessels') or (bool(manifest['after']) and all(k == 'ships.csv' or Path(k).suffix.lower() in RESOURCE_EXT for k in manifest['after']))

def route_manifest(manifest):
    return manifest.get('operation') in ('routes','recovery-routes')


def visibility_manifest(manifest):
    return manifest.get("operation") in ("visibility", "recovery-visibility")

def history_label(backup, manifest):
    if visibility_manifest(manifest):
        return "Visibility settings only" + (" (recovery)" if manifest.get("operation") == "recovery-visibility" else "")
    if route_manifest(manifest):
        return 'Routes only: '+manifest.get('deployed_region','Unknown region')+(' (recovery)' if manifest.get('operation')=='recovery-routes' else '')
    if vessel_manifest(backup, manifest):
        return 'Vessel resources only' + (' (recovery)' if manifest.get('operation') == 'recovery-vessels' else '')
    if manifest.get('deployed_region'):
        return manifest['deployed_region'] + (' (recovery)' if manifest.get('operation') == 'recovery' else '')
    return 'Previous region: ' + (manifest.get('backup_region') or region_description(backup))

def restore_dialog(app):
    root=ws.ROOT.parent/'backups'
    d=tk.Toplevel(app); d.title('XP deployment history / recovery'); d.transient(app); d.grab_set()
    tree=ttk.Treeview(d,columns=('target','status'),show='tree headings',height=12)
    tree.heading('#0',text='Backup'); tree.heading('target',text='Destination'); tree.heading('status',text='Status'); tree.column('#0',width=400); tree.column('target',width=550); tree.column('status',width=110); tree.pack(fill='both',expand=True,padx=10,pady=10)
    choices={}
    for b in sorted(root.glob('*'),key=lambda p:p.stat().st_mtime,reverse=True):
        if not b.is_dir() or b.name.startswith(('RegionSnapshot-', 'RegionSwitch-')): continue
        try:
            m=read_manifest(b)
            try: target_check(m['target'])
            except ValueError: continue
            name=history_label(b,m)
            i=tree.insert('','end',text=name+' | '+b.name,values=(m['target'],m['status'])); choices[i]=b
        except Exception:
            if (b/'deployment.txt').is_file(): tree.insert('','end',text=b.name,values=('Legacy backup','Not verified'))
    def run():
        sel=tree.selection()
        if not sel or sel[0] not in choices: return
        b=choices[sel[0]]
        try:
            m=read_manifest(b)
            if not messagebox.askyesno('Restore deployment','Restore '+('visibility settings only' if visibility_manifest(m) else 'vessel resources only' if vessel_manifest(b,m) else ('route configuration only: ' if route_manifest(m) else '') + (m.get('previous_region') or m.get('backup_region') or region_description(b)))+' over '+region_description(Path(m['target']))+'?\n\nDestination:\n'+m['target']+'\n\nClose X-Plane first. Current files will be backed up. Studio workspace and binary are untouched.',parent=d): return
            recovery=restore(b)
            app.refresh_installed_region(m['target'])
            messagebox.showinfo('Restore XP configuration','Restore verified. Recovery backup: '+str(recovery),parent=d); d.destroy()
        except Exception as e: messagebox.showerror('Restore',str(e),parent=d)
    ttk.Label(d,text='Restore the latest matching deployment. Older or externally modified installations are refused. Legacy backups are listed but not restorable.').pack(padx=10)
    ttk.Button(d,text='Help',command=lambda: __import__('seatraffic_help').open_help(d,51)).pack(pady=5)
    ttk.Button(d,text='Restore XP configuration',command=run).pack(pady=5)
    ttk.Button(d,text='Close',command=d.destroy).pack(pady=5)

def atomic_copy(src,dst):
    fd,tmp=tempfile.mkstemp(dir=dst.parent); os.close(fd)
    try: shutil.copy2(src,tmp); os.replace(tmp,dst)
    finally: Path(tmp).unlink(missing_ok=True)

def catalogue_index(rows):
    result = {}
    for row in rows:
        check_ship(row)
        sid = row['ship_id']
        if sid in result: raise ValueError('Duplicate vessel ID: '+sid)
        result[sid] = row
    return result


def disabled_assignments(ships, assignments):
    index = catalogue_index(ships)
    blocked = []
    for row in assignments:
        sid = row['ship_id']
        if row['enabled'] not in ('0','1'): raise ValueError('Invalid assignment enabled flag')
        if sid not in index: raise ValueError('Assigned vessel not registered: '+sid)
        if row['enabled']=='1' and index[sid]['enabled']!='1':
            blocked.append(sid)
    return sorted(set(blocked))


def vessel_labels(ships, ids):
    return '\n'.join(f"{s['ship_id']} — {s['name']}" for s in ships if s['ship_id'] in ids)


def enabling_rows(ships, ids):
    index = catalogue_index(ships)
    ids = set(ids)
    if not ids <= index.keys(): raise ValueError('Vessel catalogue changed; reopen the editor.')
    wakes.shared_resources(ws.ROOT)
    for sid in ids: resources(ws.ROOT,index[sid])
    return [dict(s,enabled='1') if s['ship_id'] in ids else dict(s) for s in ships]


def commit_setup(changes):
    """Commit related catalogue and assignment edits together, with rollback."""
    for name,(before,after) in changes.items():
        if ws.rows(name)!=before: raise ValueError('Local configuration changed; reopen the editor: '+name)
    changes = {name:(before,after) for name,(before,after) in changes.items() if before!=after}
    if not changes: return None
    with tempfile.TemporaryDirectory(dir=ws.ROOT.parent) as tmp:
        stage = Path(tmp)
        for name,(_,rows) in changes.items():
            fields=list(ws.FIELDS[name])
            for row in rows:
                fields.extend(k for k in row if k not in fields)
            with (stage/name).open('w',encoding='utf-8',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(rows)
        for name,(before,_) in changes.items():
            if ws.rows(name)!=before: raise ValueError('Local configuration changed; reopen the editor: '+name)
        return transaction(ws.ROOT,stage,{name:digest(stage/name) for name in changes},'VesselSetup-')


def enable_registered_vessels(ids, expected=None):
    ships=ws.rows('ships.csv')
    if expected is not None and ships!=expected: raise ValueError('Catalogue changed; reopen the editor.')
    return commit_setup({'ships.csv':(ships,enabling_rows(ships,ids))})


def save_assignment_setup(ships, data, db, route_id, states, pending):
    key=lambda r:r['database_id']==db and r['route_id']==route_id
    old={r['ship_id']:r for r in data if key(r)}
    proposed=[r for r in data if not key(r)]+[
        dict(old.get(sid,{}),database_id=db,route_id=route_id,ship_id=sid,enabled=value)
        for sid,value in states.items()]
    active={sid for sid,v in states.items() if v=='1'}
    new=enabling_rows(ships,set(pending)&active) if set(pending)&active else ships
    blocked=disabled_assignments(new,[r for r in proposed if key(r)])
    if blocked: raise ValueError('Enable these catalogue vessels or disable their route assignments:\n'+vessel_labels(new,blocked))
    index=catalogue_index(new)
    for sid in active: resources(ws.ROOT,index[sid])
    return commit_setup({'ships.csv':(ships,new),'route_assignments.csv':(data,proposed)})


def prompt_local_activation(parent):
    ships=ws.rows('ships.csv')
    blocked=disabled_assignments(ships,ws.rows('route_assignments.csv'))
    if not blocked: return True
    if not messagebox.askyesno('Enable assigned vessels?',
        'These active route assignments refer to disabled catalogue vessels:\n\n'+vessel_labels(ships,blocked)+
        '\n\nEnable them in the local catalogue now? Their wakes and resources will be checked. No cancels deployment; you may edit the assignments instead.',
        parent=parent,default='no'): return False
    enable_registered_vessels(blocked,ships)
    return True


def route_dependencies(target):
    target=target_check(target)
    ships=ws.rows('ships.csv')
    index=catalogue_index(ships)
    assignments=ws.rows('route_assignments.csv')
    blocked=disabled_assignments(ships,assignments)
    with managed(target,'ships.csv').open(encoding='utf-8-sig',newline='') as f:
        installed=catalogue_index(list(csv.DictReader(f)))
    needed={}
    for a in assignments:
        sid=a['ship_id']; local=index[sid]; remote=installed.get(sid)
        if remote is None: reason='not installed'
        elif any(local[k]!=remote[k] for k in ('category','model')): reason='model or category differs'
        elif a['enabled']=='1' and remote['enabled']!='1': reason='disabled in X-Plane catalogue'
        elif a['enabled']=='1' and any(local[k]!=remote[k] for k in ws.FIELDS['ships.csv']): reason='catalogue details differ'
        else: continue
        needed[sid]=f"{sid} — {local['name']}: {reason}"
    return blocked, list(needed.values())


def prompt_route_dependencies(parent,target):
    if not prompt_local_activation(parent): return False
    blocked,needed=route_dependencies(target)
    if blocked: raise ValueError('Assigned catalogue vessels are disabled: '+', '.join(blocked))
    if not needed: return True
    # Validate the proposed catalogue against installed routes before offering deployment.
    files=vessel_plan(target)
    if not messagebox.askyesno('Deploy vessel catalogue first?',
        'The saved routes need catalogue changes that are not yet installed:\n\n'+'\n'.join(needed[:20])+
        ('\n… and more' if len(needed)>20 else '')+
        f'\n\nDeploy the local vessel catalogue and {len(files)} source files now? This preserves installed routes and backs up affected files. Close X-Plane first. No cancels route deployment.',
        parent=parent,default='no'): return False
    backup=deploy_vessels(target)
    messagebox.showinfo('Vessel deployment verified',
        'Vessel catalogue deployed. Route deployment still requires your separate confirmation.\nBackup: '+str(backup),parent=parent)
    blocked,needed=route_dependencies(target)
    if blocked or needed: raise ValueError('Catalogue still differs after deployment; retry.')
    return True


def assignments(app,route,db):
    from seatraffic_vessel_picker import wait_modal
    d=tk.Toplevel(app); d.title('Vessel assignments — '+route.name+' / '+route.route_id); d.transient(app)
    ttk.Label(d,text='Select a vessel and Assign / enable. The catalogue vessel must also be enabled. Save applies changes locally; deploy routes to X-Plane afterwards. Multiple assignments are candidates, not a timetable.',wraplength=690).pack(padx=12,pady=8)
    ships=ws.rows('ships.csv'); data=ws.rows('route_assignments.csv'); key=lambda r:r['database_id']==db and r['route_id']==route.route_id
    old={r['ship_id']:r['enabled'] for r in data if key(r)}
    index=catalogue_index(ships); pending=set()
    tree=ttk.Treeview(d,columns=('name','category','catalogue','assignment'),show='tree headings',height=16)
    tree.heading('#0',text='Ship ID'); tree.column('#0',width=85)
    for k,w in (('name',170),('category',100),('catalogue',120),('assignment',130)):
        tree.heading(k,text=k.title());tree.column(k,width=w)
    tree.pack(fill='both',expand=True,padx=10)
    def refresh():
        selected=tree.selection()
        tree.delete(*tree.get_children())
        for s in ships:
            sid=s['ship_id']
            enabled=s['enabled']=='1' or sid in pending
            state='Not assigned' if sid not in old else 'Disabled' if old[sid]=='0' else 'Enabled' if enabled else 'Blocked — vessel disabled'
            tree.insert('', 'end',iid=sid,text=sid,values=(s['name'],s['category'],'Enable on save' if sid in pending else 'Enabled' if enabled else 'Disabled',state))
        if selected:tree.selection_set(selected)
    def change(value):
        selected=set(tree.selection())
        needs={sid for sid in selected if index[sid]['enabled']!='1' and sid not in pending} if value=='1' else set()
        if needs:
            if not messagebox.askyesno('Enable catalogue vessels?',
                'These vessels are registered but disabled:\n\n'+vessel_labels(ships,needs)+
                '\n\nEnable them locally when you save these assignments? No leaves the selection unchanged.',parent=d,default='no'):return
            pending.update(needs)
        for sid in selected:
            if value is None: old.pop(sid,None)
            else: old[sid]=value
            if value!='1':pending.discard(sid)
        refresh()
    def save():
        try:
            blocked={sid for sid,v in old.items() if v=='1' and (sid not in index or index[sid]['enabled']!='1') and sid not in pending}
            if blocked:
                if not blocked <= index.keys():raise ValueError('Remove assignments for missing catalogue IDs: '+', '.join(sorted(blocked-index.keys())))
                if not messagebox.askyesno('Enable assigned vessels?',
                    'Existing active assignments need these catalogue vessels enabled:\n\n'+vessel_labels(ships,blocked)+
                    '\n\nEnable them on save? No returns to the editor.',parent=d,default='no'):return
                pending.update(blocked)
            save_assignment_setup(ships,data,db,route.route_id,old,pending)
            d.destroy()
        except Exception as e: messagebox.showerror('Assignments',str(e),parent=d)
    bar=ttk.Frame(d); bar.pack(pady=10)
    for label,cmd in [('Assign / enable',lambda:change('1')),('Disable',lambda:change('0')),('Remove',lambda:change(None)),('Save locally',save),('Cancel',d.destroy)]: ttk.Button(bar,text=label,command=cmd).pack(side='left')
    ttk.Button(bar,text='Help',command=lambda: __import__('seatraffic_help').open_help(d,32)).pack(side='left')
    refresh(); wait_modal(app,d,tree)


def save_catalogue_row(original_data, original_id, updates):
    """Edit a registered ID without deriving its identity from the filtered UI."""
    existing=next((r for r in original_data if r['ship_id']==original_id),None)
    if existing is None:raise ValueError('Select a registered vessel')
    row={**existing,**updates}
    if row['ship_id']!=original_id:raise ValueError('Existing ship ID cannot be changed')
    if row['category'] not in core.TYPE_BY_TOKEN:raise ValueError('Select a supported vessel category')
    if row['speed_knots'].lower()=='auto':
        row['speed_knots']=f"{core.TYPE_BY_TOKEN[row['category']].speed*core.MS_TO_KNOTS:.2f}"
    if not row['length_m'] or not row['beam_m']:
        model_path=managed(ws.ROOT,row['model'])
        mesh=core.load_obj8(str(model_path))
        if mesh is None or not mesh.faces:raise ValueError('Invalid vessel geometry')
        beam,_,length=mesh.dims
        if not row['length_m']:row['length_m']=f'{length:.3f}'
        if not row['beam_m']:row['beam_m']=f'{beam:.3f}'
    check_ship(row); resources(ws.ROOT,row); wakes.shared_resources(ws.ROOT)
    others=[r for r in original_data if r['ship_id']!=original_id]
    if any(r['name'].casefold()==row['name'].casefold() for r in others):raise ValueError('Duplicate vessel name')
    import seatraffic_catalogue_assets as assets
    if row['model']!=existing['model']:
        idx=assets.catalogue_index(others,ws.ROOT)
        key=assets.signatures(managed(ws.ROOT,row['model']))
        if key[0] in idx.assets or managed(ws.ROOT,row['model']).resolve() in idx.paths:
            raise ValueError('Model already registered')
    if ws.rows('ships.csv')!=original_data:raise ValueError('Catalogue changed; reopen editor')
    if row==existing:return None
    if existing['enabled']=='1' and row['enabled']=='0' and any(a['ship_id']==original_id and a['enabled']=='1' for a in ws.rows('route_assignments.csv')):
        raise ValueError('Disable or remove active route assignments before disabling this catalogue vessel.')
    from seatraffic_asset_migration import migrate
    new=[row if r['ship_id']==original_id else r for r in original_data]
    return migrate(apply=True,rows=new,original=original_data,only_ids={original_id})['backup']


def catalogue(app, model=None, category=None):
    from seatraffic_vessel_picker import (vessel_files, choose_models, catalogue_rows,
                                            LABELS, TOKENS, ALL, wait_modal)
    from seatraffic_model_import import open_import
    # The ship builder uses the same validated import transaction as menu/New.
    if model is not None:
        return open_import(app,initial_category=category,paths=[model])
    d=tk.Toplevel(app);d.title('Vessel catalogue');d.transient(app)
    d.minsize(700,460)
    d.columnconfigure(0,weight=1)
    original_data=ws.rows('ships.csv')
    visible=[];selected=None
    current_filter=ALL
    fields=ws.FIELDS['ships.csv']
    variables={k:tk.StringVar() for k in fields}
    snapshot={}
    widgets={}
    summary=tk.StringVar()
    wake_summary=tk.StringVar(value='Select a vessel to inspect its wake assets.')
    filter_var=tk.StringVar(value=ALL)
    selection_var=tk.StringVar()
    header=ttk.Frame(d,padding=(12,10,12,4));header.grid(row=0,column=0,sticky='ew')
    header.columnconfigure(1,weight=1)
    ttk.Label(header,text='Category filter:').grid(row=0,column=0,sticky='w',padx=(0,10))
    category_filter=ttk.Combobox(header,textvariable=filter_var,values=[ALL,*LABELS.values()],
                                state='readonly',width=30)
    category_filter.grid(row=0,column=1,sticky='ew',pady=3)
    ttk.Label(header,textvariable=summary,wraplength=680).grid(row=1,columnspan=2,sticky='w',pady=(4,4))
    ttk.Label(header,text='Registered vessel:').grid(row=2,column=0,sticky='w',padx=(0,10))
    combo=ttk.Combobox(header,textvariable=selection_var,state='readonly',width=52)
    combo.grid(row=2,column=1,sticky='ew',pady=3)
    details=ttk.LabelFrame(d,text='Vessel details',padding=(10,6));details.grid(row=1,column=0,sticky='nsew',padx=12,pady=4)
    details.columnconfigure(1,weight=1)
    labels={'ship_id':'Vessel ID','name':'Vessel name','category':'Vessel category',
            'model':'Model file','length_m':'Length (m)','beam_m':'Beam (m)',
            'speed_knots':'Speed (knots)','wake_size':'Wake size','wake_enabled':'Show wake',
            'enabled':'Enabled in SeaTraffic'}
    readonly={'ship_id','model'}
    checkfields={'wake_enabled','enabled'}
    combofields={'category','wake_size'}
    for i,k in enumerate(fields):
        ttk.Label(details,text=labels.get(k,k.replace('_',' '))).grid(row=i,column=0,sticky='w',padx=(0,15),pady=2)
        if k in combofields:
            choices=list(LABELS.values()) if k=='category' else ['auto','small','medium','large']
            widget=ttk.Combobox(details,textvariable=variables[k],values=choices,state='readonly',width=45)
        elif k in checkfields:
            widget=ttk.Checkbutton(details,variable=variables[k],onvalue='1',offvalue='0')
        else:
            widget=ttk.Entry(details,textvariable=variables[k],state='readonly' if k in readonly else 'normal',width=53)
        widget.grid(row=i,column=1,sticky='w' if k in checkfields else 'ew',pady=2)
        widgets[k]=widget
    ttk.Label(details,text='Enter Auto for the category default speed.',foreground='gray').grid(row=len(fields),column=1,sticky='w',pady=(2,0))
    wakebox=ttk.LabelFrame(d,text='Wake assets',padding=8);wakebox.grid(row=2,column=0,sticky='ew',padx=12,pady=4)
    ttk.Label(wakebox,textvariable=wake_summary,wraplength=665,justify='left').pack(anchor='w')
    bar=ttk.Frame(d,padding=(12,4,12,10));bar.grid(row=3,column=0,sticky='ew')
    # Buttons are split into two rows so the catalogue fits a normal desktop.
    left=ttk.Frame(bar);left.pack(fill='x',pady=3)
    right=ttk.Frame(bar);right.pack(fill='x',pady=3)
    import_button=ttk.Button(left,text='Import new vessel…',command=lambda:new())
    import_button.pack(side='left')
    browse_button=ttk.Button(left,text='Browse local replacement…',command=lambda:browse())
    browse_button.pack(side='left',padx=6)
    check_button=ttk.Button(left,text='Check wakes',command=lambda:check_wakes());check_button.pack(side='left')
    save_button=ttk.Button(right,text='Save changes locally',command=lambda:save());save_button.pack(side='left')
    ttk.Button(right,text='Close',command=lambda:close()).pack(side='right')
    ttk.Button(right,text='Help',command=lambda:__import__('seatraffic_help').open_help(d,27)).pack(side='right',padx=6)

    def read_form():
        return {k:(TOKENS.get(v.get(),'') if k=='category' else v.get().strip()) for k,v in variables.items()}

    def dirty():
        return selected is not None and read_form()!=snapshot

    def may_discard():
        return not dirty() or messagebox.askyesno('Unsaved vessel changes',
                    'Discard the unsaved changes to this vessel?',parent=d)

    def set_enabled(active):
        for k,widget in widgets.items():
            widget.configure(state=('readonly' if k in readonly or k in combofields else 'normal') if active else 'disabled')
        for button in (browse_button,check_button,save_button):
            button.configure(state='normal' if active else 'disabled')

    def load(row):
        nonlocal selected,snapshot
        selected=row
        for k in fields:
            value=row.get(k,'') if row else ''
            variables[k].set(LABELS.get(value,value) if k=='category' else value)
        snapshot=read_form()
        set_enabled(row is not None)
        wake_summary.set('Select Check wakes to verify this vessel.' if row else
                        'No registered vessels in this category. Use Import new vessel to add one.')

    def refresh(select_id=None):
        nonlocal visible,current_filter
        current_filter=filter_var.get()
        visible=catalogue_rows(original_data,TOKENS.get(current_filter))
        combo.configure(values=[r['name']+' — '+r['ship_id'] for r in visible],
                        state='readonly' if visible else 'disabled',height=max(1,min(20,len(visible))))
        available={p.resolve() for p in vessel_files(ws.ROOT/'ships')} if (ws.ROOT/'ships').is_dir() else set()
        registered={(ws.ROOT/r['model']).resolve() for r in original_data}
        missing=sum(not (ws.ROOT/r['model']).is_file() for r in original_data)
        text=f'{len(visible)} of {len(original_data)} registered vessels | {len(available-registered)} unregistered models (all categories)'
        if missing:text+=f' | {missing} registered model(s) missing'
        summary.set(text)
        if visible:
            idx=next((i for i,r in enumerate(visible) if r['ship_id']==select_id),0)
            combo.current(idx);load(visible[idx])
        else:
            selection_var.set('');load(None)

    def filter_changed(_=None):
        if not may_discard():
            filter_var.set(current_filter);return
        refresh()

    def vessel_changed(_=None):
        i=combo.current()
        if i<0:return
        if not may_discard():
            if selected is not None:
                combo.current(next(j for j,r in enumerate(visible) if r['ship_id']==selected['ship_id']))
            return
        load(visible[i])

    def new():
        nonlocal original_data
        if not may_discard():return
        if selected is not None:load(selected)
        added=open_import(app,initial_category=TOKENS.get(current_filter),parent=d)
        if added:
            original_data=ws.rows('ships.csv')
            filter_var.set(LABELS[added[0]['category']]);refresh(added[0]['ship_id'])

    def browse():
        token=TOKENS.get(variables['category'].get())
        if not token:
            messagebox.showerror('Vessel catalogue','Select a vessel category first.',parent=d);return
        from seatraffic_catalogue_assets import category_directory
        selected_paths=choose_models(d,initialdir=ws.ROOT/'ships'/category_directory(token),multiple=False,
                    initial_category=token,require_category=True,fixed_category=True,
                    exclude_registered=True,workspace_only=True)
        if not selected_paths:return
        try:
            path=Path(selected_paths[0]).resolve()
            if not ws.inside(path):raise ValueError('Choose a model in the Studio workspace')
            mesh=core.load_obj8(str(path))
            if mesh is None or not mesh.faces:raise ValueError('Invalid vessel geometry')
            beam,_,length=mesh.dims
            variables['model'].set(str(path.relative_to(ws.ROOT.resolve())))
            variables['length_m'].set(f'{length:.3f}');variables['beam_m'].set(f'{beam:.3f}')
            wake_summary.set('Replacement selected. Save changes to validate and generate its wake assets.')
        except Exception as exc:messagebox.showerror('Replacement model',str(exc),parent=d)

    def check_wakes():
        try:
            row=read_form()
            wakes.shared_resources(ws.ROOT)
            size=wakes.size_for(row['length_m'],row['wake_size'])
            status=wakes.individual_status(ws.ROOT,row)
            wake_summary.set('Shared wakes: Ready | Effective catalogue size: '+size+'\n'+
                             ' | '.join(k.title()+': '+v for k,v in status.items()))
        except Exception as exc:
            wake_summary.set('Wake validation failed — see details.')
            messagebox.showerror('Wake validation',str(exc),parent=d)

    def save():
        nonlocal original_data
        if selected is None:return
        try:
            row=read_form()
            backup=save_catalogue_row(original_data,selected['ship_id'],row)
            original_data=ws.rows('ships.csv')
            if current_filter!=ALL:filter_var.set(LABELS[row['category']])
            refresh(row['ship_id'])
            app.vessel_tab.sync_route()
            wake_summary.set('Changes saved locally.' if backup else 'No changes to save.')
        except Exception as exc:messagebox.showerror('Vessel catalogue',str(exc),parent=d)

    def close():
        if may_discard():d.destroy()
    category_filter.bind('<<ComboboxSelected>>',filter_changed)
    combo.bind('<<ComboboxSelected>>',vessel_changed)
    d.protocol('WM_DELETE_WINDOW',close)
    d.bind('<Escape>',lambda _:close())
    refresh()
    wait_modal(app,d,combo)
