#!/usr/bin/env python3

import json
import math
import os
import sys
import hashlib
import tkinter as tk

from pathlib import Path
from tkinter import ttk, messagebox

from vessel_geometry_viewer import VesselGeometry

from vessel_lighting_editor import (
    LIGHT_TYPES,
    LightingView,
)

from vessel_family_lighting_editor import (
    FamilyLightingEditor,
    fingerprint,
)


VERSION = "H2.3e.1"

WORK = Path(__file__).resolve().parent

CONFIG_DIR = WORK / "configurations"

CENTRED_LIGHTS = {
    "forward_masthead",
    "aft_masthead",
    "stern",
}

LIGHT_KEYS = {
    item[0] for item in LIGHT_TYPES
}


class ConfigurationEditor(FamilyLightingEditor):

    def __init__(self, root, geometry):

        self.ready = False
        self.saved_snapshot = None

        self.show_crosshairs = tk.BooleanVar(
            master=root,
            value=True
        )

        self.model_hash = hashlib.sha256(
            geometry.filename.read_bytes()
        ).hexdigest()

        self.config_path = (
            CONFIG_DIR
            / (
                geometry.filename.stem
                + "-"
                + self.model_hash[:12]
                + ".json"
            )
        )

        super().__init__(root, geometry)

        self.root.title(
            f"SeaTraffic Configuration Editor - {VERSION}"
        )

        self.install_configuration_controls()
        self.install_visual_controls()

        self.ready = True

        self.saved_snapshot = self.snapshot()

        self.update_selection()
        self.redraw_all()

        self.root.protocol(
            "WM_DELETE_WINDOW",
            self.close_editor
        )

        print("Configuration:", self.config_path)

        if self.config_path.is_file():

            self.load_configuration(
                confirm=False
            )

    def install_configuration_controls(self):

        palette = None

        def search(widget):

            nonlocal palette

            for child in widget.winfo_children():

                if isinstance(child, ttk.LabelFrame):

                    if child.cget("text") == "Lighting palette":
                        palette = child
                        return

                search(child)

        search(self.root)

        if palette is None:
            raise RuntimeError(
                "Lighting palette not found"
            )

        self.centreline_control = None
        self.mirror_control = None

        def update_controls(widget):

            for child in widget.winfo_children():

                if isinstance(child, ttk.Checkbutton):

                    label = child.cget("text")

                    if label == "Centreline assistance":

                        self.centreline_control = child

                        child.configure(
                            text="Keep lights centred",
                            command=self.centreline_changed
                        )

                    elif label == "Mirror navigation lights":

                        self.mirror_control = child

                        child.configure(
                            command=self.mirror_changed
                        )

                update_controls(child)

        update_controls(palette)

        if self.centreline_control is None:
            raise RuntimeError(
                "Centreline control not found"
            )

        if self.mirror_control is None:
            raise RuntimeError(
                "Mirror control not found"
            )

        # Keep the configuration buttons near
        # the top of the palette.

        controls = ttk.Frame(palette)

        first = palette.winfo_children()[0]

        controls.pack(
            fill="x",
            before=first,
            pady=(0, 6)
        )

        ttk.Button(
            controls,
            text="Save configuration",
            command=self.save_configuration
        ).pack(fill="x", pady=2)

        ttk.Button(
            controls,
            text="Load configuration",
            command=self.load_configuration
        ).pack(fill="x", pady=2)

        self.save_status = tk.StringVar(
            master=self.root,
            value="Using family defaults"
        )

        ttk.Label(
            controls,
            textvariable=self.save_status,
            wraplength=205
        ).pack(anchor="w", pady=3)

        ttk.Separator(
            controls
        ).pack(fill="x", pady=3)

        # Route the inherited Close button through
        # the unsaved-change protection.

        def replace_close(widget):

            for child in widget.winfo_children():

                if isinstance(child, ttk.Button):

                    if child.cget("text") == "Close":

                        child.configure(
                            command=self.close_editor
                        )

                replace_close(child)

        replace_close(self.root)

    def install_visual_controls(self):

        toolbar = None

        def search(widget):

            nonlocal toolbar

            for child in widget.winfo_children():

                if isinstance(child, ttk.Checkbutton):

                    if child.cget("text") == "Wireframe":
                        toolbar = child.master
                        return

                search(child)

        search(self.root)

        if toolbar is None:
            raise RuntimeError(
                "Geometry toolbar not found"
            )

        ttk.Checkbutton(
            toolbar,
            text="Show crosshairs",
            variable=self.show_crosshairs,
            command=self.update_selection
        ).pack(side="left", padx=4)

        # Extend each existing view without
        # modifying the accepted base modules.

        for view in self.views:

            original_draw = view.draw_selection

            def draw_selection(
                v=view,
                base=original_draw
            ):

                base()

                if not self.show_crosshairs.get():

                    v.delete("selection")

                self.draw_centreline(v)

                v.tag_raise("selection")
                v.tag_raise("light_marker")
                v.tag_raise("fixed_label")

            view.draw_selection = draw_selection

    def draw_centreline(self, view):

        view.delete("vessel_centreline")

        # The longitudinal centreline is X = 0.
        # In plan view it is horizontal.
        # In bow and stern views it is vertical.

        px, py = view.project(
            (0.0, 0.0, 0.0)
        )

        if view.vertical == 0:

            view.create_line(
                0,
                py,
                view.winfo_width(),
                py,
                fill="#087dba",
                width=1.5,
                dash=(7, 4),
                tags="vessel_centreline"
            )

        elif view.horizontal == 0:

            view.create_line(
                px,
                28,
                px,
                view.winfo_height(),
                fill="#087dba",
                width=1.5,
                dash=(7, 4),
                tags="vessel_centreline"
            )

        else:
            return

        view.create_text(
            12,
            34,
            text="Centreline X = 0",
            anchor="nw",
            fill="#087dba",
            font=("TkDefaultFont", 9),
            tags="vessel_centreline"
        )

    def centreline_changed(self):

        key = self.active_light

        if (
            self.centreline.get()
            and key in CENTRED_LIGHTS
        ):

            position = self.lights[key]

            if position is not None:

                self.lights[key] = (
                    0.0,
                    position[1],
                    position[2]
                )

                self.selected = list(
                    self.lights[key]
                )

            else:

                self.selected[0] = 0.0

            self.mouse_text.set(
                "Selected light centred: X = 0"
            )

        self.update_selection()

    def mirror_changed(self):

        key = self.active_light

        if (
            self.mirror_lights.get()
            and key in ("port", "starboard")
            and self.lights[key] is not None
        ):

            x, y, z = self.lights[key]

            x = (
                -abs(x)
                if key == "port"
                else abs(x)
            )

            opposite = (
                "starboard"
                if key == "port"
                else "port"
            )

            self.lights[key] = (x, y, z)

            self.lights[opposite] = (
                -x, y, z
            )

            self.selected = [x, y, z]

        self.update_selection()

    def snapshot(self):

        return {
            "lights": {
                key: (
                    list(position)
                    if position is not None
                    else None
                )
                for key, position
                in self.lights.items()
            },
            "mirror_navigation": (
                self.mirror_lights.get()
            ),
            "keep_centred": (
                self.centreline.get()
            ),
        }

    def update_selection(self):

        super().update_selection()

        if not self.ready:
            return

        if self.active_light in CENTRED_LIGHTS:

            self.centreline_control.state(
                ["!disabled"]
            )

        else:

            self.centreline_control.state(
                ["disabled"]
            )

        if self.active_light in (
            "port", "starboard"
        ):

            self.mirror_control.state(
                ["!disabled"]
            )

        else:

            self.mirror_control.state(
                ["disabled"]
            )

        dirty = (
            self.snapshot()
            != self.saved_snapshot
        )

        if dirty:

            status = "Unsaved changes"

        elif self.config_path.is_file():

            status = "Configuration saved"

        else:

            status = "No saved configuration"

        self.save_status.set(status)

    def select_light(self, key):

        super().select_light(key)

        if (
            self.centreline.get()
            and key in CENTRED_LIGHTS
        ):

            self.centreline_changed()

    def save_configuration(self):

        data = {
            "schema_version": 1,
            "editor_version": VERSION,
            "model": self.geometry.filename.name,
            "model_sha256": self.model_hash,
            "geometry_sha256": fingerprint(
                self.geometry.filename
            ),
            "profile_id": (
                self.profile["profile_id"]
                if self.recognised
                else None
            ),
            "configuration": self.snapshot()
        }

        temporary = self.config_path.with_suffix(
            ".json.tmp"
        )

        try:

            CONFIG_DIR.mkdir(
                parents=True,
                exist_ok=True
            )

            with temporary.open(
                "w",
                encoding="utf-8"
            ) as handle:

                json.dump(
                    data,
                    handle,
                    indent=4,
                    allow_nan=False
                )

                handle.write("\n")
                handle.flush()

                os.fsync(handle.fileno())

            os.replace(
                temporary,
                self.config_path
            )

        except Exception as exc:

            messagebox.showerror(
                "Save failed",
                str(exc),
                parent=self.root
            )

            return False

        self.saved_snapshot = self.snapshot()

        self.update_selection()

        print(
            "PASS: Configuration saved:",
            self.config_path
        )

        self.mouse_text.set(
            "Vessel configuration saved"
        )

        return True

    def validate_configuration(self, data):

        if data.get("schema_version") != 1:

            raise ValueError(
                "Unsupported configuration schema"
            )

        if data.get("model") != (
            self.geometry.filename.name
        ):

            raise ValueError(
                "Configuration belongs to another vessel"
            )

        if data.get("model_sha256") != self.model_hash:

            raise ValueError(
                "Vessel model has changed"
            )

        if data.get("geometry_sha256") != fingerprint(
            self.geometry.filename
        ):

            raise ValueError(
                "Geometry fingerprint mismatch"
            )

        expected_profile = (
            self.profile["profile_id"]
            if self.recognised
            else None
        )

        if data.get("profile_id") != expected_profile:

            raise ValueError(
                "Lighting family mismatch"
            )

        config = data["configuration"]

        lights = config["lights"]

        if set(lights) != LIGHT_KEYS:

            raise ValueError(
                "Invalid lighting configuration"
            )

        validated = {}

        for key, position in lights.items():

            if position is None:

                validated[key] = None
                continue

            if (
                not isinstance(position, list)
                or len(position) != 3
            ):

                raise ValueError(
                    f"Invalid position: {key}"
                )

            if not all(
                type(value) in (int, float)
                and math.isfinite(value)
                for value in position
            ):

                raise ValueError(
                    f"Invalid coordinates: {key}"
                )

            validated[key] = tuple(
                float(value)
                for value in position
            )

        for key in (
            "mirror_navigation",
            "keep_centred"
        ):

            if type(config[key]) is not bool:

                raise ValueError(
                    f"Invalid setting: {key}"
                )

        return validated, config

    def load_configuration(
        self,
        confirm=True
    ):

        if not self.config_path.is_file():

            if confirm:

                messagebox.showinfo(
                    "Load configuration",
                    "No saved configuration for this vessel.",
                    parent=self.root
                )

            return False

        if (
            confirm
            and self.snapshot()
            != self.saved_snapshot
        ):

            if not messagebox.askyesno(
                "Load configuration",
                "Discard unsaved changes?",
                parent=self.root
            ):

                return False

        try:

            data = json.loads(
                self.config_path.read_text(
                    encoding="utf-8"
                )
            )

            lights, config = (
                self.validate_configuration(data)
            )

        except Exception as exc:

            messagebox.showerror(
                "Load failed",
                str(exc),
                parent=self.root
            )

            print(
                "FAIL: Configuration rejected:",
                exc
            )

            return False

        self.lights = lights

        self.mirror_lights.set(
            config["mirror_navigation"]
        )

        self.centreline.set(
            config["keep_centred"]
        )

        self.active_light = None

        self.selected = [0.0, 0.0, 0.0]

        self.saved_snapshot = self.snapshot()

        self.update_selection()

        print(
            "PASS: Configuration loaded:",
            self.config_path
        )

        self.mouse_text.set(
            "Saved vessel configuration restored"
        )

        return True

    def close_editor(self):

        if (
            self.snapshot()
            != self.saved_snapshot
        ):

            answer = messagebox.askyesnocancel(
                "Unsaved configuration",
                "Save lighting changes before closing?",
                parent=self.root
            )

            if answer is None:
                return

            if answer:

                if not self.save_configuration():
                    return

        self.root.destroy()


def main():

    if len(sys.argv) != 2:

        raise SystemExit(
            "Usage: "
            "vessel_configuration_editor.py model.obj"
        )

    geometry = VesselGeometry(sys.argv[1])

    root = tk.Tk()

    ConfigurationEditor(root, geometry)

    print("PASS: Configuration editor initialised")
    print("Editor version:", VERSION)

    root.mainloop()

    print("PASS: Configuration editor closed normally")


if __name__ == "__main__":
    main()
