"""Read-only route preview. Approximation of SeaTraffic runtime motion."""
import math, bisect, time
import tkinter as tk
from tkinter import ttk, messagebox
import seatraffic_core as core
import seatraffic_workspace as ws

K=1852/3600
R=core.EARTH_RADIUS

def number(row,key,default):
    v=row.get(key,''); n=float(v) if v not in ('',None) else default
    if not math.isfinite(n): raise ValueError(key+' must be finite')
    return n

def offset(p,n,e):
    lat,lon=map(math.radians,p); d=math.hypot(n,e)/R; h=math.atan2(e,n)
    q=math.asin(max(-1,min(1,math.sin(lat)*math.cos(d)+math.cos(lat)*math.sin(d)*math.cos(h))))
    l=lon+math.atan2(math.sin(h)*math.sin(d)*math.cos(lat),math.cos(d)-math.sin(lat)*math.sin(q))
    return math.degrees(q),(math.degrees(l)+180)%360-180

def vector(p,q):
    return ((q[0]-p[0])*math.pi/180*R, math.remainder(q[1]-p[1],360)*math.pi/180*R*math.cos(math.radians(p[0])))

def bearing(p,q):
    n,e=vector(p,q); return math.degrees(math.atan2(e,n))%360

def blend(t):
    t=max(0,min(1,t)); return t*t*(3-2*t)

