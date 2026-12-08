"""Select vessel OBJ8 files without displaying known wake resources."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import seatraffic_core as core


def vessel_files(folder):
    return sorted((p for p in Path(folder).iterdir() if p.is_file()
                   and p.suffix.lower() == '.obj' and not core.is_wake_resource(p)),
                  key=lambda p: p.name.casefold())


def choose_models(parent, initialdir=None, multiple=True):
    folder = Path(initialdir or Path.home())
    if not folder.is_dir(): folder = Path.home()
    result = []
    dialog = tk.Toplevel(parent)
    dialog.title('Select vessel models'); dialog.geometry('800x500')
    dialog.transient(parent.winfo_toplevel())
    location = tk.StringVar(value=str(folder))
    bar = ttk.Frame(dialog, padding=8); bar.pack(fill='x')
    ttk.Entry(bar, textvariable=location, state='readonly').pack(side='left', fill='x', expand=True)
    body = ttk.Frame(dialog, padding=8); body.pack(fill='both', expand=True)
    listing = tk.Listbox(body, selectmode='extended' if multiple else 'browse', exportselection=False)
    listing.pack(side='left', fill='both', expand=True)
    scroll = ttk.Scrollbar(body, command=listing.yview); scroll.pack(side='right', fill='y'); listing.configure(yscrollcommand=scroll.set)
    paths = []
    def refresh():
        nonlocal paths
        try: paths = vessel_files(location.get())
        except OSError as exc:
            paths = []; messagebox.showerror('Vessel models', str(exc), parent=dialog)
        listing.delete(0, 'end')
        for path in paths: listing.insert('end', path.name)
        count.set(f'{len(paths)} models — wake and ripple resources hidden')
    def browse():
        chosen = filedialog.askdirectory(parent=dialog, initialdir=location.get())
        if chosen: location.set(chosen); refresh()
    def accept():
        result.extend(str(paths[i]) for i in listing.curselection())
        if result: dialog.destroy()
    ttk.Button(bar, text='Choose folder…', command=browse).pack(side='right', padx=5)
    count = tk.StringVar(); ttk.Label(dialog, textvariable=count).pack(anchor='w', padx=8)
    buttons = ttk.Frame(dialog, padding=8); buttons.pack(fill='x')
    ttk.Button(buttons, text='Select', command=accept).pack(side='right')
    ttk.Button(buttons, text='Cancel', command=dialog.destroy).pack(side='right', padx=6)
    listing.bind('<Double-1>', lambda event: accept())
    dialog.bind('<Escape>', lambda event: dialog.destroy())
    refresh(); dialog.grab_set(); listing.focus_set(); parent.wait_window(dialog)
    return result
