# SeaTraffic Studio

## Current distribution: SeaTraffic v3.5.1 (program v3.5)

Read [SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf](SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf) and [RELEASE_NOTES.md](../RELEASE_NOTES.md). All fourteen vessel types are supported in Route Studio and the XP12 map; use the illustrated key for map symbols. The updated SeaTraffic-LittleXpconnect-v3.5 download enables kinds 1–14 in Little Navmap; its upstream identity is unchanged. The optional XP-Ship-Studio-v3.5-Source.zip is a separate MIT-licensed converter source download requiring Python, Tkinter, NumPy and Pillow. It contains no vessel models or textures. Regions and the previously published sample route/vessel files are unchanged. For an upgrade, back up the plugin and Studio workspace; preserve your routes, vessel catalogue, assignments, settings, lighting and models. Install the new plugin binary AND map_icons/vessel_types.png together. Use the new Studio source and docs; keep your personal workspace. Legacy per-vessel/category map PNGs are no longer used; never remove a referenced model texture. See the new supplement for vessel import/deployment and longer ripple wakes. This Linux runtime requires GLIBC symbol versions up to 2.38; other library dependencies also apply. The public visibility configuration retains 20 km render / 75 km tracking; private preferences and ferry frequencies are not included. The existing Edition 3 manual and earlier supplements remain valid for historical and unchanged features.


Optional standalone configurator for SeaTraffic v3.5. Studio edits and previews configuration; the plugin delivers it in X-Plane. Ordinary SeaTraffic users do not need Studio.

Tested locally with Python 3.13.5 on Debian 13. Install Python with Tk support, then from the Studio directory run:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python seatraffic_gui.py
```

Dependency installation in a fresh environment remains a release acceptance check. Use one Studio instance at a time. See [Studio user guide](STUDIO_USER_GUIDE.md) for onboarding, regional management, editing, simulation and deployment.

The supplied public workspace/ and regions/ are included in the current distribution. Keep personal workspace changes, backups/, osm_cache/ and deployment_tests/ out of public source control. The application also stores preferences and map tiles under ~/.seatraffic_gui. Internet access is needed for uncached online maps and OSM downloads.

Software licence: LGPL 2.1, subject to inherited-source review. Artwork and route data have separate terms. See the release notes and licensing notices.

## New in v3.3

The standard 18-vessel fleet is preconfigured. See [Animated Smoke and Fleet Guide](V3.3-SMOKE-AND-FLEET.md) and the new Help menu entry. Studio settings and personal routes are not included.


**Edition 3 manual:** See SeaTraffic-User-and-Technical-Manual-Edition-3.pdf (also supplied as searchable Studio Help). Clean Studio includes two registered public regions, Worldwide and Great Britain, and the full 18-vessel catalogue. Browse model lists on-disk model files; the catalogue selector lists registered vessels.

## Import and deploy vessels in v3.5

Open the vessel catalogue and choose the intended vessel category before browsing the incoming OBJ8 model. Select the vessel, confirm its display name and dimensions, and complete registration; Studio checks its associated resources and prepares missing individual wakes. Preview the full saved OBJ8 mesh, and confirm that the registered vessel is enabled. Assign the vessel to the selected route in Assignments and save the route configuration. A registered model alone will not create a route or an assignment.

With X-Plane closed, deploy the vessel resources when a new vessel or its resources have changed, and deploy route configuration when a route or assignment has changed. These are separate operations. Check deployment history to confirm both succeeded; close and restart X-Plane. Rename a registered vessel in its catalogue details rather than altering the OBJ filename or catalogue identifier. The illustrated X-Plane map category key is available in Studio Help and the v3.5 supplement.

The optional XP Ship Studio converter is a separate MIT-licensed source distribution. Convert only models you have permission to use; inspect the final OBJ8 and associated textures before importing. No FSX models or textures are supplied with the converter.
