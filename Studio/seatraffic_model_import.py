"""Import standalone OBJ8 models into the local Studio catalogue."""
import csv, tempfile, shutil, math, re
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog
import tkinter as tk
from tkinter import ttk
import seatraffic_fleet as fleet
import seatraffic_smoke as smoke
import seatraffic_core as core
import seatraffic_workspace as ws
import seatraffic_deploy as dep


def prepare(paths, categories=None):
    rows = ws.rows('ships.csv')
    used = {r['ship_id'] for r in rows}
    names = {r['name'].casefold() for r in rows}
    models = {Path(r['model']).name.casefold() for r in rows}
    additions, files = [], {}
    for raw in paths:
        p = Path(raw).resolve()
        if p.name.casefold() in models:
            raise ValueError('Model already registered: '+p.name)
        if p.suffix != '.obj' or core.is_wake_resource(p):
            raise ValueError('Not a vessel OBJ: '+str(p))
        lines = p.read_text(encoding='utf-8-sig').splitlines()
        header = [s.strip() for s in lines if s.strip()][:3]
        if header not in (['I','800','OBJ'],['A','800','OBJ']):
            raise ValueError('Expected OBJ8: '+p.name)
        mesh = core.load_obj8(str(p))
        if mesh is None or not mesh.faces or not all(math.isfinite(v) for v in mesh.dims):
            raise ValueError('Invalid vessel geometry: '+p.name)
        beam, _, length = mesh.dims
        category = (categories or {}).get(str(p), 'Auto')
        if category == 'Auto': category=core.guess_model_type(p)
        if category not in core.TYPE_TOKENS:
            raise ValueError('Select a supported category for '+p.name)
        name = re.sub(r'^.*?_(?:container|tanker|lng|ropax|cruise)_','',p.stem,flags=re.I).replace('_',' ').title()
        if name.casefold() in names: raise ValueError('Duplicate vessel name: '+name)
        n=1
        while 'ST%04d'%n in used: n+=1
        sid='ST%04d'%n
        row=dict(ship_id=sid,name=name,category=category,model='ships/'+p.name,length_m=f'{length:.3f}',beam_m=f'{beam:.3f}',speed_knots=f'{core.TYPE_BY_TOKEN[category].speed*core.MS_TO_KNOTS:.2f}',wake_size='auto',wake_enabled='1',enabled='0')
        dep.check_ship(row)
        for src in dep.resources(p.parent,{'model':p.name}):
            rel=Path('ships')/src.relative_to(p.parent)
            dest=dep.managed(ws.ROOT,rel)
            if dest.exists() and (not dest.is_file() or dep.digest(dest)!=dep.digest(src)):
                raise ValueError('Existing resource differs: '+str(rel))
            if rel in files and dep.digest(files[rel])!=dep.digest(src):
                raise ValueError('Conflicting incoming resource: '+str(rel))
            files[rel]=src
        additions.append(row); used.add(sid); names.add(name.casefold()); models.add(p.name.casefold())
    if len(rows)+len(additions)>4096: raise ValueError('Catalogue limit exceeded')
    return rows, additions, files


def commit(rows, additions, files):
    if ws.rows('ships.csv')!=rows: raise ValueError('Catalogue changed; restart import')
    ws.ROOT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ws.ROOT.parent) as tmp:
        stage=Path(tmp)
        for rel,src in files.items():
            dst=dep.managed(stage,rel); dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,dst)
            live=dep.managed(ws.ROOT,rel)
            if live.exists() and dep.digest(live)!=dep.digest(dst): raise ValueError('Resource changed: '+str(rel))
        fields=list(dict.fromkeys(ws.FIELDS['ships.csv']+[k for r in rows for k in r]))
        with (stage/'ships.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows+additions)
        for row in additions: dep.resources(stage,row)
        # Geometry-matched defaults are committed in the same transaction as the catalogue.
        smoke_path=ws.ROOT/'vessel_smoke.csv'; previous=smoke.load(smoke_path)
        auto,unknown=fleet.missing_defaults(additions,stage,previous,smoke.read_templates(smoke.template_library(smoke_path)))
        planned=[*files,Path('ships.csv')]
        if auto:
            if any(not (ws.ROOT/p).is_file() for p in dep.SMOKE_ASSETS):raise ValueError('Install the complete smoke resources before applying defaults')
            smoke.save(stage/'vessel_smoke.csv',previous+auto); planned.append(Path('vessel_smoke.csv'))
        if smoke.load(smoke_path)!=previous:raise ValueError('Smoke configuration changed; restart import')
        after={str(rel):dep.digest(stage/rel) for rel in planned}
        return dep.transaction(ws.ROOT,stage,after,'ModelImport-')


def open_import(app):
    from seatraffic_vessel_picker import choose_models
    paths=choose_models(app, initialdir=ws.ROOT / "ships")
    if not paths: return
    try:
        categories={}
        for raw in paths:
            p=Path(raw).resolve()
            if not core.guess_model_type(p):
                d=tk.Toplevel(app); d.title('Vessel category'); d.transient(app); d.grab_set()
                ttk.Label(d,text=p.name+' — select category (Auto could not identify this model)').pack(padx=12,pady=8)
                value=tk.StringVar(value='Auto'); choice=ttk.Combobox(d,textvariable=value,values=['Auto',*core.TYPE_TOKENS],state='readonly',width=32); choice.pack(padx=12,pady=5)
                result=[]
                def accept():
                    if value.get()=='Auto':
                        messagebox.showinfo('Category','Choose a supported category for this model.',parent=d);return
                    result.append(value.get());d.destroy()
                ttk.Button(d,text='OK',command=accept).pack(side='left',padx=12,pady=10)
                ttk.Button(d,text='Cancel',command=d.destroy).pack(side='right',padx=12,pady=10)
                app.wait_window(d)
                if not result:return
                categories[str(p)]=result[0]
        rows, additions, files=prepare(paths,categories)
        summary='\n'.join(f"{r['ship_id']} — {r['name']} ({r['category']}, {r['length_m']} m)" for r in additions)
        if not messagebox.askyesno('Import new vessel models',summary+'\n\nImport into Studio only? New catalogue entries are disabled until you review their settings. Existing resources will not be overwritten with different content.',parent=app): return
        backup=commit(rows,additions,files)
        app.vessel_tab.sync_route()
        messagebox.showinfo('Import complete',f'{len(additions)} vessels imported.\nKnown geometry receives smoke defaults automatically. Unknown geometry needs visual funnel positioning.\nReview speed, wake and enabled settings in Vessel catalogue. Open Vessel Lighting Manager for family recognition and activation.\nBackup: {backup}',parent=app)
    except Exception as e: messagebox.showerror('Vessel import',str(e),parent=app)
