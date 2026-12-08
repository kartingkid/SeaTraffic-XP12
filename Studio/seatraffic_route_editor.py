"""F4.1 local route geometry editor. Waypoint identities survive renumbering."""
import copy, math, shutil, tempfile, os
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
import seatraffic_core as core
import seatraffic_workspace as ws

class Geometry:
    def __init__(self, points, terminals):
        self.original = list(map(tuple, points))
        self.nodes = list(enumerate(self.original))
        self.closed = self.original[0] == self.original[-1]
        self.terminals = [(int(r['waypoint_index'])-1, dict(r)) for r in terminals]
        self.fixed = {0, len(points)-1} | {i for i,r in self.terminals}
        self.next_id = len(points)
        self.undo, self.redo = [], []
    def checkpoint(self):
        self.undo.append(self.nodes[:]); self.redo.clear()
    def history(self, redo=False):
        a,b = (self.redo,self.undo) if redo else (self.undo,self.redo)
        if a: b.append(self.nodes[:]); self.nodes = a.pop()
    def insert(self, i, p):
        self.nodes.insert(i+1,(self.next_id,p)); self.next_id+=1
        return i+1
    def move(self,i,p,unlock=False):
        ident=self.nodes[i][0]
        if ident in self.fixed and not unlock: return
        self.nodes[i]=(ident,p)
        if self.closed and i in (0,len(self.nodes)-1):
            j=len(self.nodes)-1 if i==0 else 0
            self.nodes[j]=(self.nodes[j][0],p)
    def delete(self,i):
        if self.nodes[i][0] in self.fixed or len(self.nodes)<=2: return False
        self.checkpoint(); self.nodes.pop(i); return True
    @property
    def points(self): return [p for _,p in self.nodes]
    def remap(self):
        indices={ident:i+1 for i,(ident,p) in enumerate(self.nodes)}
        return [dict(r,waypoint_index=str(indices[ident])) for ident,r in self.terminals]

