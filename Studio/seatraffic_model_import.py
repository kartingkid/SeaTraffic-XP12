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
import seatraffic_wakes as wakes
import seatraffic_catalogue_assets as assets


def suggested_name(p):
    return assets.manifest_name(p) or re.sub(r'^.*?_(?:container|tanker|lng|ropax|cruise)_','',p.stem,flags=re.I).replace('_',' ').title()


def prepare(paths, categories=None, names=None):
    # Check even disabled vessels: any route can select any of the shared sizes.
    wakes.shared_resources(ws.ROOT)
    rows = ws.rows('ships.csv')
    used = {r['ship_id'] for r in rows}
    used_names = {r['name'].casefold() for r in rows}
    index=assets.catalogue_index(rows,ws.ROOT)
    registered_assets=set(index.assets)
    if any(index.fingerprint(p) is None for p in index.paths):
        raise ValueError('Existing registered model has missing or unreadable assets; repair catalogue before import')
    additions, files = [], {}
    for raw in paths:
        p = Path(raw).resolve()
        key=assets.signatures(p)
        if p in index.paths or key[0] in registered_assets:
            raise ValueError('Identical vessel assets already registered: '+p.name)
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
        name = (names or {}).get(str(p), suggested_name(p)).strip()
        if name.casefold() in used_names: raise ValueError('Duplicate vessel name: '+name)
        n=1
        while 'ST%04d'%n in used: n+=1
        sid='ST%04d'%n
        row=dict(ship_id=sid,name=name,category=category,model=str(assets.model_directory(category,sid)/p.name),length_m=f'{length:.3f}',beam_m=f'{beam:.3f}',speed_knots=f'{core.TYPE_BY_TOKEN[category].speed*core.MS_TO_KNOTS:.2f}',wake_size='auto',wake_enabled='1',enabled='0')
        dep.check_ship(row)
        source_files=dep.resources(p.parent,{'model':p.name}) | dep.individual_files(p.parent,p.name)
        thumbnail=assets.thumbnail_path(p)
        if thumbnail is not None:source_files.add(thumbnail)
        for src in source_files:
            rel=Path(row['model']).parent/src.relative_to(p.parent)
            dest=dep.managed(ws.ROOT,rel)
            if dest.exists() and (not dest.is_file() or dep.digest(dest)!=dep.digest(src)):
                raise ValueError('Existing resource differs: '+str(rel))
            if rel in files and dep.digest(files[rel])!=dep.digest(src):
                raise ValueError('Conflicting incoming resource: '+str(rel))
            files[rel]=src
        additions.append(row); used.add(sid); used_names.add(name.casefold()); registered_assets.add(key[0])
    if len(rows)+len(additions)>4096: raise ValueError('Catalogue limit exceeded')
    return rows, additions, files


