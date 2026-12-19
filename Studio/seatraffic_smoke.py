"""J3.2 local workspace editor; no simulator deployment."""
import csv, math, os, tempfile, copy, hashlib, json
from pathlib import Path
import tkinter as tk
import seatraffic_fleet as fleet
from tkinter import ttk, messagebox, filedialog
from lighting.navigation.vessel_geometry_viewer import VesselGeometry, GeometryView
FIELDS='vessel_id funnel_id enabled x y z profile intensity idle_intensity'.split()
PROFILES=('marine_diesel','light_diesel','heavy_diesel','steam')

LEVELS={"Off":0.0,"Low":0.1,"Medium":0.5,"High":1.0}

def level_name(value):
    v=float(value)
    return "Off" if v==0 else "Low" if v<0.3 else "Medium" if v<0.75 else "High"

def validate(rows):
    seen=set(); enabled=0
    for r in rows:
        ship=r['vessel_id']; f=int(r['funnel_id']); en=int(r['enabled'])
        if not ship or len(ship.encode())>63 or any(c in ship for c in ',\r\n"') or not 1<=f<=64 or en not in (0,1): raise ValueError('Invalid vessel or funnel identifier')
        key=(ship,f)
        if key in seen: raise ValueError('Duplicate funnel: '+str(key))
        seen.add(key); enabled+=en
        for k,lim in zip('xyz',(500,500,1000)):
            v=float(r[k]);
            if not math.isfinite(v) or abs(v)>lim: raise ValueError('Invalid '+k+' coordinate')
        n,i=map(float,(r['intensity'],r['idle_intensity']))
        if not 0<=i<=n<=1 or r['profile'] not in PROFILES: raise ValueError('Invalid smoke profile or intensity')
    if enabled>512: raise ValueError('Runtime limit: 512 enabled funnels')

def load(path):
    if not path.exists(): return []
    with path.open(newline='',encoding='utf-8-sig') as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=FIELDS: raise ValueError('Unexpected smoke CSV header')
        rows=list(reader)
    validate(rows); return rows

def save(path,rows):
    validate(rows)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w',newline='',encoding='utf-8') as f:
            w=csv.DictWriter(f,FIELDS,lineterminator='\n'); w.writeheader(); w.writerows(rows)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def geometry_fingerprint(path):
    return fleet.fingerprint(path)

def builtin_defaults(geometry, ship, path):
    row=fleet.catalogue_row(path.parent/'ships.csv',ship)
    return fleet.supplied_defaults(geometry.filename,row) if row else []

def template_library(path):
    return path.parent / 'smoke_geometry_defaults.json'

def read_templates(path):
    if not path.exists(): return {}
    data=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data,dict): raise ValueError('Invalid geometry template library')
    return data

def template_rows(rows, ship):
    result=[dict(r, vessel_id=ship, idle_intensity='0') for r in rows]
    validate(result)
    return result

def save_template(path, fingerprint, rows):
    data=read_templates(path)
    data[fingerprint]=template_rows(rows,'template')
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(data,f,indent=2)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def defaults(geometry, ship, path):
    data=read_templates(template_library(path))
    key=geometry_fingerprint(geometry.filename)
    return template_rows(data[key],ship) if key in data else builtin_defaults(geometry,ship,path)

def matching_additions(ships, root, existing, fingerprint, template):
    occupied={r['vessel_id'] for r in existing}
    additions=[]; names=[]
    for ship in ships:
        sid=ship['ship_id']
        if sid in occupied: continue
        model=(root/ship['model']).resolve()
        if not model.is_relative_to(root.resolve()) or not model.is_file(): continue
        if geometry_fingerprint(model)!=fingerprint: continue
        additions.extend(template_rows(template,sid)); names.append(ship['name']); occupied.add(sid)
    validate(existing+additions)
    return additions,names