class Journey:
    def __init__(self,route,settings,terminals,ship):
        self.points=list(route.points); self.settings=settings
        kind=core.TYPE_BY_TOKEN.get(route.type)
        self.length=number(ship,'length_m',2*kind.semilen if kind else 30)
        self.beam=number(ship,'beam_m',self.length/5)
        self.speed=number(settings,'speed_knots',number(ship,'speed_knots',kind.speed/K if kind else 10))*K
        default=max(.025,min(.15,3/max(1,self.length)))
        self.acc=number(settings,'acceleration_mps2',default); self.dec=number(settings,'deceleration_mps2',1.4*default)
        if min(self.length,self.beam,self.speed)<=0 or min(self.acc,self.dec)<0: raise ValueError('Invalid vessel dimensions or movement settings')
        self.circular=settings.get('route_mode')=='circular' and self.points[0]==self.points[-1]
        self.term={int(r['waypoint_index'])-1:r for r in terminals}
        if self.circular and len(self.points)-1 in self.term: self.term.setdefault(0,self.term.pop(len(self.points)-1))
        if any(i<0 or i>=len(self.points) for i in self.term): raise ValueError('Invalid terminal waypoint')
        self.multi=len(self.term)>=2
        self.nodes=sorted(self.term) if self.multi else [0,len(self.points)-1]
        self.circular=self.circular and self.multi
        self.reset()
    def reset(self,start=0):
        self.index=start; self.direction=1 if self.circular or start<len(self.nodes)-1 else -1
        self.heading=None; self.elapsed=0; self.completed=False; self.begin()
    def begin(self):
        self.a=self.nodes[self.index]; j=self.index+self.direction
        if self.circular: j%=len(self.nodes)
        self.b=self.nodes[j]; self.next_index=j
        if self.circular and self.b<=self.a: ids=list(range(self.a,len(self.points)))+list(range(1,self.b+1))
        else: ids=list(range(self.a,self.b+self.direction,self.direction))
        self.path=[self.points[i] for i in ids]; self.ids=ids; self.cum=[0.]
        for p,q in zip(self.path,self.path[1:]): self.cum.append(self.cum[-1]+core.haversine(p,q))
        self.clear=0 if self.multi else min(self.length/2,self.cum[-1]*.25)
        self.distance=self.cum[-1]-2*self.clear
        if self.distance<=0: raise ValueError('Zero length leg')
        inv=(1/self.acc if self.acc else 0)+(1/self.dec if self.dec else 0)
        self.peak=min(self.speed,math.sqrt(2*self.distance/inv)) if inv else self.speed
        self.ta=self.peak/self.acc if self.acc else 0; self.td=self.peak/self.dec if self.dec else 0
        self.tc=max(0,(self.distance-.5*self.peak*(self.ta+self.td))/self.peak)
        self.duration=self.ta+self.tc+self.td; self.t=0
        self.wait=number(self.term.get(self.b,{}),'wait_sec',number(self.settings,'start_wait_sec' if self.b==0 else 'end_wait_sec',300))
        if self.wait<0: raise ValueError('Negative terminal wait')
    def cycle_seconds(self):
        """Estimate a full return cycle without advancing the preview."""
        import copy
        j=copy.copy(self); j.reset(0); total=0.0
        legs=len(j.nodes) if j.circular else 2*(len(j.nodes)-1)
        for _ in range(legs):
            total+=j.duration+j.wait
            j.index=j.next_index
            if not j.circular and j.index in (0,len(j.nodes)-1):
                j.direction=1 if j.index==0 else -1
            j.begin()
        return total
    def sample(self):
        t=min(self.t,self.duration); v=self.peak
        if t<self.ta: v=self.acc*t; d=.5*v*t; state='Departure'
        elif t<self.ta+self.tc: d=.5*self.peak*self.ta+self.peak*(t-self.ta); state='Transit'
        else:
            rem=self.duration-t; v=self.dec*rem if self.td else self.peak; d=self.distance-.5*v*rem; state='Approach'
        if self.t>=self.duration: v=0; d=self.distance; state='Berthed'
        s=d+self.clear; i=max(0,min(len(self.path)-2,bisect.bisect_right(self.cum,s)-1)); p,q=self.path[i:i+2]; seg=self.cum[i+1]-self.cum[i]; f=(s-self.cum[i])/seg if seg else 0
        n,e=vector(p,q); pos=offset(p,n*f,e*f); h=bearing(p,q)
        for k in (i,i+1):
            if not 0<k<len(self.path)-1 or self.ids[k] in self.term: continue
            w=min(40,max(8,self.length/2),.2*min(self.cum[k]-self.cum[k-1],self.cum[k+1]-self.cum[k])); delta=s-self.cum[k]
            if w<1 or abs(delta)>=w: continue
            p=self.path[k]; pn,pe=vector(p,self.path[k-1]); qn,qe=vector(p,self.path[k+1]); pl=math.hypot(pn,pe); ql=math.hypot(qn,qe)
            if min(pl,ql)<1: continue
            pn,pe,qn,qe=pn/pl,pe/pl,qn/ql,qe/ql; dot=-(pn*qn+pe*qe)
            if dot>.9998 or dot<-.866: continue
            z=(delta+w)/(2*w); u=1-z; pos=offset(p,w*(u*u*pn+z*z*qn),w*(u*u*pe+z*z*qe)); h=math.degrees(math.atan2(-u*pe+z*qe,-u*pn+z*qn))%360; break
        for node,remaining in ((self.a,t),(self.b,self.duration-t)):
            row=self.term.get(node,{})
            if not self.multi or not row.get('berth_heading_deg'): continue
            window=min(number(row,'align_sec',0),self.duration/2); weight=blend(1-remaining/window) if window else 0
            if node==self.b and state=='Berthed': weight=1; pos=self.points[node]
            bh=number(row,'berth_heading_deg',h); rad=math.radians(bh); fw=number(row,'berth_forward_m',0); st=number(row,'berth_starboard_m',0)
            pos=offset(pos,weight*(fw*math.cos(rad)-st*math.sin(rad)),weight*(fw*math.sin(rad)+st*math.cos(rad)))
            if node==self.b and weight>0: h=(h+((bh-h+180)%360-180)*weight)%360; state='Alignment' if state!='Berthed' else state
        return pos,h,v,state,self.ids[i]+1
    def advance(self,dt,loop=True):
        while dt>1e-8 and not self.completed:
            step=min(.25,dt); dt-=step; self.t+=step; self.elapsed+=step
            if self.t>=self.duration+self.wait:
                self.index=self.next_index
                if not loop and (self.index==0 if self.circular else self.index in (0,len(self.nodes)-1)):
                    self.completed=True; self.t=self.duration+self.wait
                else:
                    if not self.circular and self.index in (0,len(self.nodes)-1): self.direction=1 if self.index==0 else -1
                    self.begin()
            _,h,_,_,_=self.sample()
            if self.heading is None: self.heading=h
            else: self.heading=(self.heading+max(-3*step,min(3*step,(h-self.heading+180)%360-180)))%360


