#!/usr/bin/env python3
"""SeaTraffic H2.4 isolated illumination editor. Never writes beside input assets."""
import argparse, csv, hashlib, json, tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, colorchooser
from PIL import Image, ImageTk, ImageDraw
import numpy as np

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read_obj(p):
    xyz=[]; uv=[]; idx=[]; draws=[]; records=[]; texture=None
    for line in p.read_text(errors='replace').splitlines():
        a=line.split()
        if not a: continue
        if a[0]=='TEXTURE': texture=p.parent/line.strip().split(None,1)[1]
        if a[0] in ('VT','IDX','IDX10','TRIS'): records.append(' '.join(a))
        if a[0]=='VT':
            xyz.append(tuple(map(float,a[1:4]))); uv.append(tuple(map(float,a[7:9])))
        elif a[0].startswith('ANIM_'): raise ValueError('Animated geometry is not supported in this editor')
        elif a[0] in ('IDX','IDX10'): idx.extend(map(int,a[1:]))
        elif a[0]=='TRIS': draws.append(tuple(map(int,a[1:3])))
    if not texture or not texture.is_file(): raise ValueError('Day texture missing')
    triangles=[]; spatial=[]
    for start,count in draws:
        if start<0 or count<0 or count%3 or start+count>len(idx): raise ValueError('Invalid TRIS')
        for i in range(start,start+count,3):
            if any(j<0 or j>=len(uv) for j in idx[i:i+3]): raise ValueError('Invalid index')
            triangles.append([uv[j] for j in idx[i:i+3]]); spatial.append([xyz[j] for j in idx[i:i+3]])
    if not triangles or not np.isfinite(np.asarray(spatial)).all() or not np.isfinite(np.asarray(triangles)).all(): raise ValueError('Invalid UV geometry')
    return texture,triangles,np.asarray(spatial),len(xyz),hashlib.sha256('\n'.join(records).encode()).hexdigest()

def window_selection(day, mask, box, colour, threshold=100):
    """Select complete four-connected dark components touched by the rectangle."""
    from PIL import ImageDraw
    arr=np.asarray(day); dark=(arr[:,:,:3].max(axis=2)<=threshold)&(arr[:,:,3]>0)
    x0,y0,x1,y1=box
    seeds=np.argwhere(dark[y0:y1+1,x0:x1+1])
    # Flood fill only touched components; avoid repeatedly visiting a component.
    remaining=Image.fromarray(dark.astype('uint8')*255).copy()
    for y,x in seeds:
        pos=(int(x+x0),int(y+y0))
        if remaining.getpixel(pos)==255: ImageDraw.floodfill(remaining,pos,128)
    selected=np.asarray(remaining)==128
    result=np.asarray(mask).copy(); result[selected]=colour
    return Image.fromarray(result),int(selected.sum())

def catalogue_entries(root):
    root=Path(root).resolve(); entries=[]
    with (root/'ships.csv').open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            values=[(k,str(v or '').strip()) for k,v in row.items() if k is not None]
            paths=[v for k,v in values if v.lower().endswith('.obj')]
            if not paths: continue
            p=(root/paths[0]).resolve()
            if not p.is_relative_to(root) or not p.is_file(): continue
            names=[v for k,v in values if k.strip().lower().replace(' ','_') in ('name','vessel_name','ship_name','display_name','vessel','ship','title') and v]
            name=names[0] if names else p.stem.replace('_',' ')
            entries.append((name,p))
    return sorted(set(entries),key=lambda item:(item[0].casefold(),str(item[1])))

