"""Read-only fleet assignment report; active workspace takes precedence over snapshots."""
import csv
import json
import uuid
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import seatraffic_core as core
import seatraffic_workspace as ws

ALL = "All saved regions"
CURRENT = "Current workspace"
VISIBLE = "Visible map area"
FILTERS = ("All vessels", "Assigned", "Enabled assignments", "Inactive / disabled", "No explicit assignment")
HEADINGS = ("Vessel", "Ship ID", "Category", "Region", "Route", "Route ID", "Status")


@dataclass(frozen=True)
class Row:
    name: str
    ship_id: str
    category: str
    region: str
    route: str
    route_id: str
    status: str
    database_id: str = ""
    assigned: bool = False
    enabled: bool = False
    known_vessel: bool = True

    def values(self):
        return (self.name, self.ship_id, self.category, self.region, self.route, self.route_id, self.status)


def read_csv(path, required, warnings, optional=False):
    try:
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, strict=True)
            if not reader.fieldnames or not set(required).issubset(reader.fieldnames) or len(set(reader.fieldnames)) != len(reader.fieldnames):
                raise ValueError("Invalid CSV header")
            rows = []
            for row in reader:
                if None in row or any(row.get(k) is None for k in required):
                    warnings.append(f"{path}: malformed row {reader.line_num}")
                    continue
                rows.append({k: (v or "").strip() for k, v in row.items()})
            return rows
    except FileNotFoundError:
        if not optional:
            warnings.append(f"{path}: file not found")
    except (OSError, UnicodeError, csv.Error, ValueError) as exc:
        warnings.append(f"{path}: {exc}")
    return []


def read_route_index(folder, warnings):
    try:
        header, routes, issues = core.read_routes_file(folder / "routes.txt")
        db = core.metadata(header, "database_id")
        if not db:
            warnings.append(f"{folder}: routes have no database ID")
        elif str(uuid.UUID(db)) != db:
            raise ValueError("Noncanonical database ID")
        warnings.extend(f"{folder}: {issue}" for issue in issues)
        if any(not r.route_id for r in routes):
            warnings.append(f"{folder}: some routes have no route ID")
        return db, {r.route_id: r.name for r in routes if r.route_id}
    except (OSError, UnicodeError, ValueError) as exc:
        warnings.append(f"{folder}/routes.txt: {exc}")
        return "", {}


