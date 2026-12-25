#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SeaTraffic Route Studio - a Tkinter front end for building and editing SeaTraffic routes.txt files.

  * open / save routes.txt, import + export TXT, KMZ and KML (Google Earth), merge imports into the current file
  * build ferry routes from OpenStreetMap (uses buildroutes.py)
  * add approximate cargo / tanker / cruise shipping lanes (seatraffic_lanes.py) with a map-tile check for land
  * draw routes by clicking on the map
  * live preview on OpenStreetMap and on satellite imagery, plus "Open in Google Earth"
  * vessel browser with a rotatable, textured 3D preview of the models SeaTraffic uses, and a way to add more
  * ship builder: container ships, tankers, LNG carriers and ferries with editable liveries (needs seatraffic_shipgen.py)

Requires:  pip install tkintermapview numpy      (tkintermapview brings Pillow)
           Everything except the map previews and the coloured vessel previews works without them.
"""
import base64
import io
import math
import os
import re
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk, filedialog, messagebox, simpledialog, colorchooser
from pathlib import Path

import seatraffic_core as core
import seatraffic_workspace as ws
import seatraffic_route_editor as route_editor
import seatraffic_deploy as dep
import seatraffic_simulator as sim
import seatraffic_regions as regions

try:
    import tkintermapview
except ImportError:                     # the app still runs; map tabs explain what to install
    tkintermapview = None
RENDER_MISSING = None                   # full-colour textured vessel previews need numpy + Pillow
for _mod in ('numpy', 'PIL'):
    try:
        __import__(_mod)
    except ImportError:
        RENDER_MISSING = 'numpy' if _mod == 'numpy' else 'pillow'
        break
HAVE_RENDER = RENDER_MISSING is None

APP_NAME = 'SeaTraffic Route Studio v3.5'
NAVY, ACCENT, BG, PANEL = '#14213d', '#2a6fdb', '#eef1f6', '#ffffff'
TEXT, MUTED, LINE = '#1d2433', '#6b7790', '#d5dbe6'
OSM_TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
SAT_TILES = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'
MAX_OVERVIEW = 400          # maximum route overlays in overview mode
ALL_TYPES = 'All types'


def type_choices():
    return ['%s  -  %s' % (t.token, t.label) for t in core.SHIP_TYPES]


def token_of(choice):
    return choice.split()[0] if choice else core.TYPE_TOKENS[3]


def choice_of(token):
    t = core.TYPE_BY_TOKEN.get(token) or core.SHIP_TYPES[3]
    return '%s  -  %s' % (t.token, t.label)


def decimate(points, limit=400):
    if len(points) <= limit:
        return points
    step = len(points) / float(limit)
    out = [points[int(i * step)] for i in range(limit)]
    out[-1] = points[-1]
    return out


def overview_geometry(points):
    # Normalised Web Mercator coordinates, matching the map tile projection.
    xy = []
    for lat, lon in points:
        lat = math.radians(max(-85.05112878, min(85.05112878, lat)))
        xy.append(((lon + 180.0) / 360.0,
                   (1.0 - math.asinh(math.tan(lat)) / math.pi) / 2.0))
    return (min(x for x, y in xy), min(y for x, y in xy),
            max(x for x, y in xy), max(y for x, y in xy)), xy


def overview_candidates(index, view, limit=MAX_OVERVIEW):
    left, top, right, bottom = view
    cx, cy = (left + right) / 2, (top + bottom) / 2
    hits = []
    for route, (a, b, c, d), xy in index:
        if c < left or a > right or d < top or b > bottom:
            continue
        best = math.inf
        best_point = None

        for (x, y), (xx, yy) in zip(xy, xy[1:]):
            dx, dy = xx-x, yy-y
            lo, hi = 0.0, 1.0
            for p, q in ((-dx, x-left), (dx, right-x),
                         (-dy, y-top), (dy, bottom-y)):
                if p == 0:
                    if q < 0:
                        lo, hi = 1.0, 0.0
                        break
                elif p < 0:
                    lo = max(lo, q/p)
                else:
                    hi = min(hi, q/p)
                if lo > hi:
                    break
            if lo <= hi:
                den = dx*dx + dy*dy
                t = max(lo, min(hi, ((cx-x)*dx+(cy-y)*dy)/den)) if den else lo
                px = x + t*dx
                py = y + t*dy
                distance = (px-cx)**2 + (py-cy)**2

                if distance < best:
                    best = distance
                    best_point = (px, py)

        if best_point is not None:
            hits.append((best, route, best_point))

    hits.sort(key=lambda item: item[0])
    total = len(hits)

    if not hits:
        return [], 0

    # Distribute routes over occupied viewport cells.
    # Unused capacity is automatically redistributed.
    grid_size = 8

    width = max(right-left, 1e-12)
    height = max(bottom-top, 1e-12)

    cells = {}

    for distance, route, (px, py) in hits:
        gx = max(0, min(
            grid_size-1,
            int((px-left)/width*grid_size)
        ))

        gy = max(0, min(
            grid_size-1,
            int((py-top)/height*grid_size)
        ))

        cells.setdefault((gx, gy), []).append(route)

    # Round-robin across occupied geographical cells.
    # The unrestricted result also uses this ordering,
    # allowing the list and map to share one scan.
    ordered = []
    depth = 0

    while len(ordered) < total:
        for routes in cells.values():
            if depth < len(routes):
                ordered.append(routes[depth])

        depth += 1

    return ordered[:limit], total


def open_external(path):
    if sys.platform.startswith('win'):
        os.startfile(path)                                  # noqa
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', path])
    else:
        subprocess.Popen(['xdg-open', path])


def setup_style(root):
    families = set(tkfont.families())
    fam = next((f for f in ('Segoe UI', 'SF Pro Text', 'Helvetica Neue', 'Noto Sans', 'DejaVu Sans') if f in families),
               'Helvetica')
    for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont'):
        try:
            tkfont.nametofont(name).configure(family=fam, size=10)
        except tk.TclError:
            pass
    st = ttk.Style(root)
    try:
        st.theme_use('clam')
    except tk.TclError:
        pass
    root.configure(bg=BG)
    st.configure('.', background=BG, foreground=TEXT, font=(fam, 10), bordercolor=LINE)
    st.configure('TFrame', background=BG)
    st.configure('Card.TFrame', background=PANEL)
    st.configure('TLabel', background=BG, foreground=TEXT)
    st.configure('Card.TLabel', background=PANEL)
    st.configure('Muted.TLabel', foreground=MUTED)
    st.configure('Info.TLabel', background=PANEL, foreground=TEXT, padding=8)
    st.configure('Header.TFrame', background=NAVY)
    st.configure('Title.TLabel', background=NAVY, foreground='white', font=(fam, 15, 'bold'))
    st.configure('Sub.TLabel', background=NAVY, foreground='#9fb0cf', font=(fam, 9))
    st.configure('TButton', padding=(10, 5), background='#e3e8f1', borderwidth=1, relief='flat')
    st.map('TButton', background=[('active', '#d3dbea'), ('disabled', '#eef1f6')])
    st.configure('Accent.TButton', background=ACCENT, foreground='white', padding=(12, 5))
    st.map('Accent.TButton', background=[('active', '#1f5cc0'), ('disabled', '#9db8e6')])
    st.configure('Toolbar.TButton', padding=(10, 6), background=BG)
    st.configure('Toolbutton', padding=(10, 6))
    st.configure('Treeview', rowheight=26, background=PANEL, fieldbackground=PANEL, bordercolor=LINE)
    st.map('Treeview', background=[('selected', ACCENT)], foreground=[('selected', 'white')])
    st.configure('Treeview.Heading', font=(fam, 10, 'bold'), background='#dfe5ee', relief='flat', padding=(6, 5))
    st.configure('TNotebook', background=BG, borderwidth=0)
    st.configure('TNotebook.Tab', padding=(16, 7), background='#dfe5ee')
    st.map('TNotebook.Tab', background=[('selected', PANEL)])
    st.configure('TEntry', padding=4, fieldbackground=PANEL)
    st.configure('TCombobox', padding=4, fieldbackground=PANEL)
    st.configure('Horizontal.TProgressbar', background=ACCENT)
    return fam


# ---------------------------------------------------------------------------------------------------------
# Dialogs
# ---------------------------------------------------------------------------------------------------------
class FormDialog(tk.Toplevel):
    """Small modal form: optional name, optional ship type, optional checkbox. Result in .result (dict) or None."""

    def __init__(self, parent, title, message='', name='', type_token='ped/sml',
                 ask_name=True, ask_type=True, check=None):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=BG)
        self.result = None
        body = ttk.Frame(self, padding=18)
        body.pack(fill='both', expand=True)
        row = 0
        if message:
            ttk.Label(body, text=message, wraplength=380, justify='left').grid(row=row, column=0, columnspan=2,
                                                                            sticky='w', pady=(0, 10))
            row += 1
        self.name_var = tk.StringVar(value=name)
        self.type_var = tk.StringVar(value=choice_of(type_token))
        self.check_var = tk.BooleanVar(value=bool(check and check[1]))
        if ask_name:
            ttk.Label(body, text='Name').grid(row=row, column=0, sticky='w', pady=4, padx=(0, 12))
            e = ttk.Entry(body, textvariable=self.name_var, width=44)
            e.grid(row=row, column=1, sticky='ew', pady=4)
            e.focus_set()
            e.select_range(0, 'end')
            row += 1
        if ask_type:
            ttk.Label(body, text='Vessel type').grid(row=row, column=0, sticky='w', pady=4, padx=(0, 12))
            ttk.Combobox(body, textvariable=self.type_var, values=type_choices(), state='readonly',
                         width=42).grid(row=row, column=1, sticky='ew', pady=4)
            row += 1
        if check:
            ttk.Checkbutton(body, text=check[0], variable=self.check_var).grid(row=row, column=0, columnspan=2,
                                                                              sticky='w', pady=(8, 0))
            row += 1
        bar = ttk.Frame(body)
        bar.grid(row=row, column=0, columnspan=2, sticky='e', pady=(16, 0))
        ttk.Button(bar, text='Cancel', command=self.destroy).pack(side='right', padx=(8, 0))
        ttk.Button(bar, text='OK', style='Accent.TButton', command=self.ok).pack(side='right')
        self.bind('<Return>', lambda e: self.ok())
        self.bind('<Escape>', lambda e: self.destroy())
        center_on(self, parent)
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass

    def ok(self):
        self.result = {'name': self.name_var.get().strip(), 'type': token_of(self.type_var.get()),
                       'check': self.check_var.get()}
        self.destroy()


def center_on(win, parent):
    win.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - win.winfo_width()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - win.winfo_height()) // 3
    win.geometry('+%d+%d' % (max(0, x), max(0, y)))


class ExportDialog(tk.Toplevel):
    """Pick an output size and a few on/off options before saving an image. .result = {'scale': n, key: bool...}"""

    def __init__(self, parent, title, scales, checks=(), message=''):
        super().__init__(parent)
        self.title(title)
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=BG)
        self.result = None
        self.scales = scales
        body = ttk.Frame(self, padding=18)
        body.pack(fill='both', expand=True)
        if message:
            ttk.Label(body, text=message, wraplength=380, justify='left').pack(anchor='w', pady=(0, 10))
        ttk.Label(body, text='Image size').pack(anchor='w')
        self.size_var = tk.StringVar(value=scales[0][0])
        ttk.Combobox(body, textvariable=self.size_var, values=[x[0] for x in scales], state='readonly',
                     width=46).pack(fill='x', pady=(2, 10))
        self.vars = {}
        for key, label, default in checks:
            self.vars[key] = tk.BooleanVar(value=default)
            ttk.Checkbutton(body, text=label, variable=self.vars[key]).pack(anchor='w', pady=2)
        bar = ttk.Frame(body)
        bar.pack(fill='x', pady=(16, 0))
        ttk.Button(bar, text='Cancel', command=self.destroy).pack(side='right', padx=(8, 0))
        ttk.Button(bar, text='Choose file...', style='Accent.TButton', command=self.ok).pack(side='right')
        self.bind('<Return>', lambda e: self.ok())
        self.bind('<Escape>', lambda e: self.destroy())
        center_on(self, parent)
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass

    def ok(self):
        chosen = self.size_var.get()
        scale = next((v for lbl, v in self.scales if lbl == chosen), self.scales[0][1])
        self.result = dict({k: v.get() for k, v in self.vars.items()}, scale=scale)
        self.destroy()


def safe_name(text, fallback='image'):
    return re.sub(r'[^\w\-]+', '_', text).strip('_') or fallback


class ShipBuilderDialog(tk.Toplevel):
    """Create a new vessel (OBJ8 + livery texture) from a template and a livery, with a live preview."""
    COLOUR_FIELDS = [('hull', 'Hull'), ('bottom', 'Below waterline'), ('deck', 'Deck'), ('superstructure', 'Superstructure'),
                     ('funnel', 'Funnel'), ('funnel_band', 'Funnel band'), ('text', 'Lettering'), ('tanks', 'Tanks (LNG)')]

    def __init__(self, tab):
        super().__init__(tab.app)
        import seatraffic_shipgen as sg
        self.sg, self.tab, self.app = sg, tab, tab.app
        self.title('Create vessel')
        self.transient(tab.app)
        self.configure(bg=BG)
        self.tmp = tempfile.mkdtemp(prefix='seatraffic_preview_')
        self.seed, self.yaw, self._photo, self._job = 1, 0.95, None, None
        self.base = None
        body = ttk.Frame(self, padding=16)
        body.pack(fill='both', expand=True)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky='nsw')
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky='nsew', padx=(16, 0))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self.v = {k: tk.StringVar() for k in ('kind', 'preset', 'company', 'ship_name', 'length', 'st_type', 'origin',
                                              'logo', 'logo_text', 'containers', 'outdir')}
        self.colour = {k: '#888888' for k, _ in self.COLOUR_FIELDS}
        self.cbtn = {}
        kinds = [sg.KINDS[k]['label'] for k in sg.KINDS]
        self.kind_keys = list(sg.KINDS)
        r = 0

        def row(label, widget):
            nonlocal r
            ttk.Label(left, text=label).grid(row=r, column=0, sticky='w', pady=3, padx=(0, 10))
            widget.grid(row=r, column=1, sticky='ew', pady=3)
            r += 1
        self.kind_cb = ttk.Combobox(left, textvariable=self.v['kind'], values=kinds, state='readonly', width=30)
        row('Ship type', self.kind_cb)
        self.preset_cb = ttk.Combobox(left, textvariable=self.v['preset'], state='readonly', width=30)
        row('Livery preset', self.preset_cb)
        row('Hull lettering', ttk.Entry(left, textvariable=self.v['company'], width=32))
        row('Ship name (near bow)', ttk.Entry(left, textvariable=self.v['ship_name'], width=32))
        lf = ttk.Frame(left)
        ttk.Entry(lf, textvariable=self.v['length'], width=7).pack(side='left')
        ttk.Label(lf, text='  SeaTraffic type').pack(side='left')
        ttk.Combobox(lf, textvariable=self.v['st_type'], values=core.TYPE_TOKENS, state='readonly', width=9).pack(side='left', padx=4)
        row('Length (m)', lf)
        row('Model origin at', ttk.Combobox(left, textvariable=self.v['origin'], values=['bow (like the Damen models)', 'centre'],
                                            state='readonly', width=30))
        cf = ttk.LabelFrame(left, text='Livery colours', padding=8)
        cf.grid(row=r, column=0, columnspan=2, sticky='ew', pady=(8, 4))
        r += 1
        for i, (key, label) in enumerate(self.COLOUR_FIELDS):
            ttk.Label(cf, text=label).grid(row=i // 2, column=(i % 2) * 2, sticky='w', padx=(0, 6), pady=2)
            b = tk.Button(cf, width=8, relief='flat', bd=1, command=lambda k=key: self.pick(k))
            b.grid(row=i // 2, column=(i % 2) * 2 + 1, padx=(0, 14), pady=2)
            self.cbtn[key] = b
        lg = ttk.Frame(left)
        ttk.Combobox(lg, textvariable=self.v['logo'], values=['none', 'star7', 'text'], state='readonly', width=7).pack(side='left')
        ttk.Entry(lg, textvariable=self.v['logo_text'], width=14).pack(side='left', padx=6)
        ttk.Label(lg, text='(funnel logo: star7 = Maersk-style star, text = letters)', style='Muted.TLabel').pack(side='left')
        row('Funnel logo', lg)
        self.cont_entry = ttk.Entry(left, textvariable=self.v['containers'], width=32)
        row('Container colours', self.cont_entry)
        of = ttk.Frame(left)
        ttk.Entry(of, textvariable=self.v['outdir'], width=26).pack(side='left', fill='x', expand=True)
        ttk.Button(of, text='...', width=3, command=self.browse).pack(side='left', padx=(4, 0))
        row('Save files in', of)

        self.canvas = tk.Canvas(right, width=560, height=300, bg='#cfdbea', highlightthickness=1, highlightbackground=LINE)
        self.canvas.pack(fill='both', expand=True)
        self.rot = tk.DoubleVar(value=self.yaw)
        sc = ttk.Scale(right, from_=0, to=2 * math.pi, variable=self.rot, command=lambda e: self.schedule_preview())
        sc.pack(fill='x', pady=(6, 0))
        self.info = ttk.Label(right, text='', style='Muted.TLabel', wraplength=540, justify='left')
        self.info.pack(fill='x', pady=(6, 0))
        bar = ttk.Frame(right)
        bar.pack(fill='x', pady=(10, 0))
        ttk.Button(bar, text='Close', command=self.close).pack(side='right', padx=(8, 0))
        ttk.Button(bar, text='Create vessel', style='Accent.TButton', command=self.create).pack(side='right')
        ttk.Button(bar, text='Shuffle containers', command=self.shuffle).pack(side='left')
        ttk.Button(bar, text='Update preview', command=self.preview).pack(side='left', padx=6)

        self.v['outdir'].set(str(ws.ROOT / 'vessels'))
        self.kind_cb.bind('<<ComboboxSelected>>', lambda e: self.on_kind())
        self.preset_cb.bind('<<ComboboxSelected>>', lambda e: self.on_preset())
        self.v['kind'].set(kinds[0])
        self.on_kind()
        center_on(self, self.app)
        self.protocol('WM_DELETE_WINDOW', self.close)

    # -- form <-> livery
    def kind(self):
        return self.kind_keys[[self.sg.KINDS[k]['label'] for k in self.kind_keys].index(self.v['kind'].get())]

    def on_kind(self):
        k = self.kind()
        presets = list(self.sg.PRESETS[k])
        self.preset_cb.configure(values=presets)
        self.v['preset'].set(presets[0])
        self.v['length'].set(str(self.sg.KINDS[k]['length']))
        self.v['st_type'].set(self.sg.KINDS[k]['st_type'])
        self.on_preset()

    def on_preset(self):
        liv = self.sg.PRESETS[self.kind()][self.v['preset'].get()]
        self.v['company'].set(liv.company)
        self.v['ship_name'].set(liv.ship_name)
        self.v['logo'].set(liv.logo)
        self.v['logo_text'].set(liv.logo_text)
        self.v['containers'].set(', '.join(liv.containers))
        self.v['length'].set(str(int(liv.default_length or self.sg.KINDS[self.kind()]['length'])))   # e.g. the Queen Mary 2 is 345 m
        self.v['origin'].set('bow (like the Damen models)')
        for k, _ in self.COLOUR_FIELDS:
            self.set_colour(k, getattr(liv, k))
        self.base_livery = liv
        self.schedule_preview()

    def set_colour(self, key, hexcol):
        self.colour[key] = hexcol
        lum = sum(int(hexcol[i:i + 2], 16) for i in (1, 3, 5)) / 3
        self.cbtn[key].configure(bg=hexcol, activebackground=hexcol, text=hexcol, fg='#000000' if lum > 140 else '#ffffff')

    def pick(self, key):
        c = colorchooser.askcolor(color=self.colour[key], parent=self, title='Choose colour')
        if c and c[1]:
            self.set_colour(key, c[1])
            self.schedule_preview()

    def livery(self):
        from dataclasses import replace
        cols = [c.strip() for c in self.v['containers'].get().split(',') if re.fullmatch(r'#[0-9a-fA-F]{6}', c.strip())]
        kw = {k: self.colour[k] for k, _ in self.COLOUR_FIELDS}
        return replace(self.base_livery, company=self.v['company'].get().strip(), ship_name=self.v['ship_name'].get().strip(),
                       logo=self.v['logo'].get(), logo_text=self.v['logo_text'].get().strip(),
                       containers=cols or self.base_livery.containers, **kw)

    def length(self):
        try:
            return max(20.0, min(450.0, float(self.v['length'].get())))
        except ValueError:
            return float(self.sg.KINDS[self.kind()]['length'])

    def origin(self):
        return 'bow' if self.v['origin'].get().startswith('bow') else 'centre'

    def browse(self):
        d = filedialog.askdirectory(parent=self, title='Folder for the new .obj and .png files',
                                    initialdir=self.v['outdir'].get() or os.path.expanduser('~'))
        if d:
            self.v['outdir'].set(d)

    def shuffle(self):
        self.seed += 1
        self.preview()

    # -- preview
    def schedule_preview(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(250, self.preview)

    def preview(self):
        self._job = None
        if not HAVE_RENDER:
            self.info.configure(text='The live preview needs numpy: %s -m pip install numpy  (you can still create the vessel).' % sys.executable)
            return
        try:
            kind, liv = self.kind(), self.livery()
            op, pp, info = self.sg.write(kind, self.length(), liv, self.tmp, self.origin(), self.seed, 'preview')
            mesh = core.load_obj8(op)
            tex = core.load_texture(pp)
            w, h = max(300, self.canvas.winfo_width()), max(200, self.canvas.winfo_height())
            img = core.render_image(mesh, tex, self.rot.get(), 0.28, w, h, zoom=1.9)
            buf = io.BytesIO()
            img.save(buf, 'PNG', compress_level=1)
            self._photo = tk.PhotoImage(master=self.canvas, data=base64.b64encode(buf.getvalue()))
            self.canvas.delete('all')
            self.canvas.create_image(0, 0, anchor='nw', image=self._photo)
            self.info.configure(text='%.0f x %.0f m, %d triangles. SeaTraffic type: %s. Files will be named %s.obj / .png' % (
                info['length'], info['beam'], info['triangles'], self.v['st_type'].get(), self.file_base()))
        except Exception as e:
            self.info.configure(text='Preview failed: %s' % e)

    def file_base(self):
        liv = self.livery()
        parts = [liv.name, self.kind(), liv.ship_name or '']
        return self.sg.safe('_'.join(p for p in parts if p))

    # -- create
    def create(self):
        outdir = self.v['outdir'].get().strip()
        if not outdir:
            messagebox.showinfo(APP_NAME, 'Choose a folder to save the files in.', parent=self)
            return
        if not ws.inside(outdir):
            messagebox.showerror(APP_NAME, 'Choose a folder inside the Studio workspace.', parent=self)
            return
        try:
            op, pp, info = self.sg.write(self.kind(), self.length(), self.livery(), outdir, self.origin(), self.seed, self.file_base(),
                                         self.v['st_type'].get())
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Could not create the vessel:\n%s' % e, parent=self)
            return
        self.app.settings['vessel_out_dir'] = outdir
        core.save_settings(self.app.settings)
        v = self.tab.add_generated(op, self.v['st_type'].get())
        self.app.status('Created %s (%d triangles) as %s.' % (os.path.basename(op), info['triangles'], v.type))
        messagebox.showinfo(APP_NAME, 'Created:\n%s\n%s\n\nIt is now in the vessel list as "%s". Use "Export library.txt" to make '
                            'SeaTraffic use it.' % (op, pp, v.type), parent=self)

    def close(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.destroy()


class LanesDialog(tk.Toplevel):
    """Add approximate cargo / tanker / cruise shipping lanes (SeaTraffic's OpenStreetMap data only has ferries)."""

    def __init__(self, app):
        super().__init__(app)
        import seatraffic_lanes as L
        self.L, self.app = L, app
        self.title('Add shipping lanes')
        self.transient(app)
        self.configure(bg=BG)
        self.lane_by_iid = {}
        body = ttk.Frame(self, padding=16)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='SeaTraffic\'s OpenStreetMap data only contains ferries, so cargo, tanker and cruise ships never '
                  'sail unless routes of those types exist. These are approximate, hand-built lanes for simulation only (not '
                  'survey data, not for navigation). Review them on the map after adding.', wraplength=780, justify='left',
                  style='Muted.TLabel').pack(anchor='w', pady=(0, 10))
        wrap = ttk.Frame(body)
        wrap.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(wrap, columns=('types', 'km', 'check'), selectmode='extended', height=18)
        self.tree.heading('#0', text='Lane')
        self.tree.heading('types', text='Vessel types')
        self.tree.heading('km', text='km')
        self.tree.heading('check', text='Map check')
        self.tree.column('#0', width=340)
        self.tree.column('types', width=130)
        self.tree.column('km', width=60, anchor='e')
        self.tree.column('check', width=150)
        sb = ttk.Scrollbar(wrap, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        for gname in L.GROUPS:
            gid = self.tree.insert('', 'end', iid='g:' + gname, text=gname, open=True)
            for i, lane in enumerate(l for l in L.LANES if l.group == gname):
                iid = '%s#%d' % (gname, i)
                self.lane_by_iid[iid] = lane
                self.tree.insert(gid, 'end', iid=iid, text=lane.name + ('   (narrow waters - review)' if lane.review else ''),
                                 values=(', '.join(lane.types), '%.0f' % L.length_km(lane.points()), ''))
        self.tree.bind('<<TreeviewSelect>>', lambda e: self.on_select())
        self._busy_sel = False
        opt = ttk.Frame(body)
        opt.pack(fill='x', pady=(10, 0))
        self.type_vars = {}
        for t in ('cargo', 'tanker', 'cruise'):
            self.type_vars[t] = tk.BooleanVar(value=True)
            ttk.Checkbutton(opt, text=t, variable=self.type_vars[t], command=self.on_select).pack(side='left', padx=(0, 10))
        self.parallel = tk.BooleanVar(value=False)
        ttk.Checkbutton(opt, text='Two parallel lanes per route (1 km either side)', variable=self.parallel,
                        command=self.on_select).pack(side='left', padx=(10, 0))
        self.info = ttk.Label(body, text='', style='Muted.TLabel')
        self.info.pack(anchor='w', pady=(8, 0))
        bar = ttk.Frame(body)
        bar.pack(fill='x', pady=(10, 0))
        ttk.Button(bar, text='Select all', command=self.select_all).pack(side='left')
        ttk.Button(bar, text='Clear', command=lambda: self.tree.selection_set(())).pack(side='left', padx=6)
        self.check_btn = ttk.Button(bar, text='Check against map tiles', command=self.check)
        self.check_btn.pack(side='left', padx=(12, 0))
        ttk.Button(bar, text='Close', command=self.destroy).pack(side='right')
        ttk.Button(bar, text='Add selected lanes', style='Accent.TButton', command=self.add).pack(side='right', padx=8)
        self.on_select()
        center_on(self, app)

    def select_all(self):
        self.tree.selection_set(list(self.lane_by_iid))

    def on_select(self):
        if getattr(self, '_busy_sel', False):
            return
        sel = list(self.tree.selection())
        extra = [c for g_ in sel if g_.startswith('g:') for c in self.tree.get_children(g_)]
        if extra:                                           # clicking a group selects its lanes
            self._busy_sel = True
            self.tree.selection_set([x for x in sel if not x.startswith('g:')] + extra)
            self._busy_sel = False
        lanes = self.chosen_lanes()
        n = sum(len(self.types_for(l)) * (2 if self.parallel.get() else 1) for l in lanes)
        self.info.configure(text='%d lane(s) selected -> %d route(s) will be added.' % (len(lanes), n))

    def chosen_lanes(self):
        return [self.lane_by_iid[i] for i in self.tree.selection() if i in self.lane_by_iid]

    def types_for(self, lane):
        return [t for t in lane.types if self.type_vars[t].get()]

    def add(self):
        lanes = self.chosen_lanes()
        if not lanes:
            messagebox.showinfo(APP_NAME, 'Select one or more lanes first.', parent=self)
            return
        new = []
        for lane in lanes:
            ts = self.types_for(lane)
            if ts:
                for typ, name, pts in self.L.lane_routes(lane, types=ts, parallel=self.parallel.get()):
                    new.append(core.Route(typ, name, pts))
        added, skipped = self.app.add_routes(new, 'shipping lanes')
        self.info.configure(text='Added %d route(s); %d already in the list. They are selected in the route list and shown on the map.'
                            % (len(added), skipped))

    def check(self):
        lanes = self.chosen_lanes() or list(self.lane_by_iid.values())
        if not HAVE_RENDER:
            messagebox.showinfo(APP_NAME, 'The map check needs Pillow: %s -m pip install pillow' % sys.executable, parent=self)
            return
        n = len(self.L.tiles_needed(lanes))
        if not messagebox.askyesno(APP_NAME, 'Checking %d lane(s) downloads up to %d OpenStreetMap tiles the first time (they are '
                                   'cached on disk afterwards).\n\nContinue?' % (len(lanes), n), parent=self):
            return
        fetch = core.make_tile_fetcher(OSM_TILES, 'osm')
        L = self.L

        def job():
            return {id(l): L.check_lane_on_tiles(l, fetch) for l in lanes}

        def done(res, err):
            if err:
                messagebox.showerror(APP_NAME, 'Map check failed: %s' % err, parent=self)
                return
            bad = 0
            for iid, lane in self.lane_by_iid.items():
                r = res.get(id(lane))
                if r is None:
                    continue
                if r['unknown'] > r['samples'] * 0.5:
                    txt = 'no map tiles'
                elif r['land']:
                    txt = 'LAND? %d pts (%.3f, %.3f)' % (r['land'], *r['land_points'][0])
                    bad += 1
                else:
                    txt = 'OK'
                self.tree.set(iid, 'check', txt)
            self.app.status('Map check done: %d lane(s) with suspected land.' % bad)
        self.app.run_bg(job, done, 'Checking lanes against map tiles...')


class OSMDialog(tk.Toplevel):
    """Download ferry/cruise routes from OpenStreetMap (Overpass) and merge them into the project."""
    DESCRIPTIONS = {
        'british-isles': 'UK, Ireland, Isle of Man, Channel Islands, Scilly, Orkney, Shetland, Hebrides + all crossings to the continent',
        'nw-europe': 'Everything above plus the continental coast from northern Spain to Denmark / west Sweden',
        'europe': 'All of Europe incl. Mediterranean and Baltic (large download, can take many minutes)',
        'world': 'Every ferry in OpenStreetMap (very large; the Overpass server may time out)',
        'custom': 'Your own box, entered as south,west,north,east (e.g. 49,-11,61.5,2)',
    }

    def __init__(self, app):
        super().__init__(app)
        import buildroutes
        self.bld = buildroutes
        self.app = app
        self.title('Build routes from OpenStreetMap')
        self.transient(app)
        self.configure(bg=BG)
        self.q = queue.Queue()
        self.busy = False
        body = ttk.Frame(self, padding=18)
        body.pack(fill='both', expand=True)
        ttk.Label(body, text='Region').grid(row=0, column=0, sticky='w', pady=4, padx=(0, 12))
        self.region = tk.StringVar(value='british-isles')
        cb = ttk.Combobox(body, textvariable=self.region, state='readonly', width=24,
                          values=sorted(buildroutes_regions(self.bld)) + ['custom'])
        cb.grid(row=0, column=1, sticky='w')
        cb.bind('<<ComboboxSelected>>', lambda e: self.on_region())
        self.desc = ttk.Label(body, text='', style='Muted.TLabel', wraplength=430, justify='left')
        self.desc.grid(row=1, column=0, columnspan=2, sticky='w', pady=(2, 8))
        ttk.Label(body, text='Custom box').grid(row=2, column=0, sticky='w', pady=4)
        self.bbox = tk.StringVar(value='49,-11,61.5,2')
        self.bbox_entry = ttk.Entry(body, textvariable=self.bbox, width=30, state='disabled')
        self.bbox_entry.grid(row=2, column=1, sticky='w')
        self.cache = regions.cache_path(self.region.get())
        self.new_region = tk.BooleanVar(value=False)
        ttk.Checkbutton(body, text='Create a new saved region (instead of adding to active region)', variable=self.new_region).grid(row=7,column=0,columnspan=2,sticky='w')
        self.offline = tk.BooleanVar(value=False)
        self.off_cb = ttk.Checkbutton(body, text='Re-use the last download instead of querying the server',
                                      variable=self.offline)
        self.off_cb.grid(row=3, column=0, columnspan=2, sticky='w', pady=(8, 0))
        if not self.cache.exists():
            self.off_cb.state(['disabled'])
        self.log = tk.Text(body, height=9, width=64, bg=PANEL, relief='flat', state='disabled', wrap='word',
                           highlightthickness=1, highlightbackground=LINE)
        self.log.grid(row=4, column=0, columnspan=2, sticky='ew', pady=(12, 6))
        self.pb = ttk.Progressbar(body, mode='indeterminate')
        self.pb.grid(row=5, column=0, columnspan=2, sticky='ew')
        bar = ttk.Frame(body)
        bar.grid(row=6, column=0, columnspan=2, sticky='e', pady=(14, 0))
        ttk.Button(bar, text='Close', command=lambda: None if self.busy else self.destroy()).pack(side='right', padx=(8, 0))
        self.go = ttk.Button(bar, text='Download and add routes', style='Accent.TButton', command=self.start)
        self.go.pack(side='right')
        self.on_region()
        center_on(self, app)

    def on_region(self):
        r = self.region.get()
        self.desc.configure(text=self.DESCRIPTIONS.get(r, ''))
        self.bbox_entry.configure(state='normal' if r == 'custom' else 'disabled')
        self.offline.set(False)
        self.cache = regions.cache_path(r)
        self.off_cb.state(['!disabled'] if r == 'custom' or self.cache.exists() else ['disabled'])

    def say(self, msg):
        try:
            self.log.configure(state='normal')
            self.log.insert('end', msg + '\n')
            self.log.see('end')
            self.log.configure(state='disabled')
        except tk.TclError:
            pass

    def start(self):
        if self.busy:
            return
        bbox = None
        if self.region.get() == 'custom':
            try:
                bbox = tuple(float(v) for v in self.bbox.get().split(','))
                assert len(bbox) == 4
            except (ValueError, AssertionError):
                messagebox.showerror(APP_NAME, 'Enter the box as four numbers: south,west,north,east', parent=self)
                return
        core.APP_DIR.mkdir(parents=True, exist_ok=True)
        region, offline = self.region.get(), self.offline.get()
        self.cache = regions.cache_path(region,bbox)
        osm_file = str(self.cache)
        if offline and not self.cache.is_file():
            messagebox.showerror(APP_NAME,'No cached download for this region / bounding box.',parent=self); return
        self.create_region = self.new_region.get()
        self.download_region = region
        self.protocol('WM_DELETE_WINDOW', lambda: None)
        self.busy = True
        self.go.state(['disabled'])
        self.pb.start(12)

        def work():
            try:
                kw = dict(bbox=bbox, offline=offline, osm_file=osm_file, log=lambda m: self.q.put(('log', m)))
                if region != 'custom':
                    kw['region'] = region
                self.q.put(('done', self.bld.run(**kw)))
            except Exception as e:                     # shown in the log, not fatal
                self.q.put(('error', e))
        threading.Thread(target=work, daemon=True).start()
        self.after(150, self.poll)

    def poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == 'log':
                    self.say(val)
                elif kind == 'error':
                    self.finish()
                    self.say('FAILED: %s' % val)
                    return
                else:
                    routes, datadate, stats = val
                    self.finish()
                    new = [core.Route(t, n, pts) for t, n, pts in routes]
                    if self.create_region:
                        try:
                            if (self.app.dirty or (self.app.routes and not regions.active())) and not self.app.cmd_save(): return
                            name = simpledialog.askstring(APP_NAME,'New region name:',initialvalue=self.download_region,parent=self)
                            if not name: return
                            db = regions.create(name,new,core.DEFAULT_HEADER+['# OSM region: '+self.download_region, '# OSM data date: '+str(datadate)])
                            regions.switch(db)
                            self.app.load_path(str(ws.ROOT/'routes.txt'))
                            self.say('Created region: '+name)
                        except Exception as e: self.say('FAILED: '+str(e))
                        return
                    added, skipped = self.app.add_routes(new, 'OpenStreetMap')
                    self.say('Added %d routes (%d already present or too short).' % (len(added), skipped))
                    return
        except queue.Empty:
            pass
        except tk.TclError:
            return
        self.after(150, self.poll)

    def finish(self):
        self.busy = False
        self.protocol('WM_DELETE_WINDOW', self.destroy)
        try:
            self.pb.stop()
            self.go.state(['!disabled'])
            if self.cache.exists():
                self.off_cb.state(['!disabled'])
        except tk.TclError:
            pass


def buildroutes_regions(bld):
    return list(bld.REGIONS)


# ---------------------------------------------------------------------------------------------------------
# Vessels tab
# ---------------------------------------------------------------------------------------------------------
class VesselTab(ttk.Frame):
    HULL = '#b4c3d8'

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.settings = app.settings
        self.vessels = core.default_vessels()
        for u in self.settings.get('user_vessels', []):
            if u.get('path') and not core.is_wake_resource(u['path']):
                self.vessels.append(core.Vessel(u.get('type', 'ped/sml'), os.path.basename(u['path']), 'User', u['path']))
        self.index, self.libmap, self.libs = {}, {}, []
        self.mesh = None
        self.cur = None
        self.yaw, self.pitch, self.zoom = 0.9, 0.38, 1.0
        self._drag = None
        self.spin = tk.BooleanVar(value=False)
        self.flip_tex = tk.BooleanVar(value=False)
        self.spin.trace_add('write', lambda *a: None if self.spin.get() else self.schedule_full())
        self.tex = None
        self._photo = None
        self._full_job = None
        self._fast_job = None

        paned = ttk.PanedWindow(self, orient='horizontal')
        paned.pack(fill='both', expand=True)
        left = ttk.Frame(paned, padding=(10, 10, 6, 10))
        right = ttk.Frame(paned, padding=(6, 10, 10, 10))
        paned.add(left, weight=50)
        paned.add(right, weight=50)
        self.vessel_paned = paned
        self._sash_placed = False

        ttk.Label(left, text='Vessels known to SeaTraffic', font=('TkDefaultFont', 11, 'bold')).pack(anchor='w')
        ttk.Label(left, text='SeaTraffic picks a model of the route\'s type for each ship. "Routes" = how many routes in your '
                  'list use that type.', style='Muted.TLabel', wraplength=420, justify='left').pack(anchor='w', pady=(0, 6))
        self.assigned_only = tk.BooleanVar(value=False)
        self.assignment_status = ttk.Label(left, text='Select a route', wraplength=420)
        self.assignment_status.pack(anchor='w')
        ttk.Checkbutton(left, text='Assigned vessels only', variable=self.assigned_only, command=self.sync_route).pack(anchor='w')
        self.catalogue_by_uid = {}
        self.assigned_uids = set()
        wrap = ttk.Frame(left)
        wrap.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(wrap, columns=('type', 'model', 'source', 'status', 'routes'), show='headings',
                                 selectmode='browse')
        for col, txt, w in (('type', 'Type', 64), ('model', 'Model', 240), ('source', 'Source', 100),
                            ('status', 'On disk', 72), ('routes', 'Routes', 64)):
            self.tree.heading(col, text=txt)
            self.tree.column(col, width=w, minwidth=110 if col == 'model' else w,
                             anchor='w', stretch=(col == 'model'))
        sb = ttk.Scrollbar(wrap, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        for t in core.SHIP_TYPES:
            self.tree.tag_configure(t.token, foreground=t.colour)
        self.tree.bind('<<TreeviewSelect>>', lambda e: self.on_select())

        bar = ttk.Frame(left)
        bar.pack(fill='x', pady=(8, 0))
        ttk.Button(bar, text='Locate folders...', command=self.locate).pack(side='left')
        ttk.Button(bar, text='Add vessel...', style='Accent.TButton', command=self.add_vessel).pack(side='left', padx=6)
        ttk.Button(bar, text='Remove', command=self.remove).pack(side='left')
        ttk.Button(left, text='Create new vessel with livery...', style='Accent.TButton', command=self.create_vessel).pack(
            fill='x', pady=(8, 0))
        ttk.Button(left, text='Export library.txt for my vessels...', command=self.export_library).pack(
            fill='x', pady=(6, 0))

        self.info = ttk.Label(right, text='Select a vessel', style='Info.TLabel', justify='left', wraplength=520)
        self.info.pack(fill='x')
        self.canvas = tk.Canvas(right, bg='#cfdbea', highlightthickness=1, highlightbackground=LINE, cursor='fleur')
        self.canvas.pack(fill='both', expand=True, pady=(8, 0))
        tools = ttk.Frame(right)
        tools.pack(fill='x', pady=(6, 0))
        ttk.Checkbutton(tools, text='Auto-rotate', variable=self.spin).pack(side='left')
        ttk.Button(tools, text='Reset view', command=self.reset_view).pack(side='left', padx=8)
        ttk.Checkbutton(tools, text='Flip texture', variable=self.flip_tex, command=self.redraw).pack(side='left')
        ttk.Button(tools, text='Save PNG...', style='Accent.TButton', command=self.save_png).pack(side='right')
        c = self.canvas
        c.bind('<ButtonPress-1>', self.drag_start)
        c.bind('<B1-Motion>', self.drag_move)
        c.bind('<ButtonRelease-1>', self.drag_end)
        c.bind('<MouseWheel>', lambda e: self.zoom_by(1.1 if e.delta > 0 else 1 / 1.1))
        c.bind('<Button-4>', lambda e: self.zoom_by(1.1))
        c.bind('<Button-5>', lambda e: self.zoom_by(1 / 1.1))
        c.bind('<Configure>', lambda e: self.schedule_full())

        self.refresh()
        dirs = self.settings.get('vessel_dirs', [])
        if dirs:
            self.scan(dirs)
        self.after(80, self.tick)

    # -- list ------------------------------------------------------------------------------------------------
    def refresh(self, select=None):
        self.tree.delete(*self.tree.get_children())
        order = {t: i for i, t in enumerate(core.TYPE_TOKENS)}
        counts = self.route_counts()
        for v in sorted(self.vessels, key=lambda v: order.get(v.type, 99)):
            if self.assigned_only.get() and v.uid not in self.assigned_uids:
                continue
            self.tree.insert('', 'end', iid=str(v.uid), tags=(v.type,),
                             values=(v.type, os.path.basename(v.ref), v.source, 'yes' if v.path else 'no', counts.get(v.type, 0)))
        if select is not None and self.tree.exists(str(select)):
            self.tree.selection_set(str(select))
            self.tree.see(str(select))

    def place_sash(self):
        if not self._sash_placed and self.vessel_paned.winfo_ismapped() and self.vessel_paned.winfo_width() > 100:
            self.vessel_paned.sashpos(0, int(self.vessel_paned.winfo_width()*0.50))
            self._sash_placed = True

    def sync_route(self):
        routes = self.app.selected_routes()
        route = routes[0] if len(routes) == 1 else None
        db = core.metadata(self.app.header, 'database_id')
        ships = ws.rows('ships.csv')
        assignments = ws.rows('route_assignments.csv')
        ids = {a['ship_id'] for a in assignments if route and a['route_id'] == route.route_id
               and a['database_id'] == db and a['enabled'] == '1'}
        self.catalogue_by_uid = {}
        self.assigned_uids = set()
        for row in ships:
            path = ws.ROOT / row['model']
            if core.is_wake_resource(path):
                continue
            candidates = [v for v in self.vessels if v.type == row['category'] and
                          os.path.basename(v.path or v.ref).lower() == path.name.lower()]
            v = next((v for v in candidates if v.path and os.path.abspath(v.path) == str(path)), None)
            if v is None:
                v = candidates[0] if candidates else core.Vessel(row['category'], path.name, 'Catalogue')
                if not candidates:
                    self.vessels.append(v)
            if path.is_file():
                v.path = str(path)
            self.catalogue_by_uid[v.uid] = row
            if row['ship_id'] in ids and row.get('enabled') != '0':
                self.assigned_uids.add(v.uid)
        blocked = sorted(ids - {r['ship_id'] for r in ships if r['enabled']=='1'})
        self.assignment_status.configure(text=(route.name + ': ' +
            ('Blocked assignment — enable catalogue vessel(s): '+', '.join(blocked) if blocked else
            ('%d enabled assigned vessel(s)' % len(self.assigned_uids) if self.assigned_uids else
             'Automatic selection (no enabled registered assignments)'))) if route else 'Select one route')
        keep = self.selected()
        target = next((v.uid for v in self.vessels if v.uid in self.assigned_uids), None)
        if keep and keep.uid in self.assigned_uids:
            target = keep.uid
        self.refresh(select=target)
        if target is not None:
            self.on_select()
        else:
            self.cur = self.mesh = self.tex = None
            self.info.configure(text='No assigned vessel preview. Select a model to browse.')
            self.redraw()

    def route_counts(self):
        counts = {}
        for r in self.app.routes:
            counts[r.type] = counts.get(r.type, 0) + 1
        return counts

    def update_counts(self):
        """Refresh the Routes column when the route list changes (without rebuilding the list)."""
        counts = self.route_counts()
        for v in self.vessels:
            if self.tree.exists(str(v.uid)):
                self.tree.set(str(v.uid), 'routes', counts.get(v.type, 0))
        if self.cur and self.cur.uid not in self.catalogue_by_uid:
            self.on_select_info_only()

    def selected(self):
        sel = self.tree.selection()
        return next((v for v in self.vessels if str(v.uid) == sel[0]), None) if sel else None

    def on_select(self):
        v = self.selected()
        self.cur, self.mesh, self.tex = v, None, None
        if not v:
            self.redraw()
            return
        t = core.TYPE_BY_TOKEN.get(v.type)
        n_routes = self.route_counts().get(v.type, 0)
        lines = ['%s  (%s)' % (os.path.basename(v.ref), t.label if t else v.type),
                 'SeaTraffic sails this type at about %.0f kn and treats it as roughly %d m long.' %
                 (t.speed * core.MS_TO_KNOTS, 2 * t.semilen) if t else '',
                 ('Used by %d route(s) of type %s in your list.' % (n_routes, v.type)) if n_routes else
                 ('No routes of type %s in your list yet, so this vessel will not sail until you add some '
                  '(draw them or import a KMZ).' % v.type)]
        row = self.catalogue_by_uid.get(v.uid)
        if row:
            lines = [row['name'] + ' / ' + row['ship_id'],
                     'Catalogue: %s kn | length %s m | beam %s m' % (row['speed_knots'], row['length_m'], row['beam_m']),
                     'Assigned to selected route' if v.uid in self.assigned_uids else 'Registered vessel']
        if v.dups:
            lines.append('%d other copy/copies of this model were found on disk; showing the one under Resources/plugins '
                         'when available.' % v.dups)
        if v.path and os.path.isfile(v.path):
            try:
                self.mesh = core.load_obj8(v.path)
                m = self.mesh
                lines.append('Model: %.1f x %.1f x %.1f m (X x Y x Z), %s triangles (full mesh)' % (
                    m.dims[0], m.dims[1], m.dims[2], format(m.total_faces, ',')))
                lines.append(v.path)
                lines.append(self.load_texture_for(m))
            except Exception as e:
                lines.append('Cannot preview: %s' % e)
        else:
            if '/' in v.ref:
                lines.append('SeaTraffic asks for the library path "%s".' % v.ref)
                if self.libs:
                    lines.append('Read %d library.txt file(s) (%d paths) but nothing matched - is that OpenSceneryX version '
                                 'installed under the folder you chose?' % (len(self.libs), len(self.libmap)))
                else:
                    lines.append('No library.txt was found in or above the folders you chose. Use "Locate folders..." and '
                                 'pick the OpenSceneryX folder itself (the one that contains library.txt).')
            else:
                lines.append('Not found on disk - use "Locate folders..." and pick your SeaTraffic plugin folder.')
        self.info.configure(text='\n'.join(l for l in lines if l))
        self.reset_view()

    def on_select_info_only(self):
        """Re-run the text part of on_select without reloading the mesh."""
        v = self.cur
        if not v:
            return
        n = self.route_counts().get(v.type, 0)
        text = self.info.cget('text').split('\n')
        text = [l for l in text if not l.startswith('Used by ') and not l.startswith('No routes of type')]
        line = ('Used by %d route(s) of type %s in your list.' % (n, v.type)) if n else \
               ('No routes of type %s in your list yet, so this vessel will not sail until you add some '
                '(draw them or import a KMZ).' % v.type)
        text.insert(min(2, len(text)), line)
        self.info.configure(text='\n'.join(text))

    def load_texture_for(self, m):
        self.tex = None
        if not m.tex_name:
            return 'The model has no texture.'
        if not HAVE_RENDER:
            return ('Texture %s: the colour preview needs %s, which is not installed for this Python.\n'
                    'Run:  %s -m pip install %s\n(Debian/Ubuntu alternative: sudo apt install python3-%s)' % (
                        m.tex_name, RENDER_MISSING, sys.executable, RENDER_MISSING,
                        'numpy' if RENDER_MISSING == 'numpy' else 'pil'))
        if not m.tex_path:
            return 'Texture "%s" was not found next to the model (looked for .png and .dds, any letter case).' % m.tex_name
        try:
            self.tex = core.load_texture(m.tex_path)
            h, w = self.tex.pixels.shape[:2]
            note = ''
            if m.tex_path.lower().endswith('.dds'):             # DDS row order varies: pick the one that hits real colour
                self.tex.flip = core.guess_dds_flip(m, self.tex)
                note = '  [DDS orientation auto-detected: %s]' % ('top-first' if self.tex.flip else 'bottom-first')
            return 'Texture: %s (%d x %d)%s' % (os.path.basename(m.tex_path), w, h, note)
        except Exception as e:
            return 'Texture %s could not be read: %s' % (os.path.basename(m.tex_path), e)

    # -- scanning / adding -----------------------------------------------------------------------------------
    def locate(self):
        d = filedialog.askdirectory(parent=self, title='Folder with models: SeaTraffic plugin folder, or the OpenSceneryX folder (contains library.txt)',
                                    initialdir=self.settings.get('last_vessel_dir') or os.path.expanduser('~'))
        if not d:
            return
        dirs = self.settings.setdefault('vessel_dirs', [])
        if d not in dirs:
            dirs.append(d)
        self.settings['last_vessel_dir'] = d
        core.save_settings(self.settings)
        self.scan(dirs)

    def scan(self, dirs):
        self.app.status('Scanning %d folder(s) for .obj models and library.txt files...' % len(dirs))
        q = queue.Queue()

        def work():
            q.put(core.scan_folders([d for d in dirs if os.path.isdir(d)]))
        threading.Thread(target=work, daemon=True).start()

        def poll():
            try:
                res = q.get_nowait()
            except queue.Empty:
                self.after(200, poll)
                return
            self.apply_scan(res)
        poll()

    def apply_scan(self, res):
        """res = (idx, libmap, library_files) from core.scan_folders"""
        self.index, self.libmap, self.libs = res
        self.vessels = [v for v in self.vessels if v.variant_of is None and not core.is_wake_resource(v.path or v.ref)]       # drop old extra variants and wake resources
        extras = []
        for v in self.vessels:
            if v.source == 'User':
                continue
            cands = core.find_candidates(v, self.index, self.libmap)
            if '/' not in v.ref:
                # a plain model name found in several places = duplicate copies (e.g. your project folder AND X-Plane),
                # not variants: show it once, preferring the copy X-Plane actually loads
                cands.sort(key=lambda p: 0 if 'resources/plugins' in p.replace('\\', '/').lower() else 1)
                v.dups = max(0, len(cands) - 1)
                cands = cands[:1]
            v.path = cands[0] if cands else None
            for k, p in enumerate(cands[1:12], 2):          # library paths with several models: list each one
                extras.append(core.Vessel(v.type, '%s [%d]' % (v.ref, k), v.source, p, variant_of=v.uid))
        self.vessels.extend(extras)
        have = {(os.path.basename(v.path).lower(), v.type) for v in self.vessels if v.source == 'User' and v.path}
        known = {os.path.abspath(v.path) for v in self.vessels if v.path}
        adopted = 0
        for p, typ in core.adopt_generated(self.index):         # ships made by the ship builder, found in the scanned folders
            key = (os.path.basename(p).lower(), typ)
            if os.path.abspath(p) in known or key in have:
                continue
            self.vessels.append(core.Vessel(typ, os.path.basename(p), 'User', p))
            have.add(key)
            adopted += 1
        if adopted:
            self.save_user_vessels()
        found = sum(1 for v in self.vessels if v.path)
        self.app.status('Found %d of %d vessel models on disk (%d library.txt file(s) read, %d library paths)%s.' % (
            found, len(self.vessels), len(self.libs), len(self.libmap),
            '; added %d ship(s) from the ship builder' % adopted if adopted else ''))
        keep = self.cur.uid if self.cur else None
        self.refresh(select=keep)
        self.sync_route()

    def add_vessel(self):
        from seatraffic_vessel_picker import choose_models, catalogue_index, model_choice
        files = choose_models(self, initialdir=self.settings.get('last_vessel_dir') or ws.ROOT / 'ships')
        if not files:
            return
        files = [p for p in files if not core.is_wake_resource(p)]
        if not files:
            messagebox.showinfo(APP_NAME, 'Wake objects are supporting resources, not vessel models.', parent=self)
            return
        self.settings['last_vessel_dir'] = os.path.dirname(files[0])
        index = catalogue_index(ws.rows('ships.csv'), ws.ROOT)
        guesses = {p: model_choice(p,index).category for p in files}  # catalogue classification takes priority
        unknown = [p for p in files if not guesses[p]]
        chosen = None
        if unknown:
            dlg = FormDialog(self.app, 'Add vessels', message='Which SeaTraffic vessel type should %s be used for?%s' % (
                os.path.basename(unknown[0]) if len(unknown) == 1 else 'these %d models' % len(unknown),
                '' if len(unknown) == len(files) else '\n(The other %d were recognised from their names.)' % (len(files) - len(unknown))),
                ask_name=False, type_token=self.cur.type if self.cur else 'ped/sml')
            self.app.wait_window(dlg)
            if not dlg.result:
                return
            chosen = dlg.result['type']
        added, last = 0, None
        for p in files:
            typ = guesses[p] or chosen
            ex = next((e for e in self.vessels if e.source == 'User' and e.path and os.path.abspath(e.path) == os.path.abspath(p)), None)
            if ex:
                last = ex
                continue
            last = core.Vessel(typ, os.path.basename(p), 'User', p)
            self.vessels.append(last)
            added += 1
        self.save_user_vessels()
        self.refresh(select=last.uid)
        self.app.status('Added %d vessel(s); %d already in the list.' % (added, len(files) - added))

    def create_vessel(self):
        try:
            ShipBuilderDialog(self)
        except ImportError as e:
            messagebox.showerror(APP_NAME, 'The ship builder needs seatraffic_shipgen.py (same folder) and Pillow.\n\n%s' % e,
                                 parent=self)

    def add_generated(self, obj_path, st_type):
        """Add a vessel created by the ship builder to the user list and select it."""
        for ex in self.vessels:
            if ex.source == 'User' and ex.path and os.path.abspath(ex.path) == os.path.abspath(obj_path):
                ex.type = st_type
                self.save_user_vessels()
                self.refresh(select=ex.uid)
                self.tree.selection_set(str(ex.uid))
                return ex
        v = core.Vessel(st_type, os.path.basename(obj_path), 'User', obj_path)
        self.vessels.append(v)
        self.save_user_vessels()
        self.refresh(select=v.uid)
        self.tree.selection_set(str(v.uid))
        if messagebox.askyesno(APP_NAME, 'Register this generated vessel in the plugin catalogue?', parent=self):
            dep.catalogue(self.app, obj_path, st_type)
        return v

    def remove(self):
        v = self.selected()
        if not v:
            return
        if v.source != 'User':
            messagebox.showinfo(APP_NAME, 'Built-in vessels belong to SeaTraffic and cannot be removed here.', parent=self)
            return
        self.vessels.remove(v)
        self.save_user_vessels()
        self.cur = self.mesh = None
        self.refresh()
        self.redraw()

    def save_user_vessels(self):
        self.settings['user_vessels'] = [{'type': v.type, 'path': v.path} for v in self.vessels if v.source == 'User']
        core.save_settings(self.settings)

    def export_library(self):
        user = [v for v in self.vessels if v.source == 'User' and v.path]
        if not user:
            messagebox.showinfo(APP_NAME, 'Add at least one vessel first.', parent=self)
            return
        p = filedialog.asksaveasfilename(parent=self, title='Save library.txt (put it in your scenery package)',
                                         initialfile='library.txt', defaultextension='.txt',
                                         filetypes=[('X-Plane library', 'library.txt'), ('Text', '*.txt')])
        if not p:
            return
        txt = simpledialog.askstring(APP_NAME, 'Optional region the models apply to, as west,south,east,north.\n'
                                     'Leave blank to apply everywhere.', parent=self)
        region = None
        if txt and txt.strip():
            try:
                region = tuple(float(x) for x in txt.split(','))
                assert len(region) == 4
            except (ValueError, AssertionError):
                messagebox.showerror(APP_NAME, 'Region must be four numbers: west,south,east,north', parent=self)
                return
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(core.make_library_txt([(v.type, v.path) for v in user], os.path.dirname(p), region))
        messagebox.showinfo(APP_NAME, 'Wrote %d EXPORT_EXTEND line(s) to\n%s\n\nPaths are relative to that folder, so '
                            'keep the .obj files (and textures) with it.' % (len(user), p), parent=self)

    def save_png(self):
        if not self.mesh or not self.cur:
            messagebox.showinfo(APP_NAME, 'Select a vessel with a preview first.', parent=self)
            return
        if not HAVE_RENDER:
            messagebox.showinfo(APP_NAME, 'Saving images needs numpy: %s -m pip install numpy' % sys.executable, parent=self)
            return
        w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
        dlg = ExportDialog(self.app, 'Save vessel image',
                           scales=[('Current size  (%d x %d)' % (w, h), 1), ('2x  (%d x %d)' % (2 * w, 2 * h), 2),
                                   ('3x  (%d x %d)' % (3 * w, 3 * h), 3)],
                           checks=[('transparent', 'Transparent background (good for icons)', False)],
                           message='Saves exactly the view you see now (angle, zoom, texture flip) at high quality.')
        self.app.wait_window(dlg)
        if not dlg.result:
            return
        name = safe_name(os.path.splitext(os.path.basename(self.cur.ref))[0] + '_' + self.cur.type, 'vessel')
        p = filedialog.asksaveasfilename(parent=self, title='Save vessel image', defaultextension='.png',
                                         initialfile=name + '.png', filetypes=[('PNG image', '*.png')],
                                         initialdir=self.settings.get('last_image_dir') or os.path.expanduser('~'))
        if not p:
            return
        self.settings['last_image_dir'] = os.path.dirname(p)
        core.save_settings(self.settings)
        mesh, tex, yaw, pitch, zoom = self.mesh, self.tex, self.yaw, self.pitch, self.zoom
        flip = (not tex.flip) if (tex is not None and self.flip_tex.get()) else None
        sc, tr = dlg.result['scale'], dlg.result['transparent']

        def job():
            core.render_hq(mesh, tex, yaw, pitch, w * sc, h * sc, zoom, flip=flip, transparent=tr).save(p, 'PNG')
            return p

        def done(res, err):
            if err:
                messagebox.showerror(APP_NAME, 'Could not save the image:\n%s' % err, parent=self)
            else:
                self.app.status('Saved %d x %d image to %s' % (w * sc, h * sc, res))
        self.app.run_bg(job, done, 'Rendering image...')

    # -- 3D preview ------------------------------------------------------------------------------------------
    def reset_view(self):
        self.yaw, self.pitch, self.zoom = 0.9, 0.38, 1.0
        self.redraw()

    def drag_start(self, e):
        self._drag = (e.x, e.y)

    def drag_move(self, e):
        if self._drag:
            dx, dy = e.x - self._drag[0], e.y - self._drag[1]
            self.yaw += dx * 0.01
            self.pitch = max(-1.5, min(1.5, self.pitch + dy * 0.01))
            self._drag = (e.x, e.y)
            self.request_fast()

    def drag_end(self, e):
        self._drag = None
        self.schedule_full()

    def zoom_by(self, f):
        self.zoom = max(0.2, min(6.0, self.zoom * f))
        self.request_fast()
        self.schedule_full()

    def request_fast(self):
        # Coalesce busy input events. The full triangle set is retained at
        # half pixel resolution; no random holes while turning the vessel.
        if self._fast_job is None:
            self._fast_job = self.after(15, self._draw_fast)

    def _draw_fast(self):
        self._fast_job = None
        self.redraw(fast=True)

    def schedule_full(self):
        if self._full_job is not None:
            self.after_cancel(self._full_job)
        self._full_job = self.after(180, self._draw_full)

    def _draw_full(self):
        self._full_job = None
        self.redraw()

    def tick(self):
        if self.spin.get() and self.mesh and self.winfo_viewable():
            self.yaw += 0.04
            self.request_fast()
        self.after(70, self.tick)

    def redraw(self, fast=False):
        if not fast:
            for attr in ('_fast_job', '_full_job'):
                job = getattr(self, attr)
                if job is not None:
                    self.after_cancel(job)
                    setattr(self, attr, None)
        c = self.canvas
        c.delete('all')
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 20:
            return
        if not self.mesh:
            msg = 'Select a vessel to preview it' if not self.cur else 'No preview available'
            c.create_text(w / 2, h / 2, text=msg, fill='#5b6b85', font=('TkDefaultFont', 12))
            return
        c.create_text(8, h - 6, anchor='sw', text='Drag to rotate - scroll to zoom', fill='#6b7790', tags='hint')
        if HAVE_RENDER:
            try:
                kw = dict(scale=0.5) if fast else {}
                if self.tex is not None and self.flip_tex.get():
                    kw['flip'] = not self.tex.flip                  # manual override if a texture looks upside down
                img = core.render_image(self.mesh, self.tex, self.yaw, self.pitch, w, h, self.zoom, **kw)
                buf = io.BytesIO()
                img.save(buf, 'PNG', compress_level=1)
                self._photo = tk.PhotoImage(master=c, data=base64.b64encode(buf.getvalue()))   # Tk reads PNG natively
                # (keep the reference in self._photo or Tk drops the image)
                c.create_image(0, 0, anchor='nw', image=self._photo)
                c.tag_raise('hint')
                return
            except Exception as e:                              # fall back to plain shaded polygons
                self.app.status('Textured preview failed (%s) - showing plain shading.' % e)
        for shade, pts in core.project_mesh(self.mesh, self.yaw, self.pitch, w, h, self.zoom):
            col = core.shade_colour(self.HULL, shade)
            c.create_polygon(pts, fill=col, outline=col)
        c.tag_raise('hint')


# ---------------------------------------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------------------------------------
class App(tk.Tk):

    def __init__(self):
        super().__init__()
        self.settings = core.load_settings()
        self.fam = setup_style(self)
        self.title(APP_NAME)
        self.geometry('%dx%d' % (min(1800, self.winfo_screenwidth()-40), min(1000, self.winfo_screenheight()-90)))
        self.minsize(1100, 660)
        self.routes, self.header, self.path, self.dirty = [], [], None, False
        self.visible = []
        self._overview_index = []
        self._overview_pending = None
        self._filtered_routes = []
        self._area_routes = []
        self._area_list_key = None
        self._geo_cache = None
        self._last_browse_map = None
        self._active_map_widget = None
        self._route_lengths = {}
        self.scope_var = tk.StringVar(value='Visible map area')
        self.sort_col, self.sort_rev = 'name', False
        self.draw_mode, self.draw_pts = False, []
        self.maps = []
        self.map_specs = []
        self._map_job = self._refresh_job = None
        self._backed_up = set()
        self.skip_dups = tk.BooleanVar(value=True)
        self.last_type = 'ped/sml'
        self.status_var = tk.StringVar(value='Ready')
        self.file_var = tk.StringVar(value='No file open')
        self.count_var = tk.StringVar()

        self.build_menu()
        self.build_header()
        self.build_toolbar()
        self.build_installed_indicator()
        self.build_body()
        self.build_statusbar()
        self.bind_shortcuts()
        self.protocol('WM_DELETE_WINDOW', self.on_close)
        self.after(150, self.place_sash)
        self.after(250, self.watch_map_view)
        last = str(ws.ROOT / 'routes.txt')
        if last and os.path.isfile(last):
            self.load_path(last)
        self.refresh_installed_region()

    def place_sash(self):
        try:
            self.paned.sashpos(0, int(self.paned.winfo_width()*0.28))
            self.vessel_tab.place_sash()
        except tk.TclError:
            pass

    # -- UI construction -------------------------------------------------------------------------------------
    def build_menu(self):
        m = tk.Menu(self)
        menu = tk.Menu(m, tearoff=0)
        menu.add_command(label='New Workspace...', accelerator='Ctrl+N', command=self.new_workspace)
        menu.add_command(label='Open Workspace...', command=self.region_dialog)
        menu.add_command(label='Open routes.txt...', accelerator='Ctrl+O', command=self.cmd_open)
        menu.add_command(label='Save', accelerator='Ctrl+S', command=self.cmd_save)
        menu.add_command(label='Save As...', accelerator='Ctrl+Shift+S', command=lambda: self.cmd_save(True))
        menu.add_separator()
        menu.add_command(label='Quit', command=self.on_close)
        m.add_cascade(label='File', menu=menu)
        menu = tk.Menu(m, tearoff=0)
        menu.add_command(label='Regional manager...', command=self.region_dialog)
        m.add_cascade(label='Regions', menu=menu)
        menu = tk.Menu(m, tearoff=0)
        menu.add_command(label='Build from OpenStreetMap...', command=self.cmd_osm)
        menu.add_command(label='Add shipping lanes (cargo / tanker / cruise)...', command=self.cmd_lanes)
        menu.add_command(label='Draw a new route', command=self.start_draw)
        menu.add_separator()
        menu.add_command(label='Edit selected...', command=self.cmd_edit)
        menu.add_command(label='Edit waypoints...', command=self.edit_waypoints)
        menu.add_command(label='Terminal at waypoint...', command=self.edit_terminal)
        menu.add_command(label='Vessel assignments...', command=self.edit_assignments)
        menu.add_command(label='Route settings...', command=self.edit_route_settings)
        menu.add_command(label='Reverse direction', command=self.cmd_reverse)
        menu.add_separator()
        menu.add_command(label='Select all shown', accelerator='Ctrl+A', command=self.select_all)
        menu.add_command(label='Delete selected', accelerator='Del', command=self.cmd_delete)
        m.add_cascade(label='Routes', menu=menu)
        menu = tk.Menu(m, tearoff=0)
        menu.add_command(label='Vessel catalogue...', command=lambda: dep.catalogue(self))
        menu.add_command(label='Vessel assignment report...', command=lambda: __import__('seatraffic_assignment_report').open_report(self))
        menu.add_command(label='Import new vessel models...', command=self.import_new_vessel_models)
        menu.add_command(label='Set incoming vessels folder...', command=lambda: __import__('seatraffic_model_import').choose_incoming_folder(self))
        menu.add_command(label='Import plugin vessel resources...', command=self.import_vessel_resources)
        menu.add_separator()
        menu.add_command(label='Vessel Lighting Manager...', command=self.edit_lighting)
        menu.add_command(label='Vessel Funnel & Smoke Editor...', command=lambda: __import__('seatraffic_smoke').open_manager(self))
        m.add_cascade(label='Vessels', menu=menu)
        menu = tk.Menu(m, tearoff=0)
        menu.add_command(label='Import TXT / KMZ / KML...', accelerator='Ctrl+I', command=self.cmd_import)
        menu.add_command(label='Export TXT / KMZ / KML...', accelerator='Ctrl+E', command=self.cmd_export)
        menu.add_separator()
        menu.add_command(label='Import plugin workspace...', command=self.import_workspace)
        menu.add_command(label='Open in Google Earth', command=self.cmd_google_earth)
        m.add_cascade(label='Import / Export', menu=menu)
        menu = tk.Menu(m, tearoff=0)
        menu.add_command(label='Validate plugin configuration...', command=self.cmd_validate_config)
        menu.add_command(label='Deploy / Install workspace...', command=self.deploy_workspace)
        menu.add_command(label='Deploy vessel resources only...', command=self.deploy_vessels)
        menu.add_command(label='Deploy route configuration only...', command=self.deploy_routes)
        menu.add_command(label='Visibility and tracking settings...', command=self.edit_visibility)
        menu.add_separator()
        menu.add_command(label='XP deployment history / Recovery...', command=lambda: dep.restore_dialog(self))
        m.add_cascade(label='Deployment', menu=menu)
        menu = tk.Menu(m, tearoff=0)
        from seatraffic_help import open_help, TOPICS
        menu.add_command(label='Quick Start Guide', command=lambda: open_help(self, 5))
        menu.add_command(label='Complete User and Technical Manual', command=lambda: open_help(self))
        menu.add_command(label='Animated Smoke and Fleet', command=lambda: __import__('seatraffic_help').open_v33_help(self))
        menu.add_command(label='Collision avoidance and tracking (v3.4)', command=lambda: __import__('seatraffic_help').open_v34_help(self))
        menu.add_command(label='Vessel integration and wakes (v3.5)', command=lambda: __import__('seatraffic_help').open_v35_help(self))
        menu.add_command(label='X-Plane vessel map symbols', command=lambda: __import__('seatraffic_help').open_v35_help(self, section='7. X-Plane map symbol key'))
        topics = tk.Menu(menu, tearoff=0)
        for label, page in TOPICS:
            topics.add_command(label=label, command=lambda n=page: open_help(self, n))
        menu.add_cascade(label='Configuration Help', menu=topics)
        menu.add_command(label='Default Settings Reference', command=lambda: open_help(self, 53))
        menu.add_command(label='Troubleshooting', command=lambda: open_help(self, 54))
        menu.add_separator()
        menu.add_command(label='About / data sources', command=self.cmd_about)
        m.add_cascade(label='Help', menu=menu)
        self.config(menu=m)

    def build_header(self):
        hd = ttk.Frame(self, style='Header.TFrame', padding=(18, 12))
        hd.pack(fill='x')
        ttk.Label(hd, text=APP_NAME, style='Title.TLabel').pack(side='left')
        ttk.Label(hd, textvariable=self.file_var, style='Sub.TLabel').pack(side='right')

    def build_toolbar(self):
        tb = ttk.Frame(self, padding=(10, 8, 10, 4))
        tb.pack(fill='x')
        def btn(text, cmd, style='Toolbar.TButton'):
            b = ttk.Button(tb, text=text, command=cmd, style=style)
            b.pack(side='left', padx=(0, 4))
            return b
        btn('Change region...', self.region_dialog)
        btn('Open', self.cmd_open)
        btn('Save', self.cmd_save, 'Accent.TButton')
        ttk.Separator(tb, orient='vertical').pack(side='left', fill='y', padx=8)
        btn('Import...', self.cmd_import)
        btn('Export...', self.cmd_export)
        ttk.Separator(tb, orient='vertical').pack(side='left', fill='y', padx=8)
        btn('Build from OpenStreetMap...', self.cmd_osm)
        btn('Shipping lanes...', self.cmd_lanes)
        self.draw_btn = btn('Draw route', self.start_draw)
        btn('Simulate route', self.simulate_route)
        btn('Edit waypoints', self.edit_waypoints)
        tb = ttk.Frame(self, padding=(10, 0, 10, 4))
        tb.pack(fill='x')
        btn('Open in Google Earth', self.cmd_google_earth)
        ttk.Separator(tb, orient='vertical').pack(side='left', fill='y', padx=8)
        btn('Terminal', self.edit_terminal)
        btn('Settings', self.edit_route_settings)
        ttk.Separator(tb, orient='vertical').pack(side='left', fill='y', padx=8)
        btn('Assignments', self.edit_assignments)
        self.deploy_btn = btn('Deploy workspace', self.deploy_workspace)

    def build_installed_indicator(self):
        self.installed_var = tk.StringVar(value='XP installed region: checking...')
        self.installed_path_var = tk.StringVar()
        bar = ttk.Frame(self, padding=(10, 2, 10, 4))
        bar.pack(fill='x')
        ttk.Label(bar, textvariable=self.installed_var,
                  font=('TkDefaultFont', 10, 'bold')).pack(anchor='w')
        ttk.Label(bar, textvariable=self.installed_path_var,
                  style='Muted.TLabel', wraplength=1050).pack(anchor='w')

    def refresh_installed_region(self, folder=None):
        # Read only: never import or change the active Studio workspace.
        target = Path(folder) if folder is not None else Path.home() / 'X-Plane 12/Resources/plugins/SeaTraffic'
        try:
            target = target.resolve()
            dep.target_check(target)
            if not (target / 'routes.txt').is_file():
                name = 'No routes.txt found'
            else:
                name = dep.region_description(target)
        except (OSError, ValueError, RuntimeError):
            name = 'Plugin configuration unavailable'
        self.installed_var.set('XP installed region (on disk): ' + name)
        self.installed_path_var.set('Inspected folder: ' + str(target))

    def build_body(self):
        self.paned = ttk.PanedWindow(self, orient='horizontal')
        self.paned.pack(fill='both', expand=True, padx=10, pady=(4, 0))
        left = ttk.Frame(self.paned, padding=(0, 0, 8, 0))
        right = ttk.Frame(self.paned)
        self.paned.add(left, weight=28)
        self.paned.add(right, weight=72)

        # ---- left: route list
        self.region_var = tk.StringVar(value="No region loaded")
        ttk.Label(left, textvariable=self.region_var, font=("TkDefaultFont", 12, "bold"), wraplength=350).pack(anchor="w", pady=(0, 6))
        top = ttk.Frame(left)
        top.pack(fill='x', pady=(0, 6))
        self.q_var = tk.StringVar()
        self.q_var.trace_add('write', lambda *a: self.schedule_refresh())
        e = ttk.Entry(top, textvariable=self.q_var)
        e.pack(side='left', fill='x', expand=True)
        ttk.Label(top, text='  search', style='Muted.TLabel').pack(side='left')
        self.type_var = tk.StringVar(value=ALL_TYPES)
        cb = ttk.Combobox(left, textvariable=self.type_var, state='readonly',
                          values=[ALL_TYPES] + core.TYPE_TOKENS)
        cb.pack(fill='x', pady=(0, 6))
        cb.bind('<<ComboboxSelected>>', lambda e: self.refresh_tree())

        ttk.Label(left, text='Show routes',
                  style='Muted.TLabel').pack(anchor='w')

        scope = ttk.Combobox(
            left,
            textvariable=self.scope_var,
            state='readonly',
            values=('Visible map area', 'All routes')
        )

        scope.pack(fill='x', pady=(0, 6))
        scope.bind('<<ComboboxSelected>>',
                   lambda e: self.change_route_scope())

        wrap = ttk.Frame(left)
        wrap.pack(fill='both', expand=True)
        self.tree = ttk.Treeview(wrap, columns=('type', 'name', 'pts', 'km'), show='headings', selectmode='extended')
        for col, txt, w, anc in (('type', 'Type', 70, 'w'), ('name', 'Route', 210, 'w'),
                                 ('pts', 'Pts', 44, 'e'), ('km', 'km', 56, 'e')):
            self.tree.heading(col, text=txt, command=lambda c=col: self.sort_by(c))
            self.tree.column(col, width=w, anchor=anc, stretch=(col == 'name'))
        sb = ttk.Scrollbar(wrap, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side='left', fill='both', expand=True)
        sb.pack(side='right', fill='y')
        for t in core.SHIP_TYPES:
            self.tree.tag_configure(t.token, foreground=t.colour)
        self.tree.bind('<<TreeviewSelect>>', lambda e: self.on_select())
        self.tree.bind('<Double-1>', lambda e: self.cmd_edit())
        self.tree.bind('<Delete>', lambda e: self.cmd_delete())
        for seq in ('<Button-3>', '<Button-2>', '<Control-Button-1>'):
            self.tree.bind(seq, self.popup)
        self.menu = tk.Menu(self, tearoff=0)
        self.menu.add_command(label='Edit...', command=self.cmd_edit)
        self.menu.add_command(label='Reverse direction', command=self.cmd_reverse)
        self.menu.add_command(label='Export selected...', command=self.cmd_export)
        self.menu.add_separator()
        self.menu.add_command(label='Delete', command=self.cmd_delete)

        self.sel_info = ttk.Label(left, text='No route selected', style='Info.TLabel', wraplength=410, justify='left')
        self.sel_info.pack(fill='x', pady=(8, 0))
        bar = ttk.Frame(left)
        bar.pack(fill='x', pady=(8, 0))
        ttk.Button(bar, text='Edit...', command=self.cmd_edit).pack(side='left')
        ttk.Button(bar, text='Reverse', command=self.cmd_reverse).pack(side='left', padx=6)
        ttk.Button(bar, text='Delete', command=self.cmd_delete).pack(side='left')
        ttk.Checkbutton(bar, text='skip duplicates on import', variable=self.skip_dups).pack(side='right')

        # ---- right: draw bar + notebook
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        self.draw_bar = ttk.Frame(right, padding=(10, 6))
        self.draw_label = ttk.Label(self.draw_bar, text='', style='Muted.TLabel')
        self.draw_label.pack(side='left')
        ttk.Button(self.draw_bar, text='Cancel', command=self.cancel_draw).pack(side='right')
        ttk.Button(self.draw_bar, text='Finish route', style='Accent.TButton', command=self.finish_draw).pack(
            side='right', padx=6)
        ttk.Button(self.draw_bar, text='Undo point', command=self.undo_point).pack(side='right')
        self.nb = ttk.Notebook(right)
        self.nb.grid(row=1, column=0, sticky='nsew')
        self.add_map_tab('  OpenStreetMap  ', OSM_TILES, '\u00a9 OpenStreetMap contributors')
        self.add_map_tab('  Satellite (Earth view)  ', SAT_TILES, 'Imagery \u00a9 Esri, Maxar, Earthstar Geographics')
        self.vessel_tab = VesselTab(self.nb, self)
        self.nb.add(self.vessel_tab, text='  Vessels  ')
        self.nb.bind('<<NotebookTabChanged>>', self.on_tab_changed)

    def on_tab_changed(self, event=None):
        if self.nb.select() == str(self.vessel_tab):
            self.vessel_tab.sync_route()
            self.after_idle(self.vessel_tab.place_sash)
            return

        try:
            idx = self.nb.index(self.nb.select())
        except tk.TclError:
            return

        if idx >= len(self.maps):
            return

        m = self.maps[idx]

        if m is None:
            return

        previous = self._active_map_widget

        if previous is not None and previous is not m:
            position = previous.get_position()
            zoom = previous.zoom

            # Avoid unnecessary redraw of the old
            # route overlays during repositioning.
            m.delete_all_path()
            self.clear_route_markers(m)

            m.set_zoom(zoom)
            m.set_position(*position)

        self._active_map_widget = m
        self._last_browse_map = m

        # Changing imagery must not refit the selection.
        self._preserve_map_view = m

        self._area_list_key = None
        self._overview_pending = None
        m._studio_view = None

        self.schedule_maps()

    def add_map_tab(self, title, tiles, credit):
        frame = ttk.Frame(self.nb)
        self.nb.add(frame, text=title)
        if tkintermapview is None:
            ttk.Label(frame, text='Map previews need the tkintermapview package.\n\n    pip install tkintermapview\n\n'
                      'then restart the app. Everything else works without it.', justify='left',
                      padding=30).pack(anchor='nw')
            self.maps.append(None)
            self.map_specs.append(None)
            return
        m = tkintermapview.TkinterMapView(frame, corner_radius=0)
        m.set_tile_server(tiles, max_zoom=18)
        m.set_position(54.0, -3.5)
        m.set_zoom(5)
        m.add_left_click_map_command(lambda coords, widget=m: self.on_map_click(coords, widget))
        m.pack(fill='both', expand=True)
        bar = ttk.Frame(frame)
        bar.pack(fill='x')
        idx = len(self.maps)
        ttk.Button(bar, text='Save map as PNG...', command=lambda: self.save_map_png(idx)).pack(side='left', padx=6, pady=4)
        ttk.Button(bar, text='Show area routes', command=self.clear_map_selection).pack(side='left', padx=6)
        ttk.Label(bar, text=credit, style='Muted.TLabel', padding=(6, 2)).pack(side='right')
        self.maps.append(m)
        self.map_specs.append((tiles, credit, 'osm' if tiles is OSM_TILES else 'esri'))

    def build_statusbar(self):
        sb = ttk.Frame(self, padding=(12, 5))
        sb.pack(fill='x', side='bottom')
        ttk.Label(sb, text='Workspace: '+str(ws.ROOT.resolve()), style='Muted.TLabel').pack(fill='x', anchor='w')
        line = ttk.Frame(sb)
        line.pack(fill='x')
        ttk.Label(line, textvariable=self.status_var, style='Muted.TLabel').pack(side='left')
        ttk.Label(line, textvariable=self.count_var, style='Muted.TLabel').pack(side='right')

    def bind_shortcuts(self):
        self.bind('<Control-n>', lambda e: self.new_workspace())
        self.bind('<Control-o>', lambda e: self.cmd_open())
        self.bind('<Control-s>', lambda e: self.cmd_save())
        self.bind('<Control-S>', lambda e: self.cmd_save(True))
        self.bind('<Control-i>', lambda e: self.cmd_import())
        self.bind('<Control-e>', lambda e: self.cmd_export())
        self.bind('<Control-a>', lambda e: self.select_all() if self.focus_get() is self.tree else None)
        self.bind('<Escape>', lambda e: self.cancel_draw() if self.draw_mode else None)
        self.bind('<Return>', lambda e: self.finish_draw() if self.draw_mode else None)

    # -- helpers ---------------------------------------------------------------------------------------------
    def status(self, msg):
        self.status_var.set(msg)

    def set_dirty(self, flag=True):
        self.dirty = flag
        name = os.path.basename(self.path) if self.path else 'untitled'
        self.file_var.set('%s%s' % (self.path or 'Unsaved project', '  (unsaved changes)' if flag else ''))
        self.update_region_display()

    def update_region_display(self):
        name = regions.label_for(core.metadata(self.header, 'database_id'))
        self.title('%s%s - %s' % ('*' if self.dirty else '', name, APP_NAME))
        self.region_var.set('%s — %s routes%s' % (name, format(len(self.routes), ','), ' (unsaved)' if self.dirty else ''))
        self.deploy_btn.configure(text='Deploy '+name)

    def selected_routes(self):
        by = {str(r.uid): r for r in self.routes}
        return [by[i] for i in self.tree.selection() if i in by]

    def confirm_discard(self):
        if not self.dirty:
            return True
        a = messagebox.askyesnocancel(APP_NAME, 'Save changes to the current routes first?', parent=self)
        if a is None:
            return False
        return self.cmd_save() if a else True

    # -- route list ------------------------------------------------------------------------------------------
    def schedule_refresh(self):
        if self._refresh_job:
            self.after_cancel(self._refresh_job)
        self._refresh_job = self.after(200, self.refresh_tree)

    def sort_by(self, col):
        self.sort_rev = (not self.sort_rev) if col == self.sort_col else False
        self.sort_col = col
        self.refresh_tree()

    def area_mode(self):
        return self.scope_var.get() == 'Visible map area'

    def browsing_map(self):
        try:
            idx = self.nb.index(self.nb.select())
            if idx < len(self.maps):
                m = self.maps[idx]
                if m is not None:
                    self._last_browse_map = m
                    return m
        except tk.TclError:
            pass

        return self._last_browse_map

    def change_route_scope(self):
        self._area_list_key = None
        self._overview_pending = None

        # Do not retain hidden bulk selections.
        self.tree.selection_remove(
            *self.tree.selection()
        )

        m = self.browsing_map()

        if m is not None:
            self._preserve_map_view = m
            m._studio_view = None

        self.refresh_tree(select_uids=[])

    def geographical_scan(self, m):
        view = self.map_view(m)
        key = (id(self._overview_index), view)

        cached = self._geo_cache

        if cached is None or cached[0] != key:
            hits, total = overview_candidates(
                self._overview_index,
                view,
                limit=None
            )

            self._geo_cache = (key, hits, total)

        return self._geo_cache[1:]

    def area_list(self, m):
        if m is None:
            return list(self._filtered_routes)

        # No rendering limit for the working list.
        hits, total = self.geographical_scan(m)

        ids = {r.uid for r in hits}

        # Retain the existing Treeview sort order.
        return [
            r for r in self._filtered_routes
            if r.uid in ids
        ]

    def populate_route_list(self, rows, keep):
        self.visible = rows

        old_ids = tuple(self.tree.get_children())
        new_ids = tuple(str(r.uid) for r in rows)

        if old_ids != new_ids:
            if old_ids:
                self.tree.delete(*old_ids)

            for r in rows:
                self.tree.insert(
                    '', 'end',
                    iid=str(r.uid),
                    tags=(r.type,),
                    values=(
                        r.type,
                        r.name,
                        len(r.points),
                        '%.1f' % (
                            self._route_lengths[r.uid] / 1000.0
                        )
                    )
                )
        else:
            # Geometry or route names may have been edited.
            for r in rows:
                self.tree.item(
                    str(r.uid),
                    tags=(r.type,),
                    values=(
                        r.type,
                        r.name,
                        len(r.points),
                        '%.1f' % (
                            self._route_lengths[r.uid] / 1000.0
                        )
                    )
                )

        retained = [
            iid for iid in new_ids
            if iid in keep
        ]

        if set(self.tree.selection()) != set(retained):
            self.tree.selection_set(retained)

        counts = {}

        for r in self.routes:
            counts[r.type] = counts.get(r.type, 0) + 1

        scope = 'in map area' if self.area_mode() else 'shown'

        self.count_var.set(
            '%s routes (%s %s)   ' % (
                format(len(self.routes), ','),
                format(len(rows), ','),
                scope
            ) +
            '  '.join(
                '%s %d' % (t, n)
                for t, n in sorted(counts.items())
            )
        )

    def sync_area_list(self, m):
        if not self.area_mode() or m is None:
            return

        key = (id(m), self.map_view(m))

        if key == self._area_list_key:
            return

        self._area_list_key = key
        keep = set(self.tree.selection())
        rows = self.area_list(m)
        self._area_routes = rows

        old_ids = tuple(self.tree.get_children())
        new_ids = tuple(str(r.uid) for r in rows)

        if old_ids != new_ids:
            self.populate_route_list(rows, keep)
            self.on_select()

            # The active viewport refresh will render
            # immediately after synchronising the list.
            if self._map_job is not None:
                self.after_cancel(self._map_job)
                self._map_job = None

    def refresh_tree(self, select_uids=None):
        if self._refresh_job:
            self.after_cancel(self._refresh_job)

        self._refresh_job = None

        keep = (
            {str(u) for u in select_uids}
            if select_uids is not None
            else set(self.tree.selection())
        )

        q = self.q_var.get().strip().lower()
        tf = self.type_var.get()

        rows = [
            r for r in self.routes
            if (tf == ALL_TYPES or r.type == tf)
            and (
                not q
                or q in r.name.lower()
                or q in (r.route_id or '').lower()
            )
        ]

        self._route_lengths = {
            r.uid: r.length_m()
            for r in rows
        }

        keys = {
            'type': lambda r: (
                core.TYPE_TOKENS.index(r.type)
                if r.type in core.TYPE_TOKENS else 99,
                r.name.lower()
            ),
            'name': lambda r: r.name.lower(),
            'pts': lambda r: len(r.points),
            'km': lambda r: self._route_lengths[r.uid]
        }

        rows.sort(
            key=keys[self.sort_col],
            reverse=self.sort_rev
        )

        self._filtered_routes = rows

        self._overview_index = [
            (r, *overview_geometry(r.points))
            for r in rows
            if len(r.points) >= 2
        ]

        self._area_list_key = None
        self._geo_cache = None
        self.update_region_display()

        m = self.browsing_map()

        if self.area_mode():
            rows = self.area_list(m)
            self._area_routes = rows

            if m is not None:
                self._area_list_key = (
                    id(m), self.map_view(m)
                )

        self.populate_route_list(rows, keep)

        if getattr(self, 'vessel_tab', None):
            self.vessel_tab.update_counts()

        self.on_select()

    def on_select(self):
        sel = self.selected_routes()
        if not sel:
            self.sel_info.configure(text='No route selected - showing up to %d routes in the visible map area.' % MAX_OVERVIEW)
        elif len(sel) == 1:
            r = sel[0]
            d = r.duration_s()
            t = core.TYPE_BY_TOKEN.get(r.type)
            self.sel_info.configure(text='%s\n%s  |  %d points  |  %.1f km%s' % (
                ('%s — %s' % (r.route_id, r.name or '(Unnamed route)')), r.type, len(r.points), r.length_m() / 1000.0,
                '  |  about %d min at %.0f kn' % (round(d / 60.0), t.speed * core.MS_TO_KNOTS) if d else ''))
        elif len(sel) > MAX_OVERVIEW:
            self.sel_info.configure(
                text='%s routes selected | Map displays up to %d routes in the visible area. All selected routes remain available for bulk operations.'
                % (format(len(sel), ','), MAX_OVERVIEW))
        else:
            self.sel_info.configure(text='%d routes selected  |  %.0f km in total' % (
                len(sel), sum(r.length_m() for r in sel) / 1000.0))
        if getattr(self, 'vessel_tab', None):
            self.vessel_tab.sync_route()
        self.schedule_maps()

    def select_all(self):
        self.tree.selection_set(self.tree.get_children())

    def popup(self, e):
        row = self.tree.identify_row(e.y)
        if row and row not in self.tree.selection():
            self.tree.selection_set(row)
        if row:
            self.menu.tk_popup(e.x_root, e.y_root)

    # -- maps ------------------------------------------------------------------------------------------------
    def schedule_maps(self):
        if self._map_job:
            self.after_cancel(self._map_job)
        self._map_job = self.after(120, self.update_maps)

    def update_maps(self):
        self._map_job = None
        try:
            idx = self.nb.index(self.nb.select())
        except tk.TclError:
            return
        if idx < len(self.maps) and self.maps[idx] is not None:
            m = self.maps[idx]

            self._active_map_widget = m
            self._last_browse_map = m

            if self.area_mode() and not self.draw_mode:
                self.sync_area_list(m)

            self.render_map(m)

    def clear_map_selection(self):
        self.scope_var.set('Visible map area')
        self.tree.selection_remove(*self.tree.selection())
        self._area_list_key = None
        self.refresh_tree()

    def map_view(self, m):
        scale = 2 ** round(m.zoom)
        left, top = m.upper_left_tile_pos
        right, bottom = m.lower_right_tile_pos
        return tuple(v / scale for v in (left, top, right, bottom))

    def watch_map_view(self):
        # Observe the viewport without replacing the library's mouse bindings.
        # Two consecutive samples must agree before rebuilding overlays.
        try:
            idx = self.nb.index(self.nb.select())
            m = self.maps[idx] if idx < len(self.maps) else None
            count = len(self.tree.selection())
            if (m is not None and not self.draw_mode
                    and (
                        self.area_mode()
                        or count == 0
                        or count > MAX_OVERVIEW
                    )):
                view = self.map_view(m)
                sample = (idx, view)
                if sample == self._overview_pending and view != getattr(m, '_studio_view', None):
                    if self._map_job is None:
                        if self.area_mode():
                            self.sync_area_list(m)

                        self.render_map(
                            m, viewport_only=True
                        )
                self._overview_pending = sample
            else:
                self._overview_pending = None
        finally:
            self.after(250, self.watch_map_view)

    @staticmethod
    def clear_route_markers(m):
        # Avoid tkintermapview Marker.delete(), which calls canvas.update()
        # and can dispatch a nested Studio refresh during deletion.
        markers = list(m.canvas_marker_list)
        m.canvas_marker_list.clear()
        for marker in markers:
            marker.deleted = True
            for name in ('polygon', 'big_circle', 'canvas_text',
                         'canvas_icon', 'canvas_image'):
                item = getattr(marker, name, None)
                if item is not None:
                    m.canvas.delete(item)
                setattr(marker, name, None)
        # Remove orphaned marker items left by earlier nested refreshes.
        m.canvas.delete('marker')

    def render_map(self, m, viewport_only=False):
        if getattr(self, '_studio_rendering', False):
            self.schedule_maps()
            return
        self._studio_rendering = True
        try:
            self._render_map_impl(m, viewport_only)
        finally:
            self._studio_rendering = False

    def _render_map_impl(self, m, viewport_only=False):
        m.delete_all_path()
        self.clear_route_markers(m)
        if self.draw_mode:
            m._studio_routes = []
            for i, p in enumerate(self.draw_pts, 1):
                m.set_marker(p[0], p[1], text=str(i))
            if len(self.draw_pts) >= 2:
                m.set_path(self.draw_pts, color=core.type_colour(self.last_type), width=4)
            return
        sel = self.selected_routes()
        view = self.map_view(m)
        m._studio_view = view
        large_selection = len(sel) > MAX_OVERVIEW
        preserve = getattr(self, "_preserve_map_view", None) is m
        self._preserve_map_view = None

        selection_key = frozenset(r.uid for r in sel)
        previous_key = getattr(m, '_studio_selection_key', None)
        m._studio_selection_key = selection_key

        fit_selection = (
            bool(sel)
            and not preserve
            and not self.area_mode()
            and not viewport_only
            and selection_key != previous_key
        )

        if self.area_mode():
            local, total = self.geographical_scan(m)
            local_ids = {r.uid for r in local}

            # Selected routes take priority, provided
            # they intersect the current viewport.
            priority = [
                r for r in sel
                if r.uid in local_ids
            ][:MAX_OVERVIEW]

            priority_ids = {r.uid for r in priority}

            shown = (
                priority +
                [
                    r for r in local
                    if r.uid not in priority_ids
                ]
            )[:MAX_OVERVIEW]

        elif large_selection:
            selected_index = [
                entry for entry in self._overview_index
                if entry[0].uid in selection_key
            ]

            if fit_selection:
                # The map fit is asynchronous. Use a bounded
                # worldwide preview until the viewport settles.
                candidate_view = (0.0, 0.0, 1.0, 1.0)
            else:
                candidate_view = view

            shown, total = overview_candidates(
                selected_index, candidate_view
            )

        elif sel:
            shown, total = sel, len(sel)

        else:
            local, total = self.geographical_scan(m)
            shown = local[:MAX_OVERVIEW]

        m._studio_routes = [
            (
                r,
                r.points
                if len(sel) == 1 and r.uid in selection_key
                else decimate(r.points)
            )
            for r in shown
        ]
        for r, points in m._studio_routes:
            m.set_path(
                points,
                color=core.type_colour(r.type),
                width=4 if r.uid in selection_key else 2
            )
        if len(sel) == 1:
            a, b = sel[0].points[0], sel[0].points[-1]
            m.set_marker(a[0], a[1], text='start')
            m.set_marker(b[0], b[1], text='end')
            for row in ws.rows('route_terminals.csv'):
                if row['route_id'] == sel[0].route_id:
                    i = int(row['waypoint_index']) - 1
                    if 0 <= i < len(sel[0].points):
                        pt = sel[0].points[i]
                        m.set_marker(*pt, text=row['terminal_name'], marker_color_circle='green')
                        line = ws.berth_line(pt, row)
                        if line: m.set_path(line, color='blue', width=3)
        if fit_selection:
            bounds = [r.bounds() for r in sel]
            s = min(b[0] for b in bounds)
            w = min(b[1] for b in bounds)
            n = max(b[2] for b in bounds)
            e = max(b[3] for b in bounds)

            from seatraffic_map_bounds import fit_route_bounds
            fit_route_bounds(m, s, w, n, e)

            if large_selection:
                # Force a geographical refresh after fitting.
                m._studio_view = None

        if self.area_mode():
            coverage = (
                100.0 * len(shown) / total
                if total else 0.0
            )

            message = (
                'Map: %s of %s local routes drawn (%.1f%%)'
                ' | %s selected'
                % (
                    format(len(shown), ','),
                    format(total, ','),
                    coverage,
                    format(len(sel), ',')
                )
            )

            if total > MAX_OVERVIEW:
                message += ' | Zoom in for more detail'

            self.status(message)

        elif large_selection:
            self.status(
                'Map: %d of %d selected routes in this area | %s selected in total'
                % (len(shown), total, format(len(sel), ','))
            )
        elif not sel:
            self.status('Map: %d of %d routes in this area%s' %
                        (len(shown), total, ' — zoom in for more detail' if total > MAX_OVERVIEW else ''))

    def run_bg(self, fn, done, busy='Working...'):
        """Run fn() in a thread; done(result, error) is called back on the UI thread."""
        self.status(busy)
        self.config(cursor='watch')
        q = queue.Queue()

        def work():
            try:
                q.put((fn(), None))
            except Exception as e:
                q.put((None, e))
        threading.Thread(target=work, daemon=True).start()

        def poll():
            try:
                res, err = q.get_nowait()
            except queue.Empty:
                self.after(120, poll)
                return
            self.config(cursor='')
            done(res, err)
        poll()

    def save_map_png(self, idx):
        m = self.maps[idx] if idx < len(self.maps) else None
        if m is None:
            return
        if not HAVE_RENDER:                                   # PIL is needed to compose the image
            messagebox.showinfo(APP_NAME, 'Saving images needs Pillow: %s -m pip install pillow' % sys.executable, parent=self)
            return
        sel = self.selected_routes()
        routes = list(sel or overview_candidates(self._overview_index, self.map_view(m))[0])
        if not routes:
            messagebox.showinfo(APP_NAME, 'There are no routes in the preview to save.', parent=self)
            return
        w, h = m.winfo_width(), m.winfo_height()
        dlg = ExportDialog(self, 'Save map image',
                           scales=[('Same size as the preview  (%d x %d)' % (w, h), 1),
                                   ('Sharper, 2x  (%d x %d)' % (2 * w, 2 * h), 2)],
                           checks=[('legend', 'Show a legend of vessel types', True),
                                   ('labels', 'Label the routes (when 8 or fewer)', True)],
                           message='Saves the map exactly as framed in the preview, with %d route(s). '
                                   'Map tiles are downloaded once and cached.' % len(routes))
        self.wait_window(dlg)
        if not dlg.result:
            return
        base = routes[0].name if len(routes) == 1 else 'routes_%s' % ('osm' if idx == 0 else 'satellite')
        p = filedialog.asksaveasfilename(parent=self, title='Save map image', defaultextension='.png',
                                         initialfile=safe_name(base, 'routes') + '.png',
                                         filetypes=[('PNG image', '*.png')],
                                         initialdir=self.settings.get('last_image_dir') or os.path.expanduser('~'))
        if not p:
            return
        self.settings['last_image_dir'] = os.path.dirname(p)
        core.save_settings(self.settings)
        lat, lon = m.get_position()
        zoom = float(getattr(m, 'zoom', 7))
        tiles, credit, provider = self.map_specs[idx]
        fetch = core.make_tile_fetcher(tiles, provider)
        opts = dlg.result

        def job():
            img = core.render_map_png(routes, (lat, lon), zoom, w, h, fetch, credit, scale=opts['scale'],
                                      legend=opts['legend'], labels=opts['labels'])
            img.save(p, 'PNG')
            return img.size

        def done(res, err):
            if err:
                messagebox.showerror(APP_NAME, 'Could not save the map image:\n%s' % err, parent=self)
            else:
                self.status('Saved %d x %d map image to %s' % (res[0], res[1], p))
        self.run_bg(job, done, 'Rendering map image (downloading tiles the first time)...')

    # -- drawing new routes ----------------------------------------------------------------------------------
    def start_draw(self):
        if not any(self.maps):
            messagebox.showinfo(APP_NAME, 'Drawing needs the map preview: pip install tkintermapview', parent=self)
            return
        if self.nb.index(self.nb.select()) > 1:
            self.nb.select(0)
        self.draw_mode, self.draw_pts = True, []
        self.draw_bar.grid(row=0, column=0, sticky='ew')
        self.update_draw_label()
        self.schedule_maps()

    def update_draw_label(self):
        self.draw_label.configure(text='Drawing: click along the water from start to end  (%d points)   '
                                  'Enter = finish, Esc = cancel' % len(self.draw_pts))

    def select_map_route(self, route, m):
        iid = str(route.uid)
        if not self.tree.exists(iid):
            return
        self._preserve_map_view = m
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        self.tree.see(iid)
        self.on_select()
        self.status('Selected %s — %s' % (route.route_id, route.name or '(Unnamed route)'))

    def map_route_hits(self, coords, m):
        from tkintermapview.utility_functions import decimal_to_osm
        left, top = m.upper_left_tile_pos
        right, bottom = m.lower_right_tile_pos
        sx = m.canvas.winfo_width() / (right - left)
        sy = m.canvas.winfo_height() / (bottom - top)
        zoom = round(m.zoom)
        def pixel(p):
            x, y = decimal_to_osm(*p, zoom)
            return (x-left)*sx, (y-top)*sy
        x, y = pixel(coords)
        hits = []
        for route, points in getattr(m, '_studio_routes', []):
            best = 9.0
            xy = [pixel(p) for p in points]
            for (a,b),(c,d) in zip(xy, xy[1:]):
                dx,dy = c-a,d-b
                den = dx*dx+dy*dy
                t = max(0,min(1,((x-a)*dx+(y-b)*dy)/den)) if den else 0
                best = min(best, math.hypot(x-a-t*dx,y-b-t*dy))
            if best < 9.0 and self.tree.exists(str(route.uid)):
                hits.append((best,route))
        return [r for _,r in sorted(hits,key=lambda item:item[0])]

    def on_map_click(self, coords, m=None):
        if self.draw_mode:
            self.draw_pts.append((round(coords[0], 7), round(coords[1], 7)))
            self.update_draw_label()
            self.schedule_maps()
        elif m is not None and (
            len(self.selected_routes()) != 1
            or self.area_mode()
        ):
            hits = self.map_route_hits(coords, m)

            current = self.selected_routes()

            if self.area_mode() and len(current) == 1:
                r = current[0]

                if not hits or (
                    len(hits) == 1
                    and hits[0].uid == r.uid
                ):
                    i = min(
                        range(len(r.points)),
                        key=lambda i: ws.distance(
                            coords, r.points[i]
                        )
                    )

                    self._waypoint = (r.uid, i + 1)

                    self.status(
                        'Selected waypoint %d of %d — use Terminal to edit'
                        % (i + 1, len(r.points))
                    )

                    return

            if len(hits) == 1:
                self.select_map_route(hits[0], m)
            elif hits:
                menu = tk.Menu(self, tearoff=0)
                for r in hits:
                    menu.add_command(label='%s | %s | %.1f km' % (
                        r.route_id, r.name or '(Unnamed route)', r.length_m()/1000),
                        command=lambda route=r: self.select_map_route(route,m))
                try:
                    menu.tk_popup(m.winfo_pointerx(), m.winfo_pointery())
                finally:
                    menu.grab_release()
        elif len(self.selected_routes()) == 1:
            r = self.selected_routes()[0]
            i = min(range(len(r.points)), key=lambda i: ws.distance(coords, r.points[i]))
            self._waypoint = (r.uid, i + 1)
            self.status('Selected waypoint %d of %d — use Terminal to edit' % (i+1, len(r.points)))

    def undo_point(self):
        if self.draw_pts:
            self.draw_pts.pop()
            self.update_draw_label()
            self.schedule_maps()

    def cancel_draw(self):
        self.draw_mode, self.draw_pts = False, []
        self.draw_bar.grid_remove()
        self.schedule_maps()

    def finish_draw(self):
        if len(self.draw_pts) < 2:
            messagebox.showinfo(APP_NAME, 'Click at least two points on the map first.', parent=self)
            return
        dlg = FormDialog(self, 'New route', name='New route', type_token=self.last_type)
        self.wait_window(dlg)
        if not dlg.result:
            return
        self.last_type = dlg.result['type']
        r = core.Route(self.last_type, dlg.result['name'] or 'Unnamed', list(self.draw_pts))
        self.cancel_draw()
        self.add_routes([r], 'drawing', skip_duplicates=False)

    # -- editing ---------------------------------------------------------------------------------------------
    def add_routes(self, new, label, skip_duplicates=None):
        if skip_duplicates is None:
            skip_duplicates = self.skip_dups.get()
        added, skipped = core.merge_routes(self.routes, new, skip_duplicates)
        if added:
            self.set_dirty(True)
            self.q_var.set('')
            self.type_var.set(ALL_TYPES)
            self.refresh_tree(select_uids=[r.uid for r in added])
        self.status('Added %d route(s) from %s%s.' % (len(added), label, ', skipped %d' % skipped if skipped else ''))
        return added, skipped

    def cmd_edit(self):
        sel = self.selected_routes()
        if not sel:
            return
        one = len(sel) == 1
        dlg = FormDialog(self, 'Edit route' if one else 'Change type of %d routes' % len(sel),
                         name=sel[0].name if one else '', type_token=sel[0].type, ask_name=one)
        self.wait_window(dlg)
        if not dlg.result:
            return
        for r in sel:
            r.type = dlg.result['type']
            if one and dlg.result['name']:
                r.name = dlg.result['name']
        self.last_type = dlg.result['type']
        self.set_dirty(True)
        self.refresh_tree()

    def cmd_reverse(self):
        if self.protected_selection():
            return
        for r in self.selected_routes():
            r.reverse()
        self.set_dirty(True)
        self.schedule_maps()
        self.status('Reversed direction.')

    def cmd_delete(self):
        sel = self.selected_routes()
        if not sel:
            return
        if len(sel) > 1 and not messagebox.askyesno(APP_NAME, 'Delete %d routes?' % len(sel), parent=self):
            return
        if self.protected_selection():
            return
        gone = {r.uid for r in sel}
        self.routes = [r for r in self.routes if r.uid not in gone]
        self.set_dirty(True)
        self.refresh_tree(select_uids=[])

    # -- files -----------------------------------------------------------------------------------------------
    def import_workspace(self):
        if not self.confirm_discard(): return
        folder = filedialog.askdirectory(parent=self, title='Import complete SeaTraffic configuration',
                                         initialdir=str(ws.ROOT.parent))
        if not folder: return
        source = os.path.realpath(folder)
        destination = str(ws.ROOT.resolve())
        if source == destination:
            messagebox.showwarning(APP_NAME, 'Source is already the active workspace.', parent=self)
            return
        if not messagebox.askyesno(APP_NAME,
                'Import complete SeaTraffic workspace?\n\nSource:\n%s\n\nDestination:\n%s\n\n'
                'Existing configuration will be backed up. Conflicting local resources will cancel the import.'
                % (source, destination), parent=self): return
        progress = tk.Toplevel(self)
        progress.title('Importing workspace')
        progress.transient(self)
        progress.protocol('WM_DELETE_WINDOW', lambda: None)
        ttk.Label(progress, text='Validating, backing up and importing files... ', padding=16).pack()
        ttk.Label(progress, text=destination, padding=8).pack()
        progress.grab_set()
        self.status('Importing workspace — please wait...')
        progress.update_idletasks()
        result = None
        try:
            if regions.active(): regions.snapshot()
            result = ws.import_config(source)
            if not self.load_path(str(ws.ROOT / 'routes.txt')):
                raise RuntimeError('Files imported and verified, but route display could not be reloaded.')
        except Exception as e:
            progress.destroy()
            self.status('Workspace import requires attention')
            detail = str(e)
            if result is not None:
                detail += '\n\nImport committed. Backup: '+str(result['backup'])
            messagebox.showerror(APP_NAME, detail, parent=self)
            return
        progress.destroy()
        self.status('Workspace import verified')
        messagebox.showinfo(APP_NAME,
            'Workspace imported and verified successfully.\n\n'
            'Routes: {routes:,}\nConfiguration files: {configuration}\nVessels: {vessels}\n'
            'Resources: {resources}\nOBJ files: {obj}\nPNG files: {png}\n\n'
            'Destination:\n{destination}\n\nBackup:\n{backup}'.format(destination=destination, **result),
            parent=self)

    def import_new_vessel_models(self):
        import seatraffic_model_import
        seatraffic_model_import.open_import(self)

    def import_vessel_resources(self):
        folder = filedialog.askdirectory(parent=self, title='Installed plugin resource folder')
        if not folder: return
        if not messagebox.askyesno(APP_NAME, 'Copy catalogue models, textures and complete shared wake assets into workspace? Existing affected files will be backed up before replacement.', parent=self): return
        try:
            n = dep.import_resources(folder)
            self.vessel_tab.sync_route()
            messagebox.showinfo(APP_NAME, 'Imported and verified %d vessel and wake resource files.' % n, parent=self)
        except Exception as e: messagebox.showerror(APP_NAME, str(e), parent=self)

    def edit_waypoints(self):
        sel = self.selected_routes()
        if len(sel) != 1 or tkintermapview is None:
            messagebox.showinfo(APP_NAME, "Select one route with map support.", parent=self); return
        if not self.cmd_save(): return
        route_editor.Editor(self, sel[0], tkintermapview.TkinterMapView, OSM_TILES, SAT_TILES, self.simulate_route)

    def simulate_route(self):
        sel = self.selected_routes()
        if len(sel) != 1 or tkintermapview is None:
            messagebox.showinfo(APP_NAME, "Select one route and ensure map support is installed.", parent=self); return
        try:
            sim.open_simulator(self, sel[0], tkintermapview.TkinterMapView, OSM_TILES)
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e), parent=self)

    def edit_assignments(self):
        sel = self.selected_routes()
        if len(sel) != 1:
            messagebox.showinfo(APP_NAME, 'Select one route first.', parent=self); return
        if self.cmd_save():
            dep.assignments(self, sel[0], core.metadata(self.header, 'database_id'))
            self.vessel_tab.sync_route()
            self.nb.select(self.vessel_tab)

    def edit_lighting(self):
        import seatraffic_lighting
        seatraffic_lighting.open_manager(self)

    def deploy_vessels(self):
        try:
            folder = filedialog.askdirectory(parent=self, title='Select installed SeaTraffic plugin', initialdir=os.path.expanduser('~/X-Plane 12/Resources/plugins/SeaTraffic'))
            if not folder: return
            if not dep.prompt_local_activation(self): return
            self.vessel_tab.sync_route()
            files = dep.vessel_plan(folder)
            smoke_count=sum(p in dep.SMOKE_ASSETS for p in files)
            ships=ws.rows('ships.csv')
            enabled=sum(r['enabled']=='1' for r in ships)
            catalogue_summary=f'\nCatalogue: {enabled} enabled, {len(ships)-enabled} disabled (not available to routes).'
            smoke_summary=('\nSmoke: vessel_smoke.csv and %d particle resources.' % smoke_count) if Path('vessel_smoke.csv') in files else '\nSmoke: no configuration present.'
            if not messagebox.askyesno(APP_NAME, 'Deploy vessel catalogue and %d source files (including catalogue), plus generated lighting assets, to:\n%s\n\nInstalled routes and route settings are preserved. Close X-Plane first. Existing affected files will be backed up.' % (len(files),folder)+catalogue_summary+smoke_summary, parent=self): return
            backup = dep.deploy_vessels(folder)
            messagebox.showinfo(APP_NAME, 'Vessel deployment verified. Backup: '+str(backup), parent=self)
        except Exception as e: messagebox.showerror(APP_NAME, str(e), parent=self)

    def edit_visibility(self):
        import seatraffic_visibility
        seatraffic_visibility.open_dialog(self)

    def deploy_routes(self):
        if self.draw_mode:
            messagebox.showinfo(APP_NAME, 'Finish drawing before deployment.', parent=self); return
        if self.dirty and not messagebox.askyesno(APP_NAME, 'Save the displayed workspace and deploy it?', parent=self): return
        if not self.cmd_save(): return
        try:
            h, saved, warnings = core.read_routes_file(ws.ROOT/'routes.txt')
            if warnings or core.metadata(h, 'database_id') != core.metadata(self.header, 'database_id') or [(r.route_id,r.name,r.type,r.points) for r in saved] != [(r.route_id,r.name,r.type,r.points) for r in self.routes]:
                # Compare canonical serialisations as coordinates may be rounded on save.
                if warnings or core.format_routes_txt(saved,h) != core.format_routes_txt(self.routes,self.header):
                    raise ValueError('Displayed routes do not match saved workspace. Reload before deployment.')
            folder = filedialog.askdirectory(parent=self, title='Select installed SeaTraffic plugin', initialdir=os.path.expanduser('~/X-Plane 12/Resources/plugins/SeaTraffic'))
            if not folder: return
            if not dep.prompt_route_dependencies(self,folder):
                self.vessel_tab.sync_route(); return
            self.vessel_tab.sync_route()
            plan = dep.route_plan(folder)
            changes = '\n'.join(name + (' (unchanged)' if dep.digest(Path(folder)/name)==checksum else ' (update)') for name,checksum in plan.items())
            if not messagebox.askyesno(APP_NAME, 'Deploy route configuration only: '+regions.label()+'\nCurrently installed: '+dep.region_description(Path(folder))+'\nDestination: '+folder+'\n\n'+changes+'\n\nVessel catalogue, models, lighting, wakes and plugin binary are preserved. Close X-Plane first. Existing route files will be backed up.', parent=self): return
            backup = dep.deploy_routes(folder, plan)
            self.refresh_installed_region(folder)
            messagebox.showinfo(APP_NAME, 'Deployment verified. Backup: '+str(backup), parent=self)
        except Exception as e: messagebox.showerror(APP_NAME, str(e), parent=self)

    def deploy_workspace(self):
        if self.draw_mode:
            messagebox.showinfo(APP_NAME, 'Finish drawing before deployment.', parent=self); return
        if self.dirty and not messagebox.askyesno(APP_NAME, 'Save the displayed workspace and deploy it?', parent=self): return
        if not self.cmd_save(): return
        try:
            h, saved, warnings = core.read_routes_file(ws.ROOT/'routes.txt')
            if warnings or core.metadata(h, 'database_id') != core.metadata(self.header, 'database_id') or [(r.route_id,r.name,r.type,r.points) for r in saved] != [(r.route_id,r.name,r.type,r.points) for r in self.routes]:
                # Compare canonical serialisations as coordinates may be rounded on save.
                if warnings or core.format_routes_txt(saved,h) != core.format_routes_txt(self.routes,self.header):
                    raise ValueError('Displayed routes do not match saved workspace. Reload before deployment.')
            if not dep.prompt_local_activation(self): return
            self.vessel_tab.sync_route()
            files = dep.plan()
            folder = filedialog.askdirectory(parent=self, title='Select installed SeaTraffic plugin', initialdir=os.path.expanduser('~/X-Plane 12/Resources/plugins/SeaTraffic'))
            if not folder: return
            if not messagebox.askyesno(APP_NAME, 'Deploy %s (%d routes, %d files) to:\n%s\n\nCurrently installed: %s\nClose X-Plane before continuing. Existing files will be backed up. Plugin executable is not changed.' % (regions.label(), len(self.routes), len(files), folder, dep.region_description(Path(folder))), parent=self): return
            backup = dep.deploy(folder, files)
            self.refresh_installed_region(folder)
            messagebox.showinfo(APP_NAME, 'Deployment verified. Backup: '+str(backup), parent=self)
        except Exception as e: messagebox.showerror(APP_NAME, str(e), parent=self)

    def protected_selection(self):
        ids = {r.route_id for r in self.selected_routes()}
        if any(row['route_id'] in ids for name in ('route_terminals.csv','route_settings.csv','route_assignments.csv') for row in ws.rows(name)):
            messagebox.showwarning(APP_NAME, 'Remove associated configuration before reversing or deleting this route.', parent=self)
            return True
        return False

    def edit_terminal(self):
        self.edit_sidecar('route_terminals.csv')

    def edit_route_settings(self):
        self.edit_sidecar('route_settings.csv')

    def edit_sidecar(self, name):
        sel = self.selected_routes()
        if len(sel) != 1:
            messagebox.showinfo(APP_NAME, 'Select one route first.', parent=self); return
        r = sel[0]
        if not self.cmd_save(): return
        key = {'database_id': core.metadata(self.header, 'database_id'), 'route_id': r.route_id}
        if name == 'route_terminals.csv':
            picked = getattr(self, '_waypoint', (None, 1))
            i = simpledialog.askinteger(APP_NAME, 'Waypoint (1–%d)' % len(r.points), initialvalue=picked[1] if picked[0] == r.uid else 1, minvalue=1, maxvalue=len(r.points), parent=self)
            if i is None: return
            key['waypoint_index'] = str(i)
        try:
            ws.editor(self, name, key, r)
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e), parent=self)
        self.schedule_maps()

    def cmd_validate_config(self):
        folder = ws.ROOT.resolve()
        self.status('Validating saved workspace...')
        self.config(cursor='watch')
        self.update_idletasks()
        try:
            header, routes, warns = core.read_routes_file(folder / 'routes.txt')
            core.validate_ids(routes)
            tables, errors = core.inspect_config(folder, routes, header)
            missing = [n for n in ws.FIELDS if not (folder / n).is_file()]
            issues = list(warns) + list(errors) + ['Missing: '+n for n in missing]
            report = 'Saved workspace:\n%s\n\nRoutes: %s\n' % (folder, len(routes))
            report += '\n'.join('%s: %d rows' % (name, len(rows)) for name, rows in tables.items())
            if self.dirty:
                report += '\n\nUnsaved edits are not included in this validation.'
            if issues:
                self.status('Workspace validation: issues found')
                messagebox.showwarning(APP_NAME, report + '\n\n' + '\n'.join(issues[:20]), parent=self)
            else:
                self.status('Workspace validation passed')
                messagebox.showinfo(APP_NAME, report + '\n\nNo reference errors found.', parent=self)
        except Exception as e:
            self.status('Workspace validation failed')
            messagebox.showerror(APP_NAME, 'Workspace validation failed:\n%s\n\n%s' % (folder, e), parent=self)
        finally:
            self.config(cursor='')

    def new_workspace(self):
        if self.draw_mode:
            messagebox.showinfo(APP_NAME, 'Finish drawing before creating a workspace.', parent=self)
            return
        name = simpledialog.askstring(APP_NAME, 'Name for new empty workspace:', parent=self)
        if not name or not name.strip():
            return
        name = name.strip()
        try:
            if name.casefold() in {n.strip().casefold() for n in regions.names().values()}:
                raise ValueError('A saved region already has this name.')
            if self.dirty:
                if not messagebox.askokcancel(APP_NAME, 'Save current changes before creating the empty workspace?', parent=self):
                    return
                if not self.cmd_save():
                    return
            elif self.routes and not regions.active():
                if not self.cmd_save():
                    return
            db = regions.create(name, [])
            regions.switch(db)
            self.q_var.set('')
            self.type_var.set(ALL_TYPES)
            self._overview_pending = None
            for m in self.maps:
                if m is not None:
                    m.delete_all_path()
                    self.clear_route_markers(m)
                    m._studio_routes = []
            if not self.load_path(str(ws.ROOT / 'routes.txt')):
                raise RuntimeError('Workspace switched; restart Studio to reload it.')
            self.status('Created empty workspace: ' + name)
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e), parent=self)

    def region_dialog(self):
        if self.draw_mode:
            messagebox.showinfo(APP_NAME, 'Finish drawing before switching regions.', parent=self); return
        if self.dirty and not self.cmd_save(): return
        if self.routes and not regions.active() and not self.cmd_save(): return
        d = tk.Toplevel(self); d.title('Regional manager'); d.transient(self); d.grab_set()
        body = ttk.Frame(d, padding=14); body.pack(fill='both', expand=True)
        ttk.Label(body, text='Active: '+regions.label()).pack(anchor='w')
        tree = ttk.Treeview(body, columns=('name','id'), show='headings', height=7)
        tree.heading('name', text='Region'); tree.heading('id', text='Database ID')
        tree.column('name', width=180); tree.column('id', width=300); tree.pack(fill='both', expand=True)
        def refresh():
            tree.delete(*tree.get_children())
            for db, name in regions.names().items():
                tree.insert('', 'end', iid=db, values=(name,db))
        def guard(fn):
            try: fn()
            except Exception as e: messagebox.showerror(APP_NAME,str(e),parent=d)
        def register_current():
            if not self.cmd_save(): return
            name = simpledialog.askstring(APP_NAME,'Name for current workspace:',parent=d)
            if not name: return
            db = regions.active()
            if db in regions.names():
                p = regions.folder(db)/'region.json'
                import json
                tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps({'name':name})); os.replace(tmp,p)
            else: regions.snapshot(name)
            self.set_dirty(False); refresh()
        def open_selected():
            selected = tree.selection()
            if not selected: return
            regions.switch(selected[0])
            self.q_var.set(''); self.type_var.set(ALL_TYPES)
            self._overview_pending = None
            for m in self.maps:
                if m is not None:
                    m.delete_all_path(); self.clear_route_markers(m); m._studio_routes = []
            if not self.load_path(str(ws.ROOT/'routes.txt')): raise RuntimeError('Region switched; restart Studio to reload it.')
            d.destroy()
        def import_region():
            p = filedialog.askdirectory(parent=d,title='Select regional configuration folder')
            if not p: return
            name = simpledialog.askstring(APP_NAME,'Region name:',parent=d)
            if name: regions.register(Path(p),name); refresh()
        def delete_selected():
            selected = tree.selection()
            if len(selected) != 1:
                messagebox.showinfo(APP_NAME, 'Select one region to delete.', parent=d); return
            db = selected[0]
            name = regions.names().get(db, db)
            if db == regions.active():
                raise ValueError('Open another region before deleting the active region.')
            if len(regions.names()) <= 1:
                raise ValueError('The last saved region cannot be deleted.')
            if not messagebox.askyesno(APP_NAME,
                    'Remove saved region "'+name+'"?\n\nA recoverable archive will be retained. Vessel resources and the deployed plugin will not change.', parent=d):
                return
            archive = regions.archive_region(db)
            refresh()
            messagebox.showinfo(APP_NAME, 'Region removed.\nRecovery archive:\n'+str(archive), parent=d)
        for text, fn in [('Name / register current',register_current),('Import saved region',import_region),('Open selected region',open_selected),('Delete Region...',delete_selected)]:
            ttk.Button(body,text=text,command=lambda fn=fn:guard(fn)).pack(side='left',padx=3,pady=8)
        ttk.Button(body,text='Help',command=lambda: __import__('seatraffic_help').open_help(d,17)).pack(side='left',padx=3)
        refresh()

    def cmd_open(self):
        if not self.confirm_discard():
            return
        p = filedialog.askopenfilename(parent=self, title='Open routes file',
                                       initialdir=self.settings.get('last_dir') or os.path.expanduser('~'),
                                       filetypes=[('SeaTraffic routes', '*.txt'), ('Google Earth', '*.kmz *.kml'),
                                                  ('All files', '*.*')])
        if p:
            if (ws.ROOT / 'routes.txt').exists() and os.path.abspath(p) != str(ws.ROOT / 'routes.txt'):
                messagebox.showinfo(APP_NAME, 'Use Import to merge routes, or Import plugin workspace to replace the workspace.', parent=self)
                return
            self.load_path(p)

    def load_path(self, p):
        try:
            self.config(cursor='watch')
            self.update_idletasks()
            header, routes, warns = core.read_routes_file(p, self.last_type)
        except Exception as e:
            messagebox.showerror(APP_NAME, 'Could not read %s\n\n%s' % (p, e), parent=self)
            return False
        finally:
            self.config(cursor='')
        is_txt = os.path.splitext(p)[1].lower() == '.txt'
        self.routes, self.header = routes, header
        self.path = str(ws.ROOT / 'routes.txt')
        self.settings['last_dir'] = os.path.dirname(p)
        if is_txt:
            self.settings['last_file'] = self.path
        core.save_settings(self.settings)
        self.set_dirty(os.path.abspath(p) != self.path)
        self.refresh_tree(select_uids=[])
        self.status('Loaded %d routes from %s' % (len(routes), os.path.basename(p)))
        if warns:
            messagebox.showwarning(APP_NAME, '\n'.join(warns[:8]), parent=self)
        return True

    def cmd_save(self, save_as=False):
        if save_as:
            self.cmd_export()
            return False
        ws.ROOT.mkdir(parents=True, exist_ok=True)
        p = str(ws.ROOT / 'routes.txt')
        self.header = core.ensure_ids(self.routes, self.header)
        if save_as or not p:
            p = filedialog.asksaveasfilename(parent=self, title='Save routes.txt', defaultextension='.txt',
                                             initialfile=os.path.basename(self.path) if self.path else 'routes.txt',
                                             initialdir=self.settings.get('last_dir') or os.path.expanduser('~'),
                                             filetypes=[('SeaTraffic routes', '*.txt')])
        if not p:
            return False
        try:
            if os.path.exists(p) and p not in self._backed_up:
                shutil.copy2(p, p + '.bak')            # one backup per session, in case of a bad edit
                self._backed_up.add(p)
            # Protect existing sidecar references and terminal geometry.
            for folder in {os.path.dirname(p), os.path.dirname(self.path or p)}:
                tables, errors = core.inspect_config(folder, self.routes, self.header)
                if errors:
                    raise ValueError('Configuration references: ' + '; '.join(errors[:5]))
                original = os.path.join(folder, 'routes.txt')
                if tables.get('route_terminals.csv') and os.path.isfile(original):
                    _, old, _ = core.read_routes_file(original)
                    before = {r.route_id: r.points for r in old}
                    after = {r.route_id: r.points for r in self.routes}
                    for row in tables['route_terminals.csv']:
                        rid = row['route_id']
                        if before.get(rid) != after.get(rid):
                            raise ValueError('Terminal route geometry changed: ' + rid + '. Use terminal-aware editing in F2.')
            self.header = core.ensure_ids(self.routes, self.header)
            core.write_routes_file(self.routes, p, self.header)
        except (OSError, ValueError) as e:
            messagebox.showerror(APP_NAME, 'Could not save:\n%s' % e, parent=self)
            return False
        self.path = p
        self.settings['last_file'] = p
        self.settings['last_dir'] = os.path.dirname(p)
        core.save_settings(self.settings)
        self.set_dirty(False)
        self.status('Saved %d routes to %s' % (len(self.routes), p))
        return True

    def cmd_import(self):
        files = filedialog.askopenfilenames(parent=self, title='Import routes (added to the current list)',
                                            initialdir=self.settings.get('last_dir') or os.path.expanduser('~'),
                                            filetypes=[('Routes (TXT, KMZ, KML)', '*.txt *.kmz *.kml'),
                                                       ('SeaTraffic routes', '*.txt'),
                                                       ('Google Earth', '*.kmz *.kml'), ('All files', '*.*')])
        if not files:
            return
        has_kml = any(os.path.splitext(f)[1].lower() in ('.kmz', '.kml') for f in files)
        dlg = FormDialog(self, 'Import routes', ask_name=False, ask_type=has_kml, type_token=self.last_type,
                         message='%d file(s) will be merged into the current routes.%s' % (
                             len(files), '\nGoogle Earth lines without a recognisable type get the type below '
                             '(a folder or style named e.g. "tanker" or "ped/sml" is detected automatically).'
                             if has_kml else ''),
                         check=('Skip routes that already exist (same name and end points)', self.skip_dups.get()))
        self.wait_window(dlg)
        if not dlg.result:
            return
        self.skip_dups.set(dlg.result['check'])
        self.last_type = dlg.result['type']
        self.settings['last_dir'] = os.path.dirname(files[0])
        total_added = total_skipped = 0
        notes = []
        for f in files:
            try:
                header, routes, warns = core.read_routes_file(f, self.last_type)
            except Exception as e:
                notes.append('%s: %s' % (os.path.basename(f), e))
                continue
            if not self.routes and not self.header and header:
                self.header = [h for h in header if not h.strip().startswith(('# database_id=', '# next_route_id='))]
                for r in routes: r.route_id = ''
            else:
                # Imported routes receive new IDs in the destination database.
                for r in routes:
                    r.route_id = ''
            added, skipped = core.merge_routes(self.routes, routes, self.skip_dups.get())
            total_added += len(added)
            total_skipped += skipped
            notes += ['%s: %s' % (os.path.basename(f), w) for w in warns]
        self.set_dirty(True)
        self.q_var.set('')
        self.type_var.set(ALL_TYPES)
        imported_selection = (
            [r.uid for r in self.routes[-total_added:]]
            if total_added and not self.area_mode()
            else []
        )

        self.refresh_tree(select_uids=imported_selection)
        self.status('Imported %d route(s), skipped %d.' % (total_added, total_skipped))
        if notes:
            messagebox.showwarning(APP_NAME, 'Imported %d route(s), skipped %d.\n\n%s' % (
                total_added, total_skipped, '\n'.join(notes[:10])), parent=self)

    def cmd_export(self):
        routes = self.routes
        sel = self.selected_routes()
        if sel:
            a = messagebox.askyesnocancel(APP_NAME, 'Export only the %d selected route(s)?\n\nYes = selected only\n'
                                          'No = all %d routes' % (len(sel), len(self.routes)), parent=self)
            if a is None:
                return
            routes = sel if a else self.routes
        if not routes:
            messagebox.showinfo(APP_NAME, 'There are no routes to export.', parent=self)
            return
        p = filedialog.asksaveasfilename(parent=self, title='Export routes', defaultextension='.kmz',
                                         initialdir=self.settings.get('last_dir') or os.path.expanduser('~'),
                                         filetypes=[('Google Earth KMZ', '*.kmz'), ('Google Earth KML', '*.kml'),
                                                    ('SeaTraffic routes', '*.txt')])
        if not p:
            return
        if not os.path.splitext(p)[1]:
            p += '.kmz'
        try:
            if p.lower().endswith('.txt'):
                self.header = core.ensure_ids(self.routes, self.header)
            core.write_routes_file(routes, p, self.header)
        except (OSError, ValueError) as e:
            messagebox.showerror(APP_NAME, 'Could not export:\n%s' % e, parent=self)
            return
        self.status('Exported %d route(s) to %s' % (len(routes), p))

    def cmd_google_earth(self):
        routes = self.selected_routes() or self.routes
        if not routes:
            messagebox.showinfo(APP_NAME, 'There are no routes to show.', parent=self)
            return
        p = os.path.join(tempfile.gettempdir(), 'seatraffic_preview.kmz')
        core.write_kmz(routes, p, 'SeaTraffic preview')
        try:
            open_external(p)
            self.status('Opened %d route(s) in the application registered for .kmz (Google Earth).' % len(routes))
        except Exception as e:
            messagebox.showinfo(APP_NAME, 'Could not launch Google Earth automatically (%s).\n\nThe file is at:\n%s\n'
                                'Open it from Google Earth with File > Open.' % (e, p), parent=self)

    def cmd_osm(self):
        try:
            dlg = OSMDialog(self)
        except ImportError as e:
            messagebox.showerror(APP_NAME, 'buildroutes.py must be in the same folder as this program.\n\n%s' % e,
                                 parent=self)
            return
        try:
            dlg.wait_visibility()
            dlg.grab_set()
        except tk.TclError:
            pass

    def cmd_lanes(self):
        try:
            dlg = LanesDialog(self)
            dlg.wait_visibility(); dlg.grab_set()
        except ImportError as e:
            messagebox.showerror(APP_NAME, 'seatraffic_lanes.py must be in the same folder as this program.\n\n%s' % e, parent=self)

    def cmd_about(self):
        messagebox.showinfo(APP_NAME, 'Builds and previews routes for Marginal\'s SeaTraffic plugin for X-Plane.\n\n'
                            'Ferry data: \u00a9 OpenStreetMap contributors (ODbL).\n'
                            'OpenStreetMap tiles: tile.openstreetmap.org (please respect the tile usage policy).\n'
                            'Satellite imagery: Esri World Imagery.\n'
                            'Google Earth itself cannot be embedded in a desktop window, so use "Open in Google Earth" '
                            'to view the same routes there.', parent=self)

    def on_close(self):
        if not self.confirm_discard():
            return
        core.save_settings(self.settings)
        self.destroy()


def main():
    if sys.platform.startswith('win'):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)      # crisp text on high-DPI screens
        except Exception:
            pass
    App().mainloop()


if __name__ == '__main__':
    main()
