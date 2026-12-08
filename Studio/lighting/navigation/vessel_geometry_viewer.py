#!/usr/bin/env python3

import math
import sys
import tkinter as tk

from pathlib import Path
from tkinter import ttk, messagebox


VERSION = "H2.3b.1"


class VesselGeometry:

    def __init__(self, filename):

        self.filename = Path(filename)
        self.vertices = []
        self.indices = []
        self.draws = []
        self.triangles = []

        self.load()

    def load(self):

        for line in self.filename.read_text(
            encoding="utf-8",
            errors="replace"
        ).splitlines():

            fields = line.split("#", 1)[0].split()

            if not fields:
                continue

            cmd = fields[0]

            if cmd == "VT":

                vertex = tuple(
                    map(float, fields[1:4])
                )

                if len(vertex) != 3 or not all(
                    math.isfinite(v) for v in vertex
                ):
                    raise ValueError("Invalid vertex")

                self.vertices.append(vertex)

            elif cmd in ("IDX", "IDX10"):

                self.indices.extend(
                    map(int, fields[1:])
                )

            elif cmd == "TRIS":

                self.draws.append(
                    tuple(map(int, fields[1:3]))
                )

            elif cmd.startswith("ANIM_"):

                raise ValueError(
                    "Animated geometry is not supported "
                    "by this prototype"
                )

        if not self.vertices or not self.draws:
            raise ValueError("Missing vessel geometry")

        for offset, count in self.draws:

            if (
                offset < 0
                or count < 0
                or count % 3
                or offset + count > len(self.indices)
            ):
                raise ValueError("Invalid TRIS range")

            for i in range(offset, offset + count, 3):

                ids = self.indices[i:i + 3]

                if any(
                    n < 0 or n >= len(self.vertices)
                    for n in ids
                ):
                    raise ValueError("Invalid vertex index")

                self.triangles.append(
                    tuple(self.vertices[n] for n in ids)
                )

        if not self.triangles:
            raise ValueError("No drawable triangles")

        self.bounds = [
            (
                min(p[a] for p in self.vertices),
                max(p[a] for p in self.vertices)
            )
            for a in range(3)
        ]

        print("Model:", self.filename.name)
        print("Vertices:", len(self.vertices))
        print("Indices:", len(self.indices))
        print("Triangles:", len(self.triangles))

        for axis, bounds in zip("XYZ", self.bounds):

            print(
                f"{axis}: "
                f"{bounds[0]:.4f} to {bounds[1]:.4f}"
            )


