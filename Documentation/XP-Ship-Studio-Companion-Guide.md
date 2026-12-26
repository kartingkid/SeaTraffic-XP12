# XP Ship Studio — optional SeaTraffic v3.5 companion

XP Ship Studio converts supported static FSX MDLX ship models to X-Plane OBJ8, previews the result and exports a combined model ready for the SeaTraffic Route Studio catalogue. It is not required for SeaTraffic; you may import existing compatible OBJ8 models directly.

## Requirements and launch

Use Python 3 with Tkinter, NumPy and Pillow. On Debian the system Python Tk package is normally python3-tk; a separate pyenv interpreter must have been built with Tk support. Use your chosen Python environment:

    python -m pip install numpy pillow
    python xp_ship_studio.py

Keep the converter's source modules together. Start without positional OBJ8 paths for a blank preview.

## Convert and export

1. Select an authorised FSX MDLX model, matching texture directory or files, and a new output folder. Use Auto LOD where available.
2. Convert and inspect the source components in Preview. Check bow direction, waterline, top and side views, day/night textures and UV orientation. Adjust day texture gamma only if necessary.
3. In Export to SeaTraffic, choose a display name, vessel category, confirm the source bow direction and choose the Studio incoming folder. Leave the thumbnail option selected if you want a local preview.
4. Inspect the saved Final OBJ8, including the landing/deck textures, and verify waterline and orientation. The combined export has a bow at Z=0 and waterline at Y=0. Import the final combined model, not the individual source components.
5. In Route Studio, import, review wakes, enable, save, assign and deploy. Refer to the v3.5 User and Technical Manual supplement.

The export produces a combined OBJ8, referenced textures, vessel metadata and an optional marked model-matched thumbnail. The sample fleet generator is available under Tools if desired.

## Scope and permissions

Static FSX MDLX conversion is supported; older FS2004 formats, animated/skinned parts and unimplemented material/effect features may need other work. Preview and XP12 lighting can differ. Leave source models and converted assets in your own collection unless you have explicit redistribution rights. Ship models/textures from third-party FSX collections are not part of a companion source-code distribution. The companion can be used separately from the SeaTraffic runtime.