class FunnelView(GeometryView):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.bind('<ButtonRelease-3>',self.pan_end)
    def pan_start(self,event):
        if self.pending_draw is not None:
            self.after_cancel(self.pending_draw)
        self.redraw()
        super().pan_start(event)
    def pan_move(self,event):
        if self.drag_start is None:return
        x,y,px,py=self.drag_start
        nx,ny=px+event.x-x,py+event.y-y
        dx,dy=nx-self.pan_x,ny-self.pan_y
        self.pan_x,self.pan_y=nx,ny
        self.origin_x+=dx; self.origin_y+=dy
        self.move('all',dx,dy)
    def pan_end(self,event):
        self.pan_move(event); self.drag_start=None
        if self.pending_draw is not None:self.after_cancel(self.pending_draw)
        self.redraw()

    def draw_selection(self):
        self.delete('selection')
        for i,r in enumerate(self.app.rows):
            x,y=self.project([float(r[k]) for k in 'xyz']); c='#e6a23c' if i==self.app.index else '#668b9e'
            self.create_oval(x-5,y-5,x+5,y+5,fill=c,outline='#333333',tags='selection')
            self.create_text(x+8,y-8,text='F'+str(r['funnel_id']),anchor='w',tags='selection')
    def select_point(self,event):
        a=self.app
        for i,r in enumerate(a.rows):
            x,y=self.project([float(r[k]) for k in 'xyz'])
            if math.hypot(x-event.x,y-event.y)<9:
                try: a.commit(); a.select(i)
                except ValueError as e: messagebox.showerror("Funnel",str(e),parent=a.root)
                return
        if a.index is None: return
        try: a.commit()
        except ValueError as e: messagebox.showerror('Funnel',str(e),parent=a.root); return
        u,v=self.unproject(event.x,event.y); r=a.rows[a.index]
        r['xyz'[self.horizontal]]=round(u,4); r['xyz'[self.vertical]]=round(v,4)
        if a.lock.get(): r['x']=0
        a.select(a.index)

