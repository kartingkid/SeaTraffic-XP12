#!/usr/bin/env python3
"""SeaTraffic H2.4 isolated illumination editor. Never writes beside input assets."""
import argparse, hashlib, json, tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, colorchooser
from PIL import Image, ImageTk, ImageDraw
import numpy as np

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read_obj(p):
    uv=[]; idx=[]; draws=[]; records=[]; texture=None
    for line in p.read_text(errors='replace').splitlines():
        a=line.split()
        if not a: continue
        if a[0]=='TEXTURE': texture=p.parent/line.strip().split(None,1)[1]
        if a[0] in ('VT','IDX','IDX10','TRIS'): records.append(' '.join(a))
        if a[0]=='VT': uv.append(tuple(map(float,a[7:9])))
        elif a[0] in ('IDX','IDX10'): idx.extend(map(int,a[1:]))
        elif a[0]=='TRIS': draws.append(tuple(map(int,a[1:3])))
    if not texture or not texture.is_file(): raise ValueError('Day texture missing')
    triangles=[]
    for start,count in draws:
        if start<0 or count%3 or start+count>len(idx): raise ValueError('Invalid TRIS')
        for i in range(start,start+count,3):
            if any(j<0 or j>=len(uv) for j in idx[i:i+3]): raise ValueError('Invalid index')
            triangles.append([uv[j] for j in idx[i:i+3]])
    if not triangles or not np.isfinite(np.asarray(triangles)).all(): raise ValueError('Invalid UV geometry')
    return texture,triangles,hashlib.sha256('\n'.join(records).encode()).hexdigest()

