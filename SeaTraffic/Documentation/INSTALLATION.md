# SeaTraffic v3.4 — Installation

## Current release: SeaTraffic v3.4

**Use the v3.4 plugin and Studio.** Read [SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf](SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf) and [V3.4-RELEASE-NOTES.md](V3.4-RELEASE-NOTES.md) for the current collision avoidance, tracking and diagnostic behaviour. The Edition 3 manual and earlier supplements remain available for unchanged features. The new public package includes 20 km rendering and 75 km tracking. Keep personal settings and configurations when upgrading; do not replace them with the supplied sample data unintentionally. Detailed collision diagnostics is off by default; automatic collision avoidance remains active. LittleXpconnect and Regions downloads retain their previous versions. The following earlier guide text is retained for other installation, operation and reference details; this section supersedes its older version and visibility guidance.


## Requirements

X-Plane 12 on Linux x86-64, glibc 2.38 or later, libGL.so.1, and permission to write to Resources/plugins. Debian 13 with AMD/Vulkan is the tested environment. Other platforms are unverified. Some legacy routes reference separately installed OpenSceneryX models. Python, Studio, Qt and compilers are not needed for the prebuilt runtime.

## Install the runtime

1. Close X-Plane. Move any existing SeaTraffic folder to a safe backup location outside Resources/plugins.
2. Extract the complete Linux runtime release archive (not the GitHub source ZIP).
3. Copy the supplied SeaTraffic folder into X-Plane 12/Resources/plugins/.
4. Verify that SeaTraffic/64/lin.xpl exists, with no extra nested SeaTraffic directory. Keep all supplied model, texture, icon and wake paths intact.
5. Start X-Plane near a covered route and check for moving vessels and the SeaTraffic plugin menu.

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

For source compilation see BUILD_LINUX.md and the Makefile. Back up the installed binary before replacing it. The optional modified Little Xpconnect connector is supplied as a separate v3.1 release asset.

SeaTraffic v3.4 retains compatibility with legacy continuous route settings. See the v3.2 scheduling supplement for timetable configuration.

## Fleet and region compatibility

Install the complete v3.4 runtime, including ships/, smoke/, ships.csv and vessel_smoke.csv. Use SeaTraffic-Regions-v3.3.1.zip for a regional configuration. Back up personal configuration first. Copy the chosen region's route files and standard ships.csv and vessel_smoke.csv together; do not replace them with older catalogue files. The region package does not replace model or smoke resources. Studio is optional.
