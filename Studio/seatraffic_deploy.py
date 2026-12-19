"""Studio catalogue, assignment and explicit deployment operations."""
import csv, hashlib, os, re, shutil, tempfile, json
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import seatraffic_workspace as ws
import seatraffic_core as core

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
    return files

def check_ship(row):
    for k in ws.FIELDS['ships.csv']:
        v=row.get(k,'')
        if not v or any(c in v for c in ',"\r\n'): raise ValueError('Invalid vessel field: '+k)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,63}',row['ship_id']): raise ValueError('Invalid ship ID')
    if len(row['name'].encode())>=128 or len(row['model'].encode())>=512: raise ValueError('Vessel name or path too long')
    if row['category'] not in core.TYPE_TOKENS: raise ValueError('Invalid category')
    for k,lo,hi in [('length_m',1,1000),('beam_m',.1,300),('speed_knots',.1,100)]:
        if not lo<=float(row[k])<=hi: raise ValueError('Invalid '+k)
    if float(row['beam_m'])>float(row['length_m']): raise ValueError('Beam exceeds length')
    if row['wake_size'] not in ('auto','small','medium','large') or any(row[k] not in ('0','1') for k in ('enabled','wake_enabled')): raise ValueError('Invalid wake or enabled setting')

def import_resources(source):
    source=Path(source).resolve()
    files=set()
    for row in ws.rows('ships.csv'):
        files.update(resources(source,row))
    for p in files:
        dest=safe(ws.ROOT,p.relative_to(source)); dest.parent.mkdir(parents=True,exist_ok=True)
        if p.resolve()!=dest.resolve(): shutil.copy2(p,dest)
    return len(files)

def plan():
    for name in NAMES:
        if not (ws.ROOT/name).is_file(): raise ValueError('Missing '+name)
    h,r,w=core.read_routes_file(ws.ROOT/'routes.txt'); core.validate_ids(r)
    tables,errors=core.inspect_config(ws.ROOT,r,h)
    if errors or w: raise ValueError('\n'.join((errors+w)[:15]))
    files={ws.ROOT/n for n in NAMES} | {ws.ROOT/p for p in resource_paths(ws.ROOT)}
    for row in tables['route_settings.csv']: ws.validate('route_settings.csv',row)
    ships=tables['ships.csv']
    if len(ships)>4096: raise ValueError('Too many vessels')
    for row in ships:
        check_ship(row); files.update(resources(ws.ROOT,row))
    for row in tables['route_assignments.csv']:
        if row.get('enabled') not in ('0','1'): raise ValueError('Invalid assignment enabled flag')
    files.update(ws.ROOT/p for p in smoke_paths(ws.ROOT))
    return sorted(p.relative_to(ws.ROOT) for p in files)

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()

RESOURCE_EXT = {'.obj','.png','.dds','.jpg','.jpeg','.bmp','.tga','.webp'}

def resource_paths(root):
    return {p.relative_to(root) for p in root.iterdir() if p.is_file() and p.suffix.lower() in RESOURCE_EXT} | {p.relative_to(root) for p in (root/'ships').rglob('*') if p.is_file() and p.suffix.lower() in RESOURCE_EXT}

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
    files=sorted(set(map(Path,files)) | smoke_paths(ws.ROOT))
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
    files = {Path('ships.csv')}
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
            if sid not in oldships or any(oldships[sid].get(k)!=newships[sid].get(k) for k in ('model','category')):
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

