#!/usr/bin/env python3

import sys
import tkinter as tk

from tkinter import ttk

from vessel_geometry_viewer import (
    VesselGeometry,
    GeometryView,
    GeometryInspector,
)


VERSION = "H2.3c.1"


LIGHT_TYPES = (
    (
        "port",
        "Port navigation",
        "#ed4141",
        "ship_nav_left"
    ),
    (
        "starboard",
        "Starboard navigation",
        "#20bd60",
        "ship_nav_right"
    ),
    (
        "forward_masthead",
        "Forward masthead",
        "#ffffff",
        "ship_mast_powered"
    ),
    (
        "aft_masthead",
        "Aft masthead",
        "#ffffff",
        "ship_mast_powered"
    ),
    (
        "stern",
        "Stern navigation",
        "#ffffff",
        "ship_nav_tail"
    ),
    (
        "all_round_white",
        "All-round white",
        "#ffffff",
        "ship_mast_powered_omni"
    ),
)


class LightingView(GeometryView):

    def __init__(self, *args, **kwargs):

        super().__init__(*args, **kwargs)

        self.bind(
            "<ButtonRelease-3>",
            self.pan_end
        )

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
                outline=(
                    "#647d90"
                    if wire else colour
                ),
                width=0.6
            )

        self.create_line(
            0,
            self.origin_y,
            self.winfo_width(),
            self.origin_y,
            fill="#168b94",
            dash=(5, 3)
        )

        self.draw_selection()
        self.draw_labels()

    def draw_labels(self):

        self.delete("fixed_label")

        width = self.winfo_width()
        height = self.winfo_height()

        self.create_text(
            12, 12,
            text=self.title,
            anchor="nw",
            fill="#243746",
            font=("TkDefaultFont", 10, "bold"),
            tags="fixed_label"
        )

        self.create_text(
            width - 12, 12,
            text=f"{self.zoom:.2f}x",
            anchor="ne",
            fill="#526879",
            tags="fixed_label"
        )

        if self.horizontal == 2:

            left = "BOW"
            right = "STERN"

        elif self.flip:

            left = "STARBOARD"
            right = "PORT"

        else:

            left = "PORT"
            right = "STARBOARD"

        self.create_text(
            12, height - 28,
            text=left,
            anchor="w",
            fill="#526879",
            tags="fixed_label"
        )

        self.create_text(
            width - 12, height - 28,
            text=right,
            anchor="e",
            fill="#526879",
            tags="fixed_label"
        )

        if self.vertical == 0:

            self.create_text(
                width / 2, 30,
                text="STARBOARD (+X)",
                fill="#526879",
                tags="fixed_label"
            )

            self.create_text(
                width / 2, height - 28,
                text="PORT (-X)",
                fill="#526879",
                tags="fixed_label"
            )

    def draw_selection(self):

        super().draw_selection()

        self.draw_lights()

    def draw_lights(self):

        self.delete("light_marker")

        for key, name, colour, native in LIGHT_TYPES:

            position = self.app.lights.get(key)

            if position is None:
                continue

            px, py = self.project(position)

            selected = (
                key == self.app.active_light
            )

            radius = 6 if selected else 4

            if selected:

                self.create_oval(
                    px - 10,
                    py - 10,
                    px + 10,
                    py + 10,
                    outline="#e6a23c",
                    width=2,
                    tags="light_marker"
                )

            self.create_oval(
                px - radius,
                py - radius,
                px + radius,
                py + radius,
                fill=colour,
                outline="#34495e",
                width=1.5,
                tags="light_marker"
            )

            if selected:

                self.create_text(
                    px + 12,
                    py - 12,
                    text=name,
                    anchor="w",
                    fill="#243746",
                    font=("TkDefaultFont", 9, "bold"),
                    tags="light_marker"
                )

    def select_point(self, event):

        u, v = self.unproject(
            event.x, event.y
        )

        point = list(self.app.selected)

        point[self.horizontal] = u
        point[self.vertical] = v

        self.app.selected = point

        if self.app.active_light is not None:

            self.app.lights[
                self.app.active_light
            ] = tuple(point)

        self.app.update_selection()

    def pan_start(self, event):

        if self.pending_draw is not None:

            self.after_cancel(self.pending_draw)
            self.pending_draw = None

            self.redraw()

        self.drag_start = (
            event.x,
            event.y
        )

    def pan_move(self, event):

        if self.drag_start is None:
            return

        old_x, old_y = self.drag_start

        dx = event.x - old_x
        dy = event.y - old_y

        self.pan_x += dx
        self.pan_y += dy

        self.origin_x += dx
        self.origin_y += dy

        # Move existing Canvas items rather than
        # recreating all vessel triangles.

        self.move("all", dx, dy)

        self.drag_start = (
            event.x,
            event.y
        )

        self.draw_labels()

    def pan_end(self, event):

        self.drag_start = None

        self.redraw()