def commit(app, route, geom):
    root=ws.ROOT; names=['routes.txt','route_terminals.csv']
    points=geom.points
    if len(points)<2 or any(a==b for a,b in zip(points,points[1:])) or (geom.closed and len(points)<4):
        raise ValueError('Route contains duplicate adjacent points or too few waypoints.')
    if any(not (-90<=a<=90 and -180<=b<=180) for a,b in points): raise ValueError('Invalid coordinates')
    rows=[r for r in ws.rows(names[1]) if r['route_id']!=route.route_id]+geom.remap()
    old=route.points; route.points=points; route.invalidate()
    backup=root.parent/'backups'/('F4.1-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    try:
        backup.mkdir(parents=True)
        for n in names:
            if (root/n).exists(): shutil.copy2(root/n,backup/n)
        with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
            tmp=Path(tmp)
            for n in ws.FIELDS:
                if (root/n).exists(): shutil.copy2(root/n,tmp/n)
            import csv
            fields=list(ws.FIELDS[names[1]])
            for r in rows:
                for k in r:
                    if k not in fields: fields.append(k)
            with (tmp/names[1]).open('w',newline='',encoding='utf-8') as f:
                w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
            core.write_routes_file(app.routes,tmp/names[0],app.header)
            _,errors=core.inspect_config(tmp,app.routes,app.header)
            if errors: raise ValueError('; '.join(errors[:10]))
            try:
                for n in names: os.replace(tmp/n,root/n)
            except Exception:
                for n in names:
                    if (backup/n).exists(): shutil.copy2(backup/n,root/n)
                    elif (root/n).exists(): (root/n).unlink()
                raise
    except Exception:
        route.points=old; route.invalidate(); raise
    app.set_dirty(False); app.refresh_tree(select_uids=[route.uid]); app.status('Route geometry saved locally. Backup: '+str(backup))

class Editor:
    def __init__(self,app,route,map_class,osm,sat,simulate):
        self.app,self.route,self.simulate=app,route,simulate
        self.geom=Geometry(route.points,[r for r in ws.rows('route_terminals.csv') if r['route_id']==route.route_id])
        self.win=tk.Toplevel(app); self.win.title('Edit waypoints — '+route.name+' / '+route.route_id); self.win.geometry('1150x800'); self.win.grab_set()
        self.selected=None; self.drag=False; self.edit_gesture=False; self.unlock=None; self.show=tk.BooleanVar(value=True); self.info=tk.StringVar(); self.mode=tk.StringVar(value='OSM')
        bar=ttk.Frame(self.win,padding=5); bar.pack(fill='x')
        for label,fn in [('Undo',lambda:self.history()),('Redo',lambda:self.history(True)),('Delete waypoint',self.delete),('Move protected point',self.arm),('Save locally',self.save),('Save & simulate',lambda:self.save(True)),('Cancel',self.cancel)]: ttk.Button(bar,text=label,command=fn).pack(side='left')
        ttk.Button(bar,text='Help',command=lambda: __import__('seatraffic_help').open_help(self.win,25)).pack(side='left')
        ttk.Checkbutton(bar,text='Original route',variable=self.show,command=self.render).pack(side='left')
        ttk.Label(self.win,textvariable=self.info,padding=5).pack(fill='x')
        self.m=map_class(self.win,corner_radius=0); self.m.pack(fill='both',expand=True); self.m.set_tile_server(osm,max_zoom=18)
        ttk.Button(bar,text='OSM / Satellite',command=lambda:self.switch(osm,sat)).pack(side='right')
        self.c=self.m.canvas
        # A dedicated bindtag intercepts editing gestures before map panning bindings.
        tag='RouteEditor'+str(id(self)); self.c.bindtags((tag,)+self.c.bindtags())
        for event,fn in [('<ButtonPress-1>',self.press),('<B1-Motion>',self.motion),('<ButtonRelease-1>',self.release),('<Button-3>',self.context)]: self.c.bind_class(tag,event,fn)
        self.win.bind('<Control-z>',lambda e:self.history()); self.win.bind('<Control-y>',lambda e:self.history(True)); self.win.bind('<Delete>',lambda e:self.delete()); self.win.protocol('WM_DELETE_WINDOW',self.cancel)
        from seatraffic_map_bounds import fit_route_bounds
        s,w,n,e=route.bounds()
        fit_route_bounds(self.m, s, w, n, e, minimum=.002, fraction=0)
        self.render()
    def switch(self,osm,sat):
        self.mode.set('Satellite' if self.mode.get()=='OSM' else 'OSM'); self.m.set_tile_server(sat if self.mode.get()=='Satellite' else osm,max_zoom=18); self.render()
    def render(self):
        self.m.delete_all_marker(); self.m.delete_all_path()
        if self.show.get(): self.m.set_path(self.geom.original,color='#8492a6',width=2)
        self.m.set_path(self.geom.points,color='#e57c22',width=4)
        names={i:r['terminal_name'] for i,r in self.geom.terminals}
        for i,(ident,p) in enumerate(self.geom.nodes):
            color='blue' if ident in self.geom.fixed else 'orange'
            self.m.set_marker(*p,text=str(i+1)+(' '+names[ident] if ident in names else ''),marker_color_circle='green' if i==self.selected else color)
        self.info.set('%d waypoints | %.2f km | %s | Drag point or line; right-click for options' % (len(self.geom.nodes),sum(core.haversine(a,b) for a,b in zip(self.geom.points,self.geom.points[1:]))/1000, 'WP '+str(self.selected+1) if self.selected is not None else 'No selection'))
    def pixel(self,p):
        # tkintermapview exposes tile coordinates and viewport bounds.
        from tkintermapview.utility_functions import decimal_to_osm
        x,y=decimal_to_osm(*p, round(self.m.zoom))
        left,top=self.m.upper_left_tile_pos
        right,bottom=self.m.lower_right_tile_pos
        return ((x-left)*self.c.winfo_width()/(right-left),
                (y-top)*self.c.winfo_height()/(bottom-top))
    def hit(self,e):
        xy=[self.pixel(p) for p in self.geom.points]; x,y=e.x,e.y
        ds=[min(math.hypot(a-x,b-y), math.hypot(a-x,b-15-y)) for a,b in xy]; i=min(range(len(ds)),key=ds.__getitem__)
        if ds[i]<=18: return i,None
        best=(10,None)
        for j,((a,b),(c,d)) in enumerate(zip(xy,xy[1:])):
            den=(c-a)**2+(d-b)**2
            if not den: continue
            t=max(0,min(1,((x-a)*(c-a)+(y-b)*(d-b))/den)); dist=math.hypot(x-a-t*(c-a),y-b-t*(d-b))
            if dist<best[0]: best=dist,j
        return None,best[1]
    def coord(self,e): return tuple(round(v,7) for v in self.m.convert_canvas_coords_to_decimal_coords(e.x,e.y))
    def press(self,e):
        i,j=self.hit(e)
        if i is None and j is None: return
        self.edit_gesture=True
        self.selected=i
        if i is None:
            self.geom.checkpoint(); self.selected=self.geom.insert(j,self.coord(e)); self.drag=True
        elif self.geom.nodes[i][0] not in self.geom.fixed or self.unlock==self.geom.nodes[i][0]:
            self.geom.checkpoint(); self.drag=True
        self.render(); return 'break'
    def motion(self,e):
        if self.drag:
            self.geom.move(self.selected,self.coord(e),self.unlock==self.geom.nodes[self.selected][0]); self.render(); return 'break'
        if self.edit_gesture: return 'break'
    def release(self,e):
        if self.edit_gesture:
            self.edit_gesture=False
            if self.drag: self.drag=False; self.unlock=None; self.render()
            return 'break'
    def context(self,e):
        i,j=self.hit(e); menu=tk.Menu(self.win,tearoff=False)
        if i is not None:
            self.selected=i; self.render(); menu.add_command(label='Move protected point',command=self.arm); menu.add_command(label='Delete waypoint',command=self.delete)
        elif j is not None:
            p=self.coord(e)
            def insert(): self.geom.checkpoint(); self.selected=self.geom.insert(j,p); self.render()
            menu.add_command(label='Insert waypoint',command=insert)
        else: return
        menu.tk_popup(e.x_root,e.y_root); return 'break'
    def arm(self):
        if self.selected is not None and self.geom.nodes[self.selected][0] in self.geom.fixed:
            if messagebox.askyesno('Move protected waypoint','Unlock this endpoint or terminal for one drag?',parent=self.win): self.unlock=self.geom.nodes[self.selected][0]; self.info.set('Protected waypoint unlocked for one drag')
    def history(self,redo=False): self.geom.history(redo); self.selected=None; self.unlock=None; self.render()
    def delete(self):
        if self.selected is not None:
            if self.geom.delete(self.selected): self.selected=None; self.render()
            else: messagebox.showinfo('Protected waypoint','Endpoints and terminal waypoints cannot be deleted here.',parent=self.win)
    def cancel(self):
        if self.geom.points==self.geom.original or messagebox.askyesno('Discard edits','Discard unsaved geometry changes?',parent=self.win): self.win.destroy()
    def save(self,simulate=False):
        try: commit(self.app,self.route,self.geom)
        except Exception as e: messagebox.showerror('Save failed',str(e),parent=self.win); return
        self.win.destroy()
        if simulate: self.simulate()
