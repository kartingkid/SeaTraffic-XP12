"""Studio lighting integration. Originals stay in workspace; deployment uses a staged overlay."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path
from tkinter import messagebox
import seatraffic_workspace as ws
ROOT=Path(__file__).resolve().parent/'lighting'

def enabled():
    p=ROOT/'enabled.json'
    return json.loads(p.read_text()) if p.exists() else {}

def stage_deployment(stage, files, settings=None):
    import seatraffic_deploy as dep
    settings=enabled() if settings is None else dict(settings)
    registered={r['model'] for r in ws.rows('ships.csv')}
    for rel in settings:
        if rel not in registered: raise ValueError('Lighting selection no longer in catalogue: '+rel)
        model=dep.managed(ws.ROOT,rel)
        if dep.digest(model)!=settings[rel]: raise ValueError('Original model changed; review lighting: '+rel)
    for rel in files:
        dest=dep.managed(stage,rel); dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(dep.managed(ws.ROOT,rel),dest)
    for rel in settings:
        model=dep.managed(ws.ROOT,rel)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'build'
            result=subprocess.run([sys.executable,str(ROOT/'studio_manager.py'),'build',str(model),str(out)],capture_output=True,text=True)
            if result.returncode: raise ValueError('Lighting build failed: '+rel+'\n'+result.stderr)
            manifest=json.loads((out/'manifest.json').read_text())
            dest=dep.managed(stage,rel)
            lit=dep.managed(stage,Path(rel).parent/manifest['lit'])
            if lit.exists() and dep.digest(lit)!=manifest['lit_sha256']: raise ValueError('Existing texture collision: '+str(lit))
            shutil.copy2(out/manifest['lit'],lit)
            shutil.copy2(out/model.name,dest)
    return {str(p):dep.digest(dep.managed(stage,p)) for p in set(files)|dep.resource_paths(stage)}

def open_manager(app):
    if not (ws.ROOT/'ships.csv').is_file():
        messagebox.showerror('Lighting','Import a Studio workspace first.',parent=app); return
    # Modal wait via Tk polling: prevents simultaneous workspace edits/deployment.
    import tkinter as tk
    from tkinter import ttk
    d=tk.Toplevel(app); d.title('Vessel lighting'); d.transient(app); d.grab_set()
    ttk.Label(d,text='Close the lighting manager to return to Studio.').pack(padx=24,pady=24)
    child=subprocess.Popen([sys.executable,str(ROOT/'studio_manager.py'),'gui',str(ws.ROOT)])
    d.protocol('WM_DELETE_WINDOW',lambda:messagebox.showinfo('Lighting','Close the lighting manager first.',parent=d))
    def poll():
        code=child.poll()
        if code is None: d.after(300,poll)
        else:
            d.destroy()
            if code: messagebox.showerror('Lighting','Manager exited with error. See terminal output.',parent=app)
    d.after(300,poll); app.wait_window(d)