class Editor:
    def __init__(self,root,geometry,ship,allrows,path):
        self.root=root; self.geometry=geometry; self.ship=ship; self.path=path
        self.original=copy.deepcopy(allrows); self.rows=[copy.deepcopy(r) for r in allrows if r['vessel_id']==ship]; self.index=None
        self.show_grid=tk.BooleanVar(value=True); self.wireframe=tk.BooleanVar(); self.lock=tk.BooleanVar(); self.mouse_text=tk.StringVar()
        self.vars={k:tk.StringVar() for k in FIELDS[2:-1]}; self.views=[]
        root.title('Vessel Funnel & Smoke Editor — '+ship); root.geometry(f'{min(1350, root.winfo_screenwidth()-40)}x{min(820, root.winfo_screenheight()-80)}'); root.minsize(900,650)
        bar=ttk.Frame(root); bar.pack(fill='x')
        controls=[]
        for label,cmd in [('Add funnel',self.add),('Remove funnel',self.remove),('Restore saved',self.restore),('Geometry defaults',self.restore_defaults),('Save as geometry defaults',self.save_defaults),('Apply to matching vessels',self.apply_matching),('Validate',self.check),('Save workspace',self.store),('Close',self.close)]:
            controls.append(ttk.Button(bar,text=label,command=cmd))
        for label,var in [('Grid',self.show_grid),('Wireframe',self.wireframe),('Centreline lock',self.lock)]:
            controls.append(ttk.Checkbutton(bar,text=label,variable=var,command=self.redraw))
        controls.append(ttk.Button(bar,text='Reset views',command=lambda:[v.reset_view() for v in self.views]))
        # Reflow only when the available width changes, not on height changes.
        last_width = [None]
        def reflow(event):
            if event.width == last_width[0]: return
            last_width[0] = event.width
            row = column = used = 0
            for widget in controls:
                width = widget.winfo_reqwidth()+6
                if column and used+width > event.width:
                    row += 1; column = used = 0
                widget.grid(row=row,column=column,padx=3,pady=4,sticky='w')
                used += width; column += 1
        bar.bind('<Configure>',reflow)
        for i,widget in enumerate(controls): widget.grid(row=0,column=i,padx=3,pady=4,sticky='w')
        panel=ttk.Frame(root); panel.pack(fill='both',expand=True)
        for i in range(2): panel.rowconfigure(i,weight=1); panel.columnconfigure(i,weight=1)
        for i,(title,h,v,d,rev,flip) in enumerate([('SIDE (Z/Y)',2,1,0,False,False),('PLAN (Z/X)',2,0,1,False,False),('BOW (X/Y)',0,1,2,True,False),('STERN (X/Y)',0,1,2,False,True)]):
            view=FunnelView(panel,self,title,h,v,d,reverse=rev,flip=flip); view.grid(row=i//2,column=i%2,sticky='nsew',padx=3,pady=3); self.views.append(view)
        foot=ttk.Frame(root,padding=5); foot.pack(fill='x'); self.pick=ttk.Combobox(foot,state='readonly',width=12); self.pick.grid(row=1,column=0); self.pick.bind('<<ComboboxSelected>>',self.choose)
        ttk.Label(foot,text='Funnel').grid(row=0,column=0)
        for j,k in enumerate(FIELDS[2:-1],1):
            ttk.Label(foot,text='Intensity' if k=='intensity' else k).grid(row=0,column=j)
            widget=ttk.Combobox(foot,textvariable=self.vars[k],values=('Auto',)+PROFILES if k=='profile' else ('0','1'),state='readonly',width=15 if k=='profile' else 6) if k in ('profile','enabled') else ttk.Entry(foot,textvariable=self.vars[k],width=10)
            if k=='intensity': widget=ttk.Combobox(foot,textvariable=self.vars[k],values=tuple(LEVELS),state='readonly',width=10)
            widget.grid(row=1,column=j,padx=2)
        ttk.Button(foot,text='Apply XYZ/settings',command=self.apply).grid(row=1,column=8)
        ttk.Label(root,text='Click a marker to select; click elsewhere to move. Right drag pans; wheel zooms. Smoke is suppressed whilst stationary.').pack(anchor='w')
        ttk.Label(root,textvariable=self.mouse_text).pack(anchor='w'); root.protocol('WM_DELETE_WINDOW',self.close); self.select(0 if self.rows else None)
    def redraw(self):
        for v in self.views: v.schedule_draw()
    def commit(self):
        if self.index is None:return
        r=dict(self.rows[self.index]); r.update({k:v.get() for k,v in self.vars.items()})
        if r['profile']=='Auto':
            ship=fleet.catalogue_row(self.path.parent/'ships.csv',self.ship)
            if not ship: raise ValueError('Vessel no longer in catalogue')
            r['profile']=fleet.auto_profile(ship['length_m'])
        r['intensity']=str(LEVELS[self.vars['intensity'].get()]); r['idle_intensity']='0'
        if self.lock.get(): r['x']='0'
        validate([r]); self.rows[self.index]=r
    def select(self,i):
        self.index=i; self.pick['values']=[str(r['funnel_id']) for r in self.rows]; self.pick.set('' if i is None else str(self.rows[i]['funnel_id']))
        for k,v in self.vars.items(): v.set('' if i is None else (level_name(self.rows[i][k]) if k=='intensity' else str(self.rows[i][k])))
        self.redraw()
    def choose(self,event):
        i=self.pick.current()
        try:self.commit(); self.select(i)
        except ValueError as e: messagebox.showerror('Funnel',str(e),parent=self.root); self.pick.set(str(self.rows[self.index]['funnel_id']))
    def apply(self):
        try:self.commit(); self.select(self.index)
        except ValueError as e:messagebox.showerror('Funnel',str(e),parent=self.root)
    def add(self):
        try:
            self.commit(); used={int(r['funnel_id']) for r in self.rows}; f=next((i for i in range(1,65) if i not in used),None)
            if f is None:raise ValueError('64 funnel limit')
            b=self.geometry.bounds
            ship=fleet.catalogue_row(self.path.parent/'ships.csv',self.ship)
            profile=fleet.auto_profile(ship['length_m']) if ship else 'marine_diesel'
            self.rows.append(dict(zip(FIELDS,[self.ship,f,1,0,b[1][1],sum(b[2])/2,profile,0.5,0]))); self.select(len(self.rows)-1)
        except ValueError as e:messagebox.showerror('Funnel',str(e),parent=self.root)
    def remove(self):
        if self.index is not None and messagebox.askyesno('Funnel','Remove selected funnel?',parent=self.root): self.rows.pop(self.index); self.select(0 if self.rows else None)
    def restore(self):
        if messagebox.askyesno('Funnel','Discard unsaved changes?',parent=self.root):self.rows=[copy.deepcopy(r) for r in self.original if r['vessel_id']==self.ship]; self.select(0 if self.rows else None)
    def restore_defaults(self):
        rows=defaults(self.geometry,self.ship,self.path)
        if not rows:
            messagebox.showinfo('Smoke','No verified defaults for this geometry.',parent=self.root); return
        if messagebox.askyesno('Smoke','Replace current funnels with geometry-matched defaults? Review the visual positions before saving.',parent=self.root):
            self.rows=rows; self.select(0)
    def save_defaults(self):
        try:
            self.commit()
            if not self.rows: raise ValueError('Configure at least one funnel first')
            if self.warnings(): raise ValueError('Correct out-of-bounds funnel positions first')
            if not messagebox.askyesno('Smoke','Save these visually verified positions and settings as geometry defaults? Existing template will be replaced.',parent=self.root): return
            save_template(template_library(self.path),geometry_fingerprint(self.geometry.filename),self.rows)
            messagebox.showinfo('Smoke','Geometry defaults saved locally.',parent=self.root)
        except (ValueError,OSError) as e: messagebox.showerror('Smoke',str(e),parent=self.root)
    def apply_matching(self):
        try:
            import seatraffic_workspace as ws
            self.commit()
            if load(self.path)!=self.original or [{k:str(v) for k,v in r.items()} for r in self.rows]!=[r for r in self.original if r['vessel_id']==self.ship]:
                raise ValueError('Save current vessel first, or reopen if workspace changed')
            template=defaults(self.geometry,self.ship,self.path)
            if not template: raise ValueError('Save verified geometry defaults first')
            additions,names=matching_additions(ws.rows('ships.csv'),ws.ROOT,self.original,geometry_fingerprint(self.geometry.filename),template)
            if not additions: messagebox.showinfo('Smoke','No matching unconfigured vessels.',parent=self.root); return
            if not messagebox.askyesno('Smoke','Configure matching vessels? Existing configurations are preserved.\n'+'\n'.join(names),parent=self.root): return
            if load(self.path)!=self.original: raise ValueError('Workspace changed; reopen editor')
            save(self.path,self.original+additions); self.original=load(self.path)
            messagebox.showinfo('Smoke',f'Configured {len(names)} matching vessels. Deploy normally.',parent=self.root)
        except (ValueError,OSError) as e: messagebox.showerror('Smoke',str(e),parent=self.root)
    def combined(self):return [r for r in self.original if r['vessel_id']!=self.ship]+self.rows
    def warnings(self):
        return ['Funnel '+str(r['funnel_id'])+' outside model bounds (allowance 2 m)' for r in self.rows if any(not lo-2<=float(r[k])<=hi+2 for k,(lo,hi) in zip('xyz',self.geometry.bounds))]
    def check(self):
        try:self.commit(); validate(self.combined()); messagebox.showinfo('Validation','\n'.join(self.warnings()) or 'Configuration valid. Visual placement still requires review.',parent=self.root)
        except ValueError as e:messagebox.showerror('Validation',str(e),parent=self.root)
    def store(self):
        try:
            self.commit(); warnings=self.warnings()
            if warnings and not messagebox.askyesno('Validation','\n'.join(warnings)+'\nSave anyway?',parent=self.root):return
            if load(self.path)!=self.original:raise ValueError('Workspace file changed externally; reopen editor')
            save(self.path,self.combined()); self.original=load(self.path); self.rows=[copy.deepcopy(r) for r in self.original if r['vessel_id']==self.ship]; self.select(self.index); messagebox.showinfo('Smoke','Workspace saved. Use full workspace deployment to install smoke.',parent=self.root)
        except (ValueError,OSError) as e:messagebox.showerror('Smoke',str(e),parent=self.root)
    def close(self):
        if messagebox.askyesno('Smoke','Close editor? Unsaved changes will be discarded.',parent=self.root):self.root.destroy()

def open_manager(app):
    import seatraffic_workspace as ws
    root=tk.Toplevel(app); root.title('Select vessel for smoke configuration'); root.transient(app); root.grab_set()
    ships=sorted(ws.rows('ships.csv'),key=lambda r:(r['ship_id'].casefold(),r['name'].casefold())); path=ws.ROOT/'vessel_smoke.csv'
    ttk.Label(root,text=f'{len(ships)} registered vessels').pack(padx=12,pady=(12,0))
    pick=ttk.Combobox(root,state='readonly',width=65,values=[r['ship_id']+' — '+r['name'] for r in ships],height=max(1,min(20,len(ships)))); pick.pack(padx=12,pady=12)
    if ships:pick.current(0)
    def import_csv():
        p=filedialog.askopenfilename(parent=root,title='Import accepted smoke CSV',filetypes=[('CSV','*.csv')]);
        if not p:return
        try:
            rows=load(Path(p));
            if path.exists():raise ValueError('Workspace smoke file already exists; import refused to protect edits')
            save(path,rows); messagebox.showinfo('Smoke','Imported into workspace only.',parent=root)
        except (OSError,ValueError) as e:messagebox.showerror('Smoke',str(e),parent=root)
    def edit():
        try:
            if pick.current()<0:raise ValueError('Select a vessel')
            r=ships[pick.current()]; model=(ws.ROOT/r['model']).resolve()
            if not model.is_relative_to(ws.ROOT.resolve()):raise ValueError('Model outside workspace')
            g=VesselGeometry(model); rows=load(path); child=tk.Toplevel(root); child.transient(root); Editor(child,g,r['ship_id'],rows,path); child.grab_set(); root.wait_window(child); root.grab_set()
        except (OSError,ValueError) as e:messagebox.showerror('Smoke',str(e),parent=root)
    def configure_missing():
        try:
            old=load(path)
            additions,unknown=fleet.missing_defaults(ships,ws.ROOT,old,read_templates(template_library(path)))
            names={r['ship_id']:r['name'] for r in ships}
            ready=list(dict.fromkeys(r['vessel_id'] for r in additions))
            detail='\n'.join(names[i] for i in ready) or 'No unconfigured matching vessels.'
            if unknown:detail+='\n\nManual funnel positioning required: '+', '.join(names[i] for i in unknown)
            if not additions:messagebox.showinfo('Auto smoke defaults',detail,parent=root);return
            if not messagebox.askyesno('Auto smoke defaults','Add geometry defaults without changing existing settings?\n'+detail,parent=root):return
            if load(path)!=old:raise ValueError('Workspace changed; reopen editor')
            save(path,old+additions); messagebox.showinfo('Smoke',f'{len(ready)} vessels configured. Deploy normally.',parent=root)
        except (OSError,ValueError) as e:messagebox.showerror('Smoke',str(e),parent=root)
    ttk.Button(root,text='Configure unconfigured vessels (Auto)',command=configure_missing).pack(pady=4)
    ttk.Button(root,text='Import existing smoke CSV (first use)',command=import_csv).pack(pady=4); ttk.Button(root,text='Open funnel editor',command=edit).pack(pady=4); ttk.Button(root,text='Close',command=root.destroy).pack(pady=4)
