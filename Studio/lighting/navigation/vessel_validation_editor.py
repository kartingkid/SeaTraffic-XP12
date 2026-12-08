#!/usr/bin/env python3

import sys
import tkinter as tk

from tkinter import ttk, messagebox

from vessel_geometry_viewer import VesselGeometry

from vessel_configuration_editor import (
    ConfigurationEditor,
)

from lighting_validator import (
    VERSION,
    LIGHT_NAMES,
    read_bounds,
    validate_lighting,
    summarise,
)


class ValidationEditor(ConfigurationEditor):

    def __init__(self, root, geometry):

        self.validation_ready = False

        self.model_bounds = read_bounds(
            geometry.filename
        )

        super().__init__(root, geometry)

        self.root.title(
            f"SeaTraffic Validation Editor - {VERSION}"
        )

        self.install_validation_controls()

        self.validation_ready = True

        self.update_selection()

    def install_validation_controls(self):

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

        ttk.Button(
            toolbar,
            text="Validate lighting",
            command=self.show_validation
        ).pack(side="left", padx=5)

        self.validation_status = tk.StringVar(
            master=self.root
        )

        ttk.Label(
            toolbar,
            textvariable=self.validation_status
        ).pack(side="left", padx=5)

    def findings(self):

        return validate_lighting(
            self.lights,
            self.model_bounds,
            mirror_navigation=self.mirror_lights.get(),
            keep_centred=self.centreline.get(),
            known_orientation=self.recognised
        )

    def update_selection(self):

        super().update_selection()

        if not self.validation_ready:
            return

        counts = summarise(
            self.findings()
        )

        if counts["ERROR"]:

            status = (
                f'{counts["ERROR"]} error(s)'
            )

        elif counts["WARNING"]:

            status = (
                f'{counts["WARNING"]} warning(s)'
            )

        else:

            status = "Lighting checks passed"

        self.validation_status.set(status)

    def show_validation(self):

        findings = self.findings()

        counts = summarise(findings)

        window = tk.Toplevel(self.root)

        window.title(
            "Vessel lighting validation"
        )

        window.geometry("850x520")
        window.minsize(600, 350)
        window.transient(self.root)

        frame = ttk.Frame(
            window,
            padding=12
        )

        frame.pack(
            fill="both",
            expand=True
        )

        ttk.Label(
            frame,
            text=self.geometry.filename.name,
            font=("TkDefaultFont", 12, "bold")
        ).pack(anchor="w")

        summary = (
            f'Errors: {counts["ERROR"]}    '
            f'Warnings: {counts["WARNING"]}    '
            f'Individual checks passed: {counts["VALID"]}    '
            f'Optional: {counts["OPTIONAL"]}'
        )

        ttk.Label(
            frame,
            text=summary
        ).pack(anchor="w", pady=(5, 10))

        text_frame = ttk.Frame(frame)

        text_frame.pack(
            fill="both",
            expand=True
        )

        report = tk.Text(
            text_frame,
            wrap="word",
            padx=8,
            pady=8
        )

        scrollbar = ttk.Scrollbar(
            text_frame,
            orient="vertical",
            command=report.yview
        )

        report.configure(
            yscrollcommand=scrollbar.set
        )

        scrollbar.pack(
            side="right",
            fill="y"
        )

        report.pack(
            side="left",
            fill="both",
            expand=True
        )

        colours = {
            "ERROR": "#b42318",
            "WARNING": "#946200",
            "VALID": "#18753c",
            "OPTIONAL": "#666666",
        }

        for severity, colour in colours.items():

            report.tag_configure(
                severity,
                foreground=colour
            )

        order = {
            "ERROR": 0,
            "WARNING": 1,
            "VALID": 2,
            "OPTIONAL": 3,
        }

        ordered = sorted(
            findings,
            key=lambda item: order[item.severity]
        )

        lines = [
            "VESSEL LIGHTING VALIDATION",
            self.geometry.filename.name,
            summary,
            "",
        ]

        for item in ordered:

            line = (
                f"{item.severity}: "
                f"{item.message}"
            )

            report.insert(
                "end",
                line + "\n\n",
                item.severity
            )

            lines.append(line)

        if counts["ERROR"]:

            conclusion = (
                "Invalid configuration. "
                "Correct errors before saving."
            )

        elif counts["WARNING"]:

            conclusion = (
                "Review warnings before future deployment."
            )

        else:

            conclusion = (
                "All implemented coordinate checks passed."
            )

        report.insert(
            "end",
            conclusion + "\n\n"
        )

        report.insert(
            "end",
            "These checks do not verify physical mounting, "
            "visibility sectors or maritime compliance."
        )

        report.configure(state="disabled")

        lines.append(conclusion)

        buttons = ttk.Frame(frame)

        buttons.pack(
            fill="x",
            pady=(10, 0)
        )

        def copy_report():

            window.clipboard_clear()

            window.clipboard_append(
                "\n".join(lines)
            )

            window.update_idletasks()

        ttk.Button(
            buttons,
            text="Copy report",
            command=copy_report
        ).pack(side="left")

        ttk.Button(
            buttons,
            text="Close",
            command=window.destroy
        ).pack(side="right")

        print()
        print("===== LIGHTING VALIDATION =====")

        for line in lines:
            print(line)

    def save_configuration(self):

        counts = summarise(
            self.findings()
        )

        if counts["ERROR"]:

            messagebox.showerror(
                "Invalid lighting configuration",
                "Correct validation errors before saving.",
                parent=self.root
            )

            return False

        if counts["WARNING"]:

            if not messagebox.askyesno(
                "Lighting warnings",
                f'{counts["WARNING"]} warning(s) detected.\n\n'
                "Save this configuration as a draft?",
                parent=self.root
            ):

                return False

        return super().save_configuration()


def main():

    if len(sys.argv) != 2:

        raise SystemExit(
            "Usage: vessel_validation_editor.py model.obj"
        )

    geometry = VesselGeometry(sys.argv[1])

    root = tk.Tk()

    ValidationEditor(root, geometry)

    print("PASS: Validation editor initialised")
    print("Editor version:", VERSION)

    root.mainloop()

    print("PASS: Validation editor closed normally")


if __name__ == "__main__":
    main()
