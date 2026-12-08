#!/usr/bin/env python3
"""H2.5 isolated profile manager; accepted editors run in child processes."""
import argparse, hashlib, json, sys, subprocess, shutil, tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox
from PIL import Image
import numpy as np
ROOT=Path(__file__).resolve().parent
NAV=ROOT/'navigation'; ILL=ROOT/'illumination'; WORK=ILL/'generated'
sys.path[:0]=[str(NAV),str(ILL)]
from vessel_family_lighting_editor import fingerprint
from vessel_illumination_editor_wide_preview import read_obj, catalogue_entries, digest
from lighting_validator import read_bounds, validate_lighting
from lighting_surface_validator import VesselSurface, combine_surface_findings
KEYS=['port','starboard','forward_masthead','aft_masthead','stern','all_round_white']
FAMILIES=[('LF001','Oil tanker','b6e1d98f6c9d7746eee8af3642fe04e55a9caef0e588cbf50a3d22b3d79fccff'),('LF002','LNG carrier','566668c7985d4b3bd54cc0cf3326604e6fa857e21f1a0ed93c597db05e3c3f39'),('LF003','Container A','0a9a874238c24d5e0ef85f1f619a69f22be5851769f5f505db5a028615759ac9'),('LF004','RoPax','112e4ea33470d42e9943ca966cc53c44793531705274d7a506630f4f1e020519'),('LF005','Container B','4464e707ddee08cef23666bb5cad7ef16142e68c8b7d9bcc16edd4e661442bb7')]
def load(p): return json.loads(p.read_text())
def save(p,data):
    p.parent.mkdir(parents=True,exist_ok=True); t=p.with_suffix('.tmp'); t.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n'); t.replace(p)
def initialise():
    for id,name,h in FAMILIES:
        p=ROOT/'profiles'/f'{id}.json'
        if not p.exists():
            data=dict(schema_version=1,profile_id=id,family=name,status='UNCONFIGURED',geometry_sha256=h,fingerprint_method='OBJ8-VT-IDX-TRIS-v1',defaults=dict.fromkeys(KEYS),optional_positions={})
            if id=='LF004':
                try:
                    template=load(NAV/'LF004-ropax-lighting.json')
                    if template['profile_id']==id and template['geometry_sha256']==h and set(template['defaults'])==set(KEYS):
                        data=template
                except (OSError, ValueError, KeyError, TypeError):
                    pass  # Missing or invalid optional template: configure family manually.
            save(p,data)
def profiles(): return [load(p) for p in sorted((ROOT/'profiles').glob('*.json'))]
def identify(model):
    texture,_,_,_,h=read_obj(model)
    if fingerprint(model)!=h: raise ValueError('Editor fingerprints disagree; unsupported OBJ records')
    matches=[p for p in profiles() if p['geometry_sha256']==h]
    if len(matches)!=1: raise ValueError('Unknown or ambiguous family; no defaults applied')
    with Image.open(texture) as im: size=im.size
    return matches[0],texture,size

def navpath(model): return NAV/'configurations'/f'{model.stem}-{digest(model)[:12]}.json'
def individual(model,p):
    f=navpath(model)
    if not f.exists(): return None
    d=load(f)
    if d['model_sha256']!=digest(model) or d['geometry_sha256']!=p['geometry_sha256'] or d['profile_id']!=p['profile_id']: raise ValueError('Navigation override incompatible')
    return d['configuration']['lights']
def mask(model,p,size,individual_first=True):
    keys=['vessel-'+digest(model),'family-'+p['geometry_sha256']] if individual_first else ['family-'+p['geometry_sha256']]
    for key in keys:
        j=WORK/(key+'.json'); f=WORK/(key+'.png')
        if not j.exists() and not f.exists(): continue
        d=load(j)
        if d['schema']!=1 or d['family']!=p['geometry_sha256'] or d['size']!=list(size) or d['mask_sha256']!=digest(f): raise ValueError('Mask metadata/checksum incompatible')
        with Image.open(f) as im:
            if im.size!=size or im.mode!='RGB': raise ValueError('Mask image incompatible')
            im.load()
        return key,f
    return None,None

def findings(model,lights):
    if set(lights)!=set(KEYS): raise ValueError('Unexpected navigation keys')
    return combine_surface_findings(validate_lighting(lights,read_bounds(model)),lights,VesselSurface(model))
def prepare(model):
    p,texture,size=identify(model); override=individual(model,p); lights=override if override is not None else p['defaults']
    if override is None and p['status']=='UNCONFIGURED': raise ValueError('Navigation defaults not configured')
    if not all(lights[k] is not None for k in KEYS[:5]): raise ValueError('Five standard navigation lights required')
    issues=findings(model,lights)
    if any(x.severity=='ERROR' for x in issues): raise ValueError('Navigation validation errors')
    key,f=mask(model,p,size)
    if f is None: raise ValueError('No compatible illumination mask')
    with Image.open(texture) as im: alpha=np.asarray(im.convert('RGBA'))[:,:,3]
    with Image.open(f) as im: rgb=np.array(im)
    rgb[alpha==0]=0
    if not rgb.any(): raise ValueError('No illuminated pixels')
    out=ROOT/'prepared'/digest(model); out.mkdir(parents=True,exist_ok=True)
    lit=out/(model.stem+'_LIT.png'); Image.fromarray(rgb).save(lit)
    save(out/'lighting.json',dict(schema_version=1,profile_id=p['profile_id'],model=str(model),model_sha256=digest(model),texture_sha256=digest(texture),geometry_sha256=p['geometry_sha256'],navigation_source='individual' if override is not None else 'family',lights=lights,mask_source=key,mask_sha256=digest(f),lit=lit.name,lit_sha256=digest(lit),findings=[vars(x) for x in issues],status='PROVISIONAL_H3_INPUT'))
    return out