class LightingEditor(GeometryInspector):

    def __init__(self, root, geometry):

        self.lights = {
            key: None
            for key, name, colour, native
            in LIGHT_TYPES
        }

        self.active_light = None

        self.palette_buttons = {}
        self.palette_status = {}

        super().__init__(root, geometry)

        self.root.title(
            f"SeaTraffic Vessel Lighting Editor - {VERSION}"
        )

    def build_interface(self):

        self.root.geometry("1450x900")

        header = ttk.Frame(
            self.root,
            padding=10
        )

        header.pack(fill="x")

        ttk.Label(
            header,
            text="SeaTraffic Vessel Lighting Editor",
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
            self.root,
            padding=(10, 4)
        )

        toolbar.pack(fill="x")

        ttk.Checkbutton(
            toolbar,
            text="Coordinate grid",
            variable=self.show_grid,
            command=self.redraw_all
        ).pack(side="left", padx=4)

        ttk.Checkbutton(
            toolbar,
            text="Wireframe",
            variable=self.wireframe,
            command=self.redraw_all
        ).pack(side="left", padx=4)

        ttk.Button(
            toolbar,
            text="Reset views",
            command=self.reset_views
        ).pack(side="left", padx=4)

        ttk.Button(
            toolbar,
            text="Inspect geometry",
            command=self.inspect_mode
        ).pack(side="left", padx=4)

        ttk.Button(
            toolbar,
            text="Copy XYZ",
            command=self.copy_coordinates
        ).pack(side="left", padx=4)

        ttk.Button(
            toolbar,
            text="Close",
            command=self.root.destroy
        ).pack(side="right", padx=4)

        body = ttk.Frame(
            self.root,
            padding=8
        )

        body.pack(
            fill="both",
            expand=True
        )

        panel = ttk.Frame(body)

        panel.pack(
            side="left",
            fill="both",
            expand=True
        )

        for row in range(2):
            panel.rowconfigure(row, weight=1)

        for column in range(2):
            panel.columnconfigure(column, weight=1)

        self.views = [

            LightingView(
                panel, self,
                "SIDE - STARBOARD (Z / Y)",
                2, 1, 0
            ),

            LightingView(
                panel, self,
                "PLAN (Z / X)",
                2, 0, 1
            ),

            LightingView(
                panel, self,
                "BOW (X / Y)",
                0, 1, 2,
                reverse=True
            ),

            LightingView(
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

        palette = ttk.LabelFrame(
            body,
            text="Lighting palette",
            padding=10
        )

        palette.pack(
            side="right",
            fill="y",
            padx=(8, 0)
        )

        self.active_text = tk.StringVar(
            value="Geometry inspection mode"
        )

        ttk.Label(
            palette,
            textvariable=self.active_text,
            wraplength=205
        ).pack(
            anchor="w",
            pady=(0, 10)
        )

        for key, name, colour, native in LIGHT_TYPES:

            item = ttk.Frame(palette)

            item.pack(
                fill="x",
                pady=5
            )

            swatch = tk.Canvas(
                item,
                width=24,
                height=24,
                highlightthickness=0,
                background="#455563"
            )

            swatch.pack(
                side="left",
                padx=(0, 6)
            )

            swatch.create_oval(
                6, 6, 18, 18,
                fill=colour,
                outline="#aab8c5"
            )

            controls = ttk.Frame(item)

            controls.pack(
                side="left",
                fill="x",
                expand=True
            )

            button = ttk.Button(
                controls,
                text=name,
                command=lambda k=key: self.select_light(k)
            )

            button.pack(fill="x")

            self.palette_buttons[key] = button

            status = tk.StringVar(
                value="Not positioned"
            )

            self.palette_status[key] = status

            ttk.Label(
                controls,
                textvariable=status,
                font=("TkDefaultFont", 9)
            ).pack(anchor="w")

        ttk.Separator(
            palette
        ).pack(fill="x", pady=10)

        ttk.Button(
            palette,
            text="Remove selected light",
            command=self.remove_light
        ).pack(fill="x", pady=3)

        ttk.Button(
            palette,
            text="Clear all lights",
            command=self.clear_lights
        ).pack(fill="x", pady=3)

        ttk.Button(
            palette,
            text="Copy light definitions",
            command=self.copy_lights
        ).pack(fill="x", pady=3)

        self.count_text = tk.StringVar()

        ttk.Label(
            palette,
            textvariable=self.count_text
        ).pack(anchor="w", pady=10)

        ttk.Label(
            palette,
            text=(
                "Select a light, then click "
                "on the vessel.\n\n"
                "Use a second view to adjust "
                "the remaining coordinate.\n\n"
                "Family defaults will be "
                "introduced in H2.3d."
            ),
            wraplength=205,
            justify="left"
        ).pack(anchor="w")

        footer = ttk.Frame(
            self.root,
            padding=10
        )

        footer.pack(fill="x")

        ttk.Label(
            footer,
            textvariable=self.coordinate_text,
            font=("TkDefaultFont", 12, "bold")
        ).pack(anchor="w")

        ttk.Label(
            footer,
            textvariable=self.mouse_text
        ).pack(anchor="w", pady=3)

        ttk.Label(
            footer,
            text=(
                "Left click: position | "
                "Mouse wheel: zoom | "
                "Right drag: pan"
            )
        ).pack(anchor="w")

        ttk.Label(
            footer,
            text=(
                "PROTOTYPE ONLY - "
                "No vessel files are modified"
            )
        ).pack(anchor="w", pady=(4, 0))

    def select_light(self, key):

        self.active_light = key

        position = self.lights[key]

        if position is not None:

            self.selected = list(position)

        else:

            xmin, xmax = self.geometry.bounds[0]

            x = 0.0

            if key == "port":
                x = xmin

            elif key == "starboard":
                x = xmax

            self.selected = [
                x,
                self.selected[1],
                self.selected[2]
            ]

        self.update_selection()

    def inspect_mode(self):

        self.active_light = None

        self.update_selection()

    def remove_light(self):

        if self.active_light is not None:

            self.lights[self.active_light] = None

        self.update_selection()

    def clear_lights(self):

        for key in self.lights:
            self.lights[key] = None

        self.active_light = None

        self.update_selection()

    def update_selection(self):

        super().update_selection()

        count = 0

        for key, name, colour, native in LIGHT_TYPES:

            position = self.lights[key]

            button = self.palette_buttons[key]

            button.configure(
                text=(
                    "> " + name
                    if key == self.active_light
                    else name
                )
            )

            if position is None:

                self.palette_status[key].set(
                    "Not positioned"
                )

            else:

                count += 1

                self.palette_status[key].set(
                    "Position assigned"
                )

        self.count_text.set(
            f"{count} of {len(LIGHT_TYPES)} lights positioned"
        )

        if self.active_light is None:

            self.active_text.set(
                "Geometry inspection mode"
            )

        else:

            name = next(
                item[1]
                for item in LIGHT_TYPES
                if item[0] == self.active_light
            )

            self.active_text.set(
                f"Selected: {name}"
            )

    def copy_lights(self):

        lines = []

        for key, name, colour, native in LIGHT_TYPES:

            position = self.lights[key]

            if position is None:
                continue

            x, y, z = position

            lines.append(
                f"LIGHT_NAMED {native} "
                f"{x:.4f} {y:.4f} {z:.4f}"
            )

        if not lines:

            self.mouse_text.set(
                "No lights positioned"
            )

            return

        result = "\n".join(lines)

        self.root.clipboard_clear()
        self.root.clipboard_append(result)

        print()
        print("===== PREVIEW LIGHT DEFINITIONS =====")
        print(result)
        print("PREVIEW ONLY - NOT DEPLOYED")

        self.mouse_text.set(
            f"Copied {len(lines)} preview light definitions"
        )


def main():

    if len(sys.argv) != 2:

        raise SystemExit(
            "Usage: vessel_lighting_editor.py model.obj"
        )

    geometry = VesselGeometry(sys.argv[1])

    root = tk.Tk()

    LightingEditor(root, geometry)

    print("PASS: Lighting editor initialised")
    print("Editor version:", VERSION)

    root.mainloop()

    print("PASS: Lighting editor closed normally")


if __name__ == "__main__":
    main()
