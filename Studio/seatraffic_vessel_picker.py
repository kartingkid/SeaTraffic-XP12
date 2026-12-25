"""Category-aware vessel model selection. Catalogue metadata is authoritative."""
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import seatraffic_core as core
import seatraffic_catalogue_assets as assets

ALL = 'All categories'
SELECT = 'Select vessel category…'
LABELS = {t.token: t.label for t in core.SHIP_TYPES}
TOKENS = {label:token for token,label in LABELS.items()}


def _exists(widget):
    try:return widget is not None and bool(widget.winfo_exists())
    except (tk.TclError,KeyError):return False


def _viewable(widget):
    try:return _exists(widget) and bool(widget.winfo_viewable())
    except tk.TclError:return False


def wait_modal(parent, dialog, focus=None):
    """Map a transient dialog before grabbing input; restore a nested grab.

    X11/Wayland window managers can map a new Toplevel asynchronously.
    update_idletasks alone does not guarantee visibility. A dialog closed
    while waiting to map is a normal cancellation, not an import failure.
    """
    previous=parent.grab_current()
    old_status=previous.grab_status() if _exists(previous) else None
    try:old_focus=parent.focus_get()
    except (tk.TclError,KeyError):old_focus=None
    try:
        dialog.update_idletasks()
        if not _exists(dialog):return
        if not _viewable(dialog):
            dialog.wait_visibility()
        if not _exists(dialog):return
        if not _viewable(dialog):
            raise tk.TclError('Dialog could not become visible')
        dialog.grab_set()
        if _viewable(focus):focus.focus_set()
        parent.wait_window(dialog)
    except tk.TclError:
        if _exists(dialog):raise
        # Closing a dialog during wait_visibility can raise TclError.
    finally:
        if _exists(dialog):
            dialog.destroy()
        # Restore the catalogue's previous modal grab, but never steal input
        # from an unrelated new dialog or attempt to grab an unmapped window.
        if _exists(parent):
            try:
                current=parent.grab_current()
                if _viewable(previous) and current is None:
                    if old_status=='global':previous.grab_set_global()
                    elif old_status=='local':previous.grab_set()
                    current=previous
                if _viewable(old_focus) and (current is None or current==previous):
                    old_focus.focus_set()
            except (tk.TclError,KeyError):
                # Parent/previous window may have closed in the nested loop.
                pass


@dataclass(frozen=True)
class ModelChoice:
    path: Path
    category: str | None
    classification: str
    registered: bool


def vessel_files(folder):
    return sorted((p for p in Path(folder).rglob('*.obj') if p.is_file() and p.resolve().is_relative_to(Path(folder).resolve())
                   and p.suffix.lower() == '.obj' and not core.is_wake_resource(p)),
                  key=lambda p: str(p).casefold())


def catalogue_rows(rows, category=None):
    """Filter by saved category, independently of the model filename."""
    return sorted((r for r in rows if category is None or r['category']==category),
                  key=lambda r:(r['name'].casefold(),r['ship_id'].casefold()))


def catalogue_index(rows, workspace):
    return assets.catalogue_index(rows,workspace)


def model_choice(path,index):
    path=Path(path).resolve()
    saved=index.paths.get(path)
    if saved is not None:
        return ModelChoice(path,saved['category'],'Registered',True)
    key=index.fingerprint(path)
    guessed=core.guess_model_type(path)
    if key is None:
        return ModelChoice(path,guessed,'Incomplete assets',False)
    if key[0] in index.assets:
        category=assets.recorded_category(path,index) or guessed
        return ModelChoice(path,category,'Already registered',True)
    if key[1] in index.geometries:
        cats={r['category'] for r in index.geometries[key[1]]}
        return ModelChoice(path,guessed or (next(iter(cats)) if len(cats)==1 else None),'New variant',False)
    return ModelChoice(path,guessed,'Not registered' if guessed else 'Unclassified',False)


def filtered_models(folder, rows, workspace, *, category=None,
                    include_unclassified=False, include_other=False,
                    exclude_registered=False,index=None):
    if category is not None and category not in LABELS:
        raise ValueError('Unsupported vessel category: '+str(category))
    index=index or catalogue_index(rows,workspace)
    result=[]
    for path in vessel_files(folder):
        item=model_choice(path,index)
        if exclude_registered and item.registered: continue
        if category is not None:
            if item.category is None and not include_unclassified: continue
            if item.category is not None and item.category!=category:
                if not include_other or item.registered: continue
        result.append(item)
    return result


