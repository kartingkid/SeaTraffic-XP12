# Changelog

## v3.5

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


## v3.4

SeaTraffic v3.4 adds automatic simulated vessel coordination to the Linux X-Plane 12 plugin, with matching Studio v3.4 configuration and help. The previous Edition 3 User and Technical Manual and scheduling and smoke supplements remain applicable, except where this supplement updates behaviour.

## What is new

- Head-on encounters: suitable ships move to starboard, pass with verified clearance, and recover their own routes. The planner checks buffered hull corridors and can try a narrower verified alternative.
- Crossing and following: bounded speed adjustment for suitable encounters, followed by a return to normal route speed.
- Terminals: occupancy and reservations, approach speed control and verified short departure holds to reduce berth congestion.
- Independent 3D render distance and aircraft-centred tracking radius, with presets suitable for local and general aviation flights. Little Navmap vessel reporting respects tracking coverage. Committed recovery can continue after a vessel leaves this coverage.
- Detailed collision diagnostics is a persistent X-Plane SeaTraffic menu option, off by default. Active avoidance is independent of diagnostic logging; key actions and failures remain recorded in Log.txt.
- Studio v3.4 adds a collision avoidance and tracking help topic and updates the visibility dialog help. Existing Edition 3 help is retained.

## Installation and settings

Use the v3.4 Linux plugin and optional v3.4 Studio. Close X-Plane before installation or Studio deployment. On an existing installation, back up and retain private assignments, routes, terminal and vessel settings, smoke configuration, prefs and visibility.conf; do not replace them with the sample configurations unless intended. Follow the installation and Little Navmap setup guides. Existing v3.1 LittleXpconnect and v3.3.1 Regions packages are retained unchanged; they are separate optional downloads, not new v3.4 components.

New packaged visibility defaults are 20 km 3D rendering and 75 km tracking. Studio can save other supported presets for future use and deploy only visibility.conf to an existing installation. The legacy missing/invalid visibility file fallback remains 20 km rendering and original tile coverage.

## Limitations

Avoidance is not guaranteed for all encounters. The planner depends on available X-Plane terrain/water probe results, route geometry, hull estimates, time and other traffic. Missing or invalid probes, insufficient clearance, crowded terminals or late entry may leave an encounter unresolved. Little Navmap icons are not physical hull outlines. Coverage exit is not the same event as route recovery. SeaTraffic is simulated marine traffic, not a real-world navigation aid.

Existing schedules, seasonal operation, docking, lights, wake effects, smoke and labels were checked in the development acceptance sequence. Performance is installation- and scenario-dependent.

See SeaTraffic-v3.4-Collision-Avoidance-Supplement.pdf for the new controls, log meanings and limitations.


## 3.3 — December 2026

- Animated native particle funnel smoke with four profiles and Off/Low/Medium/High intensity per funnel; independent persistent global smoke switch.
- Studio funnel geometry editor, geometry defaults and safe configuration of previously unconfigured vessel IDs.
- Automatic size-based profiles, extended fishing and military categories, and assignment report with visible-map scope.
- 18 supplied catalogue vessels, including the three Cunard vessels; individual wakes and earlier moving side ripples.
- Existing v3.2 scheduling, docking, labels, navigation lighting, wakes and Little Navmap behaviour retained.
- Regions package updated to retain the full v3.3 catalogue; Little Xpconnect is unchanged.

## 3.2 — December 2026

- Simulator UTC-driven scheduled departures, fleet count and departure interval.
- Optional daily departure windows and seasonal restrictions.
- Continuous operation remains available for existing routes.
- Studio scheduling validation and fleet-size advisory.
- Corrected runtime and Studio version identification.
- Preserves docking, lighting, wakes and optional Little Navmap integration.

Tested on Debian 13 x86-64 with X-Plane 12. Little Xpconnect and regional packages retain their v3.1 identifiers; they are unchanged. Other platforms are not validated. See the scheduling supplement and existing installation documentation.

## 3.1 — December 2026

- Vessel navigation lighting and illumination configuration.


## 3.0 — December 2026 production candidate

- Persistent route database identities, route IDs, catalogue and assignments.
- Configurable terminal alignment, offsets, dwell and route operating settings.
- Smooth acceleration/deceleration, heading smoothing and rounded intermediate turns; automatic legacy motion profiles.
- Optimised -O2 build and individual vessel wakes, with global Show wakes control.
- Optional Studio route editing, simulation, validation, deployment and verified restore.
- Maintainer accepted extended runtime, Mersey docking and Little Navmap operation on Debian 13. Public fleet, regional clean installation and redistribution review remain pending.


## 3.0 — November 2026 (locally validated)

### Added
- Separate bow and side wakes for three vessel-size categories.
- Nine stern wake stages across three vessel-size categories, with matching foam textures.
- Read-only vessel telemetry for optional modified Little Xpconnect integration.
- Linux installation, build and moving-map documentation.

### Changed
- Modernised the plugin for the tested X-Plane 12 Linux/Vulkan environment.
- Preserved vessel route positions across disable/enable within a session.
- Refined wake geometry, transparency and appearance.
- Removed obsolete wake-loading paths and separated historical development resources.

### Fixed
- Guarded active-route retrieval and traversal.
- Added waypoint bounds validation and safe handling of invalid route state.
- Addressed observed loading and runtime failures through staged testing.
- Optional connector normalises negative headings and validates vessel telemetry before forwarding boat records.

### Validation
Local packages passed installation and runtime testing in a separate simulator installation on the maintainer's workstation. Other platforms and clean-room compilation remain unverified. Public distribution is subject to corresponding source and asset rights requirements.

## Earlier versions
The original SeaTraffic project is credited to Jonathan Harris (Marginal). This changelog describes the modernisation, not a reconstructed history of all upstream releases.


## December 2026 production candidate

Added persistent route IDs, vessel assignment pools, terminal dwell/alignment, automatic motion profiles, rounded turns, individual wakes and optional Studio regional management, map editing, simulation and verified deployment/recovery. Public package acceptance remains pending.
