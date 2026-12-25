"""Offline illustrated manual viewer; no PDF renderer needed at runtime."""
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk
ROOT = Path(__file__).resolve().parent / 'docs' / 'manual'
TOPICS = [('Getting started', 9), ('Workspaces and regions',17), ('Import and export',19), ('Route creation and editing',21), ('Vessel catalogue',27), ('Vessel assignments',32), ('Route settings and wakes',29), ('Terminal alignment and docking',33), ('Navigation lighting',39), ('Vessel illumination',41), ('Visibility and tracking',45), ('Deployment and recovery',49), ('Little Navmap',52), ('Scheduling and seasonal operation',63), ('Animated smoke and fleet',64), ('Funnel geometry editor',65), ('Vessel assignment report',68)]
LEGACY_PAGE_MAP = {1: 1, 5: 8, 9: 14, 17: 22, 19: 24, 21: 26, 25: 30, 27: 33, 29: 34, 32: 37, 33: 40, 39: 47, 41: 49, 42: 45, 45: 53, 49: 52, 51: 56, 52: 57, 53: 58, 54: 59}
def open_help(parent, page=1):
    # Catalogue and assignment dialog help now leads directly to the
    # current workflow. The complete Edition 3 viewer remains available.
    if page in (27, 32):
        return open_v35_help(parent, section=(
            '3. Import, review and enable' if page == 27 else '5. Assign and deploy'))
    page = LEGACY_PAGE_MAP.get(page, page)
    try:
        entries=json.loads((ROOT/'index.json').read_text(encoding='utf-8'))
    except Exception as exc:
        messagebox.showerror('Studio Help',str(exc),parent=parent); return
    w=tk.Toplevel(parent); w.title('SeaTraffic Studio — User and Technical Manual, Edition 3'); w.geometry(f'{min(1250,w.winfo_screenwidth()-60)}x{min(900,w.winfo_screenheight()-100)}'); w.transient(parent)
    oldgrab=parent.grab_current()
    if oldgrab: w.grab_set()
    def close():
        w.destroy()
        if oldgrab and oldgrab.winfo_exists(): oldgrab.grab_set()
    w.protocol('WM_DELETE_WINDOW',close)
    bar=ttk.Frame(w,padding=6); bar.pack(fill='x'); query=tk.StringVar(w); status=tk.StringVar(w); zoom=tk.StringVar(w,value='Fit width')
    panes=ttk.Panedwindow(w,orient='horizontal'); panes.pack(fill='both',expand=True); left=ttk.Frame(panes,width=290); right=ttk.Frame(panes); panes.add(left,weight=1); panes.add(right,weight=4)
    listing=tk.Listbox(left,width=36,exportselection=False); ls=ttk.Scrollbar(left,command=listing.yview); listing.configure(yscrollcommand=ls.set); ls.pack(side='right',fill='y'); listing.pack(fill='both',expand=True)
    canvas=tk.Canvas(right,background='#d9d9d9',highlightthickness=0); vs=ttk.Scrollbar(right,command=canvas.yview); hs=ttk.Scrollbar(right,orient='horizontal',command=canvas.xview); canvas.configure(yscrollcommand=vs.set,xscrollcommand=hs.set); vs.pack(side='right',fill='y'); hs.pack(side='bottom',fill='x'); canvas.pack(fill='both',expand=True)
    current=max(1,min(page,len(entries))); matches=[]; pending=None
    def draw(reset=False):
        with Image.open(ROOT/f'{current:02}.png') as im:
            width=max(100,canvas.winfo_width()-12) if zoom.get()=='Fit width' else int(im.width*int(zoom.get().rstrip('%'))/100)
            photo=ImageTk.PhotoImage(im.resize((width,round(im.height*width/im.width)),Image.Resampling.LANCZOS),master=w)
        canvas.delete('all'); canvas.create_image(0,0,image=photo,anchor='nw'); canvas.photo=photo; canvas.configure(scrollregion=canvas.bbox('all'))
        if reset: canvas.yview_moveto(0); canvas.xview_moveto(0)
        status.set(f'Page {current} of {len(entries)} — {entries[current-1]["title"]}')
    def go(n):
        nonlocal current
        current=max(1,min(n,len(entries))); listing.selection_clear(0,'end')
        if current in matches:
            k=matches.index(current); listing.selection_set(k); listing.see(k)
        draw(True)
    def search(*args):
        words=query.get().casefold().split(); matches[:]=[e['page'] for e in entries if all(word in e['text'].casefold() for word in words)]; listing.delete(0,'end')
        for n in matches: listing.insert('end',f'{n:02}  {entries[n-1]["title"]}')
        if current in matches: listing.selection_set(matches.index(current))
    def select(event):
        if listing.curselection(): go(matches[listing.curselection()[0]])
    def resize(event):
        nonlocal pending
        if pending: w.after_cancel(pending)
        pending=w.after(120,redraw)
    def redraw():
        nonlocal pending
        pending=None; draw()
    ttk.Button(bar,text='Previous',command=lambda:go(current-1)).pack(side='left'); ttk.Button(bar,text='Next',command=lambda:go(current+1)).pack(side='left'); ttk.Label(bar,text='Search:').pack(side='left',padx=(12,3)); ttk.Entry(bar,textvariable=query,width=24).pack(side='left'); ttk.Button(bar,text='Clear',command=lambda:query.set('')).pack(side='left'); z=ttk.Combobox(bar,textvariable=zoom,values=['Fit width','75%','100%','125%','150%'],state='readonly',width=10); z.pack(side='left',padx=8); z.bind('<<ComboboxSelected>>',lambda e:draw()); ttk.Button(bar,text='Close',command=close).pack(side='right'); ttk.Label(w,textvariable=status,padding=5).pack(fill='x'); query.trace_add('write',search); listing.bind('<<ListboxSelect>>',select); canvas.bind('<Configure>',resize); canvas.bind('<Button-4>',lambda e:canvas.yview_scroll(-3,'units')); canvas.bind('<Button-5>',lambda e:canvas.yview_scroll(3,'units')); search(); w.update_idletasks(); go(current)


