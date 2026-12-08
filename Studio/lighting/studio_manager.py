"""Family-first Studio manager. Existing build CLI remains compatible."""
import sys, tempfile, subprocess, time, shutil, csv
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
import manager as m
import native_builder as native

def build(model,out):
    config=m.prepare(model)/'lighting.json'
    native.build(model,config,out)

def create_family(model,name):
    h=m.fingerprint(model)
    if m.read_obj(model)[-1]!=h: raise ValueError('Fingerprint mismatch')
    if any(p['geometry_sha256']==h for p in m.profiles()): raise ValueError('Geometry already registered')
    ids={p['profile_id'] for p in m.profiles()}; n=1
    while f'LF{n:03d}' in ids:n+=1
    id=f'LF{n:03d}'
    p=dict(schema_version=1,profile_id=id,family=name,status='UNCONFIGURED',geometry_sha256=h,fingerprint_method='OBJ8-VT-IDX-TRIS-v1',defaults=dict.fromkeys(m.KEYS),optional_positions={},reference_model=model.name,external_lights=[],operational_lights=[])
    m.save(m.ROOT/'profiles'/f'{id}.json',p); return id

class StudioManager:
    def __init__(self,root,plugin):
        self.root=root; self.plugin=plugin.resolve(); self.child=None; self.group=None; self.target=None; self.results={}; self.members={}; self.models={}; self.selections={}
        root.title('SeaTraffic Studio — Vessel Lighting Manager'); root.geometry('1180x720'); root.minsize(850,480)
        self.heading=ttk.Label(root,font=('TkDefaultFont',15,'bold')); self.heading.pack(anchor='w',padx=12,pady=8)
        self.summary=ttk.Label(root); self.summary.pack(anchor='w',padx=12)
        frame=ttk.Frame(root); frame.pack(fill='both',expand=True,padx=12,pady=8)
        self.tree=ttk.Treeview(frame,show='headings',selectmode='browse'); self.tree.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(frame,command=self.tree.yview); scroll.pack(side='right',fill='y'); self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind('<Double-1>',lambda e:self.run(self.open_selected)); self.tree.bind('<<TreeviewSelect>>',lambda e:self.detail())
        self.info=ttk.Label(root,wraplength=1050); self.info.pack(fill='x',padx=12)
        self.bar=ttk.Frame(root); self.bar.pack(fill='x',padx=12,pady=6)
        self.bar2=ttk.Frame(root); self.bar2.pack(fill='x',padx=12,pady=6)
        root.protocol('WM_DELETE_WINDOW',self.close); self.refresh()
    def settings(self):
        p=m.ROOT/'enabled.json'; return m.load(p) if p.exists() else {}
    def rel(self,model):return model.relative_to(self.plugin).as_posix()
    def run(self,fn):
        try:
            if self.child and self.child.poll() is None:raise ValueError('Close the visual editor first')
            fn()
        except Exception as e:messagebox.showerror('Vessel lighting',str(e),parent=self.root)
    def scan(self):
        self.profiles={p['profile_id']:p for p in m.profiles()}; self.members={k:[] for k in self.profiles}; self.members['unknown']=[]; self.models={}
        with (self.plugin/'ships.csv').open(encoding='utf-8-sig',newline='') as f:
            for i,r in enumerate(csv.DictReader(f)):
                model=(self.plugin/r['model']).resolve(); key=str(i); error=''
                try:
                    if not model.is_relative_to(self.plugin):raise ValueError('Unsafe model path')
                    p,_,_=m.identify(model); group=p['profile_id']
                except Exception as e:group='unknown'; error=str(e)
                self.models[key]=(r['ship_id'],r['name'],model,error); self.members[group].append(key)
    def state(self,key):
        _,_,model,error=self.models[key]
        if error:return ('Unknown','Unknown','Not checked','—','—')
        try:
            p,_,size=m.identify(model); nav=m.individual(model,p); mask,_=m.mask(model,p,size)
            n='Individual' if nav is not None else ('Family' if p['status']!='UNCONFIGURED' else 'Not set'); l='Individual' if mask and mask.startswith('vessel-') else ('Family' if mask else 'Not set')
            setting=self.settings().get(self.rel(model)); enabled='Yes' if setting==m.digest(model) else ('Review' if setting else 'No')
            result=self.results.get(str(model),'Not checked'); deployment='Not checked'
            if self.target:
                try:
                    live=self.target/self.rel(model)
                    if not live.is_file():deployment='Not installed'
                    elif enabled=='Review':deployment='Pending'
                    elif enabled=='Yes':
                        with tempfile.TemporaryDirectory() as tmp:
                            out=Path(tmp)/'build'; build(model,out); d=m.load(out/'manifest.json'); deployment='Matches' if m.digest(live)==d['derived_sha256'] and m.digest(live.parent/d['lit'])==d['lit_sha256'] and m.digest(live.parent/d['day'])==d['day_sha256'] else 'Pending'
                    else:
                        _,tex,_=m.identify(model); deployment='Matches' if m.digest(live)==m.digest(model) and m.digest(live.parent/tex.name)==m.digest(tex) else 'Pending'
                except Exception:deployment='Pending / review'
            return n,l,result,enabled,deployment
        except Exception as e:return ('Review','Review',str(e),'Review','—')
    def refresh(self):
        old=self.tree.selection(); self.scan(); self.tree.delete(*self.tree.get_children()); self.info.configure(text='')
        for bar in (self.bar,self.bar2):
            for w in bar.winfo_children():w.destroy()
        if self.group is None:
            self.heading.configure(text='Vessel families'); cols=('ID','Family','Members','Navigation defaults','Illumination defaults','Enabled'); widths=(80,220,80,160,160,100)
            self.columns(cols,widths)
            for id,p in self.profiles.items():
                keys=self.members[id]; enabled=sum(self.settings().get(self.rel(self.models[k][2]))==m.digest(self.models[k][2]) for k in keys); mask=m.WORK/('family-'+p['geometry_sha256']+'.png')
                self.tree.insert('','end',iid=id,values=(id,p['family'],len(keys),'Configured' if p['status']!='UNCONFIGURED' else 'Not set','Saved' if mask.is_file() else 'Not set',f'{enabled}/{len(keys)}'))
            if self.members['unknown']:self.tree.insert('','end',iid='unknown',values=('—','Unclassified',len(self.members['unknown']),'—','—','—'))
            actions=[('Open family',self.open_selected),('Rename family',self.rename),('Validate fleet',lambda:self.bulk(list(self.models),'validate')),('Enable fleet',lambda:self.bulk(list(self.models),'enable')),('Disable fleet',lambda:self.bulk(list(self.models),'disable'))]
            extra=[]
        else:
            self.heading.configure(text='Unclassified vessels' if self.group=='unknown' else self.group+' — '+self.profiles[self.group]['family']); self.columns(('ID','Vessel','Navigation','Illumination','Validation','Enabled','Deployment'),(80,210,110,110,150,80,120))
            for k in self.members[self.group]:self.tree.insert('','end',iid=k,values=(*self.models[k][:2],*self.state(k)))
            actions=[('← Back to families',self.back)]
            if self.group=='unknown':actions += [('Create family from selected vessel',self.new_family)]; extra=[]
            else:
                actions += [('Edit family navigation',lambda:self.launch('nav',True)),('Edit family illumination',lambda:self.launch('ill',True)),('Validate family',lambda:self.bulk(self.members[self.group],'validate')),('Enable family',lambda:self.bulk(self.members[self.group],'enable')),('Disable family',lambda:self.bulk(self.members[self.group],'disable'))]
                extra=[('Vessel navigation',lambda:self.launch('nav',False)),('Vessel illumination',lambda:self.launch('ill',False)),('Use family navigation',lambda:self.restore('nav')),('Use family illumination',lambda:self.restore('ill')),('Validate vessel',lambda:self.bulk([self.selected()],'validate')),('Enable vessel',lambda:self.bulk([self.selected()],'enable')),('Disable vessel',lambda:self.bulk([self.selected()],'disable'))]
        for bar,items in [(self.bar,actions),(self.bar2,extra+[('Refresh',self.refresh),('Check installed assets…',self.choose_target),('Help',self.help),('Close Lighting Manager',self.close)])]:
            for i,(label,fn) in enumerate(items):ttk.Button(bar,text=label,command=lambda f=fn:self.run(f)).grid(row=i//5,column=i%5,sticky='ew',padx=2,pady=2)
        self.summary.configure(text=f'{len(self.profiles)} families | {len(self.models)} catalogue entries | {len(self.members["unknown"])} unclassified'+(f' | Comparing: {self.target}' if self.target else ''))
        if old and self.tree.exists(old[0]):self.tree.selection_set(old[0]); self.tree.see(old[0])
    def columns(self,cols,widths):
        self.tree.configure(columns=cols)
        for c,w in zip(cols,widths):self.tree.heading(c,text=c); self.tree.column(c,width=w,minwidth=55)
    def selected(self):
        s=self.tree.selection()
        if not s:raise ValueError('Select a row first')
        return s[0]
    def detail(self):
        if self.group is not None and self.tree.selection():
            k=self.selected(); self.info.configure(text=self.models[k][3] or str(self.models[k][2]))
    def open_selected(self):
        if self.group is None:
            self.group=self.selected(); self.refresh()
            key=self.selections.get(self.group)
            if key is not None and self.tree.exists(key):self.tree.selection_set(key); self.tree.see(key)
        elif self.group!='unknown':self.launch('nav',False)
    def back(self):
        previous=self.group
        if self.tree.selection():self.selections[previous]=self.selected()
        self.group=None; self.refresh()
        if previous and self.tree.exists(previous):self.tree.selection_set(previous); self.tree.see(previous)
    def rename(self):
        id=self.selected(); p=self.profiles[id]; name=simpledialog.askstring('Rename family','Family name:',initialvalue=p['family'],parent=self.root)
        if name and name.strip():p['family']=name.strip(); m.save(m.ROOT/'profiles'/f'{id}.json',p); self.refresh()
    def new_family(self):
        model=self.models[self.selected()][2]
        if not model.is_relative_to(self.plugin):raise ValueError('Unsafe model path')
        name=simpledialog.askstring('New family','Family name:',parent=self.root)
        if name and name.strip():self.group=create_family(model,name.strip()); self.refresh()
    def launch(self,kind,family):
        key=self.selected(); model=self.models[key][2]; p,_,_=m.identify(model)
        self.child=subprocess.Popen([sys.executable,str(m.ROOT/'editor_bridge.py'),kind,str(model),p['profile_id'],str(self.plugin),'family' if family else 'individual']); self.root.after(400,self.poll)
    def poll(self):
        if self.child.poll() is None:self.root.after(400,self.poll)
        else:
            code=self.child.returncode; self.child=None
            self.results.clear(); self.refresh()
            self.root.deiconify(); self.root.lift(); self.root.focus_force()
            if code:messagebox.showerror('Editor exited','Editor exited with an error. See terminal output.',parent=self.root)
    def restore(self,kind):
        model=self.models[self.selected()][2]; p,_,size=m.identify(model)
        if kind=='nav':
            if p['status']=='UNCONFIGURED':raise ValueError('Family navigation not configured')
            files=[m.navpath(model)]
        else:
            if not m.mask(model,p,size,False)[1]:raise ValueError('Family illumination not configured')
            files=[m.WORK/('vessel-'+m.digest(model)+ext) for ext in ('.json','.png')]
        if messagebox.askyesno('Use family defaults','Archive only the individual '+kind+' override?',parent=self.root):
            dest=m.ROOT/'retired'/str(time.time_ns()); dest.mkdir(parents=True)
            for f in files:
                if f.exists():shutil.move(str(f),dest/f.name)
            self.results.clear(); self.refresh()
    def bulk(self,keys,action):
        if not keys:raise ValueError('No member vessels')
        if action!='validate' and not messagebox.askyesno('Lighting',f'{action.title()} lighting for {len(keys)} catalogue entries? No deployment.',parent=self.root):return
        data=self.settings(); errors=[]; passed=[]
        for k in keys:
            _,name,model,error=self.models[k]
            try:
                if action=='disable':data.pop(self.rel(model),None)
                else:
                    if error:raise ValueError(error)
                    with tempfile.TemporaryDirectory() as tmp:build(model,Path(tmp)/'build')
                    report=m.load(m.ROOT/'prepared'/m.digest(model)/'lighting.json'); self.results[str(model)]='Warning' if any(x['severity']=='WARNING' for x in report['findings']) else 'Passed'
                    if action=='enable':data[self.rel(model)]=m.digest(model)
                passed.append(name)
            except Exception as e:self.results[str(model)]='Failed'; errors.append(name+': '+str(e))
        if action=='disable' or (action=='enable' and not errors):m.save(m.ROOT/'enabled.json',data)
        self.refresh(); messagebox.showinfo('Lighting',f'{len(passed)} succeeded; {len(errors)} failed. '+('No enablement changes saved. ' if action=='enable' and errors else '')+'No deployment.\n'+'\n'.join(errors),parent=self.root)
    def choose_target(self):
        path=filedialog.askdirectory(parent=self.root,title='Select installed SeaTraffic plugin folder')
        if path:
            p=Path(path).resolve()
            if not (p/'64'/'lin.xpl').is_file() or p==self.plugin:raise ValueError('Select installed plugin, not workspace')
            self.target=p; self.refresh()
    def help(self):
        import sys
        from pathlib import Path

        studio_root = str(Path(__file__).resolve().parent.parent)

        if studio_root not in sys.path:
            sys.path.insert(0, studio_root)

        from seatraffic_help import open_help
        open_help(self.root, 42)
    def close(self):
        if self.child and self.child.poll() is None:messagebox.showwarning('Editor open','Close the visual editor first'); return
        self.root.destroy()

if __name__=='__main__':
    m.initialise()
    if sys.argv[1]=='build':build(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        root=tk.Tk(); StudioManager(root,Path(sys.argv[2])); root.mainloop()
