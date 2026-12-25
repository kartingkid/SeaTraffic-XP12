# SeaTraffic v3.5 — Vessel integration and visual enhancements

SeaTraffic for X-Plane 12 and SeaTraffic Route Studio now offer a more complete vessel import, configuration and simulation workflow.

## Highlights

- All fourteen runtime vessel categories are available throughout the Studio catalogue, import workflow and map representation, including fishing, military, tug and service/workboat.
- Category-aware incoming and registered vessel folders, content-based duplicate checking, measured vessel dimensions, and validated shared/individual wake resources.
- Guided import and catalogue enablement, clear vessel assignment status, and distinct vessel-only and route-only deployment workflows with validation and recovery.
- Complete-mesh OBJ8 previews in Studio, replacing triangle subsampling for registered models.
- A shared top-down 14-category map icon atlas, rotating with heading and remaining approximately constant in on-screen size when zooming. The manual supplement and Studio Help include an illustrated key of every symbol and its colour (X-Plane map only).
- Updated SeaTraffic-compatible Little Xpconnect category validation (1–14).
- Dimension- and speed-aware ripple wake duration, extended towards the stern trail. Existing bow, attached side and central stern wakes are preserved. The existing global 512-instance ripple limit remains.
- Offline v3.5 vessel integration help and a matching downloadable User and Technical Manual supplement.
- Optional XP Ship Studio FSX MDLX-to-OBJ8 conversion and combined-model export workflow (separate companion utility; not required to use SeaTraffic).

## Existing functions

The established v3.4 collision avoidance, route scheduling, docking/terminal controls, visibility/telemetry, animated smoke and navigation/illumination features remain.

## Upgrading

Back up the existing plugin configuration and Studio workspace. Replace program/plugin components using the distribution instructions, not by overwriting personal route, vessel or assignment data. Use the updated Little Xpconnect distribution if viewing new boat types in Little Navmap. The existing Edition 3 manual and earlier supplements continue to apply; see the v3.5 supplement for the new workflow.

The map atlas is shared by category, not by individual ship. Existing private per-vessel preview files can remain; do not remove texture files used by OBJ models. Custom imported models must have properly licensed local geometry and textures. No private FSX collection is required.

Wake reach is approximate, dependent on speed, heading changes, fade stages, and the available instance budget. Performance depends on traffic density and simulator configuration; no new personal ferry frequency or visibility setting is imposed as a public default.

## Optional companion downloads

- SeaTraffic-LittleXpconnect-v3.5 (Linux binary and source): all 14 vessel kinds.
- XP-Ship-Studio-v3.5-Source.zip: MIT-licensed converter source, with dependencies installed separately; no vessel assets.