def open_v33_help(parent):
    """Open the animated smoke chapter of the unified Edition 3 manual."""
    open_help(parent,64)


def open_v34_help(parent):
    """Open the local v3.4 supplement without disturbing Edition 3 help."""
    try:
        content = (ROOT.parent / 'SeaTraffic-v3.4-Collision-Avoidance-Supplement.txt').read_text(encoding='utf-8')
    except OSError as exc:
        messagebox.showerror('Studio Help', str(exc), parent=parent)
        return
    w = tk.Toplevel(parent)
    w.title('SeaTraffic v3.4 — Collision avoidance and tracking')
    w.geometry(f'{min(900,w.winfo_screenwidth()-80)}x{min(760,w.winfo_screenheight()-100)}')
    w.transient(parent)
    oldgrab = parent.grab_current()
    if oldgrab:
        w.grab_set()
    def close():
        w.destroy()
        if oldgrab and oldgrab.winfo_exists():
            oldgrab.grab_set()
    w.protocol('WM_DELETE_WINDOW', close)
    frame = ttk.Frame(w, padding=12)
    frame.pack(fill='both', expand=True)
    body = tk.Text(frame, wrap='word', padx=12, pady=12, font='TkTextFont')
    scroll = ttk.Scrollbar(frame, command=body.yview)
    body.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right', fill='y')
    body.pack(side='left', fill='both', expand=True)
    body.insert('1.0', content)
    body.configure(state='disabled')
    ttk.Button(w, text='Close', command=close).pack(pady=8)


def open_v35_help(parent, section=None):
    """Open the offline v3.5 companion text, optionally at a workflow section."""
    try:
        content = (ROOT.parent / 'SeaTraffic-v3.5-Vessel-Integration-Supplement.txt').read_text(encoding='utf-8')
    except OSError as exc:
        messagebox.showerror('Studio Help', str(exc), parent=parent)
        return
    w = tk.Toplevel(parent)
    w.title('SeaTraffic v3.5 - Vessel integration and visual enhancements')
    w.geometry(f'{min(960,w.winfo_screenwidth()-80)}x{min(800,w.winfo_screenheight()-100)}')
    w.transient(parent.winfo_toplevel())
    oldgrab = parent.grab_current()

    def close():
        try:
            if w.winfo_exists():
                w.destroy()
            if oldgrab and oldgrab.winfo_exists():
                oldgrab.grab_set()
        except tk.TclError:
            pass

    w.protocol('WM_DELETE_WINDOW', close)
    frame = ttk.Frame(w, padding=12)
    frame.pack(fill='both', expand=True)
    body = tk.Text(frame, wrap='word', padx=12, pady=12, font='TkTextFont')
    scroll = ttk.Scrollbar(frame, command=body.yview)
    body.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right', fill='y')
    body.pack(side='left', fill='both', expand=True)
    body.insert('1.0', content)
    # Insert the actual atlas key underneath the section heading. The text
    # legend remains available if the graphic cannot be loaded.
    at = body.search('7. X-Plane map symbol key', '1.0', stopindex='end', exact=True)
    if at:
        place = body.index(f'{at} + 2 lines linestart')
        try:
            with Image.open(ROOT.parent / 'SeaTraffic-v3.5-Map-Symbols.png') as im:
                width = min(im.width, max(220, w.winfo_screenwidth()-180))
                sized = im.resize((width, round(im.height*width/im.width)), Image.Resampling.LANCZOS) if width < im.width else im.copy()
            body.map_symbols_photo = ImageTk.PhotoImage(sized, master=w)
            body.image_create(place, image=body.map_symbols_photo, padx=0, pady=5)
            body.insert(f'{place} + 1 chars', '\n')
        except (OSError, tk.TclError):
            # Offline text reference is still complete.
            pass
    body.configure(state='disabled')
    if section:
        at = body.search(section, '1.0', stopindex='end', exact=True)
        if at:
            body.yview(at)
    ttk.Button(w, text='Close', command=close).pack(pady=8)
    w.bind('<Escape>', lambda _event: close())

    # Contextual help is often opened from an existing modal catalogue.
    # Taking the grab only when mapped avoids 'window not viewable'.
    if oldgrab:
        try:
            w.wait_visibility()
            w.grab_set()
        except tk.TclError:
            close()
