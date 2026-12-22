"""Global visibility preferences and independent deployment."""
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import seatraffic_deploy as dep
import seatraffic_workspace as ws

DEFAULT = (20, 75)
LEGACY = (20, 0)

def preferences():
    return ws.ROOT.parent / 'visibility-preferences.conf'

def encode(render, tracking):
    if render not in (10,20,30) or tracking not in (0,30,75,125,250,500):
        raise ValueError('Unsupported production visibility setting')
    return f'render_km={render}\ntracking_km={tracking}\n'

def read(path, missing):
    if not path.exists(): return missing
    values = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'): continue
        key, sep, value = line.partition('=')
        if not sep or key.strip() in values: raise ValueError('Invalid visibility configuration')
        values[key.strip()] = int(value.strip())
    if set(values) != {'render_km','tracking_km'}: raise ValueError('Invalid visibility keys')
    pair = values['render_km'], values['tracking_km']
    encode(*pair)
    return pair

def save(pair):
    path = preferences()
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        src = Path(tmp)/'visibility.conf'; src.write_text(encode(*pair),encoding='utf-8')
        dep.atomic_copy(src,path)

def deploy(target, pair, expected):
    target = dep.target_check(target)
    dep.verify_state(target, {'visibility.conf':expected})
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp); src = stage/'visibility.conf'
        src.write_text(encode(*pair),encoding='utf-8')
        return dep.transaction(target,stage,{'visibility.conf':dep.digest(src)},'Visibility-',operation='visibility')

def open_dialog(app):
    d=tk.Toplevel(app); d.title('Visibility and tracking settings'); d.transient(app); d.grab_set()
    render=tk.StringVar(d); tracking=tk.StringVar(d)
    target=tk.StringVar(d,value=str(Path.home()/'X-Plane 12/Resources/plugins/SeaTraffic'))
    status=tk.StringVar(d,value='Global preferences — independent of regional workspace')
    def set_pair(pair): render.set(str(pair[0])); tracking.set(str(pair[1]))
    def pair(): return int(render.get()),int(tracking.get())
    def guarded(fn):
        def run():
            try: fn()
            except Exception as e: messagebox.showerror('Visibility settings',str(e),parent=d)
        return run
    def choose():
        p=filedialog.askdirectory(parent=d,initialdir=target.get(),title='Select installed SeaTraffic plugin')
        if p: target.set(p)
    def installed():
        p=dep.managed(dep.target_check(target.get()),'visibility.conf'); set_pair(read(p,LEGACY)); status.set('Installed settings read' if p.exists() else 'No configuration: original behaviour')
    def save_ui(): save(pair()); status.set('Global preferences saved; installation unchanged')
    def deploy_ui():
        t=dep.target_check(target.get()); p=dep.managed(t,'visibility.conf'); expected=dep.digest(p) if p.is_file() else None; selected=pair(); text=encode(*selected)
        if not messagebox.askyesno('Deploy visibility settings',f'Destination: {t}\n\n{text}\nClose X-Plane before continuing. Only visibility.conf will change. Continue?',parent=d): return
        backup=deploy(t,selected,expected); status.set('Deployment verified'); messagebox.showinfo('Visibility settings',f'Deployment verified. Backup: {backup}',parent=d)
    def help_ui():
        from seatraffic_help import open_v34_help
        open_v34_help(d)
    set_pair(DEFAULT)
    try: set_pair(read(preferences(),DEFAULT))
    except Exception as e: status.set(f'Preferences not loaded: {e}')
    frame=ttk.Frame(d,padding=12); frame.pack(fill='both',expand=True)
    ttk.Label(frame,text='X-Plane rendering distance (km)').pack(anchor='w')
    for n in (10,20,30): ttk.Radiobutton(frame,text=str(n),variable=render,value=str(n)).pack(anchor='w')
    ttk.Label(frame,text='Little Navmap tracking coverage').pack(anchor='w',pady=(10,0))
    for n,label in ((30,'Local — 30 km'),(75,'General aviation — 75 km'),(125,'Regional — 125 km'),(250,'Extended — 250 km'),(0,'Original tile coverage (legacy)'),(500,'Wide — 500 km (legacy)')): ttk.Radiobutton(frame,text=label,variable=tracking,value=str(n)).pack(anchor='w')
    ttk.Label(frame,text='Installed plugin folder').pack(anchor='w',pady=(10,0)); ttk.Entry(frame,textvariable=target,width=65).pack(fill='x')
    for label,fn in [('Browse...',choose),('Read installed settings',installed),('Save preferences',save_ui),('Restore recommended defaults',lambda:set_pair(DEFAULT)),('Deploy visibility settings',deploy_ui),('Help',help_ui),('Close',d.destroy)]: ttk.Button(frame,text=label,command=guarded(fn)).pack(fill='x',pady=2)
    ttk.Label(frame,textvariable=status,wraplength=480).pack(pady=5)