def open_simulator(app,route,map_class,tiles):
    db=core.metadata(app.header,'database_id'); rid=route.route_id
    relevant=lambda name:[r for r in ws.rows(name) if r.get('route_id')==rid and r.get('database_id')==db]
    settings=next(iter(relevant('route_settings.csv')),{}); terminals=relevant('route_terminals.csv')
    ids={r['ship_id'] for r in relevant('route_assignments.csv') if r.get('enabled','1')!='0'}
    ships=[r for r in ws.rows('ships.csv') if r.get('enabled','1')!='0' and (r['ship_id'] in ids if ids else r.get('category')==route.type)]
    choices={r['name']+' / '+r['ship_id']:r for r in ships} or {'Generic route type':{}}
    win=tk.Toplevel(app); win.title('Route Simulator — '+route.name); win.geometry('1100x750')
    bar=ttk.Frame(win,padding=6); bar.pack(fill='x'); ship=tk.StringVar(value=next(iter(choices))); rate=tk.StringVar(value='10'); loop=tk.BooleanVar(value=True); follow=tk.BooleanVar(value=False); info=tk.StringVar(); start=tk.StringVar()
    ttk.Label(bar,text='Vessel').pack(side='left'); combo=ttk.Combobox(bar,textvariable=ship,values=list(choices),state='readonly',width=30); combo.pack(side='left'); ttk.Label(bar,text='Playback ×').pack(side='left'); ttk.Combobox(bar,textvariable=rate,values=['1','2','5','10','30','60'],state='readonly',width=4).pack(side='left'); ttk.Checkbutton(bar,text='Loop',variable=loop).pack(side='left'); ttk.Checkbutton(bar,text='Follow',variable=follow).pack(side='left')
    controls=ttk.Frame(win,padding=6); controls.pack(fill='x'); ttk.Label(controls,text='Start at').pack(side='left'); starts=ttk.Combobox(controls,textvariable=start,state='readonly',width=28); starts.pack(side='left')
    ttk.Label(win,textvariable=info,padding=6).pack(fill='x'); m=map_class(win,corner_radius=0); m.pack(fill='both',expand=True); m.set_tile_server(tiles,max_zoom=18); m.set_path(route.points,color='#df8424',width=3)
    for r in terminals:
        i=int(r['waypoint_index'])-1
        if 0<=i<len(route.points): m.set_marker(*route.points[i],text=r['terminal_name'],marker_color_circle='green')
    from seatraffic_map_bounds import fit_route_bounds
    s,w,n,e=route.bounds()
    fit_route_bounds(m, s, w, n, e, minimum=.001)
    ttk.Label(win,text='© OpenStreetMap contributors | Approximate runtime preview; not collision detection.').pack(anchor='e')
    running=False; job=None; last=time.monotonic(); hull=None; marker=None; journey=None
    def draw():
        nonlocal hull,marker
        p,h,v,state,i=journey.sample(); h=journey.heading if journey.heading is not None else h; rad=math.radians(h)
        if hull: hull.delete()
        def pt(f,s): return offset(p,f*math.cos(rad)-s*math.sin(rad),f*math.sin(rad)+s*math.cos(rad))
        L=journey.length; B=journey.beam; outline=[pt(L/2,0),pt(L*.28,B/2),pt(-L/2,B/2),pt(-L/2,-B/2),pt(L*.28,-B/2),pt(L/2,0)]
        hull=m.set_path(outline,color='#173e79',width=3)
        if marker is None: marker=m.set_marker(*p,text='Vessel',marker_color_circle='#173e79')
        else: marker.set_position(*p)
        if follow.get(): m.set_position(*p)
        info.set(f'{rid} | {state} | {v/K:.2f} kn | Heading {h:.1f}° | WP {i} → {journey.b+1} | Elapsed {journey.elapsed:.0f}s | Wait remaining {max(0,journey.duration+journey.wait-journey.t) if state=="Berthed" else 0:.0f}s')
    def reset(*_):
        nonlocal journey,running
        running=False
        try:
            journey=Journey(route,settings,terminals,choices[ship.get()]); labels=[f'{i+1}: '+journey.term.get(i,{}).get('terminal_name','Endpoint') for i in journey.nodes]; starts.configure(values=labels)
            if start.get() not in labels: start.set(labels[0])
            journey.reset(labels.index(start.get())); draw()
        except Exception as exc: messagebox.showerror('Route simulator',str(exc),parent=win)
    def play():
        nonlocal running,last
        if journey is None: return
        if journey.completed: reset()
        running=True; last=time.monotonic()
    def pause():
        nonlocal running
        running=False
    def step():
        pause()
        if journey: journey.advance(1,loop.get()); draw()
    def tick():
        nonlocal job,last,running
        now=time.monotonic()
        if running and journey:
            journey.advance(min(.2,now-last)*float(rate.get()),loop.get()); draw()
            if journey.completed: running=False
        last=now; job=win.after(100,tick)
    def close():
        if job is not None: win.after_cancel(job)
        win.destroy()
    for label,fn in [('Play',play),('Pause',pause),('Stop / reset',reset),('Step 1s',step)]: ttk.Button(controls,text=label,command=fn).pack(side='left',padx=3)
    combo.bind('<<ComboboxSelected>>',reset); starts.bind('<<ComboboxSelected>>',reset); win.protocol('WM_DELETE_WINDOW',close); reset(); tick()