class GeometryView(tk.Canvas):

    def __init__(
        self, parent, app, title,
        horizontal, vertical, depth,
        reverse=False, flip=False
    ):

        super().__init__(
            parent,
            background="#f5f7fa",
            highlightthickness=1,
            highlightbackground="#aab8c5"
        )

        self.app = app
        self.title = title

        self.horizontal = horizontal
        self.vertical = vertical
        self.depth = depth

        self.reverse = reverse
        self.flip = flip

        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0

        self.scale = 1.0
        self.origin_x = 0.0
        self.origin_y = 0.0

        self.drag_start = None
        self.pending_draw = None

        self.ordered_triangles = sorted(
            app.geometry.triangles,
            key=lambda t: sum(
                p[self.depth] for p in t
            ),
            reverse=self.reverse
        )

        self.bind("<Configure>", self.schedule_draw)
        self.bind("<Button-1>", self.select_point)

        self.bind("<Button-4>", self.wheel)
        self.bind("<Button-5>", self.wheel)
        self.bind("<MouseWheel>", self.wheel)

        self.bind("<ButtonPress-3>", self.pan_start)
        self.bind("<B3-Motion>", self.pan_move)

        self.bind("<Motion>", self.mouse_position)

    def schedule_draw(self, event=None):

        if self.pending_draw is not None:
            self.after_cancel(self.pending_draw)

        self.pending_draw = self.after(
            35, self.redraw
        )

    def calculate_transform(self):

        width = max(self.winfo_width(), 100)
        height = max(self.winfo_height(), 100)

        umin, umax = self.app.geometry.bounds[
            self.horizontal
        ]

        vmin, vmax = self.app.geometry.bounds[
            self.vertical
        ]

        uc = (umin + umax) / 2
        vc = (vmin + vmax) / 2

        uspan = max(umax - umin, 1.0)
        vspan = max(vmax - vmin, 1.0)

        self.scale = min(
            max(width - 90, 20) / uspan,
            max(height - 90, 20) / vspan
        ) * self.zoom

        sign = -1 if self.flip else 1

        self.origin_x = (
            width / 2
            - sign * uc * self.scale
            + self.pan_x
        )

        self.origin_y = (
            height / 2
            + vc * self.scale
            + self.pan_y
        )

    def project(self, point):

        sign = -1 if self.flip else 1

        return (
            self.origin_x
            + sign * point[self.horizontal] * self.scale,

            self.origin_y
            - point[self.vertical] * self.scale
        )

    def unproject(self, px, py):

        sign = -1 if self.flip else 1

        u = sign * (
            px - self.origin_x
        ) / self.scale

        v = (
            self.origin_y - py
        ) / self.scale

        return u, v

    def grid_step(self):

        target = 65 / max(self.scale, 0.0001)

        power = 10 ** math.floor(
            math.log10(target)
        )

        for factor in (1, 2, 5, 10):

            step = factor * power

            if step >= target:
                return step

        return power * 10

    def draw_grid(self):

        width = self.winfo_width()
        height = self.winfo_height()

        a = self.unproject(0, height)
        b = self.unproject(width, 0)

        umin, umax = sorted((a[0], b[0]))
        vmin, vmax = sorted((a[1], b[1]))

        step = self.grid_step()

        sign = -1 if self.flip else 1

        u = math.ceil(umin / step) * step

        while u <= umax:

            px = (
                self.origin_x
                + sign * u * self.scale
            )

            self.create_line(
                px, 0, px, height,
                fill="#dbe3ea"
            )

            self.create_text(
                px, height - 12,
                text=f"{u:g}",
                fill="#607587",
                font=("TkDefaultFont", 8)
            )

            u += step

        v = math.ceil(vmin / step) * step

        while v <= vmax:

            py = self.origin_y - v * self.scale

            self.create_line(
                0, py, width, py,
                fill="#dbe3ea"
            )

            self.create_text(
                22, py - 6,
                text=f"{v:g}",
                fill="#607587",
                font=("TkDefaultFont", 8)
            )

            v += step

    def redraw(self):

        self.pending_draw = None

        self.delete("all")

        self.calculate_transform()

        if self.app.show_grid.get():
            self.draw_grid()

        wire = self.app.wireframe.get()

        for triangle in self.ordered_triangles:

            points = []

            for vertex in triangle:
                points.extend(self.project(vertex))

            average_y = sum(
                p[1] for p in triangle
            ) / 3

            colour = (
                "#a87575"
                if average_y < 0
                else "#b5c7d5"
            )

            self.create_polygon(
                points,
                fill="" if wire else colour,
                outline="#647d90",
                width=0.6
            )

        self.create_line(
            0, self.origin_y,
            self.winfo_width(), self.origin_y,
            fill="#168b94",
            dash=(5, 3)
        )

        self.create_text(
            12, 12,
            text=self.title,
            anchor="nw",
            fill="#243746",
            font=("TkDefaultFont", 11, "bold")
        )

        self.create_text(
            self.winfo_width() - 12, 12,
            text=f"{self.zoom:.2f}x",
            anchor="ne",
            fill="#526879"
        )

        self.draw_selection()

    def draw_selection(self):

        self.delete("selection")

        px, py = self.project(
            self.app.selected
        )

        self.create_line(
            px, 25,
            px, self.winfo_height(),
            fill="#cc861d",
            dash=(4, 3),
            tags="selection"
        )

        self.create_line(
            0, py,
            self.winfo_width(), py,
            fill="#cc861d",
            dash=(4, 3),
            tags="selection"
        )

        self.create_oval(
            px - 5, py - 5,
            px + 5, py + 5,
            fill="#e6a23c",
            outline="#744b15",
            width=2,
            tags="selection"
        )

    def select_point(self, event):

        u, v = self.unproject(
            event.x, event.y
        )

        self.app.selected[self.horizontal] = u
        self.app.selected[self.vertical] = v

        self.app.update_selection()

    def mouse_position(self, event):

        u, v = self.unproject(
            event.x, event.y
        )

        axes = "XYZ"

        self.app.mouse_text.set(
            f"{self.title} | "
            f"{axes[self.horizontal]} = {u:.2f} m | "
            f"{axes[self.vertical]} = {v:.2f} m"
        )

    def wheel(self, event):

        before = self.unproject(
            event.x, event.y
        )

        zoom_in = (
            getattr(event, "num", None) == 4
            or getattr(event, "delta", 0) > 0
        )

        factor = 1.15 if zoom_in else 1 / 1.15

        self.zoom = max(
            0.25,
            min(20.0, self.zoom * factor)
        )

        self.calculate_transform()

        point = [0.0, 0.0, 0.0]

        point[self.horizontal] = before[0]
        point[self.vertical] = before[1]

        px, py = self.project(point)

        self.pan_x += event.x - px
        self.pan_y += event.y - py

        self.redraw()

    def pan_start(self, event):

        self.drag_start = (
            event.x,
            event.y,
            self.pan_x,
            self.pan_y
        )

    def pan_move(self, event):

        if self.drag_start is None:
            return

        x, y, px, py = self.drag_start

        self.pan_x = px + event.x - x
        self.pan_y = py + event.y - y

        self.schedule_draw()

    def reset_view(self):

        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0

        self.redraw()