def assignments(app,route,db):
    d=tk.Toplevel(app); d.title('Vessel assignments — '+route.name+' / '+route.route_id); d.transient(app); d.grab_set()
    ttk.Label(d,text='No enabled assignments: automatic selection. Multiple assignments are candidates, not a timetable.',wraplength=650).pack(padx=12,pady=8)
    ships=ws.rows('ships.csv'); data=ws.rows('route_assignments.csv'); key=lambda r:r['database_id']==db and r['route_id']==route.route_id
    old={r['ship_id']:r['enabled'] for r in data if key(r)}
    tree=ttk.Treeview(d,columns=('name','category','state'),show='tree headings',height=16)
    tree.heading('#0',text='Ship ID'); tree.column('#0',width=100)
    for k in ('name','category','state'): tree.heading(k,text=k.title())
    tree.pack(fill='both',expand=True,padx=10)
    def refresh():
        tree.delete(*tree.get_children())
        for s in ships: tree.insert('', 'end',iid=s['ship_id'],text=s['ship_id'],values=(s['name'],s['category'],('Enabled' if old[s['ship_id']]=='1' else 'Disabled') if s['ship_id'] in old else 'Not assigned'))
    def change(value):
        for sid in tree.selection():
            if value is None: old.pop(sid,None)
            else: old[sid]=value
        refresh()
    def save():
        try: ws.write('route_assignments.csv',[r for r in data if not key(r)]+[dict(database_id=db,route_id=route.route_id,ship_id=s,enabled=v) for s,v in old.items()]); d.destroy()
        except Exception as e: messagebox.showerror('Assignments',str(e),parent=d)
    bar=ttk.Frame(d); bar.pack(pady=10)
    for label,cmd in [('Assign / enable',lambda:change('1')),('Disable',lambda:change('0')),('Remove',lambda:change(None)),('Save locally',save),('Cancel',d.destroy)]: ttk.Button(bar,text=label,command=cmd).pack(side='left')
    ttk.Button(bar,text='Help',command=lambda: __import__('seatraffic_help').open_help(d,32)).pack(side='left')
    refresh(); app.wait_window(d)

