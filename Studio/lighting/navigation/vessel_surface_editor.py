#!/usr/bin/env python3

import sys
import tkinter as tk

from vessel_geometry_viewer import VesselGeometry

from vessel_validation_editor import ValidationEditor

from lighting_surface_validator import (
    VERSION,
    VesselSurface,
    combine_surface_findings,
)


class SurfaceValidationEditor(ValidationEditor):

    def __init__(self, root, geometry):

        self.surface = VesselSurface(
            geometry.filename
        )

        print(
            "Surface triangles:",
            len(self.surface.triangles)
        )

        super().__init__(root, geometry)

        self.root.title(
            f"SeaTraffic Surface Editor - {VERSION}"
        )

    def findings(self):

        base = super().findings()

        return combine_surface_findings(
            base,
            self.lights,
            self.surface
        )


def main():

    if len(sys.argv) != 2:

        raise SystemExit(
            "Usage: vessel_surface_editor.py model.obj"
        )

    geometry = VesselGeometry(sys.argv[1])

    root = tk.Tk()

    editor = SurfaceValidationEditor(
        root,
        geometry
    )

    print("PASS: Surface editor initialised")
    print("Editor version:", VERSION)

    root.mainloop()

    print(
        "Surface cache:",
        editor.surface.nearest.cache_info()
    )

    print("PASS: Surface editor closed normally")


if __name__ == "__main__":
    main()
