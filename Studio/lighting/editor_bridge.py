import sys, tkinter as tk
from tkinter import messagebox
from pathlib import Path
import manager as m
kind,model,id,plugin,*mode=sys.argv[1:]; model=Path(model); p,_,size=m.identify(model); family_mode=mode==['family']
if p['profile_id']!=id:raise ValueError('Family changed')
root=tk.Tk()
if kind=='nav':
    import vessel_family_lighting_editor as family
    family.PROFILE_PATH=m.ROOT/'profiles'/f'{id}.json'
    from vessel_surface_editor import SurfaceValidationEditor
    from vessel_geometry_viewer import VesselGeometry
    class FamilyEditor(SurfaceValidationEditor):
        def load_configuration(self,confirm=True):
            if confirm and not messagebox.askyesno('Family defaults','Reload saved family defaults?'):return False
            self.restore_defaults(); self.saved_snapshot=self.snapshot(); return True
        def save_configuration(self):
            try:
                lights=self.snapshot()['lights']; issues=m.findings(model,lights)
                if not all(lights[k] is not None for k in m.KEYS[:5]) or any(x.severity=='ERROR' for x in issues):raise ValueError('Complete the five standard lights and resolve errors first')
                p.update(defaults=lights,status='PROVISIONAL',reference_model=model.name); m.save(family.PROFILE_PATH,p); self.profile=p; self.saved_snapshot=self.snapshot(); self.update_selection(); messagebox.showinfo('Saved','Family navigation defaults saved. Individual overrides unchanged.'); return True
            except Exception as e:messagebox.showerror('Save failed',str(e)); return False
    editor=(FamilyEditor if family_mode else SurfaceValidationEditor)(root,VesselGeometry(str(model)))
    if family_mode:
        editor.restore_defaults(); editor.saved_snapshot=editor.snapshot(); root.title('Family navigation — '+p['family'])
        def relabel(w):
            for c in w.winfo_children():
                try:
                    if c.cget('text')=='Save configuration':c.configure(text='Save family defaults')
                    if c.cget('text')=='Load configuration':c.configure(text='Load family defaults')
                except tk.TclError:pass
                relabel(c)
        relabel(root)
else:
    from vessel_illumination_editor_wide_preview import Editor
    class ScopedEditor(Editor):
        def save(self,family):
            if family!=family_mode:messagebox.showinfo('Save scope','Use Save '+('family' if family_mode else 'vessel')+' mask in this editor.'); return
            if self.model!=model.resolve():messagebox.showerror('Save scope','Return to the selected reference vessel first.'); return
            super().save(family)
    editor=ScopedEditor(root,m.WORK,Path(plugin)); editor.open_path(model)
    key,_=m.mask(model,p,size,not family_mode)
    if key:editor.load(key.startswith('family-'))
    root.title(('Family' if family_mode else 'Individual')+' illumination — '+p['family'])
# Return through existing unsaved-change protection, never close the manager.
if kind=='nav':
    def rename_close(w):
        for c in w.winfo_children():
            try:
                if c.cget('text')=='Close':c.configure(text='Back to family',command=editor.close_editor)
            except tk.TclError:pass
            rename_close(c)
    rename_close(root)
else:
    # Preserve the editor's layout; rename its File menu exit action.
    menu=root.nametowidget(root.cget('menu'))
    for i in range(menu.index('end')+1):
        if menu.type(i)=='cascade' and menu.entrycget(i,'label')=='File':
            filemenu=root.nametowidget(menu.entrycget(i,'menu'))
            for j in range(filemenu.index('end')+1):
                if filemenu.type(j)=='command' and filemenu.entrycget(j,'label')=='Exit':filemenu.entryconfigure(j,label='Back to family',command=editor.close)
    # A dedicated visible button, independent of the File menu.
    from tkinter import ttk
    ttk.Button(root.pack_slaves()[0],text='Back to family',command=editor.close).pack(side='right',padx=5)
root.mainloop()