class Editor:
    def __init__(self,root,work,catalogue=None):
        self.catalogue=Path(catalogue or Path.home()/'X-Plane 12/Resources/plugins/SeaTraffic'); self.preview_pan=tk.BooleanVar(master=root,value=False); self.texture_pan=tk.BooleanVar(master=root,value=False); self.root=root; self.work=work.resolve(); self.work.mkdir(parents=True,exist_ok=True)
        self.spatial=None; self.vertex_count=0; self.preview_map=None; self.day=None; self.mask=None; self.model=None; self.tris=[]; self.history=[]; self.future=[]; self.points=[]; self.start=None; self.last=None; self.colour=(255,220,150); self.zoom=1.; self.texture_auto_fit=True; self.texture_fit_job=None; self.preview_zoom=1.; self.preview_offset=[0.,0.]; self.saved_mask=None; self.dirty=False
        root.title('SeaTraffic H2.4 — Vessel illumination editor (two-row workspace)')
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        width, height = int(screen_w * 0.95), int(screen_h * 0.90)
        root.geometry(f'{width}x{height}+{(screen_w-width)//2}+{(screen_h-height)//2}')
        root.minsize(min(1450, width), min(650, height))
        root.protocol('WM_DELETE_WINDOW',self.close)
        self.mode=tk.StringVar(value='Windows'); self.view=tk.StringVar(value='Day'); self.uv=tk.BooleanVar(value=False); self.strength=tk.IntVar(value=80); self.brush=tk.IntVar(value=8); self.threshold=tk.IntVar(value=100)
        self.window_status=tk.StringVar(value=''); self.guidance=tk.StringVar(); self.info=tk.StringVar(value='No vessel loaded')
        menu=tk.Menu(root)
        def add_menu(name,items):
            m=tk.Menu(menu,tearoff=False); menu.add_cascade(label=name,menu=m)
            for label,fn in items:
                if label is None: m.add_separator()
                else: m.add_command(label=label,command=fn)
        add_menu('File',[('Open vessel OBJ',self.open_obj),('Inspect texture',self.inspect), (None,None),('Load family mask',lambda:self.load(True)),('Save family mask',lambda:self.save(True)),('Load vessel mask',lambda:self.load(False)),('Save vessel mask',lambda:self.save(False)),('Generate LIT',self.export),(None,None),('Exit',self.close)])
        add_menu('Edit',[('Undo (Ctrl+Z)',self.undo),('Redo (Ctrl+Y)',self.redo),('Clear all illumination',self.clear)])
        add_menu('Vessel',[('Vessel catalogue',self.open_catalogue),('Vessel information',self.show_info)])
        add_menu('View',[('Fit both panels',self.fit_both)])
        add_menu('Tools',[(label,lambda v=value:self.select_tool(v)) for label,value in [('Windows On','Windows'),('Windows Off','Windows Erase'),('Rectangle','Rectangle'),('Polygon','Polygon'),('Brush','Brush'),('Erase Brush','Erase Brush')]])
        add_menu('Help',[('Operating instructions',self.show_help),('About',lambda:messagebox.showinfo('About','SeaTraffic H2.4 — isolated illumination editor. No deployment.'))]); root.config(menu=menu)
        for key,fn in [('<Control-z>',self.undo),('<Control-y>',self.redo),('<Control-Shift-Z>',self.redo)]: root.bind(key,lambda e,f=fn:(f(),'break')[1])
        header=ttk.Frame(root,padding=5); header.pack(fill='x'); ttk.Button(header,text='Select vessel',command=self.open_catalogue).pack(side='left'); ttk.Label(header,textvariable=self.info).pack(side='left',padx=8)
        panes=ttk.Panedwindow(root,orient='horizontal'); panes.pack(fill='both',expand=True)
        left=ttk.Frame(panes,padding=4); panes.add(left,weight=3)
        ttk.Label(left,text='VESSEL PREVIEW',font=('TkDefaultFont',11,'bold')).pack(anchor='w')
        self.angle=tk.StringVar(value='Port'); self.preview_mode=tk.StringVar(value='Day')
        controls=ttk.Frame(left); controls.pack(fill='x',pady=3)
        for var,values in [(self.angle,['Port','Starboard','Plan','Bow','Stern']),(self.preview_mode,['Day','Night preview'])]:
            c=ttk.Combobox(controls,textvariable=var,values=values,state='readonly',width=12); c.pack(side='left'); c.bind('<<ComboboxSelected>>',self.preview_changed)
        nav=controls
        for label,fn in [('Zoom +',lambda:self.preview_scale(1.25)),('Zoom −',lambda:self.preview_scale(.8)),('Fit',self.preview_fit)]: ttk.Button(nav,text=label,command=fn,width=7).pack(side='left')
        ttk.Checkbutton(nav,text='Pan',variable=self.preview_pan,command=self.pan_mode_changed).pack(side='left')
        self.align_spacer=ttk.Frame(left,height=1); self.align_spacer.pack(fill='x'); self.preview=tk.Canvas(left,bg='#202733',height=420,width=300); self.preview.pack(fill='both',expand=True);  self.preview.bind('<Configure>',self.preview_changed); self.preview.bind('<Button-1>',self.preview_left_down); self.preview.bind('<B1-Motion>',self.preview_left_drag); self.preview.bind('<ButtonRelease-1>',self.preview_left_up)
        
        right=ttk.Frame(panes,padding=4); panes.add(right,weight=2)
        ttk.Label(right,text='TEXTURE EDITOR',font=('TkDefaultFont',11,'bold')).pack(anchor='w')
        tools=ttk.Frame(right); tools.pack(fill='x',pady=3)
        for label,value in [('Windows On','Windows'),('Windows Off','Windows Erase')]: ttk.Radiobutton(tools,text=label,variable=self.mode,value=value,command=self.tool_changed).pack(side='left')
        ttk.Button(tools,text='Undo',command=self.undo,width=5).pack(side='left'); ttk.Button(tools,text='Redo',command=self.redo,width=5).pack(side='left')
        advanced=ttk.Frame(right); advanced.pack(fill='x',pady=3); ttk.Label(advanced,text='Tool').pack(side='left'); c=ttk.Combobox(advanced,textvariable=self.mode,values=['Windows','Windows Erase','Rectangle','Polygon','Brush','Erase Brush'],state='readonly',width=12); c.pack(side='left',padx=2); c.bind('<<ComboboxSelected>>',lambda e:self.tool_changed()); ttk.Button(advanced,text='Finish polygon',command=self.finish,width=11).pack(side='left')
        settings=tools; ttk.Button(settings,text='Colour',command=self.choose).pack(side='left'); ttk.Label(settings,text='Intensity %').pack(side='left'); ttk.Spinbox(settings,from_=0,to=100,textvariable=self.strength,width=4).pack(side='left'); ttk.Label(settings,text='Brush px').pack(side='left'); ttk.Spinbox(settings,from_=1,to=200,textvariable=self.brush,width=4).pack(side='left')
        settings2=settings; ttk.Label(settings2,text='Threshold').pack(side='left'); ttk.Spinbox(settings2,from_=0,to=255,textvariable=self.threshold,width=4).pack(side='left')
        display=advanced; ttk.Label(display,text='View').pack(side='left'); c=ttk.Combobox(display,textvariable=self.view,values=['Day','Night preview','Emission','Mask'],state='readonly',width=12); c.pack(side='left'); c.bind('<<ComboboxSelected>>',lambda e:self.refresh()); ttk.Checkbutton(display,text='UV overlay',variable=self.uv,command=self.refresh).pack(side='left')
        nav=display
        for label,fn in [('Zoom +',lambda:self.scale(1.25)),('Zoom −',lambda:self.scale(.8)),('Fit',self.fit)]: ttk.Button(nav,text=label,command=fn,width=7).pack(side='left')
        ttk.Checkbutton(nav,text='Pan',variable=self.texture_pan,command=self.pan_mode_changed).pack(side='left')
        
        frame=ttk.Frame(right); frame.pack(fill='both',expand=True); self.canvas=tk.Canvas(frame,bg='#252a30',width=300); sx=ttk.Scrollbar(frame,orient='horizontal',command=self.canvas.xview); sy=ttk.Scrollbar(frame,orient='vertical',command=self.canvas.yview); self.canvas.configure(xscrollcommand=sx.set,yscrollcommand=sy.set); sx.pack(side='bottom',fill='x'); sy.pack(side='right',fill='y'); self.canvas.pack(fill='both',expand=True); self.canvas.bind('<Configure>',self.texture_resized)
        footer=ttk.Frame(root); footer.pack(fill='x',side='bottom',before=panes); ttk.Label(footer,textvariable=self.guidance).pack(anchor='w'); ttk.Label(footer,textvariable=self.window_status).pack(anchor='w'); self.status=tk.StringVar(value='Open a vessel OBJ or inspect a native texture.'); ttk.Label(footer,textvariable=self.status).pack(fill='x'); self.canvas.bind('<Button-1>',self.down); self.canvas.bind('<B1-Motion>',self.drag); self.canvas.bind('<ButtonRelease-1>',self.up); self.canvas.bind('<ButtonPress-3>',self.texture_pan_start); self.canvas.bind('<B3-Motion>',lambda e:self.canvas.scan_dragto(e.x,e.y,gain=1)); self.canvas.bind('<Escape>',lambda e:self.cancel()); root.bind('<Escape>',lambda e:self.cancel())
        for widget,fn in [(self.canvas,self.texture_wheel),(self.preview,self.preview_wheel)]:
            for event in ('<MouseWheel>','<Button-4>','<Button-5>'): widget.bind(event,fn)
        self.preview.bind('<ButtonPress-3>',self.preview_pan_start); self.preview.bind('<B3-Motion>',self.preview_pan_move); self.preview.bind('<ButtonRelease-3>',self.preview_pan_end)
        def align_panels(event=None):
            delta=frame.winfo_rooty()-self.preview.winfo_rooty()
            height=max(0,self.align_spacer.winfo_height()+delta)
            if abs(delta)>1: self.align_spacer.configure(height=height)
        def initial_split():
            root.update_idletasks()
            # Prefer 60:40, but reserve enough room for the complete texture toolbar.
            total = panes.winfo_width()
            right_needed = max(tools.winfo_reqwidth(), advanced.winfo_reqwidth()) + 16
            left_needed = controls.winfo_reqwidth() + 8
            split = max(left_needed, min(int(total * 0.60), total - right_needed))
            panes.sashpos(0, split)
            align_panels()
        root.after(100, initial_split)
        frame.bind('<Configure>',align_panels,add='+')
        self.tool_changed()
    def select_tool(self,value):
        self.mode.set(value); self.tool_changed()
    def tool_changed(self):
        self.texture_pan.set(False); self.pan_mode_changed(); self.window_status.set(''); self.guidance.set({'Windows':'Windows On: click or drag over dark windows to illuminate complete windows.','Windows Erase':'Windows Off: click or drag over windows to remove their illumination.','Rectangle':'Drag to illuminate a rectangular area.','Polygon':'Click corners, then Finish polygon.','Brush':'Drag to paint illumination.','Erase Brush':'Drag to erase pixels manually.'}[self.mode.get()]); self.refresh()
    def fit_both(self):
        self.fit(); self.preview_fit()
    def show_info(self):
        messagebox.showinfo('Vessel information',self.info.get()+('\nFamily fingerprint: '+self.family if self.model else ''))
    def show_help(self):
        messagebox.showinfo('Operating instructions','Select a vessel from the Vessel menu.\nLeft: preview and locate texture.\nRight: Windows On/Off selects whole dark connected areas.\nWheel zooms; right drag or Pan moves each panel.\nFile saves masks and generates LIT. Edit provides Undo, Redo and Clear.\nCtrl+Z / Ctrl+Y: Undo / Redo.')
    def pan_mode_changed(self):
        self.start=None; self.points=[]
        self.canvas.configure(cursor='fleur' if self.texture_pan.get() else '')
        self.preview.configure(cursor='fleur' if self.preview_pan.get() else '')
        if self.texture_pan.get(): self.guidance.set('Pan: drag the texture to move it; untick Pan to edit.')
        elif hasattr(self,'guidance') and self.guidance.get().startswith('Pan:'): self.guidance.set('Select an editing tool to illuminate or erase windows.')
    def preview_left_down(self,e):
        if self.preview_pan.get(): self.preview_pan_start(e)
        else: self.locate_uv(e)
    def preview_left_drag(self,e):
        if self.preview_pan.get(): self.preview_pan_move(e)
    def preview_left_up(self,e):
        if self.preview_pan.get(): self.preview_pan_end(e)
    def open_catalogue(self):
        try: entries=catalogue_entries(self.catalogue)
        except Exception as e: messagebox.showerror('Catalogue',str(e)); return
        if not entries: messagebox.showwarning('Catalogue','No available OBJ paths found. Use Open vessel OBJ.'); return
        win=tk.Toplevel(self.root); win.title('Select vessel'); win.geometry('600x420')
        box=tk.Listbox(win); box.pack(fill='both',expand=True)
        for name,p in entries: box.insert('end',name+' — '+p.name)
        def select(event=None):
            if not box.curselection(): return
            if not self.guard(): return
            p=entries[box.curselection()[0]][1]; win.destroy(); self.open_path(p)
        ttk.Button(win,text='Open selected vessel',command=select).pack(); box.bind('<Double-1>',select)
    def guard(self): return not self.dirty or messagebox.askyesno('Unsaved mask','Discard unsaved mask changes?')
    def close(self):
        if self.guard(): self.root.destroy()
    def open_obj(self):
        if not self.guard(): return
        name=filedialog.askopenfilename(filetypes=[('OBJ8','*.obj')]);
        if not name:return
        self.open_path(name)
    def open_path(self,name):
        try:
            p=Path(name).resolve(); texture,tris,spatial,n,family=read_obj(p); self.load_image(texture); self.model=p; self.tris=tris; self.spatial=spatial; self.vertex_count=n; self.preview_map=None; self.preview_zoom=1.; self.preview_offset=[0.,0.]; self.info.set(f"{p.name} | {n} vertices | {len(tris)} triangles"); self.family=family; self.original={str(p):digest(p),str(texture):digest(texture)}; self.fit()
        except Exception as e: messagebox.showerror('Open failed',str(e))
    def inspect(self):
        name=filedialog.askopenfilename(filetypes=[('Textures','*.png *.dds'),('All files','*')])
        if not name:return
        try:
            with Image.open(name) as im: image=im.convert('RGBA')
            win=tk.Toplevel(self.root); win.title('Read-only inspection — '+Path(name).name)
            image.thumbnail((1000,750)); photo=ImageTk.PhotoImage(image); label=ttk.Label(win,image=photo); label.image=photo; label.pack()
        except Exception as e:messagebox.showerror('Open failed',str(e))
    def load_image(self,p):
        with Image.open(p) as im: day=im.convert('RGBA')
        self.day=day; self.texture=p; self.mask=Image.new('RGB',day.size); self.history=[]; self.future=[]; self.points=[]; self.saved_mask=self.mask.tobytes(); self.dirty=False
    def choose(self):
        c,_=colorchooser.askcolor(self.colour)
        if c:self.colour=tuple(map(int,c))
    def texture_pan_start(self,e):
        self.texture_auto_fit=False
        self.canvas.scan_mark(e.x,e.y)
    def texture_resized(self,event=None):
        if not self.texture_auto_fit or self.day is None:return
        if self.texture_fit_job is not None:self.root.after_cancel(self.texture_fit_job)
        self.texture_fit_job=self.root.after(100,self.apply_texture_fit)
    def fit(self):
        self.texture_auto_fit=True
        self.texture_resized()
    def apply_texture_fit(self):
        self.texture_fit_job=None
        if not self.texture_auto_fit or self.day is None:return
        if self.start is not None:
            self.texture_resized(); return
        w=self.canvas.winfo_width()-4; h=self.canvas.winfo_height()-4
        if w<=1 or h<=1:return
        self.zoom=min(w/self.day.width,h/self.day.height)
        self.refresh()
        self.canvas.xview_moveto(0); self.canvas.yview_moveto(0)
    def scale(self,f,x=None,y=None):
        if self.day is None:return
        self.texture_auto_fit=False
        x=self.canvas.winfo_width()/2 if x is None else x; y=self.canvas.winfo_height()/2 if y is None else y
        u=self.canvas.canvasx(x)/self.zoom; v=self.canvas.canvasy(y)/self.zoom
        self.zoom=max(.1,min(8,self.zoom*f)); self.refresh()
        self.canvas.xview_moveto((u*self.zoom-x)/(self.day.width*self.zoom)); self.canvas.yview_moveto((v*self.zoom-y)/(self.day.height*self.zoom))
    def wheel_factor(self,e):return 1.25 if getattr(e,'num',None)==4 or getattr(e,'delta',0)>0 else .8
    def texture_wheel(self,e):self.scale(self.wheel_factor(e),e.x,e.y); return 'break'
    def preview_wheel(self,e):self.preview_scale(self.wheel_factor(e),e.x,e.y); return 'break'
    def preview_scale(self,f,x=None,y=None):
        if self.spatial is None:return
        cx=self.preview.winfo_width()/2; cy=self.preview.winfo_height()/2
        x=cx if x is None else x; y=cy if y is None else y
        new=max(.25,min(12,self.preview_zoom*f)); ratio=new/self.preview_zoom
        self.preview_offset=[x-cx-(x-cx-self.preview_offset[0])*ratio,y-cy-(y-cy-self.preview_offset[1])*ratio]
        self.preview_zoom=new; self.preview_changed()
    def preview_fit(self):self.preview_zoom=1.; self.preview_offset=[0.,0.]; self.preview_changed()
    def preview_pan_start(self,e):self.pan_last=(e.x,e.y)
    def preview_pan_move(self,e):
        if not hasattr(self,'pan_last'):return
        dx=e.x-self.pan_last[0]; dy=e.y-self.pan_last[1]; self.pan_last=(e.x,e.y)
        self.preview_offset[0]+=dx; self.preview_offset[1]+=dy; self.preview.move('all',dx,dy)
    def preview_pan_end(self,e):self.preview_changed()

    def refresh(self):
        if self.day is None:return
        self.dirty=self.mask.tobytes()!=self.saved_mask
        mode=self.view.get(); arr=np.asarray(self.day); emission=np.asarray(self.mask); alpha=arr[:,:,3:4].astype(np.float32)/255
        if mode=='Day':
            im=self.day.copy()
            active=np.any(emission>0,axis=2); display=arr.copy(); display[active,:3]=(.45*arr[active,:3]+.55*np.array([255,170,30])).astype('uint8'); im=Image.fromarray(display)
        elif mode=='Mask':im=self.mask.copy()
        elif mode=='Emission':im=Image.fromarray((emission*alpha).astype('uint8'))
        else:im=Image.fromarray(np.clip(arr[:,:,:3]*.12+emission*alpha,0,255).astype('uint8'))
        w,h=self.day.size; size=(max(1,round(w*self.zoom)),max(1,round(h*self.zoom))); im=im.resize(size,Image.Resampling.NEAREST)
        if self.uv.get():
            d=ImageDraw.Draw(im)
            for tri in self.tris:
                pts=[(u*(size[0]-1),(1-v)*(size[1]-1)) for u,v in tri]; d.line(pts+[pts[0]],fill='#ff00a8',width=2)
        self.photo=ImageTk.PhotoImage(im); self.canvas.delete('all'); self.canvas.create_image(0,0,anchor='nw',image=self.photo); self.canvas.configure(scrollregion=(0,0,*size)); self.status.set(f'{self.texture.name} | {w} × {h} | {self.zoom:.0%} | {"Unsaved" if self.dirty else "Saved/unchanged"} | '+(f'Vessel editing | {len(self.tris)} UV triangles' if self.model else 'No vessel loaded'))
        self.render_preview()
        if self.points:self.canvas.create_line(*[v*self.zoom for p in self.points+[self.points[-1]] for v in p],fill='orange',width=2)
    def preview_changed(self,event=None):
        self.preview_map=None; self.render_preview()
    def render_preview(self):
        if self.spatial is None or self.day is None:return
        w=max(2,self.preview.winfo_width()); h=max(2,self.preview.winfo_height())
        if w<30 or h<30:return
        if self.preview_map is None:
            axes={'Port':(2,1,0,1,-1),'Starboard':(2,1,0,-1,1),'Plan':(2,0,1,1,1),'Bow':(0,1,2,1,-1),'Stern':(0,1,2,-1,1)}
            a,b,c,sign,depthsign=axes[self.angle.get()]; geo=self.spatial
            x=geo[:,:,a]*sign; y=-geo[:,:,b]; z=geo[:,:,c]*depthsign
            scale=self.preview_zoom*min((w-24)/max(1e-9,np.ptp(x)),(h-24)/max(1e-9,np.ptp(y)))
            x=(x-(x.min()+x.max())/2)*scale+w/2+self.preview_offset[0]; y=(y-(y.min()+y.max())/2)*scale+h/2+self.preview_offset[1]
            depth=np.full((h,w),-np.inf); um=np.zeros((h,w)); vm=np.zeros((h,w))
            for xx,yy,zz,uv in zip(x,y,z,self.tris):
                l=max(0,int(np.floor(xx.min()))); r=min(w-1,int(np.ceil(xx.max()))); t=max(0,int(np.floor(yy.min()))); bot=min(h-1,int(np.ceil(yy.max())))
                if r<l or bot<t:continue
                den=(yy[1]-yy[2])*(xx[0]-xx[2])+(xx[2]-xx[1])*(yy[0]-yy[2])
                if abs(den)<1e-10:continue
                Y,X=np.mgrid[t:bot+1,l:r+1]; A=((yy[1]-yy[2])*(X-xx[2])+(xx[2]-xx[1])*(Y-yy[2]))/den; B=((yy[2]-yy[0])*(X-xx[2])+(xx[0]-xx[2])*(Y-yy[2]))/den; C=1-A-B
                D=A*zz[0]+B*zz[1]+C*zz[2]; region=depth[t:bot+1,l:r+1]; valid=(A>=-1e-7)&(B>=-1e-7)&(C>=-1e-7)&(D>region); region[valid]=D[valid]
                for target,k in [(um,0),(vm,1)]:target[t:bot+1,l:r+1][valid]=(A*uv[0][k]+B*uv[1][k]+C*uv[2][k])[valid]
            self.preview_map=(np.isfinite(depth),np.clip(np.rint(um*(self.day.width-1)),0,self.day.width-1).astype(int),np.clip(np.rint((1-vm)*(self.day.height-1)),0,self.day.height-1).astype(int))
        valid,u,v=self.preview_map; arr=np.asarray(self.day); rgb=arr[:,:,:3]; mask=np.asarray(self.mask)
        if self.preview_mode.get()!='Day':rgb=np.clip(rgb*.12+mask*(arr[:,:,3:4]/255),0,255).astype('uint8')
        out=np.full((*valid.shape,3),[32,39,51],dtype='uint8'); out[valid]=rgb[v[valid],u[valid]]
        self.preview_photo=ImageTk.PhotoImage(Image.fromarray(out)); self.preview.delete('all'); self.preview.create_image(0,0,anchor='nw',image=self.preview_photo)
    def locate_uv(self,e):
        if self.preview_map is None:return
        valid,u,v=self.preview_map
        if not (0<=e.y<valid.shape[0] and 0<=e.x<valid.shape[1] and valid[e.y,e.x]):return
        x=u[e.y,e.x]*self.zoom; y=v[e.y,e.x]*self.zoom
        self.canvas.xview_moveto(max(0,(x-self.canvas.winfo_width()/2)/(self.day.width*self.zoom))); self.canvas.yview_moveto(max(0,(y-self.canvas.winfo_height()/2)/(self.day.height*self.zoom)))
        self.canvas.delete('locator'); self.canvas.create_oval(x-8,y-8,x+8,y+8,outline='orange',width=3,tags='locator')
    def xy(self,e):return (max(0,min(self.day.width-1,int(self.canvas.canvasx(e.x)/self.zoom))),max(0,min(self.day.height-1,int(self.canvas.canvasy(e.y)/self.zoom))))
    def snapshot(self):self.history=(self.history+[self.mask.copy()])[-30:]; self.future=[]; self.dirty=True
    def ink(self):return tuple(round(c*max(0,min(100,self.strength.get()))/100) for c in self.colour)
    def down(self,e):
        if self.texture_pan.get(): self.texture_pan_start(e); return
        if not self.model:return
        p=self.xy(e); mode=self.mode.get()
        if mode=='Polygon':self.points.append(p); self.refresh(); return
        self.start=self.last=p
        if mode in ('Brush','Erase Brush'):self.snapshot(); self.paint(p,p); self.refresh()
    def paint(self,a,b):
        width=max(1,min(200,self.brush.get())); c=(0,0,0) if self.mode.get()=='Erase Brush' else self.ink(); d=ImageDraw.Draw(self.mask); d.line([a,b],fill=c,width=width); r=width//2; d.ellipse((b[0]-r,b[1]-r,b[0]+r,b[1]+r),fill=c)
    def drag(self,e):
        if self.texture_pan.get(): self.canvas.scan_dragto(e.x,e.y,gain=1); return
        if self.start is None:return
        p=self.xy(e)
        if self.mode.get() in ('Brush','Erase Brush'):self.paint(self.last,p); self.last=p; self.refresh()
        elif self.mode.get() in ('Rectangle','Windows','Windows Erase'):self.canvas.delete('selection'); self.canvas.create_rectangle(*(v*self.zoom for v in (*self.start,*p)),outline='orange',tags='selection')
    def up(self,e):
        if self.texture_pan.get(): return
        if self.start is None:return
        if self.mode.get() in ('Rectangle','Windows','Windows Erase'):
            x,y=self.start; a,b=self.xy(e); box=(min(x,a),min(y,b),max(x,a),max(y,b))
            if self.mode.get() in ('Windows','Windows Erase'):
                try:
                    threshold=max(0,min(255,self.threshold.get()))
                    result,count=window_selection(self.day,self.mask,box,(0,0,0) if self.mode.get()=='Windows Erase' else self.ink(),threshold)
                    if count and result.tobytes()!=self.mask.tobytes():
                        self.snapshot(); self.mask=result
                    self.window_status.set(f'Windows: {count:,} dark pixels selected (threshold {threshold}).' if count else 'No dark pixels selected. Adjust threshold or selection.')
                except (ValueError,tk.TclError) as exc: messagebox.showerror('Window selection',str(exc))
            else:
                self.snapshot(); ImageDraw.Draw(self.mask).rectangle(box,fill=self.ink())
        self.start=None; self.refresh()
    def finish(self):
        if self.model and len(self.points)>=3:self.snapshot(); ImageDraw.Draw(self.mask).polygon(self.points,fill=self.ink()); self.points=[]; self.refresh()
    def cancel(self):self.points=[]; self.start=None; self.refresh()
    def undo(self):
        if self.history:
            self.future.append(self.mask.copy()); self.mask=self.history.pop(); self.points=[]; self.start=None; self.refresh()
    def redo(self):
        if self.future:
            self.history=(self.history+[self.mask.copy()])[-30:]; self.mask=self.future.pop(); self.points=[]; self.start=None; self.refresh()
    def clear(self):
        if self.model and messagebox.askyesno('Clear','Clear all illumination?'):self.snapshot(); self.mask=Image.new('RGB',self.day.size); self.refresh()
    def paths(self,family):
        key=('family-'+self.family if family else 'vessel-'+digest(self.model)); return self.work/(key+'.json'),self.work/(key+'.png')
    def save(self,family):
        if not self.model:return
        try:
            j,p=self.paths(family); self.mask.save(p); j.write_text(json.dumps({'schema':1,'family':self.family,'size':self.day.size,'mask_sha256':digest(p),'reference':self.model.name},indent=2)); self.saved_mask=self.mask.tobytes(); self.dirty=False; self.refresh(); messagebox.showinfo('Saved',str(j))
        except Exception as e:messagebox.showerror('Save failed',str(e))
    def load(self,family):
        if not self.model or not self.guard():return
        try:
            j,p=self.paths(family); meta=json.loads(j.read_text());
            if meta['family']!=self.family or meta['size']!=list(self.day.size) or meta['mask_sha256']!=digest(p):raise ValueError('Mask compatibility/checksum failed')
            with Image.open(p) as im: mask=im.convert('RGB')
            if mask.size!=self.day.size:raise ValueError('Mask dimensions mismatch')
            self.snapshot(); self.mask=mask; self.saved_mask=mask.tobytes(); self.dirty=False; self.refresh()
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
    parser=argparse.ArgumentParser(); parser.add_argument('--work',required=True,type=Path); parser.add_argument('--catalogue',type=Path); args=parser.parse_args(); root=tk.Tk(); Editor(root,args.work,args.catalogue); root.mainloop()