def collect(workspace, all_regions=True):
    """Return rows, warnings. No writes, switches, or data read from the simulator."""
    workspace = Path(workspace)
    warnings = []
    ships = {}
    for vessel in read_csv(workspace / "ships.csv", ("ship_id","name","category","enabled"), warnings):
        sid = vessel["ship_id"]
        if not sid or sid in ships:
            warnings.append(f"Missing or duplicate catalogue ID: {sid!r}")
            continue
        if vessel["enabled"] not in ("0", "1"):
            warnings.append(f"Invalid catalogue enabled value for {sid}")
        ships[sid] = vessel
    db, active_routes = read_route_index(workspace, warnings)
    root = workspace.parent / "regions"
    saved = {}
    if root.exists():
        try:
            for folder in sorted(root.iterdir()):
                if not folder.is_dir():
                    continue
                meta = folder / "region.json"
                if not meta.is_file():
                    continue
                # In current-only mode, ignore unrelated snapshots.
                if not all_regions and folder.name != db:
                    continue
                try:
                    rid = str(uuid.UUID(folder.name))
                    if rid != folder.name:
                        raise ValueError("Noncanonical region folder ID")
                    name = json.loads(meta.read_text(encoding="utf-8"))["name"]
                    if not isinstance(name, str) or not name.strip():
                        raise ValueError("Invalid region name")
                    saved[rid] = (name.strip(), folder)
                except (OSError, UnicodeError, ValueError, KeyError, TypeError) as exc:
                    warnings.append(f"{meta}: {exc}")
        except OSError as exc:
            warnings.append(f"{root}: {exc}")
    sources = [(workspace, db, saved.get(db, ("Current workspace", None))[0] + " (active)", active_routes)]
    if all_regions:
        for rid, (name, folder) in sorted(saved.items(), key=lambda x: (x[1][0].casefold(), x[0])):
            if rid == db:
                continue
            found_db, routes = read_route_index(folder, warnings)
            if found_db != rid:
                warnings.append(f"{folder}: region database ID mismatch; inspect assignments")
                routes = {}
            sources.append((folder, rid, name, routes))
    result = []
    assigned_ids = set()
    for folder, region_db, label, routes in sources:
        settings = {}
        for r in read_csv(folder / "route_settings.csv", ("database_id","route_id","enabled"), warnings, optional=True):
            if r["database_id"] == region_db:
                key = r["route_id"]
                if key in settings:
                    warnings.append(f"{folder}: duplicate route settings {key}")
                if r["enabled"] not in ("", "0", "1"):
                    warnings.append(f"{folder}: invalid route enabled value for {key}")
                settings[key] = r["enabled"]
        seen = set()
        for a in read_csv(folder / "route_assignments.csv", ("database_id","route_id","ship_id","enabled"), warnings, optional=True):
            sid, rid, adb = a["ship_id"], a["route_id"], a["database_id"]
            key = (adb, rid, sid)
            if key in seen:
                warnings.append(f"{folder}: duplicate assignment {rid} / {sid}")
            seen.add(key)
            ship = ships.get(sid)
            if ship is not None:
                assigned_ids.add(sid)
            problems = []
            if adb != region_db or not region_db:
                problems.append("Wrong database")
            if rid not in routes:
                problems.append("Missing route")
            if ship is None:
                problems.append("Missing vessel")
            if a["enabled"] not in ("0", "1"):
                problems.append("Invalid assignment")
            if problems:
                warnings.append(f"{folder}: {rid} / {sid}: {', '.join(problems)}")
            if a["enabled"] == "0":
                problems.append("Assignment disabled")
            if ship is not None and ship["enabled"] != "1":
                problems.append("Vessel disabled / invalid")
            if settings.get(rid, "1") not in ("", "1"):
                problems.append("Route disabled / invalid")
            result.append(Row(ship["name"] if ship else "(Missing catalogue vessel)", sid,
                              ship["category"] if ship else "", label,
                              routes.get(rid, "(Unresolved route)") if adb == region_db else "(Unresolved route)",
                              rid, "; ".join(problems) or "Enabled assignment", adb, True, not problems, ship is not None))
    for sid, ship in ships.items():
        if sid not in assigned_ids:
            status = "No explicit assignment" if ship["enabled"] == "1" else "No explicit assignment; vessel disabled / invalid"
            result.append(Row(ship["name"], sid, ship["category"], "", "", "", status))
    result.sort(key=lambda r: (r.name.casefold(), r.ship_id, r.region.casefold(), r.route.casefold(), r.route_id))
    return result, warnings


def filtered(rows, query="", mode=FILTERS[0]):
    tokens = query.casefold().split()
    return [r for r in rows if
            (mode == FILTERS[0] or (mode == FILTERS[1] and r.assigned)
             or (mode == FILTERS[2] and r.enabled)
             or (mode == FILTERS[3] and r.assigned and not r.enabled)
             or (mode == FILTERS[4] and not r.assigned))
            and all(t in " ".join(r.values()).casefold() for t in tokens)]


def totals(rows):
    known = {r.ship_id for r in rows if r.known_vessel}
    assigned = {r.ship_id for r in rows if r.known_vessel and r.assigned}
    enabled = {r.ship_id for r in rows if r.known_vessel and r.enabled}
    return len(known), len(assigned), len(enabled), len(known - assigned)


