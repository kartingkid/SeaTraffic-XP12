"""Local-only configuration editing for SeaTraffic Studio."""
import csv, math, shutil, tempfile, os
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox
import seatraffic_core as core
import seatraffic_schedule as schedule
ROOT = Path(__file__).resolve().parent / 'workspace'
FIELDS = {
 'route_terminals.csv': 'database_id route_id waypoint_index terminal_name wait_sec berth_heading_deg align_sec berth_forward_m berth_starboard_m'.split(),
 'route_settings.csv': 'database_id route_id enabled speed_knots wake_enabled wake_size acceleration_mps2 deceleration_mps2 start_wait_sec end_wait_sec route_mode vessel_count spacing_m'.split() + schedule.FIELDS,
 'route_assignments.csv': 'database_id route_id ship_id enabled'.split(),
 'ships.csv': 'ship_id name category model length_m beam_m speed_knots wake_size wake_enabled enabled'.split()}
def inside(path):
    return Path(path).resolve().is_relative_to(ROOT.resolve())
def rows(name):
    p = ROOT / name
    if not p.exists(): return []
    with p.open(newline='', encoding='utf-8-sig') as f: return list(csv.DictReader(f))
def write(name, data):
    ROOT.mkdir(exist_ok=True)
    fields = list(FIELDS[name])
    for row in data:
        for k in row:
            if k not in fields: fields.append(k)
    fd, tmp = tempfile.mkstemp(dir=ROOT)
    try:
        with os.fdopen(fd,'w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(data)
        os.replace(tmp, ROOT/name)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def import_config(folder):
    source=Path(folder).resolve()
    if source == ROOT.resolve(): raise ValueError("Source is already the active workspace.")
    names=['routes.txt',*FIELDS]
    for name in names:
        if not (source/name).is_file(): raise ValueError('Missing '+name)
    h,r,w=core.read_routes_file(source/'routes.txt')
    core.validate_ids(r)
    _, errors=core.inspect_config(source,r,h)
    if errors or w: raise ValueError('\n'.join((errors+w)[:10]))
    import seatraffic_deploy as dep
    # Stage and validate all incoming files before touching local configuration.
    from seatraffic_wakes import shared_resources
    paths=set(Path(n) for n in names) | dep.resource_paths(source) | dep.smoke_paths(source) | shared_resources(source)
    with (source/'ships.csv').open(newline='',encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            dep.check_ship(row)
            paths.update(p.relative_to(source) for p in dep.resources(source,row))
    ROOT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as temp:
        stage=Path(temp)
        for rel in paths:
            src=dep.managed(source,rel); dst=dep.managed(stage,rel)
            local=dep.managed(ROOT,rel)
            if str(rel) not in names and local.exists() and dep.digest(local)!=dep.digest(src):
                raise ValueError('Local resource differs; import cancelled to protect local work: '+str(rel))
            dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,dst)
        shared_resources(stage)
        after={str(rel):dep.digest(stage/rel) for rel in paths}
        backup = dep.transaction(ROOT,stage,after,'WorkspaceImport-')
    return dict(backup=backup, routes=len(r), configuration=len(names),
                vessels=len(rows('ships.csv')), resources=len(paths)-len(names),
                obj=sum(p.suffix.lower()=='.obj' for p in paths),
                png=sum(p.suffix.lower()=='.png' for p in paths))
def distance(a,b):
    return (a[0]-b[0])**2+((a[1]-b[1])*math.cos(math.radians(a[0])))**2
def berth_line(pt,row):
    if not row.get('berth_heading_deg'): return None
    h=math.radians(float(row['berth_heading_deg'])); f=float(row.get('berth_forward_m') or 0); s=float(row.get('berth_starboard_m') or 0)
    def offset(n,e): return (pt[0]+n/111319.5,pt[1]+e/(111319.5*max(.001,math.cos(math.radians(pt[0])))))
    n=f*math.cos(h)-s*math.sin(h); e=f*math.sin(h)+s*math.cos(h)
    return [offset(n-20*math.cos(h),e-20*math.sin(h)),offset(n+20*math.cos(h),e+20*math.sin(h))]
def validate(name,row):
    if name=='route_settings.csv': schedule.validate(row)
    for k,v in row.items():
        if name=='route_settings.csv' and k in schedule.FIELDS: continue
        if not v or k in ('database_id','route_id','terminal_name','waypoint_index'): continue
        if k in ('enabled','wake_enabled'):
            if v not in ('0','1'): raise ValueError(k+': use 0 or 1')
        elif k=='route_mode':
            if v not in ('shuttle','circular'): raise ValueError('Use shuttle, circular or blank')
        elif k=='wake_size':
            if v not in ('auto','small','medium','large'): raise ValueError('Invalid wake size')
        else:
            n=float(v)
            if not math.isfinite(n) or (n<0 and k not in ('berth_forward_m','berth_starboard_m')): raise ValueError('Invalid '+k)
            if k=='berth_heading_deg' and n>=360: raise ValueError('Heading must be 0–359.999')
            if k in ('wait_sec','align_sec','start_wait_sec','end_wait_sec','vessel_count') and n!=int(n): raise ValueError(k+' must be an integer')
    if name=='route_terminals.csv' and not row.get('terminal_name'): raise ValueError('Terminal name required')
def editor(app,name,key,route):
    data=rows(name)
    matches=lambda r: all(r.get(k)==v for k,v in key.items())
    old=next((r for r in data if matches(r)),{})
    d=tk.Toplevel(app); d.title(name+' — '+route.name); d.transient(app); d.grab_set()
    frame=ttk.Frame(d,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='Route ID: '+route.route_id + (' | Waypoint: '+key['waypoint_index'] if 'waypoint_index' in key else '')+'\nBlank = plugin default. Heading in degrees; offsets in metres.').grid(row=0,columnspan=2)
    variables={}
    widgets={}
    labels={'schedule_mode':'Operation', 'departure_interval_min':'Departure interval (minutes)', 'operating_start':'First departure (UTC HH:MM)', 'operating_end':'Last departure (UTC HH:MM)', 'season_start':'Season start (MM-DD)', 'season_end':'Season end (MM-DD)', 'vessel_count':'Number of vessels'}
    for i,k in enumerate((k for k in FIELDS[name] if k not in key),1):
        ttk.Label(frame,text=labels.get(k,k.replace('_',' '))).grid(row=i,column=0,sticky='w',pady=3)
        v=variables[k]=tk.StringVar(value=old.get(k,'') or {'schedule_mode':'continuous','departure_interval_min':'60','vessel_count':'1'}.get(k,''))
        choices={'enabled':['','0','1'],'wake_enabled':['','0','1'],'wake_size':['','auto','small','medium','large'],'route_mode':['','shuttle','circular'],'schedule_mode':['continuous','scheduled'],'departure_interval_min':[str(n) for n in schedule.INTERVALS]}.get(k)
        widget=ttk.Combobox(frame,textvariable=v,values=choices,state='normal' if k=='departure_interval_min' else 'readonly',width=26) if choices else ttk.Entry(frame,textvariable=v,width=28)
        widget.grid(row=i,column=1,sticky='ew')
        widgets[k]=widget
    if name=='route_settings.csv':
        summary=tk.StringVar()
        ttk.Label(frame,textvariable=summary,wraplength=460).grid(columnspan=2,sticky='w',pady=6)
        def refresh(*_):
            row={k:v.get().strip() for k,v in variables.items()}
            active=row['schedule_mode']=='scheduled'
            for k in schedule.FIELDS[1:]+['vessel_count']:
                widgets[k].configure(state='normal' if active else 'disabled')
            if not active:
                summary.set('Continuous: existing runtime behaviour.'); return
            try:
                schedule.validate(row)
                from seatraffic_simulator import Journey
                relevant=lambda n:[r for r in rows(n) if all(r.get(k)==v for k,v in key.items())]
                ids={r['ship_id'] for r in relevant('route_assignments.csv') if r.get('enabled','1')=='1'}
                ships=[r for r in rows('ships.csv') if r.get('ship_id') in ids and r.get('enabled','1')=='1']
                cycle=Journey(route,row,relevant('route_terminals.csv'),ships[0] if ships else {}).cycle_seconds()
                needed,interval=schedule.advice(row,cycle)
                summary.set(f'Estimated cycle: {cycle/60:.1f} min | Minimum vessels: {needed} | Achievable interval: {interval/60:.1f} min'+(' — increase vessel count or interval.' if needed>int(row.get('vessel_count') or '1') else '')+'\nEstimate only; blank hours/seasons = unrestricted.')
            except (ValueError, KeyError, IndexError) as exc: summary.set(str(exc))
        for v in variables.values(): v.trace_add('write',refresh)
        refresh()
    def save(remove=False):
        try:
            row={**old,**key,**{k:v.get().strip() for k,v in variables.items()}}
            if not remove: validate(name,row)
            write(name,[r for r in data if not matches(r)]+([] if remove else [row]))
            d.destroy()
        except Exception as e: messagebox.showerror('Configuration',str(e),parent=d)
    bar=ttk.Frame(frame); bar.grid(columnspan=2,pady=10)
    ttk.Button(bar,text='Save locally',command=save).pack(side='left')
    ttk.Button(bar,text='Remove',command=lambda:save(True)).pack(side='left')
    ttk.Button(bar,text='Cancel',command=d.destroy).pack(side='left')
    ttk.Button(bar,text='Help',command=lambda: __import__('seatraffic_help').open_help(d,33 if name=='route_terminals.csv' else 29)).pack(side='left')
    app.wait_window(d)