class Editor:
    def __init__(self,root,work):
        self.root=root; self.work=work.resolve(); self.work.mkdir(parents=True,exist_ok=True)
        self.day=None; self.mask=None; self.model=None; self.tris=[]; self.history=[]; self.points=[]; self.start=None; self.last=None; self.colour=(255,220,150); self.zoom=1.; self.dirty=False
        root.title('SeaTraffic H2.4 — Vessel illumination editor'); root.geometry('1250x850'); root.protocol('WM_DELETE_WINDOW',self.close)
        bar=ttk.Frame(root); bar.pack(fill='x')
        for label,fn in [('Open vessel OBJ',self.open_obj),('Inspect texture',self.inspect),('Load family mask',lambda:self.load(True)),('Save family mask',lambda:self.save(True)),('Load vessel mask',lambda:self.load(False)),('Save vessel mask',lambda:self.save(False)),('Generate LIT',self.export)]: ttk.Button(bar,text=label,command=fn).pack(side='left',padx=2,pady=4)
        tools=ttk.Frame(root); tools.pack(fill='x'); self.mode=tk.StringVar(value='Rectangle'); self.view=tk.StringVar(value='Day'); self.uv=tk.BooleanVar(value=False); self.strength=tk.IntVar(value=80); self.brush=tk.IntVar(value=8)
        for label,var,values in [('Tool',self.mode,['Rectangle','Polygon','Brush','Erase']),('View',self.view,['Day','Night preview','Emission','Mask'])]:
            ttk.Label(tools,text=label).pack(side='left'); c=ttk.Combobox(tools,textvariable=var,values=values,state='readonly',width=14); c.pack(side='left'); c.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        ttk.Checkbutton(tools,text='UV overlay',variable=self.uv,command=self.refresh).pack(side='left'); ttk.Button(tools,text='Colour',command=self.choose).pack(side='left'); ttk.Label(tools,text='Intensity %').pack(side='left'); ttk.Spinbox(tools,from_=0,to=100,textvariable=self.strength,width=5).pack(side='left'); ttk.Label(tools,text='Brush px').pack(side='left'); ttk.Spinbox(tools,from_=1,to=200,textvariable=self.brush,width=5).pack(side='left')
        for label,fn in [('Finish polygon',self.finish),('Undo',self.undo),('Clear',self.clear),('Zoom +',lambda:self.scale(1.25)),('Zoom −',lambda:self.scale(.8)),('Fit',self.fit)]: ttk.Button(tools,text=label,command=fn).pack(side='left')
        frame=ttk.Frame(root); frame.pack(fill='both',expand=True); self.canvas=tk.Canvas(frame,bg='#252a30'); sx=ttk.Scrollbar(frame,orient='horizontal',command=self.canvas.xview); sy=ttk.Scrollbar(frame,orient='vertical',command=self.canvas.yview); self.canvas.configure(xscrollcommand=sx.set,yscrollcommand=sy.set); sx.pack(side='bottom',fill='x'); sy.pack(side='right',fill='y'); self.canvas.pack(fill='both',expand=True)
        self.status=tk.StringVar(value='Open a vessel OBJ or inspect a native texture.'); ttk.Label(root,textvariable=self.status).pack(fill='x'); self.canvas.bind('<Button-1>',self.down); self.canvas.bind('<B1-Motion>',self.drag); self.canvas.bind('<ButtonRelease-1>',self.up); self.canvas.bind('<ButtonPress-3>',lambda e:self.canvas.scan_mark(e.x,e.y)); self.canvas.bind('<B3-Motion>',lambda e:self.canvas.scan_dragto(e.x,e.y,gain=1)); self.canvas.bind('<Escape>',lambda e:self.cancel()); root.bind('<Escape>',lambda e:self.cancel())
    def guard(self): return not self.dirty or messagebox.askyesno('Unsaved mask','Discard unsaved mask changes?')
    def close(self):
        if self.guard(): self.root.destroy()
    def open_obj(self):
        if not self.guard(): return
        name=filedialog.askopenfilename(filetypes=[('OBJ8','*.obj')]);
        if not name:return
        try:
            p=Path(name).resolve(); texture,tris,family=read_obj(p); self.load_image(texture); self.model=p; self.tris=tris; self.family=family; self.original={str(p):digest(p),str(texture):digest(texture)}; self.fit()
        except Exception as e: messagebox.showerror('Open failed',str(e))
    def inspect(self):
        if not self.guard():return
        name=filedialog.askopenfilename(filetypes=[('Textures','*.png *.dds'),('All files','*')]);
        if not name:return
        try:self.load_image(Path(name)); self.model=None; self.tris=[]; self.fit()
        except Exception as e:messagebox.showerror('Open failed',str(e))
    def load_image(self,p):
        with Image.open(p) as im: day=im.convert('RGBA')
        self.day=day; self.texture=p; self.mask=Image.new('RGB',day.size); self.history=[]; self.points=[]; self.dirty=False
    def choose(self):
        c,_=colorchooser.askcolor(self.colour)
        if c:self.colour=tuple(map(int,c))
    def fit(self):
        if self.day:self.zoom=min(1,self.canvas.winfo_width()/self.day.width,self.canvas.winfo_height()/self.day.height); self.zoom=max(.1,self.zoom); self.refresh()
    def scale(self,f):self.zoom=max(.1,min(8,self.zoom*f)); self.refresh()
    def refresh(self):
        if self.day is None:return
        mode=self.view.get(); arr=np.asarray(self.day); emission=np.asarray(self.mask); alpha=arr[:,:,3:4].astype(np.float32)/255
        if mode=='Day': im=self.day.copy()
        elif mode=='Mask':im=self.mask.copy()
        elif mode=='Emission':im=Image.fromarray((emission*alpha).astype('uint8'))
        else:im=Image.fromarray(np.clip(arr[:,:,:3]*.12+emission*alpha,0,255).astype('uint8'))
        w,h=self.day.size; size=(max(1,round(w*self.zoom)),max(1,round(h*self.zoom))); im=im.resize(size,Image.Resampling.NEAREST)
        if self.uv.get():
            d=ImageDraw.Draw(im)
            for tri in self.tris:
                pts=[(u*(size[0]-1),(1-v)*(size[1]-1)) for u,v in tri]; d.line(pts+[pts[0]],fill='#40c8ff',width=1)
        self.photo=ImageTk.PhotoImage(im); self.canvas.delete('all'); self.canvas.create_image(0,0,anchor='nw',image=self.photo); self.canvas.configure(scrollregion=(0,0,*size)); self.status.set(f'{self.texture.name} | {w} × {h} | {self.zoom:.0%} | {"Unsaved" if self.dirty else "Saved/unchanged"} | '+('Vessel editing' if self.model else 'Read-only texture inspection'))
        if self.points:self.canvas.create_line(*[v*self.zoom for p in self.points+[self.points[-1]] for v in p],fill='orange',width=2)
    def xy(self,e):return (max(0,min(self.day.width-1,int(self.canvas.canvasx(e.x)/self.zoom))),max(0,min(self.day.height-1,int(self.canvas.canvasy(e.y)/self.zoom))))
    def snapshot(self):self.history=(self.history+[self.mask.copy()])[-20:]; self.dirty=True
    def ink(self):return tuple(round(c*max(0,min(100,self.strength.get()))/100) for c in self.colour)
    def down(self,e):
        if not self.model:return
        p=self.xy(e); mode=self.mode.get()
        if mode=='Polygon':self.points.append(p); self.refresh(); return
        self.start=self.last=p
        if mode in ('Brush','Erase'):self.snapshot(); self.paint(p,p); self.refresh()
    def paint(self,a,b):
        width=max(1,min(200,self.brush.get())); c=(0,0,0) if self.mode.get()=='Erase' else self.ink(); d=ImageDraw.Draw(self.mask); d.line([a,b],fill=c,width=width); r=width//2; d.ellipse((b[0]-r,b[1]-r,b[0]+r,b[1]+r),fill=c)
    def drag(self,e):
        if self.start is None:return
        p=self.xy(e)
        if self.mode.get() in ('Brush','Erase'):self.paint(self.last,p); self.last=p; self.refresh()
        elif self.mode.get()=='Rectangle':self.canvas.delete('selection'); self.canvas.create_rectangle(*(v*self.zoom for v in (*self.start,*p)),outline='orange',tags='selection')
    def up(self,e):
        if self.start is None:return
        if self.mode.get()=='Rectangle':
            x,y=self.start; a,b=self.xy(e); self.snapshot(); ImageDraw.Draw(self.mask).rectangle((min(x,a),min(y,b),max(x,a),max(y,b)),fill=self.ink())
        self.start=None; self.refresh()
    def finish(self):
        if self.model and len(self.points)>=3:self.snapshot(); ImageDraw.Draw(self.mask).polygon(self.points,fill=self.ink()); self.points=[]; self.refresh()
    def cancel(self):self.points=[]; self.start=None; self.refresh()
    def undo(self):
        if self.history:self.mask=self.history.pop(); self.dirty=True; self.refresh()
    def clear(self):
        if self.model and messagebox.askyesno('Clear','Clear all illumination?'):self.snapshot(); self.mask=Image.new('RGB',self.day.size); self.refresh()
    def paths(self,family):
        key=('family-'+self.family if family else 'vessel-'+digest(self.model)); return self.work/(key+'.json'),self.work/(key+'.png')
    def save(self,family):
        if not self.model:return
        try:
            j,p=self.paths(family); self.mask.save(p); j.write_text(json.dumps({'schema':1,'family':self.family,'size':self.day.size,'mask_sha256':digest(p),'reference':self.model.name},indent=2)); self.dirty=False; self.refresh(); messagebox.showinfo('Saved',str(j))
        except Exception as e:messagebox.showerror('Save failed',str(e))
    def load(self,family):
        if not self.model or not self.guard():return
        try:
            j,p=self.paths(family); meta=json.loads(j.read_text());
            if meta['family']!=self.family or meta['size']!=list(self.day.size) or meta['mask_sha256']!=digest(p):raise ValueError('Mask compatibility/checksum failed')
            with Image.open(p) as im: mask=im.convert('RGB')
            if mask.size!=self.day.size:raise ValueError('Mask dimensions mismatch')
            self.snapshot(); self.mask=mask; self.dirty=False; self.refresh()
        except Exception as e:messagebox.showerror('Load failed',str(e))
    def export(self):
        if not self.model:return
        try:
            if any(digest(Path(p))!=h for p,h in self.original.items()):raise ValueError('Original asset changed')
            a=np.asarray(self.day)[:,:,3]; rgb=np.asarray(self.mask).copy(); rgb[a==0]=0
            if not rgb.any():raise ValueError('No illuminated pixels')
            p=self.work/(self.model.stem+'_LIT.png');
            if p.resolve() in [Path(k) for k in self.original]:raise ValueError('Output overlaps original')
            if p.exists() and not messagebox.askyesno('Replace generated texture',str(p)):return
            Image.fromarray(rgb).save(p)
            with Image.open(p) as im: im.load(); assert im.size==self.day.size and im.mode=='RGB'
            messagebox.showinfo('Generated',f'{p}\nSHA256: {digest(p)}\nOriginal assets unchanged. No deployment performed.')
        except Exception as e:messagebox.showerror('Export failed',str(e))

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--work',required=True,type=Path); args=parser.parse_args(); root=tk.Tk(); Editor(root,args.work); root.mainloop()