def commit(rows, additions, files):
    if ws.rows('ships.csv')!=rows: raise ValueError('Catalogue changed; restart import')
    wakes.shared_resources(ws.ROOT)
    files=dict(files)
    ws.ROOT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ws.ROOT.parent) as tmp:
        stage=Path(tmp)
        for rel,src in files.items():
            dst=dep.managed(stage,rel); dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,dst)
            live=dep.managed(ws.ROOT,rel)
            if live.exists() and dep.digest(live)!=dep.digest(dst): raise ValueError('Resource changed: '+str(rel))
        # Reuse compatible unregistered local wake sidecars if present. A
        # different live resource must never be silently regenerated/overwritten.
        for row in additions:
            for src in dep.individual_files(ws.ROOT,row['model']):
                rel=src.relative_to(ws.ROOT)
                dst=dep.managed(stage,rel)
                if dst.exists() and dep.digest(dst)!=dep.digest(src):
                    raise ValueError('Existing wake resource differs: '+str(rel))
                if not dst.exists():
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(src,dst)
            wake_files=wakes.ensure_individual(stage,row)
            for rel in wake_files:
                live=dep.managed(ws.ROOT,rel)
                if live.exists() and (not live.is_file() or dep.digest(live)!=dep.digest(stage/rel)):
                    raise ValueError('Existing wake resource differs: '+str(rel))
            # Include all referenced textures, including those from local sidecars.
            for rel in wake_files:
                files.setdefault(rel,stage/rel)
        fields=list(dict.fromkeys(ws.FIELDS['ships.csv']+[k for r in rows for k in r]))
        with (stage/'ships.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows+additions)
        registered=assets.catalogue_index(rows,ws.ROOT)
        if any(registered.fingerprint(p) is None for p in registered.paths):
            raise ValueError('Existing registered model assets changed; repair catalogue before import')
        signatures=set(registered.assets)
        for row in additions:
            dep.resources(stage,row)
            key=assets.signatures(stage/row['model'])
            if key[0] in signatures:raise ValueError('Identical vessel assets already registered: '+row['name'])
            signatures.add(key[0])
            mesh=core.load_obj8(str(stage/row['model']))
            if mesh is None or not mesh.faces or abs(mesh.dims[0]-float(row['beam_m']))>0.001 or abs(mesh.dims[2]-float(row['length_m']))>0.001:
                raise ValueError('Source geometry changed; restart import: '+row['name'])
        # Geometry-matched defaults are committed in the same transaction as the catalogue.
        smoke_path=ws.ROOT/'vessel_smoke.csv'; previous=smoke.load(smoke_path)
        auto,unknown=fleet.missing_defaults(additions,stage,previous,smoke.read_templates(smoke.template_library(smoke_path)))
        planned=[*(rel for rel in files if not dep.managed(ws.ROOT,rel).exists()),Path('ships.csv')]
        if auto:
            if any(not (ws.ROOT/p).is_file() for p in dep.SMOKE_ASSETS):raise ValueError('Install the complete smoke resources before applying defaults')
            smoke.save(stage/'vessel_smoke.csv',previous+auto); planned.append(Path('vessel_smoke.csv'))
        if smoke.load(smoke_path)!=previous:raise ValueError('Smoke configuration changed; restart import')
        # Confirm the shared set and collision checks immediately before commit.
        wakes.shared_resources(ws.ROOT)
        if ws.rows('ships.csv')!=rows: raise ValueError('Catalogue changed; restart import')
        for rel in files:
            live=dep.managed(ws.ROOT,rel)
            if live.exists() and (not live.is_file() or dep.digest(live)!=dep.digest(stage/rel)):
                raise ValueError('Resource changed: '+str(rel))
        after={str(rel):dep.digest(stage/rel) for rel in planned}
        return dep.transaction(ws.ROOT,stage,after,'ModelImport-')


def open_import(app, *, initial_category=None, paths=None, parent=None):
    """Single registration workflow, from the menu, catalogue or ship builder."""
    from seatraffic_vessel_picker import choose_models, LABELS, wait_modal
    parent=parent or app
    if paths is None:
        incoming=assets.incoming_directory(app)
        try:incoming.mkdir(parents=True,exist_ok=True)
        except OSError as exc:
            messagebox.showerror('Incoming vessel folder',str(exc),parent=parent);return []
        try:
            category,paths=choose_models(parent,initialdir=incoming,
                                          initial_category=initial_category,require_category=True,
                                          exclude_registered=True,return_category=True,
                                          include_unclassified=True,category_folders=True)
        except (OSError,ValueError,tk.TclError) as exc:
            messagebox.showerror('Vessel selection',str(exc),parent=parent);return []
    else:
        # The ship builder has already explicitly selected a category.
        category=initial_category
    if not paths:return []
    if category not in core.TYPE_BY_TOKEN:
        messagebox.showerror('Import vessel','Select a vessel category first.',parent=parent);return []
    try:
        wakes.shared_resources(ws.ROOT)
        categories,names={},{}
        for raw in paths:
            p=Path(raw).resolve()
            d=tk.Toplevel(parent);d.title('Confirm vessel details');d.transient(parent.winfo_toplevel())
            frame=ttk.Frame(d,padding=14);frame.pack(fill='both',expand=True)
            frame.columnconfigure(1,weight=1)
            ttk.Label(frame,text=p.name,wraplength=490).grid(row=0,columnspan=2,sticky='w',pady=(0,10))
            name=tk.StringVar(value=suggested_name(p))
            ttk.Label(frame,text='Vessel name').grid(row=1,column=0,sticky='w',padx=(0,8))
            entry=ttk.Entry(frame,textvariable=name,width=40);entry.grid(row=1,column=1,sticky='ew',pady=4)
            ttk.Label(frame,text='Selected category').grid(row=2,column=0,sticky='w')
            ttk.Label(frame,text=LABELS[category]).grid(row=2,column=1,sticky='w',pady=4)
            t=core.TYPE_BY_TOKEN[category]
            ttk.Label(frame,text='Default speed').grid(row=3,column=0,sticky='w')
            ttk.Label(frame,text=f'{t.speed*core.MS_TO_KNOTS:.2f} knots').grid(row=3,column=1,sticky='w',pady=4)
            guess=core.guess_model_type(p)
            if guess!=category:
                text=('Model suggestion: '+LABELS[guess] if guess in LABELS else 'Model has no recognised category')
                ttk.Label(frame,text=text+'. The selected category will be used.',wraplength=490).grid(row=4,columnspan=2,sticky='w',pady=5)
            ttk.Label(frame,text='Length and beam are measured from the OBJ. Studio validates shared wakes and generates missing individual wakes before registration.',wraplength=490).grid(row=5,columnspan=2,sticky='w',pady=6)
            result=[]
            def accept():
                if not name.get().strip():
                    messagebox.showinfo('Vessel details','Enter a vessel name.',parent=d);return
                result.append(name.get().strip());d.destroy()
            bar=ttk.Frame(frame);bar.grid(row=6,columnspan=2,pady=(8,0))
            ttk.Button(bar,text='Review import…',command=accept).pack(side='left',padx=4)
            ttk.Button(bar,text='Cancel',command=d.destroy).pack(side='left',padx=4)
            d.bind('<Return>',lambda _:accept());d.bind('<Escape>',lambda _:d.destroy())
            wait_modal(parent,d,entry)
            if not result:return []
            categories[str(p)],names[str(p)]=category,result[0]
        rows,additions,files=prepare(paths,categories,names)
        summary='\n'.join(f"{r['ship_id']} — {r['name']} ({r['length_m']} m, {r['speed_knots']} kn; {wakes.size_for(r['length_m'])} Auto wake)" for r in additions)
        if not messagebox.askyesno('Import new vessel models',LABELS[category]+'\n\n'+summary+'\n\nAll shared wakes are ready. Generate missing individual wake groups and register these vessels in Studio? Existing resources will not be overwritten. New vessels are disabled until reviewed.',parent=parent):return []
        original_cursor=parent.cget('cursor')
        try:
            parent.configure(cursor='watch');parent.update_idletasks()
            backup=commit(rows,additions,files)
        finally:
            parent.configure(cursor=original_cursor)
        enabled=False
        if messagebox.askyesno('Enable imported vessels?',
            'Import complete. All added vessels have validated wakes.\n\n'+summary+
            '\n\nEnable these vessels in the local catalogue now, so they can be assigned to routes? No keeps them registered but disabled. Nothing is deployed to X-Plane.',
            parent=parent,default='no'):
            try:
                fields=set(ws.FIELDS['ships.csv']) | {k for r in rows for k in r}
                expected=[{k:r.get(k,'') for k in fields} for r in rows+additions]
                dep.enable_registered_vessels([r['ship_id'] for r in additions],expected)
                for r in additions:r['enabled']='1'
                enabled=True
            except Exception as exc:
                messagebox.showwarning('Imported, activation failed','Vessels are registered but disabled. Enable them in Vessel catalogue after resolving:\n'+str(exc),parent=parent)
        try:app.vessel_tab.sync_route()
        except Exception as exc:
            messagebox.showwarning('Import complete','Vessels were registered, but the preview did not refresh: '+str(exc),parent=parent)
        messagebox.showinfo('Import complete',f'{len(additions)} vessels registered locally with validated shared and individual wakes.\nCatalogue status: {"Enabled" if enabled else "Disabled"}.\nNext: review vessel details; assign to a route; deploy vessels and routes to X-Plane.\nKnown geometry receives smoke defaults automatically. Unknown geometry needs visual funnel positioning.\nOpen Vessel Lighting Manager for family recognition and activation.\nBackup: {backup}',parent=parent)
        return additions
    except Exception as e:
        messagebox.showerror('Vessel import',str(e),parent=parent);return []


def choose_incoming_folder(app):
    chosen=filedialog.askdirectory(parent=app,title='Select incoming vessel folder',
                                  initialdir=str(assets.incoming_directory(app)))
    if chosen:
        app.settings['incoming_vessels_dir']=str(Path(chosen).resolve())
        core.save_settings(app.settings)
        app.status('Incoming vessels folder: '+app.settings['incoming_vessels_dir'])