class GeometryInspector:

    def __init__(self, root, geometry):

        self.root = root
        self.geometry = geometry

        self.selected = [
            0.0,
            0.0,
            geometry.bounds[2][0]
        ]

        self.show_grid = tk.BooleanVar(value=True)
        self.wireframe = tk.BooleanVar(value=False)

        self.mouse_text = tk.StringVar(
            value="Move mouse over a vessel view"
        )

        self.coordinate_text = tk.StringVar()

        self.root.title(
            f"SeaTraffic Geometry Inspector - {VERSION}"
        )

        self.root.geometry("1400x900")
        self.root.minsize(900, 600)

        self.build_interface()
        self.update_selection()

    def build_interface(self):

        header = ttk.Frame(
            self.root, padding=10
        )

        header.pack(fill="x")

        ttk.Label(
            header,
            text="SeaTraffic Vessel Geometry Inspector",
            font=("TkDefaultFont", 17, "bold")
        ).pack(anchor="w")

        ttk.Label(
            header,
            text=self.geometry.filename.name
        ).pack(anchor="w")

        x, y, z = self.geometry.bounds

        ttk.Label(
            header,
            text=(
                f"Length: {z[1]-z[0]:.2f} m    "
                f"Beam: {x[1]-x[0]:.2f} m    "
                f"Height: {y[1]-y[0]:.2f} m    "
                f"Triangles: {len(self.geometry.triangles)}"
            )
        ).pack(anchor="w", pady=(5, 0))

        toolbar = ttk.Frame(
            self.root, padding=(10, 4)
        )

        toolbar.pack(fill="x")

        ttk.Checkbutton(
            toolbar,
            text="Coordinate grid",
            variable=self.show_grid,
            command=self.redraw_all
        ).pack(side="left", padx=5)

        ttk.Checkbutton(
            toolbar,
            text="Wireframe",
            variable=self.wireframe,
            command=self.redraw_all
        ).pack(side="left", padx=5)

        ttk.Button(
            toolbar,
            text="Reset views",
            command=self.reset_views
        ).pack(side="left", padx=5)

        ttk.Button(
            toolbar,
            text="Reset selection",
            command=self.reset_selection
        ).pack(side="left", padx=5)

        ttk.Button(
            toolbar,
            text="Copy XYZ",
            command=self.copy_coordinates
        ).pack(side="left", padx=5)

        ttk.Button(
            toolbar,
            text="Close",
            command=self.root.destroy
        ).pack(side="right", padx=5)

        panel = ttk.Frame(
            self.root, padding=8
        )

        panel.pack(
            fill="both", expand=True
        )

        for row in range(2):
            panel.rowconfigure(row, weight=1)

        for column in range(2):
            panel.columnconfigure(column, weight=1)

        self.views = [

            GeometryView(
                panel, self,
                "SIDE - STARBOARD (Z / Y)",
                2, 1, 0
            ),

            GeometryView(
                panel, self,
                "PLAN (Z / X)",
                2, 0, 1,
                flip=False
            ),

            GeometryView(
                panel, self,
                "BOW (X / Y)",
                0, 1, 2,
                reverse=True
            ),

            GeometryView(
                panel, self,
                "STERN (X / Y)",
                0, 1, 2,
                flip=True
            )
        ]

        for i, view in enumerate(self.views):

            view.grid(
                row=i // 2,
                column=i % 2,
                sticky="nsew",
                padx=4,
                pady=4
            )

        footer = ttk.Frame(
            self.root, padding=10
        )

        footer.pack(fill="x")

        ttk.Label(
            footer,
            textvariable=self.coordinate_text,
            font=("TkDefaultFont", 13, "bold")
        ).pack(anchor="w")

        ttk.Label(
            footer,
            textvariable=self.mouse_text
        ).pack(anchor="w", pady=4)

        ttk.Label(
            footer,
            text=(
                "Left click: select coordinates | "
                "Mouse wheel: zoom | "
                "Right drag: pan"
            )
        ).pack(anchor="w")

        ttk.Label(
            footer,
            text=(
                "READ-ONLY PROTOTYPE - "
                "No vessel files are modified"
            )
        ).pack(anchor="w", pady=(4, 0))

    def redraw_all(self):

        for view in self.views:
            view.redraw()

    def reset_views(self):

        for view in self.views:
            view.reset_view()

    def reset_selection(self):

        self.selected = [
            0.0,
            0.0,
            self.geometry.bounds[2][0]
        ]

        self.update_selection()

    def update_selection(self):

        x, y, z = self.selected

        self.coordinate_text.set(
            f"Selected position: "
            f"X = {x:.3f} m    "
            f"Y = {y:.3f} m    "
            f"Z = {z:.3f} m"
        )

        for view in self.views:
            view.draw_selection()

    def copy_coordinates(self):

        value = " ".join(
            f"{v:.4f}" for v in self.selected
        )

        self.root.clipboard_clear()
        self.root.clipboard_append(value)

        self.mouse_text.set(
            f"Copied XYZ: {value}"
        )


def main():

    if len(sys.argv) != 2:

        raise SystemExit(
            "Usage: vessel_geometry_viewer.py model.obj"
        )

    geometry = VesselGeometry(sys.argv[1])

    root = tk.Tk()

    GeometryInspector(root, geometry)

    print("PASS: Geometry viewer initialised")
    print("Viewer version:", VERSION)

    root.mainloop()

    print("PASS: Geometry viewer closed normally")


if __name__ == "__main__":
    main()
