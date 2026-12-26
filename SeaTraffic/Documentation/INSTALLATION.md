# SeaTraffic v3.5 — Installation

## Current distribution: SeaTraffic v3.5.1 (program v3.5)

Read [SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf](SeaTraffic-v3.5-Vessel-Integration-Supplement.pdf) and [RELEASE_NOTES.md](../../RELEASE_NOTES.md). All fourteen vessel types are supported in Route Studio and the XP12 map; use the illustrated key for map symbols. The updated SeaTraffic-LittleXpconnect-v3.5 download enables kinds 1–14 in Little Navmap; its upstream identity is unchanged. The optional XP-Ship-Studio-v3.5-Source.zip is a separate MIT-licensed converter source download requiring Python, Tkinter, NumPy and Pillow. It contains no vessel models or textures. Regions and the previously published sample route/vessel files are unchanged. For an upgrade, back up the plugin and Studio workspace; preserve your routes, vessel catalogue, assignments, settings, lighting and models. Install the new plugin binary AND map_icons/vessel_types.png together. Use the new Studio source and docs; keep your personal workspace. Legacy per-vessel/category map PNGs are no longer used; never remove a referenced model texture. See the new supplement for vessel import/deployment and longer ripple wakes. This Linux runtime requires GLIBC symbol versions up to 2.38; other library dependencies also apply. The public visibility configuration retains 20 km render / 75 km tracking; private preferences and ferry frequencies are not included. The existing Edition 3 manual and earlier supplements remain valid for historical and unchanged features.


## Requirements

X-Plane 12 on Linux x86-64, glibc 2.38 or later, libGL.so.1, and permission to write to Resources/plugins. Debian 13 with AMD/Vulkan is the tested environment. Other platforms are unverified. Some legacy routes reference separately installed OpenSceneryX models. Python, Studio, Qt and compilers are not needed for the prebuilt runtime.

## Fresh installation (or clean replacement using the public sample data)

1. Close X-Plane. Move any existing SeaTraffic folder to a safe backup location outside Resources/plugins.
2. Extract the complete current repository Code ZIP or the Linux runtime release ZIP. The separate developer source archive is not a ready-to-install runtime.
3. Copy the supplied SeaTraffic folder into X-Plane 12/Resources/plugins/.
4. Verify that SeaTraffic/64/lin.xpl exists, with no extra nested SeaTraffic directory. Keep all supplied model, texture, icon and wake paths intact.
5. Start X-Plane near a covered route and check for moving vessels and the SeaTraffic plugin menu.

## Upgrade a personalised installation

With X-Plane and Studio closed, back up the complete existing plugin directory and Studio workspace outside Resources/plugins. For a previously working v3.4 or v3.5 development installation, preserve the user-owned route database, route assignments, route settings, route terminals, vessel catalogue, ship geometry and textures, wake resources, lighting/smoke configuration, region selections and preferences. Compare the new support resources with your installation before merging them; install the v3.5 binary and the shared `map_icons/vessel_types.png` atlas together. Do not copy the sample route/catalogue files over personal ones. Keep any PNG referenced by an OBJ8 model; retired standalone map icons are not model textures. For substantially older versions, use a separate clean installation of the complete runtime and migrate compatible user data through Studio rather than mixing unknown versions. Restart X-Plane after deploying changes.

## Select a region without Studio

The intended default runtime configuration is Worldwide. Great Britain is an alternative British Isles route collection, including international crossings. Close X-Plane and back up the existing configuration. Extract the selected regional package separately, then copy all five files together into the SeaTraffic plugin root:

- routes.txt
- ships.csv
- route_assignments.csv
- route_settings.csv
- route_terminals.csv

Use only matching configuration sets and compatible vessel resources. Replacing the set can replace personal edits and vessel catalogue entries; preserve them first. Do not mix route databases or delete model resources. Restart X-Plane. To return to Worldwide, repeat with its matching five files. No recompilation is required.

## Troubleshooting

| Symptom | Check |
|---|---|
| Plugin fails to load | Binary path, architecture, glibc, libGL and Log.txt |
| No vessels | Route coverage, model resources, external scenery and Log.txt |
| Missing wakes | Show wakes setting, route/vessel configuration and referenced OBJ/PNG files |
| No Little Navmap contacts | Optional matching modified connector; see LITTLENAVMAP_SETUP.md |

The 30 generic wake files are only part of the resource set; individual vessel wakes also need their referenced textures. Keep the entire supplied runtime together.

For source compilation see BUILD_LINUX.md and the Makefile. Back up the installed binary before replacing it. The optional modified Little Xpconnect connector is supplied as a separate v3.5 release asset.

SeaTraffic v3.5 retains compatibility with legacy continuous route settings. See the v3.2 scheduling supplement for timetable configuration.

## Fleet and region compatibility

Install the complete v3.5 runtime, including ships/, smoke/, ships.csv and vessel_smoke.csv. Use SeaTraffic-Regions-v3.3.1.zip for a regional configuration. Back up personal configuration first. Copy the chosen region's route files and standard ships.csv and vessel_smoke.csv together; do not replace them with older catalogue files. The region package does not replace model or smoke resources. Studio is optional.
