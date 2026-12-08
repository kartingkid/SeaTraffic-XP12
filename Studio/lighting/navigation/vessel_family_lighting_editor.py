#!/usr/bin/env python3

import hashlib
import json
import sys
import tkinter as tk

from pathlib import Path
from tkinter import ttk

from vessel_geometry_viewer import VesselGeometry

from vessel_lighting_editor import (
    LightingEditor,
    LightingView,
    LIGHT_TYPES,
)


VERSION = "H5.1"

PROFILE_PATH = None


def resolve_profile(path):
    geometry_hash = fingerprint(path)
    if PROFILE_PATH is not None:
        candidates = [Path(PROFILE_PATH)]
    else:
        candidates = sorted((Path(__file__).resolve().parent.parent / "profiles").glob("*.json"))
    matches = [data for candidate in candidates
               for data in [json.loads(candidate.read_text(encoding="utf-8"))]
               if data["geometry_sha256"] == geometry_hash]
    if len(matches) != 1:
        raise ValueError("Unknown or ambiguous vessel family; no defaults applied")
    profile = matches[0]
    if set(profile["defaults"]) != {item[0] for item in LIGHT_TYPES}:
        raise ValueError("Invalid family light keys")
    return profile


def fingerprint(path):

    records = []

    for line in Path(path).read_text(
        encoding="utf-8",
        errors="replace"
    ).splitlines():

        fields = line.split("#", 1)[0].split()

        if fields and fields[0] in (
            "VT", "IDX", "IDX10", "TRIS"
        ):
            records.append(" ".join(fields))

    return hashlib.sha256(
        "\n".join(records).encode("utf-8")
    ).hexdigest()


class FamilyLightingEditor(LightingEditor):

    def __init__(self, root, geometry):

        self.profile = resolve_profile(geometry.filename)
        self.recognised = True
        self.family_label = f"{self.profile['profile_id']} - {self.profile['family']}"

        self.mirror_lights = tk.BooleanVar(
            master=root,
            value=self.recognised
        )

        self.centreline = tk.BooleanVar(
            master=root,
            value=self.recognised
        )

        self.profile_status = tk.StringVar(
            master=root
        )

        super().__init__(root, geometry)

        self.root.title(
            f"SeaTraffic Family Lighting Editor - {VERSION}"
        )

        self.correct_orientation()
        self.install_family_controls()
        self.restore_defaults()

        print(
            "Family recognition:",
            self.family_label
            if self.recognised
            else "UNKNOWN"
        )

    def correct_orientation(self):

        # Looking from the bow towards the stern:
        # starboard appears on the viewer's left.

        self.views[2].flip = True

        # Looking from the stern towards the bow:
        # port appears on the viewer's left.

        self.views[3].flip = False

        self.redraw_all()

    def install_family_controls(self):

        # Locate the existing lighting palette.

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

        # Insert family controls above the
        # existing palette contents.

        first = palette.winfo_children()[0]

        controls = ttk.Frame(palette)

        controls.pack(
            fill="x",
            before=first,
            pady=(0, 8)
        )

        ttk.Label(
            controls,
            text=(
                self.family_label
                if self.recognised
                else "Unknown vessel family"
            ),
            font=("TkDefaultFont", 11, "bold"),
            wraplength=205
        ).pack(anchor="w")

        ttk.Label(
            controls,
            textvariable=self.profile_status,
            wraplength=205
        ).pack(anchor="w", pady=3)

        ttk.Checkbutton(
            controls,
            text="Mirror navigation lights",
            variable=self.mirror_lights
        ).pack(anchor="w")

        ttk.Checkbutton(
            controls,
            text="Centreline assistance",
            variable=self.centreline
        ).pack(anchor="w")

        restore = ttk.Button(
            controls,
            text="Restore family defaults",
            command=self.restore_defaults
        )

        restore.pack(fill="x", pady=4)

        if not self.recognised:
            restore.state(["disabled"])

        ttk.Separator(
            controls
        ).pack(fill="x", pady=4)

        # Replace obsolete H2.3c instructions.

        for child in palette.winfo_children():

            if isinstance(child, ttk.Label):

                if "Family defaults will be" in child.cget("text"):

                    child.configure(
                        text=(
                            "Select a light and click "
                            "on the vessel.\n\n"
                            "Use another elevation "
                            "to refine its position."
                        )
                    )

        # Use the inherited geometry view's
        # click handling, then apply assistance.

        for view in self.views:

            view.bind(
                "<Button-1>",
                lambda event, v=view:
                    self.place_light(v, event)
            )

    def restore_defaults(self):

        if not self.recognised:

            self.profile_status.set(
                "No matching family profile"
            )

            self.update_selection()
            return

        self.lights = {
            key: (
                tuple(position)
                if position is not None
                else None
            )
            for key, position
            in self.profile["defaults"].items()
        }

        self.active_light = None

        self.mirror_lights.set(True)
        self.centreline.set(True)

        self.selected = [0.0, 0.0, 0.0]

        self.update_selection()

        print(f"PASS: {self.family_label} defaults restored")

    def select_light(self, key):

        super().select_light(key)

        if (
            self.recognised
            and self.lights[key] is None
            and key in self.profile["optional_positions"]
        ):

            self.selected = list(
                self.profile["optional_positions"][key]
            )

            self.update_selection()

    def place_light(self, view, event):

        u, v = view.unproject(
            event.x, event.y
        )

        point = list(self.selected)

        point[view.horizontal] = u
        point[view.vertical] = v

        key = self.active_light

        if key is None:

            self.selected = point
            self.update_selection()
            return

        if self.centreline.get():

            if key in (
                "forward_masthead",
                "aft_masthead",
                "stern"
            ):
                point[0] = 0.0

        if (
            self.mirror_lights.get()
            and key in ("port", "starboard")
        ):

            distance = abs(point[0])

            if key == "port":

                point[0] = -distance
                opposite = "starboard"

            else:

                point[0] = distance
                opposite = "port"

            self.lights[opposite] = (
                -point[0],
                point[1],
                point[2]
            )

        self.lights[key] = tuple(point)
        self.selected = point

        self.update_selection()

    def update_selection(self):

        super().update_selection()

        if not self.recognised:

            self.profile_status.set(
                "Manual configuration"
            )

            return

        defaults = self.profile["defaults"]

        matches = all(
            self.lights[key] == (
                tuple(position)
                if position is not None
                else None
            )
            for key, position in defaults.items()
        )

        self.profile_status.set(
            ("Family not configured" if self.profile.get("status") == "UNCONFIGURED"
             else "Family defaults - " + self.profile.get("status", "configured").lower())
            if matches
            else "Custom light positions"
        )


def main():

    if len(sys.argv) != 2:

        raise SystemExit(
            "Usage: "
            "vessel_family_lighting_editor.py model.obj"
        )

    geometry = VesselGeometry(sys.argv[1])

    root = tk.Tk()

    FamilyLightingEditor(root, geometry)

    print("PASS: Family lighting editor initialised")
    print("Editor version:", VERSION)

    root.mainloop()

    print("PASS: Family lighting editor closed normally")


if __name__ == "__main__":
    main()