def choose_models(parent, initialdir=None, multiple=True, *, initial_category=None,
                  require_category=False, fixed_category=False, exclude_registered=False,
                  workspace_only=False, return_category=False, include_unclassified=False, category_folders=False):
    """Shared picker. Import requires an explicit category and returns it with paths.

    A filename/OBJ metadata suggestion is not a classification. Unknown models,
    or models with a conflicting suggestion, are selectable only via explicit
    inclusion controls; the import category remains the user's selected value.
    """
    import seatraffic_workspace as ws
    folder=Path(initialdir or Path.home()).expanduser()
    if not folder.is_dir(): folder=ws.ROOT/'ships' if workspace_only else Path.home()
    if workspace_only and not folder.resolve().is_relative_to((ws.ROOT/'ships').resolve()):
        folder=ws.ROOT/'ships'
    initial_category=initial_category if initial_category in LABELS else None
    if fixed_category and initial_category is None:
        raise ValueError('Select a category before browsing for a replacement model')
    rows=ws.rows('ships.csv')
    index=catalogue_index(rows,ws.ROOT)
    category_root=folder.resolve()
    result=[]; chosen_category=None
    importing=require_category and exclude_registered and return_category and not fixed_category
    dialog=tk.Toplevel(parent)
    dialog.title('Select new vessel models' if exclude_registered and not fixed_category else
                 'Select replacement model' if fixed_category else 'Select vessel models')
    dialog.geometry('920x600');dialog.minsize(740,500);dialog.transient(parent.winfo_toplevel())
    location=tk.StringVar(value=str(folder))
    category=tk.StringVar(value=LABELS.get(initial_category,SELECT if require_category else ALL))
    unknown=tk.BooleanVar(value=include_unclassified)
    other=tk.BooleanVar(value=False)
    show_registered=tk.BooleanVar(value=not exclude_registered)

    filterbar=ttk.Frame(dialog,padding=(10,10,10,3));filterbar.pack(fill='x')
    ttk.Label(filterbar,text='Vessel category:').pack(side='left',padx=(0,8))
    choices=[*LABELS.values()] if require_category or fixed_category else [ALL,*LABELS.values()]
    cb=ttk.Combobox(filterbar,textvariable=category,values=choices,
                    state='disabled' if fixed_category else 'readonly',width=30)
    cb.pack(side='left')
    ttk.Checkbutton(filterbar,text='Include unclassified models',variable=unknown,
                    command=lambda:refresh()).pack(side='left',padx=10)
    if not fixed_category:
        ttk.Checkbutton(filterbar,text='Include other suggested categories',variable=other,
                        command=lambda:refresh()).pack(side='left')
    bar=ttk.Frame(dialog,padding=(10,3,10,5));bar.pack(fill='x')
    ttk.Entry(bar,textvariable=location,state='readonly').pack(side='left',fill='x',expand=True)
    ttk.Button(bar,text='Choose folder…',command=lambda:browse()).pack(side='right',padx=(6,0))
    if exclude_registered and not fixed_category:
        ttk.Checkbutton(dialog,text='Show already registered models (not selectable for import)',variable=show_registered,command=lambda:refresh()).pack(anchor='w',padx=10,pady=2)
    hint=('Choose a vessel category, select one or more vessel models, then click Import selected… to confirm their details.'
          if importing else 'Select a model, then click Select model.' if fixed_category
          else 'Select one or more vessel models and confirm your selection. Unregistered categories are suggestions only.')
    ttk.Label(dialog,text=hint,wraplength=850).pack(anchor='w',padx=10,pady=(0,4))
    buttons=ttk.Frame(dialog,padding=(10,4,10,10));buttons.pack(side='bottom',fill='x')
    select_button=ttk.Button(buttons,text=('Import selected…' if importing else 'Select models' if multiple else 'Select model'),
                             command=lambda:accept(),state='disabled')
    select_button.pack(side='right')
    ttk.Button(buttons,text='Cancel',command=dialog.destroy).pack(side='right',padx=6)
    count=tk.StringVar()
    ttk.Label(dialog,textvariable=count,wraplength=850).pack(side='bottom',anchor='w',padx=10,pady=6)
    preview=ttk.Frame(dialog,padding=(10,4),height=160);preview.pack(side='bottom',fill='x');preview.pack_propagate(False)
    body=ttk.Frame(dialog,padding=(10,0,10,0));body.pack(fill='both',expand=True)
    tree=ttk.Treeview(body,columns=('category','status'),show='tree headings',
                      selectmode='extended' if multiple else 'browse')
    tree.heading('#0',text='Vessel model');tree.heading('category',text='Vessel category');tree.heading('status',text='Classification')
    tree.column('#0',width=380,minwidth=200);tree.column('category',width=225,minwidth=140)
    tree.column('status',width=150,minwidth=100)
    scroll=ttk.Scrollbar(body,command=tree.yview);scroll.pack(side='right',fill='y')
    tree.configure(yscrollcommand=scroll.set);tree.pack(side='left',fill='both',expand=True)
    preview_image=ttk.Label(preview);preview_image.pack(side='left',padx=(0,12))
    preview_text=tk.StringVar(value='Select one model for Quick View.')
    ttk.Label(preview,textvariable=preview_text,wraplength=430,justify='left').pack(side='left',fill='x',expand=True)
    preview_photo=None
    def update_quick_view():
        nonlocal preview_photo
        preview_photo=None
        preview_image.configure(image='')
        selected=[items[i] for i in tree.selection() if i in items]
        if len(selected)!=1:
            preview_text.set('Select one model for Quick View.');return
        item=selected[0];name=item.path.name
        thumbnail=assets.thumbnail_path(item.path)
        if thumbnail is None:
            preview_text.set(name+'\nNo saved thumbnail available.');return
        try:
            from PIL import Image,ImageTk
            with Image.open(thumbnail) as image:
                image.thumbnail((240,150),Image.Resampling.LANCZOS)
                preview_photo=ImageTk.PhotoImage(image,master=dialog)
            preview_image.configure(image=preview_photo)
            preview_text.set(name+'\nSaved vessel thumbnail')
        except (OSError,ValueError,tk.TclError):
            preview_text.set(name+'\nThumbnail unavailable.')
    items={}

    def refresh():
        tree.delete(*tree.get_children());items.clear()
        update_quick_view()
        select_button.configure(state='disabled')
        token=TOKENS.get(category.get())
        if require_category and token is None:
            count.set('Select a vessel category to list compatible models.')
            return
        try:
            entries=filtered_models(location.get(),rows,ws.ROOT,category=token,
                       include_unclassified=unknown.get(),include_other=other.get(),
                       exclude_registered=exclude_registered and not show_registered.get(),index=index)
        except (OSError,ValueError) as exc:
            count.set('Unable to list models: '+str(exc));return
        for i,item in enumerate(entries):
            key=str(i);items[key]=item
            tree.insert('','end',iid=key,text=str(item.path.relative_to(Path(location.get()).resolve())),
                        values=(LABELS.get(item.category,'Unclassified'),item.classification))
        scope=LABELS.get(token,ALL)
        if entries:
            count.set(f'{len(entries)} model(s) shown — {scope}'+
                      (' | Already registered models hidden' if exclude_registered and not show_registered.get() else ''))
        else:
            count.set(f'No available models for {scope}. Choose another folder'+
                      (' or include unclassified models.' if token else '.')+
                      (' Already registered models are hidden.' if exclude_registered and not show_registered.get() else ''))
    def browse():
        chosen=filedialog.askdirectory(parent=dialog,initialdir=location.get())
        if chosen:
            path=Path(chosen).resolve()
            if workspace_only and not path.is_relative_to((ws.ROOT/'ships').resolve()):
                messagebox.showerror('Replacement model','Choose a folder inside the Studio workspace ships folder.',parent=dialog);return
            location.set(str(path));refresh()
    def selection_changed(_=None):
        selected=[items[i] for i in tree.selection() if i in items]
        valid=bool(selected) and (not require_category or category.get() in TOKENS) and not any(
            (exclude_registered and item.registered) or item.classification=='Incomplete assets' for item in selected)
        select_button.configure(state='normal' if valid else 'disabled')
        update_quick_view()
    def accept():
        nonlocal chosen_category
        chosen_category=TOKENS.get(category.get())
        if require_category and chosen_category is None:return
        selected=[items[i] for i in tree.selection() if i in items]
        if not selected:return
        if any((exclude_registered and item.registered) or item.classification=='Incomplete assets' for item in selected):
            messagebox.showinfo('Vessel models','Choose only unregistered models with complete assets.',parent=dialog);return
        result.extend(str(item.path) for item in selected)
        dialog.destroy()
    def category_changed(_=None):
        if category_folders:
            token=TOKENS.get(category.get())
            if token:
                target=category_root/assets.category_directory(token)
                current=Path(location.get()).resolve()
                if current==category_root or current.parent==category_root:
                    location.set(str(target if target.is_dir() else category_root))
        refresh()
    cb.bind('<<ComboboxSelected>>',category_changed)
    tree.bind('<<TreeviewSelect>>',selection_changed)
    def double_click(event):
        row=tree.identify_row(event.y)
        if row and row in tree.selection():accept()
        return 'break'
    tree.bind('<Double-1>',double_click)
    tree.bind('<Return>',lambda _:accept())
    dialog.bind('<Escape>',lambda _:dialog.destroy())
    category_changed()
    wait_modal(parent,dialog,cb if require_category and initial_category is None else tree)
    return (chosen_category,result) if return_category else result