def export_csv(path, rows):
    with Path(path).open("x", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow((*HEADINGS, "Database ID"))
        writer.writerows((*r.values(), r.database_id) for r in rows)


def map_snapshot(app):
    """Use the same filtered viewport route list as Studio, not the 400-overlay cap."""
    db = core.metadata(app.header, "database_id")
    m = app.browsing_map()
    if m is None:
        return db, set(), "No map available."
    if getattr(app, "draw_mode", False):
        return db, set(), "Finish or cancel drawing to report visible routes."
    routes = app.area_list(m)
    ids = {r.route_id for r in routes if r.route_id}
    missing = sum(not r.route_id for r in routes)
    note = f"{missing} visible route(s) have no saved ID." if missing else ""
    return db, ids, note


def map_signature(app):
    m = app.browsing_map()
    return (core.metadata(app.header, "database_id"), id(m),
            app.map_view(m) if m is not None else None,
            id(app._overview_index), bool(getattr(app, "draw_mode", False)),
            bool(getattr(app, "dirty", False)))


def visible_rows(rows, saved_db, saved_ids, displayed_db, visible_ids):
    """Only matching saved routes from the active database; no global unassigned rows."""
    if not saved_db or saved_db != displayed_db:
        return [], set(), "Displayed routes are not the saved active workspace. Save or open the workspace before reporting."
    ids = set(visible_ids) & set(saved_ids)
    missing = len(set(visible_ids) - ids)
    note = f"{missing} visible route ID(s) are not in the saved workspace." if missing else ""
    return [r for r in rows if r.assigned and r.database_id == saved_db and r.route_id in ids], ids, note


def open_report(app):
    existing = getattr(app, "_assignment_report", None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        existing.focus_set()
        return
    d = tk.Toplevel(app)
    app._assignment_report = d
    d.title("Vessel assignment report")
    d.geometry(f"{min(1220, d.winfo_screenwidth()-60)}x{min(675, d.winfo_screenheight()-100)}")
    d.minsize(760, 410)
    d.transient(app)
    outer = ttk.Frame(d, padding=12)
    outer.pack(fill="both", expand=True)
    ttk.Label(outer, text="Catalogue vessels and their configured routes", font=("TkDefaultFont", 12, "bold")).pack(anchor="w")
    ttk.Label(outer, text="Saved configuration only. Multiple assignments are selection candidates, not scheduled or live vessel positions.").pack(anchor="w", pady=(3,8))
    toolbar = ttk.Frame(outer)
    toolbar.pack(fill="x")
    scope = tk.StringVar(value=ALL)
    mode = tk.StringVar(value=FILTERS[0])
    query = tk.StringVar()
    ttk.Label(toolbar, text="Scope:").pack(side="left")
    scope_box = ttk.Combobox(toolbar, textvariable=scope, values=(ALL, CURRENT, VISIBLE), state="readonly", width=20)
    scope_box.pack(side="left", padx=(4,12))
    ttk.Label(toolbar, text="Show:").pack(side="left")
    mode_box = ttk.Combobox(toolbar, textvariable=mode, values=FILTERS, state="readonly", width=23)
    mode_box.pack(side="left", padx=(4,12))
    ttk.Label(toolbar, text="Search:").pack(side="left")
    ttk.Entry(toolbar, textvariable=query, width=19).pack(side="left", padx=(4,4), fill="x", expand=True)
    ttk.Button(toolbar, text="Clear", command=lambda: query.set("")).pack(side="left")
    summary = tk.StringVar()
    ttk.Label(outer, textvariable=summary).pack(anchor="w", pady=8)
    frame = ttk.Frame(outer)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=HEADINGS, show="headings", selectmode="browse")
    vertical = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    horizontal = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vertical.grid(row=0, column=1, sticky="ns")
    horizontal.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    rows, warnings, shown = [], [], []
    map_source, map_warnings = [], []
    saved_db, saved_ids = "", set()
    visible_ids = set()
    last_map_key = None
    pending_map_key = None
    poll_job = None
    sort_column, descending = 0, False
    def change_sort(index):
        nonlocal sort_column, descending
        descending = not descending if sort_column == index else False
        sort_column = index
        render()
    for i, (name, width) in enumerate(zip(HEADINGS, (190,85,85,155,290,100,190))):
        tree.heading(name, text=name, command=lambda i=i: change_sort(i))
        tree.column(name, width=width, minwidth=70, stretch=name in ("Vessel", "Route", "Status"))
    tree.tag_configure("inactive", foreground="#9a5700")
    tree.tag_configure("unassigned", foreground="#777777")
    hint = tk.StringVar()
    ttk.Label(outer, textvariable=hint, wraplength=1000).pack(anchor="w", pady=(7,0))
    buttons = ttk.Frame(outer)
    buttons.pack(fill="x", pady=(8,0))
    def render(*_):
        nonlocal shown
        shown = sorted(filtered(rows, query.get(), mode.get()),
                       key=lambda r: r.values()[sort_column].casefold(), reverse=descending)
        tree.delete(*tree.get_children())
        for r in shown:
            tree.insert("", "end", values=r.values(), tags=(() if r.enabled else ("inactive",) if r.assigned else ("unassigned",)))
        n, a, e, u = totals(rows)
        if scope.get() == VISIBLE:
            with_records = len({r.route_id for r in rows if r.assigned})
            summary.set(f"Visible saved routes: {len(visible_ids)}   |   Routes with assignments: {with_records}   |   Without explicit assignments: {len(visible_ids)-with_records}   |   Vessels assigned: {a}   |   Rows shown: {len(shown)}")
        else:
            summary.set(f"Catalogue: {n}   |   With assignments: {a}   |   With enabled assignments: {e}   |   No explicit assignment: {u}   |   Rows shown: {len(shown)}")
    def update_notice(notice):
        if getattr(app, "dirty", False):
            notice += " Unsaved route edits are not included in the saved assignments."
        if warnings:
            notice += f" Incomplete or inconsistent data: {len(warnings)} warning(s)."
        hint.set(notice)
        warning_button.configure(state="normal" if warnings else "disabled")

    def update_visible():
        nonlocal rows, warnings, visible_ids, last_map_key
        warnings = list(map_warnings)
        try:
            db, ids, note = map_snapshot(app)
            rows, visible_ids, saved_note = visible_rows(map_source, saved_db, saved_ids, db, ids)
            last_map_key = map_signature(app)
            extra = " ".join(t for t in (note, saved_note) if t)
        except (ValueError, tk.TclError, AttributeError) as exc:
            rows, visible_ids = [], set()
            extra = "Map scope could not be read."
            warnings.append(str(exc))
        update_notice("Following Studio's visible map-area route list, including its route filters. Only saved explicit assignments are listed. " + extra)
        render()

    def refresh(*_):
        nonlocal rows, warnings, map_source, map_warnings, saved_db, saved_ids, last_map_key, pending_map_key
        last_map_key = pending_map_key = None
        if scope.get() == VISIBLE:
            mode_box.configure(values=FILTERS[:-1])
            if mode.get() == FILTERS[-1]:
                mode.set(FILTERS[0])
            map_source, map_warnings = collect(ws.ROOT, False)
            saved_db, saved_routes = read_route_index(ws.ROOT, [])
            saved_ids = set(saved_routes)
            update_visible()
        else:
            mode_box.configure(values=FILTERS)
            rows, warnings = collect(ws.ROOT, scope.get() == ALL)
            update_notice("No explicit assignment means no saved assignment in this scope; automatic selection may still use the vessel.")
            render()

    def watch_map():
        nonlocal poll_job, pending_map_key
        try:
            if scope.get() == VISIBLE:
                key = map_signature(app)
                # Wait for a stable sample before following a pan/zoom or filter change.
                if key != last_map_key and key == pending_map_key:
                    # Reload saved records if the active route database changed.
                    if key[0] != saved_db:
                        # A different displayed DB may have been loaded without changing
                        # the active workspace. Refresh once and then retain that snapshot.
                        refresh()
                    else:
                        update_visible()
                pending_map_key = key
        except (ValueError, tk.TclError, AttributeError):
            # A map tab may be rebuilding. A subsequent poll or Refresh retries.
            pass
        finally:
            if d.winfo_exists():
                poll_job = d.after(400, watch_map)

    def on_destroy(event):
        if event.widget is d and poll_job is not None:
            try:
                d.after_cancel(poll_job)
            except tk.TclError:
                pass

    def close_report():
        d.destroy()


    def show_warnings():
        w = tk.Toplevel(d)
        w.title("Assignment report warnings")
        w.transient(d)
        body = tk.Text(w, width=110, height=18, wrap="word")
        scroll = ttk.Scrollbar(w, command=body.yview)
        body.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        body.pack(side="left", fill="both", expand=True)
        body.insert("1.0", "\n\n".join(warnings))
        body.configure(state="disabled")
    def save_csv():
        p = filedialog.asksaveasfilename(parent=d, title="Export displayed report", defaultextension=".csv",
                                          initialdir=str(Path.home()), initialfile="vessel_assignment_report.csv",
                                          filetypes=[("CSV report", "*.csv")])
        if not p:
            return
        try:
            dest = Path(p).resolve()
            # Never overwrite managed Studio files through the report.
            if dest.is_relative_to(ws.ROOT.parent.resolve()):
                raise ValueError("Choose a location outside the Studio working directory.")
            # Refuse to replace arbitrary files (including simulator configuration).
            if dest.exists():
                raise ValueError("Choose a new filename; existing files are not overwritten.")
            export_csv(dest, shown)
            messagebox.showinfo("Assignment report", f"Exported {len(shown)} displayed rows.", parent=d)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Assignment report", str(exc), parent=d)
    ttk.Button(buttons, text="Refresh", command=refresh).pack(side="left")
    warning_button = ttk.Button(buttons, text="View warnings", command=show_warnings)
    warning_button.pack(side="left", padx=6)
    ttk.Button(buttons, text="Export CSV...", command=save_csv).pack(side="left")
    ttk.Button(buttons, text="Close", command=close_report).pack(side="right")
    d.protocol("WM_DELETE_WINDOW", close_report)
    d.bind("<Destroy>", on_destroy, add="+")
    scope.trace_add("write", refresh)
    mode.trace_add("write", render)
    query.trace_add("write", render)
    refresh()
    poll_job = d.after(400, watch_map)