def catalogue(app, model=None, category=None):
    d=tk.Toplevel(app); d.title('Vessel catalogue'); d.transient(app); d.grab_set()
    original_data=ws.rows('ships.csv')
    data=sorted(original_data,key=lambda r:(r['ship_id'].casefold(),r['name'].casefold()))
    fields=ws.FIELDS['ships.csv']; variables={k:tk.StringVar() for k in fields}
    from seatraffic_vessel_picker import vessel_files
    models={p.resolve() for p in vessel_files(ws.ROOT/'ships')} if (ws.ROOT/'ships').is_dir() else set()
    registered={(ws.ROOT/r['model']).resolve() for r in data}
    missing=sum(not (ws.ROOT/r['model']).is_file() for r in data)
    summary=f"{len(data)} registered vessels | {len(models-registered)} unregistered models"
    if missing: summary+=f" | {missing} registered model(s) missing"
    ttk.Label(d,text=summary).grid(row=0,columnspan=2,padx=10,pady=(8,0))
    combo=ttk.Combobox(d,state='readonly',values=[r['ship_id']+' — '+r['name'] for r in data],width=55,
                       height=max(1,min(20,len(data))))
    combo.grid(row=1,columnspan=2,padx=10,pady=8)
    def load(event=None):
        i=combo.current()
        if i>=0:
            for k in fields: variables[k].set(data[i].get(k,''))
    combo.bind('<<ComboboxSelected>>',load)
    for i,k in enumerate(fields,2):
        ttk.Label(d,text=k.replace('_',' ')).grid(row=i,column=0,sticky='w',padx=10)
        choices={'category':['Auto',*core.TYPE_TOKENS],'wake_size':['auto','small','medium','large'],'enabled':['0','1'],'wake_enabled':['0','1']}.get(k)
        widget=ttk.Combobox(d,textvariable=variables[k],values=choices,state='readonly',width=48) if choices else ttk.Entry(d,textvariable=variables[k],width=50)
        widget.grid(row=i,column=1,padx=10,pady=3)
    def new():
        used={r['ship_id'] for r in data}; n=1
        while 'ST%04d'%n in used: n+=1
        for k in fields: variables[k].set({'ship_id':'ST%04d'%n,'category':category or 'Auto','speed_knots':'Auto','wake_size':'auto','wake_enabled':'1','enabled':'0'}.get(k,''))
        if model and ws.inside(model): variables['model'].set(str(Path(model).resolve().relative_to(ws.ROOT.resolve()))); variables['name'].set(Path(model).stem)
        combo.set('New vessel')
    def browse():
        from seatraffic_vessel_picker import choose_models
        selected=choose_models(d, initialdir=ws.ROOT / 'ships', multiple=False)
        p=selected[0] if selected else None
        if p:
            if not ws.inside(p): messagebox.showerror('Catalogue','Copy model and textures into workspace first.',parent=d); return
            variables['model'].set(str(Path(p).resolve().relative_to(ws.ROOT.resolve())))
            if combo.current()<0:
                if not variables['name'].get():variables['name'].set(Path(p).stem)
                if variables['category'].get()=='Auto' and core.guess_model_type(p):
                    # Keep 'Auto' selected; concrete type is resolved at save.
                    pass
    def save():
        try:
            row={k:v.get().strip() for k,v in variables.items()}
            model_path=managed(ws.ROOT,row['model'])
            if row['category']=='Auto':
                row['category']=core.guess_model_type(model_path)
                if row['category'] is None:raise ValueError('Auto cannot identify category; select one explicitly')
            if row['speed_knots'].lower()=='auto':
                row['speed_knots']=f"{core.TYPE_BY_TOKEN[row['category']].speed*core.MS_TO_KNOTS:.2f}"
            if not row['length_m'] or not row['beam_m']:
                beam,_,length=core.load_obj8(str(model_path)).dims
                if not row['length_m']:row['length_m']=f'{length:.3f}'
                if not row['beam_m']:row['beam_m']=f'{beam:.3f}'
            check_ship(row); resources(ws.ROOT,row)
            i=combo.current()
            if i>=0 and row['ship_id']!=data[i]['ship_id']: raise ValueError('Existing ship ID cannot be changed')
            if i<0 and any(r['ship_id']==row['ship_id'] for r in data): raise ValueError('Duplicate ship ID')
            if ws.rows('ships.csv')!=original_data:raise ValueError('Catalogue changed; reopen editor')
            import seatraffic_smoke as smoke
            import seatraffic_fleet as fleet
            old_smoke=smoke.load(ws.ROOT/'vessel_smoke.csv')
            if i>=0 and data[i]['model']!=row['model'] and any(r['vessel_id']==row['ship_id'] for r in old_smoke):
                raise ValueError('Existing smoke geometry must be reviewed before changing model')
            new=[r for r in original_data if r['ship_id']!=row['ship_id']]+[row]
            if i<0:
                with tempfile.TemporaryDirectory(dir=ws.ROOT.parent) as tmp:
                    stage=Path(tmp)
                    keys=list(dict.fromkeys(fields+[k for r in data for k in r]))
                    with (stage/'ships.csv').open('w',newline='',encoding='utf-8') as stream:
                        writer=csv.DictWriter(stream,fieldnames=keys);writer.writeheader();writer.writerows(new)
                    auto,_=fleet.missing_defaults([row],ws.ROOT,old_smoke,smoke.read_templates(ws.ROOT/'smoke_geometry_defaults.json'))
                    planned=['ships.csv']
                    if auto:
                        if any(not (ws.ROOT/p).is_file() for p in SMOKE_ASSETS):raise ValueError('Incomplete smoke resources')
                        smoke.save(stage/'vessel_smoke.csv',old_smoke+auto);planned.append('vessel_smoke.csv')
                    transaction(ws.ROOT,stage,{r:digest(stage/r) for r in planned},'Catalogue-')
            else:
                new=[{**data[i],**r} if r['ship_id']==row['ship_id'] else r for r in new]
                ws.write('ships.csv',new)
            d.destroy()
        except Exception as e: messagebox.showerror('Catalogue',str(e),parent=d)
    bar=ttk.Frame(d); bar.grid(columnspan=2,pady=10)
    for label,cmd in [('New',new),('Browse model',browse),('Save locally',save),('Cancel',d.destroy)]: ttk.Button(bar,text=label,command=cmd).pack(side='left')
    ttk.Button(bar,text='Help',command=lambda: __import__('seatraffic_help').open_help(d,27)).pack(side='left')
    if model or not data: new()
    else: combo.current(0); load()
    app.wait_window(d)