class Manager:
    def __init__(self,root,plugin):
        self.root=root; self.plugin=plugin; self.child=None; self.entries=catalogue_entries(plugin); root.title('SeaTraffic — H2.5 Vessel Lighting Manager'); root.geometry('1050x650')
        self.choice=ttk.Combobox(root,state='readonly',values=[f'{n} | {p.name}' for n,p in self.entries]); self.choice.pack(fill='x',padx=16,pady=12); self.choice.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        self.report=tk.Text(root,wrap='word',height=20); self.report.pack(fill='both',expand=True,padx=16)
        bar=ttk.Frame(root); bar.pack(fill='x',padx=16,pady=12)
        for label,fn in [('Navigation editor',lambda:self.launch('nav')),('Illumination editor',lambda:self.launch('ill')),('Save navigation as family',self.promote),('Restore family defaults',self.restore),('Validate lighting configuration',self.export),('Refresh',self.refresh)]: ttk.Button(bar,text=label,command=lambda f=fn:self.run(f)).pack(side='left',padx=3)
        root.protocol('WM_DELETE_WINDOW',self.close)
        if self.entries:self.choice.current(0); self.refresh()
    def model(self):
        if self.choice.current()<0: raise ValueError('Select vessel')
        return self.entries[self.choice.current()][1]
    def run(self,fn):
        try:
            if self.child and self.child.poll() is None: raise ValueError('Close the visual editor first')
            fn()
        except Exception as e: messagebox.showerror('Vessel lighting',str(e))
    def refresh(self):
        lines=['Vessel family lighting profiles:']
        for p in profiles(): lines.append(f"{p['profile_id']} — {p['family']} — {p['status']}")
        try:
            m=self.model(); p,t,s=identify(m); o=individual(m,p); key,f=mask(m,p,s)
            lines+=['',m.name,f"Recognised: {p['profile_id']} — {p['family']}",f'Texture: {t.name} {s}',f'Navigation: {"individual" if o is not None else p["status"]}',f'Illumination: {key or "not configured"}', '', 'Navigation positions:']+[f'{k}: {v}' for k,v in (o if o is not None else p['defaults']).items()]
        except Exception as e: lines+=['',str(e)]
        self.report.delete('1.0','end'); self.report.insert('end','\n'.join(lines))
    def launch(self,kind):
        m=self.model(); p,_,_=identify(m)
        self.child=subprocess.Popen([sys.executable,str(ROOT/'editor_bridge.py'),kind,str(m),p['profile_id'],str(self.plugin)])
        self.root.after(500,self.poll)
    def poll(self):
        if self.child.poll() is None:self.root.after(500,self.poll)
        else:self.refresh()
    def promote(self):
        m=self.model(); p,_,_=identify(m); lights=individual(m,p)
        if lights is None or not all(lights[k] is not None for k in KEYS[:5]):raise ValueError('Save a complete individual navigation configuration first')
        issues=findings(m,lights)
        if any(x.severity=='ERROR' for x in issues):raise ValueError('Navigation validation errors')
        warnings='\n'.join(x.message for x in issues if x.severity=='WARNING')
        if messagebox.askyesno('Family defaults',f"Replace {p['profile_id']} navigation defaults? Existing individual overrides remain.\n{warnings}"):
            p.update(defaults=lights,status='PROVISIONAL',reference_model=m.name); save(ROOT/'profiles'/f"{p['profile_id']}.json",p); self.refresh()
    def restore(self):
        m=self.model(); p,_,_=identify(m)
        if p['status']=='UNCONFIGURED':raise ValueError('Family navigation defaults not configured')
        if messagebox.askyesno('Restore','Archive individual navigation and illumination overrides?'):
            import time
            dest=ROOT/'retired'/str(time.time_ns()); dest.mkdir(parents=True)
            for f in [navpath(m),WORK/('vessel-'+digest(m)+'.json'),WORK/('vessel-'+digest(m)+'.png')]:
                if f.exists():shutil.move(str(f),dest/f.name)
            self.refresh()
    def export(self):
        out=prepare(self.model()); messagebox.showinfo('Lighting validation',f'Configuration validated.\nValidation report: {out / "lighting.json"}\nNo deployment or enablement changes.')
    def close(self):
        if self.child and self.child.poll() is None:messagebox.showwarning('Editor open','Close the visual editor first'); return
        self.root.destroy()
if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--catalogue',required=True,type=Path); args=parser.parse_args(); initialise(); root=tk.Tk(); Manager(root,args.catalogue); root.mainloop()
